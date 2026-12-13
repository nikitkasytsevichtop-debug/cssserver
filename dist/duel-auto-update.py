"""One-host, runtime-only Duel 2.5 deployment; default mode is read-only check."""
import bz2, contextlib, fcntl, hashlib, ipaddress, json, os, re, socket, stat, subprocess, sys
import tempfile, time, urllib.error, urllib.request, zipfile
from pathlib import Path
C=Path('/srv/css/game/cstrike')
W=Path('/var/www/css')
N=Path('/etc/nginx/sites-enabled/default')
B=Path('/root/duel-v25-backup-verified')
SM=C/'addons/sourcemod'
L=SM/'logs/duel1.log'
plug='addons/sourcemod/plugins/duel.smx'
vmt='materials/duel25/roster.vmt'
vtf='materials/duel25/roster.vtf'
hands='addons/sourcemod/plugins/duel_hands.smx'
heroes=('iskra','vector','rubezh','pulse')
materials=('ceramic','edge','fabric','joint','steel')+tuple(f'{hero}_{m}' for hero in heroes for m in ('arc','shell','strip'))
allowed={plug,hands,vmt,vtf}
allowed|={f'models/duel/rift/v_{hero}.{ext}' for hero in heroes for ext in ('mdl','vvd','dx90.vtx')}
allowed|={f'materials/models/duel/rift/{mat}.{ext}' for mat in materials for ext in ('vmt','vtf')}
old_smx={'609d58c5f8429c70407c36a8eaa617479e45b3dcfc4eb410cffd286a071da406'}
UNIT_DROP=Path('/etc/systemd/system/css.service.d/70-duel-slots.conf')
SLOT_CFG=C/'cfg/server.cfg'
wav='i_pick i_dash i_mark i_back i_ult i_win v_pick v_probe v_mist v_ult v_win pulse zip ping back charge fog'.split()
public_ip=str(ipaddress.IPv4Address(sys.argv[2] if len(sys.argv)>2 else '127.0.0.1'))
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def cmd(*args):
    return subprocess.run(args,check=True,timeout=22,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True).stdout
def read(p):return p.read_bytes()
def nonsym(p):
    need(p.is_absolute() and p.resolve()==p and not p.is_symlink(),'Unexpected filesystem link: '+str(p))
