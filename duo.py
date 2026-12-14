#!/usr/bin/env python3
"""Deploy Meme Duo to an existing Debian CS:S server. No password collection or external status reporting."""
import argparse, bz2, contextlib, fcntl, hashlib, io, json, os, re, shutil, socket, stat, subprocess, sys, tempfile, time, urllib.request, wave
from pathlib import Path
C=Path('/srv/css/game/cstrike')
W=Path('/var/www/css')
SM=C/'addons/sourcemod'
PL=SM/'plugins'
LOG=SM/'logs/memeduo.log'
N=Path('/etc/nginx/sites-enabled/default')
B=Path('/root/css-duo-backup-v1')
RAW='https://raw.githubusercontent.com/nikitkasytsevichtop-debug/cssserver/589307104fb393e9b85dcfd92a302b3472281270/cstrike/'
FILES={'addons/sourcemod/plugins/duo_welcome.smx': 'dfc9bcc1f8ecc1235033fc87d74f72ac696d973a80c21090856a69b1069fdad5', 'addons/sourcemod/plugins/memeduo.smx': '27333129420f7bc134ebaa85c82e2afc30eb6ebbf2363efcadd6499eef360842', 'materials/models/player/memeduo/gear.vmt': 'e956909bd0c5550843f911c7f4a3e23be53752db92902be081f24abfcff2bc66', 'materials/models/player/memeduo/gear.vtf': '831b76eca49f19f3268c63b4a4226b9411f83d7480840651767e2a717e95c66b', 'materials/models/player/memeduo/portraits.vmt': '63e3352226f4828171cc8412e48848f0ebc56a8711100e7307702c26a668a7da', 'materials/models/player/memeduo/portraits.vtf': '349b3b6328d216e6d60214e4da382d3876c40d42640b4a729b41071d0f93488f', 'models/player/memeduo/ct_focus.dx90.vtx': '89c7dff35d5bdfdcd71dd5b7981cf169f5fa76236814b336008e8664d004c130', 'models/player/memeduo/ct_focus.mdl': '976f5cb2337f1e50cd2844cfa9e3cd65a8fd679c57d577f792006b0bf8e855d5', 'models/player/memeduo/ct_focus.vvd': '93b10fef3f15f312a6c5b9e967f57e7faf0aed787ccc4ebb20b71d508abbbfd7', 'models/player/memeduo/t_chill.dx90.vtx': '79bb86f95f95a6a2bb49f4019db0d6ed959825b1b9c3be8b8843271ba9174c7a', 'models/player/memeduo/t_chill.mdl': '46b63c1845138d3f06ed0eb57eae763a24aa7513c2f7f4169a2c6ca693a9c397', 'models/player/memeduo/t_chill.vvd': 'b6e07bdada5fc58b0d4c34962f278138a45a283cb287093b81e152d79339127e'}
MUSIC='sound/memeduo/welcome_v1.wav'
WELCOME='addons/sourcemod/plugins/duo_welcome.smx'
LINKS='location / { return 404; }'
def need(ok,message):
    if not ok: raise RuntimeError(message)
def cmd(*args):
    return subprocess.run(args,capture_output=True,check=True,timeout=60,text=True).stdout.strip()
def paths():
    need(C.is_dir() and W.is_dir() and (PL/'adminmenu.smx').is_file(),'Check cstrike, FastDL, adminmenu paths')
    need(C.resolve()==C and W.resolve()==W and SM.resolve()==SM and PL.resolve()==PL,'Unexpected symlink')
    need(N.resolve().is_relative_to('/etc/nginx') and N.is_file(),'Check nginx config')
    need(cmd('systemctl','show','css','-p','User','--value') not in ('','0','root'),'Expected a non-root css service')
    cmd('systemctl','is-active','css','nginx')
def get_ip():
    cfg=(C/'cfg/server.cfg').read_text(errors='replace')
    m=re.search(r'(?im)^\s*sv_downloadurl\s+"?(https?://[^"\s]+)',cfg)
    return m[1].rstrip('/') if m else 'http://127.0.0.1'
def query():
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        sock.settimeout(2)
        sock.connect((ADDR,27015))
        q=b'\xff'*4+b'TSource Engine Query\0';sock.send(q);data=sock.recv(4096)
        if data[:5]==b'\xff'*4+b'A':sock.send(q+data[5:9]);data=sock.recv(4096)
        need(data[:5]==b'\xff'*4+b'I','A2S_INFO unavailable')
        name,mp,kind,title,info=data[6:].split(b'\0',4)
        need(kind==b'cstrike' and len(info)>=9,'Expected CS:S on port 27015')
        return info[2]-info[4]
