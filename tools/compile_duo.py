"""Small single-LOD Source 1 mesh compiler for the two original Duo models.
Use installed Steam CS:S skeleton metadata. No stock meshes, textures or animations are embedded.
python3 tools/compile_duo.py /path/to/cstrike
"""
import sys,json,math,zlib
from pathlib import Path
from struct import pack,pack_into,unpack_from
from source_io import vpk,fit,cross,unit,sub
base=Path(__file__).resolve().parents[1]
src=base/'source'
out=base/'cstrike/models/player/memeduo'
palette=json.loads((src/'palette.json').read_text())
class Bin(bytearray):
    def alloc(self,n):
        k=len(self);self.extend(bytes(n));return k
    def at(self,k,f,*args):pack_into('<'+f,self,k,*args)
    def add(self,f,*args):self.extend(pack('<'+f,*args))
    def align(self):self.alloc(-len(self)%4)
def read_rig(d):
    def get(f,k):return unpack_from('<'+f,d,k)
    def text(k,o=0):
        start=k+get('i',k+o)[0]
        return d[start:d.index(0,start)].decode('ascii')
    if d[:4]!=b'IDST' or get('i',4)[0] not in (44,48):raise ValueError('Unsupported reference format')
    n,a=get('ii',156)
    if n!=50: raise ValueError('Unexpected skeleton, check the installed CS:S build')
    bones=[];points={}
    for i in range(n):
        k=a+216*i
        name=text(k);parent=get('i',k+4)[0]
        rest=get('32f',k+32)
        m=get('12f',k+96)
        points[name.split('Bip01_')[-1]]=tuple(-sum(m[t*4+j]*m[t*4+3] for t in range(3)) for j in range(3))
        bones.append((name,parent,rest,get('i',k+160)[0]))
    assert points['L_Thigh'][0]>points['R_Thigh'][0]
    return bones,points,get,text