def put(p,b):
    nonsym(p);p.parent.mkdir(parents=True,exist_ok=True)
    s=p.stat() if p.exists() else None
    fd,n=tempfile.mkstemp(prefix='.duel-',dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(b)
            if s:os.fchown(f.fileno(),s.st_uid,s.st_gid)
            os.fchmod(f.fileno(),stat.S_IMODE(s.st_mode) if s else 0o644)
        os.replace(n,p)
    finally:
        if os.path.exists(n): os.unlink(n)
def server():
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
        s.settimeout(2)
        s.connect((public_ip,27015))
        q=b'\xff'*4+b'TSource Engine Query\0';s.send(q);d=s.recv(4096)
        if d[:5]==b'\xff'*4+b'A' and len(d)>=9:s.send(q+d[5:9]);d=s.recv(4096)
        need(d[:5]==b'\xff'*4+b'I','A2S_INFO unavailable')
        name,mp,folder,game,tail=d[6:].split(b'\0',4)
        need(folder==b'cstrike' and len(tail)>=9,'Unexpected game response')
        return dict(map=mp.decode(errors='replace'),players=tail[2],slots=tail[3],bots=tail[4],private=tail[7])
def must_idle(state,slots):
    need(state['private']==1 and state['slots']==slots,'Unexpected target server state')
    need(state['players']==0 and state['bots']==0,'Players or bots are connected; no restart')
def webfiles(data):
    web={}
    for k,v in data.items():
        if k not in (plug,hands):web[k]=v;web[k+'.bz2']=bz2.compress(v)
    return web
def cfg_updated(cfg,web):
    mark=b'location / { return 404; }'
    need(cfg.count(mark)==1 and b'root /var/www/css;' in cfg,'Unknown FastDL Nginx config')
    add=[]
    for path in web:
        name=('/'+path).encode()
        regex=rb'(?m)^\s*location\s*=\s*'+re.escape(name)+rb'\s*\{[^{}]*\}'
        hits=re.findall(regex,cfg)
        if hits:
            need(len(hits)==1,'Duplicate FastDL locations')
        elif name not in cfg:
            add.append(b'location = '+name+b' { expires 7d; }\n ')
        else: raise RuntimeError('Conflicting FastDL route')
    return cfg.replace(mark,b''.join(add)+mark)
def webget(path):
    req=urllib.request.Request('http://'+public_ip+'/'+path,headers={'Host':public_ip})
    with opener.open(req,timeout=4) as r:return r.read(5_000_000)
def webcheck(web):
    # nginx reload is asynchronous; test fresh HTTP connections after it settles.
    for k,v in web.items():
        end=time.monotonic()+12
        while True:
            try:need(webget(k)==v,'FastDL mismatch: '+k);break
            except (OSError,RuntimeError) as e:
                if time.monotonic()>end:raise RuntimeError('FastDL error: '+k+': '+str(e)) from e
                time.sleep(1.0)
    try: webget('cfg/server.cfg')
    except urllib.error.HTTPError as ex:need(ex.code==404,'Unexpected private-URL response')
    else: raise RuntimeError('FastDL private-path probe returned content')
    print('FastDL:',len(web),'asset routes verified; server.cfg not exposed',flush=True)
def slot_unit(fragment):
    starts=re.findall(rb'(?m)^ExecStart=(.+)$',fragment)
    need(len(starts)==1 and b'\\' not in starts[0] and b'srcds' in starts[0],
         'Unsupported systemd ExecStart; set four slots manually and recheck')
    line,n=re.subn(rb'(?<!\S)((?:-maxplayers_override|-maxplayers|\+maxplayers)\s+)2(?!\S)',rb'\g<1>4',starts[0])
    need(n==1 and len(re.findall(rb'(?<!\S)(?:-maxplayers_override|-maxplayers|\+maxplayers)(?=\s|$)',line))==1,
         'Unrecognized slot flag; set four slots manually and recheck')
    return b'[Service]\nExecStart=\nExecStart='+line+b'\n'
def slot_cfg(data):
    # Existing visibility override is separate from the actual engine capacity.
    return re.sub(rb'(?m)^(\s*sv_visiblemaxplayers[ \t]+)("?)2\2(?=[ \t]*(?://|\r?$))',
                  rb'\g<1>\g<2>4\g<2>',data)
def preflight(data):
    cmd('systemctl','is-active','css','nginx')
    for p in (C,W,B,SM,C/plug):nonsym(p)
    need(not B.exists(),'Existing backup; [status] or inspect before installing again')
    need(sha(read(C/plug)) in old_smx,'Unknown installed version, refusing replacement')
    need((SM/'plugins/adminmenu.smx').is_file(),'SourceMod admin menu missing')
    need(all((C/('sound/duel1/'+x+'.wav')).is_file() for x in wav),'Old audio assets missing')
    need(not (SM/'data/duel11.check').exists(),'Old bot test flag present')
    log=server();print('PRECHECK',log,flush=True);need(log['slots'] in (2,4),'Unknown player limit');must_idle(log,log['slots'])
    if log['slots']==2:
        need(not cmd('systemctl','show','css','-p','DropInPaths','--value').strip(),'Existing systemd drop-in; set four slots manually and recheck')
        base=Path(cmd('systemctl','show','css','-p','FragmentPath','--value').strip()).resolve(strict=True)
        need(base.name=='css.service' and not UNIT_DROP.exists(),'Unknown css unit')
    n=N.resolve(strict=True);nonsym(n);need(n.is_relative_to(Path('/etc/nginx')),'Unexpected Nginx path')
    web=webfiles(data);newcfg=cfg_updated(read(n),web)
    paths={C/k:v for k,v in data.items()}|{W/k:v for k,v in web.items()}
    for p,v in paths.items():
        nonsym(p)
        if p!=C/plug:need(not p.exists() or read(p)==v,'Existing asset differs: '+str(p))
    paths[n]=newcfg
    if log['slots']==2:
        paths[UNIT_DROP]=slot_unit(read(base));nonsym(SLOT_CFG)
        cfg=read(SLOT_CFG);updated=slot_cfg(cfg)
        if cfg!=updated:paths[SLOT_CFG]=updated
    return n,web,paths,log
def snapshot(paths):
    B.mkdir(mode=0o700)
    meta={}
    for i,(p,v) in enumerate(paths.items()):
        s=p.stat() if p.exists() else None
        name=f'original-{i}' if s else None
        if s:(B/name).write_bytes(read(p))
        meta[str(p)]={'name':name,'new':sha(v),'old':sha(read(p)) if s else None}
    (B/'state.json').write_text(json.dumps(meta))
    return meta
def restore(meta,only=None):
    for s,record in reversed(list(meta.items())):
        p=Path(s);nonsym(p)
        if only is not None and p not in only:continue
        if p.exists():need(sha(read(p)) in (record['new'],record['old']),'Cannot overwrite later changes: '+s)
        if record['name']:
            b=read(B/record['name']);need(sha(b)==record['old'],'Backup mismatch')
            if not p.exists() or read(p)!=b:put(p,b)
        elif p.exists():p.unlink()
def markers():
    return {p:p.stat().st_size for p in (SM/'logs').glob('errors_*.log')}
def wait_ready(mark,errors,old):
    end=time.monotonic()+70
    while time.monotonic()<end:
        time.sleep(2)
        if not L.exists():continue
        data=read(L)
        msg=data[mark:] if len(data)>=mark else data
        if ('DP_READY '+READY_VERSION+' map='+old['map']+' ').encode() not in msg:continue
        try:
            state=server();cmd('systemctl','is-active','css')
            need(state['map']==old['map'] and state['private']==1 and state['slots']==4,'Server did not come up with four slots and the same map/password setting')
        except (OSError,ValueError,subprocess.CalledProcessError):continue
        for p,start in markers().items():
            if start>errors.get(p,0):
                fresh=read(p)[errors.get(p,0):].lower()
                need(not any(x in fresh for x in (b'duel.smx',b'duel.sp',b'duel_protocol',b'duel_hands')),'New Duel SourceMod errors')
        print('DUEL '+READY_VERSION+' ACTIVE',state,flush=True)
        return
    raise RuntimeError('New plugin did not verify in time')
def install(data):
    n,web,paths,old=preflight(data)
    meta=snapshot(paths);touched=set();stopped=False;started=False
    try:
        for p,v in paths.items():
            if p==C/plug:continue
            if p.exists() and read(p)==v:continue
            put(p,v);touched.add(p)
        cmd('nginx','-t')
        if n in touched:cmd('systemctl','reload','nginx')
        webcheck(web)
        must_idle(server(),old['slots'])
        mark=L.stat().st_size if L.exists() else 0;errors=markers()
        cmd('systemctl','stop','css');stopped=True
        put(C/plug,data[plug]);touched.add(C/plug)
        if UNIT_DROP in touched:cmd('systemctl','daemon-reload')
        started=True;cmd('systemctl','start','css')
        wait_ready(mark,errors,old)
        print('Rollback backup kept at',B,flush=True)
    except BaseException:
        if started:subprocess.run(['systemctl','stop','css'],timeout=22,check=False)
        restore(meta,touched)
        if n in touched:cmd('nginx','-t');cmd('systemctl','reload','nginx')
        if UNIT_DROP in touched:cmd('systemctl','daemon-reload')
        if stopped:cmd('systemctl','start','css')
        (B/'AUTO_RESTORED').touch()
        print('AUTO RESTORED; previous deployment preserved',flush=True)
        raise

# Trusted, pinned updater. Fetched packages are READ AS DATA, never executed.
import base64, io, ssl, tarfile, zipfile
ROOT=Path('/var/lib/duel-update')
STATE=ROOT/'state.json'
FEED='https://raw.githubusercontent.com/nikitkasytsevichtop-debug/cssserver/main/dist/duel-feed.json'
RAW='https://raw.githubusercontent.com/nikitkasytsevichtop-debug/cssserver/'
ORIGINAL_HASH='609d58c5f8429c70407c36a8eaa617479e45b3dcfc4eb410cffd286a071da406'
SERVICE=Path('/etc/systemd/system/duel-update.service')
TIMER=Path('/etc/systemd/system/duel-update.timer')
PROGRAM=Path('/usr/local/sbin/duel-auto-update.py')
PUB_KEY=b'-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEAnt9bWc6EX7hah0k6u8GRJdcj+vBPZ8REc/RoeTP/3DY=\n-----END PUBLIC KEY-----\n'
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):
        raise RuntimeError('Unexpected HTTP redirect')
