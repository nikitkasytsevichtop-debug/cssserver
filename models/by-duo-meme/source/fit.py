"""Run with Blender 4.x in background. Transfer the two reference meshes to a local ValveBiped SMD."""
from pathlib import Path
import mathutils as mu
import sys,re
folder=Path(__file__).resolve().parent
def read(file):
    stream=file.open(encoding='utf-8-sig',errors='replace')
    header=[]
    names={}; parents={}; loc={}
    mode=''
    for line in stream:
        s=line.strip()
        if s=='triangles':break
        header.append(line)
        if s in ['nodes','skeleton','end']:
            mode=s
        elif mode=='nodes' and '"' in s:
            i,n,p=s.split('"')[:3]
            names[int(i)]=n.lower()
            parents[int(i)]=int(p.split()[0])
        elif mode=='skeleton' and s and s[0].isdigit():
            t=s.split();i=int(t[0])
            m=mu.Euler(list(map(float,t[4:7])),'XYZ').to_matrix().to_4x4()
            m.translation=mu.Vector(list(map(float,t[1:4])))
            loc[i]=m
    def world(i):
        return loc[i] if parents[i]<0 else world(parents[i])@loc[i]
    pts={name:world(i).translation for i,name in names.items()}
    return stream,''.join(header),names,parents,pts
def fit(code,ref,out):
    stream,_,names,parents,pts=read(folder/(code+'.smd'))
    target,header,new,_,dst=read(ref)
    target.close()
    index={v:i for i,v in new.items()}
    prefix='valvebiped.bip01_'
    for k in ('pelvis','head1','l_hand','r_hand','l_foot','r_foot'):
        if prefix+k not in dst:raise ValueError('Missing reference bone '+prefix+k)
    def basis(p):
        up=(p[prefix+'head1']-p[prefix+'pelvis']).normalized()
        left=(p[prefix+'l_thigh']-p[prefix+'r_thigh']).normalized()
        back=up.cross(left).normalized()
        return mu.Matrix([back.cross(up),back,up]).transposed()
    orient=basis(dst)@basis(pts).transposed()
    scale=(dst[prefix+'head1']-dst[prefix+'pelvis']).length/(pts[prefix+'head1']-pts[prefix+'pelvis']).length
    if not .65<scale<1.4:raise ValueError('Unexpected skeleton scale')
    maps={}
    for i,k in names.items():
        if k not in dst:
            maps[i]=maps[parents[i]]
            continue
        choices=[n for j,n in names.items() if parents[j]==i and n in dst]
        if k.endswith('pelvis'):choices=[]
        if k.endswith('hand'):choices=[n for n in choices if n.endswith('finger2')]
        if k.endswith('spine4'):choices=[n for n in choices if n.endswith('neck1')]
        r=orient.copy()
        linear=r*scale
        if choices:
            tail=choices[0];a=pts[tail]-pts[k];b=dst[tail]-dst[k]
            if min(a.length,b.length)>.001:
                r=(orient@a).rotation_difference(b).to_matrix()@orient
                axis=a.normalized()
                stretch=mu.Matrix.Identity(3)*scale+mu.Matrix([[x*y for x in axis] for y in axis])*(b.length/a.length-scale)
                linear=r@stretch
        maps[i]=(index[k],linear,dst[k]-linear@pts[k],r)
    with out.open('w',encoding='utf8') as f:
        f.write(header+'triangles\n')
        for line in stream:
            t=line.split()
            if len(t)<10:
                f.write(line);continue
            p=mu.Vector(list(map(float,t[1:4])));n=mu.Vector(list(map(float,t[4:7])))
            v=mu.Vector();normal=mu.Vector();weights={}
            for j in range(10,len(t),2):
                bone,m,d,r=maps[int(t[j])];w=float(t[j+1])
                v+=(m@p+d)*w;normal+=(r@n)*w;weights[bone]=weights.get(bone,0)+w
            normal.normalize()
            f.write('0 '+' '.join('%.7f'%x for x in (*v,*normal))+' '+' '.join(t[7:9])+' '+str(len(weights))+' '+' '.join('%s %.7f'%e for e in weights.items())+'\n')
    stream.close()
    print('Wrote',out)
if __name__=='__main__':
    args=sys.argv[sys.argv.index('--')+1:]
    ref=Path(args[0]).resolve()
    for code in ('atlas','bison'):
        fit(code,ref,folder/(code+'_fit.smd'))