def mesh(name,rig):
    bones,pts,_,_=rig
    ids={b[0].split('Bip01_')[-1]:i for i,b in enumerate(bones)}
    ref,objects=json.loads((src/(name+'.json')).read_text())
    # One transform per segment. Keep accessories rigid. Blend the waist and torso.
    transforms={}
    for bn,(a,b,_) in ref.items():
        c=pts[bn];d=tuple(x+y for x,y in zip(c,sub(b,a)))
        tail={'Thigh':'Calf','Calf':'Foot','UpperArm':'Forearm','Forearm':'Hand'}.get(bn[2:])
        if tail: d=pts[bn[:2]+tail]
        if bn.endswith('_Hand'):
            axis=unit(sub(pts[bn[:2]+'Finger2'],c))
            d=tuple(x+math.dist(a,b)*y for x,y in zip(c,axis))
        if bn in ('Spine','Spine2','Pelvis','Head1'):
            off=(0,-.55,3.1) if bn!='Head1' else (0,-.4,3.35)
            c=tuple(x+y for x,y in zip(a,off));d=tuple(x+y for x,y in zip(b,off))
        transforms[bn]=fit(a,b,c,d)
    groups=[([],[]),([],[])]
    for bn,col,vertices,faces,uv,loops,normals in objects:
        # The second waist pouch was authored after the opposite glove.
        if bn.endswith('Hand') and max(abs(p[0]) for p in vertices)<10:bn='Pelvis'
        move,rotate=transforms[bn];index=ids[bn]
        vs,fs=groups[int(bool(uv))]
        if not uv:
            j=palette.index(col);st=((j%8+.5)/8,(j//8+.5)/8)
        seen={}
        for fi,face in enumerate(faces):
            tri=[]
            for li,vi in enumerate(face):
                if uv:
                    u,v=uv[loops[fi][li]];st=(u,1-v)
                key=vi,st
                if key not in seen:
                    p=vertices[vi];pos=move(p);normal=unit(rotate(normals[vi]))
                    weights=[(index,1.0)]
                    if bn in ('Spine','Spine2'):
                        anchors=[(37,'Pelvis'),(41,'Spine'),(45,'Spine1'),(50,'Spine2'),(56,'Spine4')]
                        h=max(37,min(56,p[2]))
                        for (z,l),(w,r) in zip(anchors,anchors[1:]):
                            if z<=h<=w:
                                f=(h-z)/(w-z)
                                weights=[(ids[k],v) for k,v in [(l,1-f),(r,f)] if v>0]
                                break
                    if bn.endswith('Thigh') and p[2]>33:
                        f=min(.9,(p[2]-33)/6)
                        weights=[(index,1-f),(ids['Pelvis'],f)]
                    if bn.endswith('UpperArm') and p[2]>54:
                        f=min(.48,(p[2]-54)*.085)
                        weights=[(index,1-f),(ids[bn[:2]+'Clavicle'],f)]
                    seen[key]=len(vs)
                    vs.append((pos,normal,st,sorted(weights,key=lambda x:-x[1])))
                tri.append(seen[key])
            fs.append(tri[::-1])
    return groups
def vertex_files(groups,crc):
    total=sum(len(v) for v,_ in groups)
    assert total<65535
    v=Bin();v.add('4sIIi8i4i',b'IDSV',4,crc,1,*([total]*8),0,64,64,64+48*total)
    tan=Bin()
    for vs,_ in groups:
        for pos,n,st,w in vs:
            v.add('3f4B8f',*([s for i,s in w]+[0.]*(3-len(w))),*([i for i,s in w]+[0]*(3-len(w))),len(w),*pos,*n,*st)
            t=unit(cross((0,0,1) if abs(n[2])<.95 else (0,1,0),n))
            tan.add('4f',*t,1.)
    v.extend(tan)
    x=Bin();x.add('iiHHiIiii',7,24,53,9,3,crc,1,36,1);x.add('i',44);x.add('ii',0,8)
    x.add('ii',1,8);x.add('ii',1,8);x.add('iif',len(groups),12,0.)
    start=x.alloc(9*len(groups))
    for j,(vs,fs) in enumerate(groups):
        k=start+9*j
        chunks=[fs[i:i+9000] for i in range(0,len(fs),9000)]
        a=x.alloc(25*len(chunks));x.at(k,'iiB',len(chunks),a-k,0)
        for q,tris in enumerate(chunks):
            g=a+25*q
            ids={i:u for u,i in enumerate(dict.fromkeys(i for f in tris for i in f))}
            hw={b:h for h,b in enumerate(sorted(set(b for i in ids for b,w in vs[i][3])))}
            assert len(hw)<=53
            vx=len(x)
            for i in ids:
                w=vs[i][3];x.add('4BH3b',0,1,2,len(w),i,*([hw[b] for b,_ in w]+[0]*(3-len(w))))
            ix=len(x)
            for f in tris:x.add('3H',*(ids[i] for i in f))
            strip=len(x);x.add('4iHBii',3*len(tris),0,len(ids),0,max(len(vs[i][3]) for i in ids),1,len(hw),27)
            for b,h in hw.items():x.add('ii',h,b)
            x.at(g,'6iB',len(ids),vx-g,3*len(tris),ix-g,1,strip-g,2)
    return v,x
def model(name,rig,groups,crc):
    bones,pts,get,text=rig
    d=Bin(408);strings=[]
    def label(k,name,rel=None):strings.append((k,name,k if rel is None else rel))
    def table(off,n,size):
        d.align();p=d.alloc(n*size);d.at(off,'ii',n,p);return p
    bounds=(-31,-19,-3,31,20,88)
    d.at(0,'4siI64s',b'IDST',48,crc,('player/memeduo/'+name+'.mdl').encode())
    d.at(80,'18fi',0,0,73,0,0,39,-13,-13,0,13,13,72,*bounds,68)
    d.at(328,'fi',90.,1)
    n=len(bones);a=table(156,n,216)
    for i,(nm,parent,rest,flags) in enumerate(bones):
        k=a+i*216;label(k,nm)
        d.at(k+4,'7i32fi',parent,*([-1]*6),*rest,flags|1024)
        d.at(k+172,'i',-1);label(k+176,'flesh',k);d.at(k+180,'i',1)
    d.at(364,'i',len(d));d.extend(bytes(sorted(range(n),key=lambda i:bones[i][0].lower())))
    # Technical interfaces used for animation and hit registration.
    count,old=get('ii',172);assert count==1
    count,ofs=get('ii',old+4);a=table(172,1,12);label(a,'default')
    d.at(a+4,'ii',count,12)
    for i in range(count):
        k=d.alloc(68);d.at(k,'ii6f',*get('ii6f',old+ofs+68*i))
    for field,size,fmt in [(240,92,'ii12f'),(300,20,'i3f')]:
        count,old=get('ii',field);a=table(field,count,size)
        for i in range(count):
            k=a+size*i;label(k,text(old+i*size));d.at(k+4,fmt,*get(fmt,old+size*i+4))
    count,old=get('ii',284);a=table(284,count,16)
    for i in range(count):
        k=a+16*i;o=old+16*i;label(k,text(o));typ,m,ptr=get('iii',o+4)
        d.at(k+4,'iii',typ,m,len(d)-k)
        for q in range(m):d.add('i3f3f',*get('i3f',o+ptr+28*q),0.,0.,0.)
    count,old=get('ii',320);a=table(320,count,32)
    for i in range(count):d.at(a+32*i,'i2fi',*get('i2fi',old+32*i))
    count,old=get('ii',336);a=table(336,count,8)
    for i in range(count):
        k=a+8*i;label(k+4,text(old+8*i,4),k)
    # A local neutral sequence, all movement sequences resolve via CS:S shared libraries.
    a=table(180,1,100);label(a+4,'@duo_reference',a)
    d.at(a,'i',-a);d.at(a+8,'fii',30.,0,1);d.at(a+56,'i',100);d.add('4B',255,0,0,0)
    a=table(188,1,212);label(a+4,'duo_reference',a);label(a+8,'',a)
    d.at(a,'i',-a);d.at(a+16,'ii',-1,1);d.at(a+32,'6f',*bounds)
    d.at(a+56,'7i',1,212+4*n,0,1,1,-1,-1);d.at(a+104,'ff',.2,.2)
    d.at(a+156,'i',212);d.add(str(n)+'f',*([1.]*n));d.add('i',0)
    a=table(204,2,64);label(a,'gear');label(a+64,'portraits')
    a=table(212,1,4);label(a,'models/player/memeduo/',0)
    d.at(220,'iii',2,1,len(d));d.add('hh',0,1)
    a=table(232,1,16);label(a,'body');d.at(a+4,'iii',1,1,16)
    m=d.alloc(148);total=sum(len(v) for v,_ in groups)
    d.at(m,'64sif3i',b'duo',0,90.,len(groups),148,total)
    offset=0
    for i,(vs,fs) in enumerate(groups):
        k=d.alloc(116);d.at(k,'4i',i,m-k,len(vs),offset);d.at(k+32,'i',i)
        d.at(k+52,'8i',*([len(vs)]*8));offset+=len(vs)
    label(308,'flesh',0);label(348,'',0);label(312,'',0)
    for k,s,rel in strings:
        d.at(k,'i',len(d)-rel);d.extend(s.encode('ascii')+b'\0')
    d.align();d.at(76,'i',len(d))
    return d
def compile_pair(game):
    out.mkdir(exist_ok=True,parents=True)
    for name,stock in [('ct_focus','ct_urban'),('t_chill','t_leet')]:
        rig=read_rig(vpk(game/'cstrike_pak_dir.vpk','models/player/'+stock+'.mdl'))
        groups=mesh(name,rig)
        crc=zlib.crc32((src/(name+'.json')).read_bytes()+b'duo-1.0')
        v,x=vertex_files(groups,crc)
        d=model(name,rig,groups,crc)
        for ext,data in [('mdl',d),('vvd',v),('dx90.vtx',x)]:
            (out/(name+'.'+ext)).write_bytes(data)
        print(name,len(rig[0]),'bones',sum(len(g[0]) for g in groups),'vertices',sum(len(g[1]) for g in groups),'triangles')
if __name__=='__main__':compile_pair(Path(sys.argv[1]))