outbound=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
def download(url,limit):
    need(url.startswith(RAW),'Invalid release location')
    req=urllib.request.Request(url,headers={'User-Agent':'DuelProtocolUpdater/1','Cache-Control':'no-cache'})
    with outbound.open(req,timeout=12) as res:
        data=res.read(limit+1)
    need(0<len(data)<=limit,'Download size outside policy')
    return data
def manifest(data):
    envelope=json.loads(data)
    need(type(envelope)==dict and set(envelope)=={'payload','signature'},'Invalid signed envelope')
    body=base64.b64decode(envelope['payload'],validate=True)
    sig=base64.b64decode(envelope['signature'],validate=True)
    need(len(sig)==64 and len(body)<2048,'Malformed Ed25519 signature or manifest')
    with tempfile.TemporaryDirectory() as temp:
        q=Path(temp)
        for k,b in {'key':PUB_KEY,'manifest':body,'sig':sig}.items():(q/k).write_bytes(b)
        cmd('openssl','pkeyutl','-verify','-pubin','-inkey',str(q/'key'),'-rawin','-in',str(q/'manifest'),'-sigfile',str(q/'sig'))
    v=json.loads(body)
    need(type(v)==dict and set(v)=={'seq','version','commit','file','sha256','prior'},'Unknown manifest fields')
    need(type(v['seq']) is int and 0<v['seq']<10**8,'Bad sequence')
    need(all(isinstance(v[k],str) for k in ('version','commit','file','sha256','prior')),'Bad manifest types')
    need(re.fullmatch(r'[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}',v['version']),'Bad version')
    need(re.fullmatch(r'[a-f0-9]{40}',v['commit']),'Bad commit')
    need(re.fullmatch(r'dist/Duel-Protocol-[0-9][0-9.]{0,20}\.pyz',v['file']),'Bad package path')
    need(all(re.fullmatch(r'[a-f0-9]{64}',v[k]) for k in ('sha256','prior')),'Bad SHA-256')
    return v
