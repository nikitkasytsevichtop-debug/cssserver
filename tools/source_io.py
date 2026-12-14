import math,struct
def vpk(path,wanted):
    with path.open('rb') as f:
        sig,ver,size=struct.unpack('<III',f.read(12))
        if sig!=0x55aa1234 or ver not in (1,2): raise ValueError('Unsupported VPK')
        if ver==2:f.read(16)
        start=f.tell()+size
        def string():
            s=bytearray()
            while True:
                c=f.read(1)
                if not c:raise EOFError(path)
                if c==b'\0':return s.decode('utf-8','replace')
                s.extend(c)
        while (ext:=string()):
            while (folder:=string()):
                while (name:=string()):
                    crc,pre,arc,off,n,end=struct.unpack('<IHHIIH',f.read(18))
                    head=f.read(pre)
                    if (folder+'/'+name+'.'+ext).lower().replace('\\','/')!=wanted:continue
                    if arc==32767:
                        f.seek(start+off);return head+f.read(n)
                    with path.with_name(path.name[:-7]+f'{arc:03d}.vpk').open('rb') as a:
                        a.seek(off);return head+a.read(n)
    raise FileNotFoundError(wanted)
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def add(a,b):return tuple(x+y for x,y in zip(a,b))
def scale(a,s):return tuple(x*s for x in a)
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def cross(a,b):return tuple(a[i-2]*b[i-1]-a[i-1]*b[i-2] for i in range(3))
def unit(a):return scale(a,1/math.hypot(*a))
def fit(a,b,c,d):
    f=sub(b,a);g=sub(d,c);u=unit(f);v=unit(g);h=cross(u,v);k=1/(1+dot(u,v))
    def rotate(x):
        y=cross(h,x)
        return add(add(x,y),scale(cross(h,y),k))
    def move(p):
        r=sub(p,a)
        return add(c,rotate(add(r,scale(u,dot(r,u)*(math.hypot(*g)/math.hypot(*f)-1)))))
    return move,rotate