def inspect():
    print('Plugins:',', '.join(p.name for p in sorted(PL.glob('*.smx'))))
    print('Music candidates:',', '.join(str(p.relative_to(C)) for p in tracks()))
def tracks():
    return [p for p in (C/'sound').rglob('*') if p.is_file() and p.suffix.lower() in ('.wav','.mp3') and p.parent.name!='memeduo' and (p.stat().st_size>500000 or re.search('intro|welcome|join|greet|connect|music',p.name,re.I))]
def music_choice(args):
    if args.models_only:return None,None
    plugins=[p for p in PL.glob('*.smx') if p.name!='duo_welcome.smx' and re.search(r'welcome|joinsound|join_sound|connectsound|connect_sound|joinmusic|join_music|intro_music',p.stem,re.I)]
    songs=tracks()
    if args.plugin:plugins=[PL/args.plugin]
    if args.sound:songs=[C/args.sound]
    if len(plugins)!=1 or len(songs)!=1:
        print('Music unchanged: source could not be identified unambiguously.');inspect()
        return None,None
    plugin=plugins[0];track=songs[0]
    need(plugin.parent==PL and plugin.suffix=='.smx' and plugin.is_file() and plugin.resolve()==plugin and plugin.name not in ('memeduo.smx','duo_welcome.smx','duel.smx','adminmenu.smx'),'Invalid old music plugin')
    need(track.is_file() and track.resolve()==track and track.is_relative_to(C/'sound') and track.suffix.lower() in ('.wav','.mp3'),'Invalid music file')
    print('Old welcome plugin:',plugin.name,' Track:',track.relative_to(C))
    return plugin,track
def pcm(track):
    # Rebuild a plain RIFF file with no cue, smpl or loop metadata.
    buf=io.BytesIO()
    try:
        with wave.open(str(track),'rb') as r:
            channels,width,hz=r.getnchannels(),r.getsampwidth(),r.getframerate()
            if r.getcomptype()!='NONE' or channels not in (1,2) or width not in (1,2) or hz not in (11025,22050,44100):raise wave.Error()
            need(0<r.getnframes()<=hz*600,'Invalid welcome duration')
            frames=r.readframes(r.getnframes())
    except (wave.Error,EOFError):
        need(shutil.which('ffmpeg'),'ffmpeg required to convert this track')
        frames=subprocess.run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file','-i',str(track),'-vn','-ar','22050','-ac','1','-f','s16le','pipe:1'],check=True,capture_output=True,timeout=90).stdout
        channels,width,hz=1,2,22050
    need(0<len(frames)<64000000,'Invalid sound size')
    with wave.open(buf,'wb') as w:
        w.setparams((channels,width,hz,0,'NONE','NONE'));w.writeframes(frames)
    return buf.getvalue()
def download(k):
    with urllib.request.urlopen(RAW+k,timeout=60) as r:b=r.read(12000000)
    need(hashlib.sha256(b).hexdigest()==FILES[k],'SHA256 mismatch '+k)
    return b
def nginx(cfg,assets):
    need(cfg.count(LINKS)==1 and 'root /var/www/css;' in cfg,'Unknown FastDL layout, no changes')
    extra=''
    for rel in assets:
        path='/'+rel
        if path not in cfg:extra+='location = '+path+' { expires 7d; }\n '
        else:need(re.search(r'location\s*=\s*'+re.escape(path)+r'\s*\{',cfg),'Conflicting nginx rule '+path)
    return cfg.replace(LINKS,extra+LINKS)
def safe(path):
    need(path.is_absolute() and path.resolve()==path and (not path.exists() or path.is_file()),'Unsupported path '+str(path))
def write(path,content,mode=0o644,uid=0,gid=0):
    safe(path)
    for p in reversed(path.parents):
        if not p.exists():p.mkdir(mode=0o755)
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(content);os.fchown(fd,uid,gid);os.fchmod(fd,mode)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def save(plan):
    need(not B.exists(),'Backup already exists. Use status or rollback.')
    B.mkdir(mode=0o700)
    info={}
    for i,p in enumerate(plan):
        safe(p);entry=None
        if p.exists():
            st=p.stat();entry=[str(i),stat.S_IMODE(st.st_mode),st.st_uid,st.st_gid]
            shutil.copyfile(p,B/str(i))
        info[str(p)]=entry
    (B/'restore.json').write_text(json.dumps(info))
    return info