def valid_asset(path,version):
    if path in allowed:return True
    v=version.replace('.','_')
    return bool(re.fullmatch(r'(?:materials/duel/releases/'+v+r'/[a-z0-9_/-]+\.(?:vmt|vtf)|'
         r'materials/models/duel/releases/'+v+r'/[a-z0-9_/-]+\.(?:vmt|vtf)|'
         r'models/duel/releases/'+v+r'/[a-z0-9_/-]+\.(?:mdl|vvd|dx90\.vtx))',path)
         and all(part not in ('','.','..') for part in path.split('/')))
def release(data,v):
    need(sha(data)==v['sha256'],'Package SHA-256 mismatch')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names=z.namelist()
        need(len(names)==3 and set(names)=={'__main__.py','manifest.json','assets.tar.xz'},'Unknown release format')
        need(z.getinfo('manifest.json').file_size<100000 and z.getinfo('assets.tar.xz').file_size<=12*1024**2,'ZIP exceeds bounds')
        checks=json.loads(z.read('manifest.json'))
        packed=z.read('assets.tar.xz')
        # Never import, read or run __main__.py from this archive.
    need(type(checks)==dict and 2<=len(checks)<=100 and plug in checks,'Invalid asset manifest')
    need(all(valid_asset(k,v['version']) and isinstance(h,str) and re.fullmatch(r'[a-f0-9]{64}',h) for k,h in checks.items()),'Asset outside the CS:S allowlist')
    total=0;blobs={}
    with tarfile.open(fileobj=io.BytesIO(packed),mode='r|xz') as t:
        for e in t:
            need(e.isfile() and e.name in checks and e.name not in blobs,'Unexpected or duplicate archive entry')
            total+=e.size;need(0<e.size<=4*1024**2 and total<=32*1024**2,'Runtime assets too large')
            b=t.extractfile(e).read();need(sha(b)==checks[e.name],'File SHA-256 mismatch')
            if e.name in (plug,hands):need(b[:4]==b'FFPS','Not a SourceMod plugin')
            elif e.name.endswith('.vtf'):need(b[:4]==b'VTF\0','Not a Source texture')
            elif e.name.endswith('.mdl'):need(b[:4]==b'IDST','Not a Source model')
            blobs[e.name]=b
    need(blobs.keys()==checks.keys(),'Missing runtime files')
    return blobs
