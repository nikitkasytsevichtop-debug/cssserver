#!/usr/bin/python3
"""Duel Protocol 2.5.0. Default: read-only diagnosis. --apply: one guarded repair.
Use python3 -I as root. No changes to the updater, timer, signing key or prior backups.
Only retries an intact 2.4.0 deployment. A successful install restarts idle CS:S.
"""
import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import time
from contextlib import ExitStack

PROGRAM = Path('/usr/local/sbin/duel-auto-update.py')
EXPECTED = '899c9ca8abc3635801ec29a8d5cfbac2720325b5d0eaea29783016ecea74cfdf'
PACKAGE = 'ee0c89656178ab88a7490f1a331960844b16907c04b910ced5c26efd792bea63'
PREVIOUS = '609d58c5f8429c70407c36a8eaa617479e45b3dcfc4eb410cffd286a071da406'
CURRENT = 'c79c4c10b13d49fe1edf794523a57401e6bb967c4ca3d3e0d0ecf70b73d2fd96'

def require(cond, message):
    if not cond:
        raise RuntimeError(message)

def load(host):
    require(PROGRAM.resolve(strict=True) == PROGRAM, 'Unexpected updater path')
    info = PROGRAM.stat()
    require(info.st_uid == 0 and not info.st_mode & 0o022, 'Unsafe updater ownership')
    require(hashlib.sha256(PROGRAM.read_bytes()).hexdigest() == EXPECTED, 'Different updater build')
    spec = importlib.util.spec_from_file_location('duel_pinned', PROGRAM)
    u = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    args = sys.argv
    try:
        sys.argv = [str(PROGRAM), 'status', host]
        spec.loader.exec_module(u)
    finally:
        sys.argv = args
    return u

def inspect(u):
    s = u.local_state()
    h = u.sha(u.read(u.C / u.plug))
    print('Plugin on disk:', {PREVIOUS:'2.4.0', CURRENT:'2.5.0'}.get(h,'unknown'))
    print('Update state:', {k:s[k] for k in ('last','active','failed') if k in s})
    print('Rollback marker:', (u.ROOT/'backup-250/AUTO_RESTORED').exists())
    if u.L.is_file():
        for line in reversed(u.read(u.L)[-262144:].splitlines()):
            if b'DP_READY ' in line:
                print('Last DP_READY:', line.split(b'DP_READY ')[-1].split()[:1])
                break
    print('Server:', u.server(), flush=True)
    return s, h

def public_dirs(u, data):
    # Only new public asset trees. Never chmod system, plugin, backup or config paths.
    dirs = set()
    for base in (u.C, u.W):
        for name in data:
            if name in (u.plug, u.hands):
                continue
            path = Path(name)
            require(path.parts[0] in ('models','materials') and '..' not in path.parts,
                    'Unexpected asset path')
            for parent in path.parents:
                if parent.parts:
                    dirs.add(base / parent)
    return sorted(dirs, key=lambda p:(len(p.parts),str(p)))

def prepare_dirs(u, data, owner=0):
    dirs = public_dirs(u, data)
    change = []
    for p in dirs:
        u.nonsym(p)
        if not p.exists():
            change.append(p)
            continue
        st = p.lstat()
        require(stat.S_ISDIR(st.st_mode), 'Expected directory: '+str(p))
        if st.st_mode & 0o001:
            continue
        require(st.st_uid == owner and stat.S_IMODE(st.st_mode) == 0o700,
                'Inspect restricted directory: '+str(p))
        require(all(item in dirs for item in p.iterdir()), 'Not an empty asset tree: '+str(p))
        change.append(p)
    for p in change:
        u.nonsym(p)
        if not p.exists():
            p.mkdir(mode=0o755)
        fd = os.open(p, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
        try:
            require(os.fstat(fd).st_uid == owner,'Unexpected directory owner')
            os.fchmod(fd,0o755)
        finally:
            os.close(fd)
    print('Prepared asset directories:',len(change),flush=True)

def repair(u, s, h):
    require(s.get('last',0) < 250 or (s.get('last') == 250 and
            (s.get('failed') == '2.5.0' or h == CURRENT)), 'Unexpected update history')
    require(h in (PREVIOUS,CURRENT),'Unknown installed plugin')
    u.cmd('systemctl','is-active','css')
    u.cmd('systemctl','is-active','nginx')
    user = u.cmd('systemctl','show','css','-p','User','--value').strip()
    require(user and user not in ('root','0'),'Unexpected service account')
    state = u.server()
    require(state['slots'] in (2,4),'Unexpected slots')
    u.must_idle(state,state['slots'])
    v = u.manifest(u.download(u.FEED,16384))
    require((v['seq'],v['version'],v['prior'],v['sha256']) ==
            (250,'2.5.0',PREVIOUS,PACKAGE), 'Release changed. Review before retry')
    data = u.release(u.download(u.RAW+v['commit']+'/'+v['file'],12*1024**2),v)
    require(u.sha(data[u.plug]) == CURRENT,'Unexpected plugin')
    u.nonsym(u.ROOT)
    u.nonsym(u.STATE)
    if h == CURRENT:
        require(u.active_local(s,v,data),'Existing deployment needs inspection')
        print('DUEL UPDATE VERIFIED 2.5.0 (already installed)')
        return
    original = u.ROOT/'backup-250'
    u.nonsym(original)
    if original.exists():
        require((original/'AUTO_RESTORED').is_file(), 'Incomplete previous transaction')
    u.B = u.ROOT/('backup-250-retry-'+str(time.time_ns()))
    u.READY_VERSION = '2.5.0'
    u.preflight(data)
    prepare_dirs(u,data)
    u.install(data)
    u.put(u.STATE,(json.dumps({'last':250,'active':'2.5.0','game_sha':CURRENT})+'\n').encode())
    print('DUEL UPDATE VERIFIED 2.5.0')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('host',help='VPS IPv4')
    parser.add_argument('--apply',action='store_true')
    args = parser.parse_args()
    require(os.geteuid()==0,'Run as root')
    os.umask(0o077)
    u = load(args.host)
    if not args.apply:
        inspect(u)
        for p in public_dirs(u,{k:None for k in u.allowed}):
            if p.is_dir() and not p.stat().st_mode & 1:
                print('Restricted:',p)
        return
    with ExitStack() as stack:
        for version in ('24','25'):
            fd = os.open('/run/lock/duel-v'+version+'-deploy.lock',
                         os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW,0o600)
            stack.callback(os.close,fd)
            fcntl.flock(fd,fcntl.LOCK_EX | fcntl.LOCK_NB)
        repair(u,*inspect(u))

if __name__ == '__main__':
    try:
        main()
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
        sys.exit('STOP: '+str(error))