def restore(info):
    for path,entry in reversed(list(info.items())):
        p=Path(path);safe(p)
        if entry:write(p,(B/entry[0]).read_bytes(),*entry[1:])
        else:p.unlink(missing_ok=True)
def webcheck(web):
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for k,data in web.items():
        end=time.monotonic()+10
        while True:
            try:
                req=urllib.request.Request('http://'+ADDR+'/'+k,headers={'Host':ADDR})
                with opener.open(req,timeout=5) as r:need(r.read(len(data)+1)==data,'FastDL mismatch '+k)
                break
            except Exception:
                if time.monotonic()>end:raise
                time.sleep(.5)
def wait_server(start,music):
    for i in range(50):
        time.sleep(1)
        if not LOG.is_file():continue
        txt=LOG.read_bytes()[start:]
        if b'DUO_READY models=1 enabled=1' not in txt or (music and b'DUO_MUSIC active=1' not in txt):continue
        try:query();cmd('systemctl','is-active','css');return
        except Exception:continue
    raise RuntimeError('No verified server response after restart')
def install(args):
    paths();need(query()==0,'Players connected. Retry when empty.')
    old,track=music_choice(args)
    data={k:download(k) for k in FILES if k!=WELCOME or track}
    if track:data[MUSIC]=pcm(track)
    web={}
    for k,v in data.items():
        if k.startswith(('materials/','models/','sound/')):
            web[k]=v;web[k+'.bz2']=bz2.compress(v)
    n=N.resolve()
    cfg=nginx(n.read_text(),web).encode()
    server={C/k:v for k,v in data.items()}
    if old:server[old]=None
    disabled=SM/'data/memeduo.disabled'
    if disabled.exists():server[disabled]=None
    public={W/k:v for k,v in web.items()}
    plan={**public,n:cfg,**server}
    for path in plan:safe(path)
    print('Verified',len(data),'runtime files. Music replacement:',bool(track),flush=True)
    if args.action=='check':return
    info=save(plan);stopped=False
    try:
        for path,v in public.items():write(path,v)
        write(n,cfg,*info[str(n)][1:]);cmd('nginx','-t');cmd('systemctl','reload','nginx')
        webcheck(web)
        need(query()==0,'Players joined during setup')
        start=LOG.stat().st_size if LOG.exists() else 0
        cmd('systemctl','stop','css');stopped=True
        for path,v in server.items():
            if v is None:path.unlink(missing_ok=True)
            else:write(path,v)
        cmd('systemctl','start','css');wait_server(start,bool(track))
        print('OK CS:S active, Duo enabled, FastDL verified. Music replaced:',bool(track))
    except BaseException:
        if stopped:subprocess.run(['systemctl','stop','css'],timeout=45)
        try:
            restore(info);cmd('nginx','-t');cmd('systemctl','reload','nginx')
        finally:
            if stopped:cmd('systemctl','start','css')
        B.rename(B.with_name(B.name+'-failed-'+str(time.time_ns())))
        raise
def main():
    global ADDR
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['status','check','install','rollback'],nargs='?',default='status')
    parser.add_argument('--plugin');parser.add_argument('--sound');parser.add_argument('--models-only',action='store_true')
    parser.add_argument('--ip')
    args=parser.parse_args()
    ADDR=args.ip or urllib.parse.urlsplit(get_ip()).hostname
    if args.action=='status':
        inspect();print('Duo installed:',(PL/'memeduo.smx').exists(),'Backup:',B.exists());return
    need(os.geteuid()==0,'Run from VPS root console')
    with open('/run/lock/css-duo.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if args.action=='rollback':
            info=json.loads((B/'restore.json').read_text())
            if subprocess.run(['systemctl','is-active','--quiet','css']).returncode==0:need(query()==0,'Players connected')
            cmd('systemctl','stop','css')
            try:restore(info);cmd('nginx','-t');cmd('systemctl','reload','nginx')
            finally:cmd('systemctl','start','css')
            B.rename(B.with_name(B.name+'-restored-'+str(time.time_ns())))
            print('Restored')
        else:install(args)
if __name__=='__main__':
    try:main()
    except Exception as e:sys.exit('ERROR: '+str(e))