def local_state():
    return json.loads(read(STATE)) if STATE.exists() else {'last':0}
def active_local(s,v,data):
    if sha(read(C/plug))!=sha(data[plug]):return False
    need(all((C/k).is_file() and sha(read(C/k))==sha(b) for k,b in data.items()),'Existing version is only partially installed')
    state=server();need(state['slots']==4 and state['private']==1,'Existing build does not have four private slots')
    need(('DP_READY '+v['version']+' map=').encode() in read(L)[-262144:],'Existing build not confirmed by server log')
    for k,b in webfiles(data).items():need(webget(k)==b,'Existing FastDL asset is unavailable: '+k)
    return True
def tick():
    global B, old_smx, READY_VERSION
    s=local_state()
    v=manifest(download(FEED,16384))
    if v['seq']<=s['last']:
        print('No newer signed release');return
    state=server()
    if state['players'] or state['bots']:
        print('Busy: no restart');return
    need(state['private']==1 and state['slots'] in (2,4),'Unexpected CS:S server')
    run_as=cmd('systemctl','show','css','-p','User','--value').strip()
    need(run_as and run_as not in ('root','0'),'CSS must run as a separate user')
    data=release(download(RAW+v['commit']+'/'+v['file'],12*1024**2),v)
    B=ROOT/('backup-'+str(v['seq']))
    READY_VERSION=v['version'];old_smx={v['prior']}
    if B.exists():
        if (B/'AUTO_RESTORED').exists():
            put(STATE,(json.dumps({'last':v['seq'],'failed':v['version']})+'\n').encode())
            print('Previously rolled back this release');return
        need(active_local(s,v,data),'Incomplete transaction: inspect backup before retry')
    elif not active_local(s,v,data):
        install(data)
    put(STATE,(json.dumps({'last':v['seq'],'active':v['version'],'game_sha':sha(data[plug])})+'\n').encode())
    print('DUEL UPDATE VERIFIED',v['version'],flush=True)
def bootstrap():
    need(os.geteuid()==0,'Run bootstrap as root')
    for p in (C, W, ROOT, PROGRAM, SERVICE, TIMER):
        nonsym(p)
    need(C.is_dir() and W.is_dir(),'This is not the expected CS:S host')
    cmd('systemctl','is-active','css','nginx')
    u=cmd('systemctl','show','css','-p','User','--value').strip()
    need(u and u not in ('root','0'),'CSS must run as a separate user')
    # Authenticate feed before installing anything. Nothing starts if GitHub or the signature fails.
    manifest(download(FEED,16384))
    svc=b'''[Unit]
Description=Duel Protocol signed release updater
After=network-online.target css.service nginx.service
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 /usr/local/sbin/duel-auto-update.py tick @@HOST@@
TimeoutStartSec=350
UMask=0077
PrivateTmp=true
NoNewPrivileges=true
ProtectHome=true
'''
    timer=b'''[Unit]
Description=Check for a signed Duel Protocol release
[Timer]
OnBootSec=2min
OnUnitInactiveSec=5min
AccuracySec=15s
Unit=duel-update.service
[Install]
WantedBy=timers.target
'''
    files={PROGRAM:read(Path(__file__)),SERVICE:svc.replace(b'@@HOST@@',public_ip.encode()),TIMER:timer}
    for path,b in files.items():
        need(not path.exists() or read(path)==b,'Won’t replace existing '+str(path))
    ROOT.mkdir(mode=0o700,parents=True,exist_ok=True)
    for path,b in files.items():
        if not path.exists():put(path,b)
    cmd('systemctl','daemon-reload');cmd('systemctl','enable','--now','duel-update.timer')
    print('DUEL UPDATE TIMER READY',flush=True)
    cmd('systemctl','start','--no-block','duel-update.service')
def main():
    action=sys.argv[1] if len(sys.argv)>1 else 'status'
    if action=='status':
        print(local_state(),flush=True)
        return
    need(action in ('setup','tick') and public_ip!='127.0.0.1','Usage: setup or tick followed by the VPS IPv4')
    if action=='setup':bootstrap();return
    with open('/run/lock/duel-v24-deploy.lock','a') as old_lock:
        fcntl.flock(old_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with open('/run/lock/duel-v25-deploy.lock','a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            tick()
if __name__=='__main__':main()
