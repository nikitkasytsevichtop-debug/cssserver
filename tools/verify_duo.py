"""Read back the packed mesh and validate references across MDL, VVD and VTX."""
from pathlib import Path
import math, struct, json
root=Path(__file__).resolve().parents[1]
def check(name):
    read=lambda ext:(root/'cstrike/models/player/memeduo'/(name+'.'+ext)).read_bytes()
    m,v,x=map(read,['mdl','vvd','dx90.vtx'])
    get=lambda d,k,f:struct.unpack_from('<'+f,d,k)
    def string(k,rel):
        start=get(m,k,'i')[0]+rel
        return m[start:m.index(0,start)].decode('ascii')
    assert m[:4]==b'IDST' and v[:4]==b'IDSV' and len(m)==get(m,76,'i')[0]
    assert m[8:12]==v[8:12]==x[16:20]
    assert get(m,156,'i')[0]==50
    assert get(m,336,'i')[0]==2
    assert get(m,204,'i')[0]==2
    cd=get(m,216,'i')[0];md=get(m,208,'i')[0]
    for i in range(2):
        k=md+64*i
        path=root/'cstrike/materials'/string(cd,0)/string(k,k)
        assert path.with_suffix('.vmt').is_file() and path.with_suffix('.vtf').read_bytes()[:4]==b'VTF\0'
    n=get(v,16,'i')[0];start,tan=get(v,56,'ii')
    assert tan==start+48*n and len(v)==tan+16*n
    for i in range(n):
        rec=get(v,start+48*i,'3f4B8f')
        assert all(map(math.isfinite,rec))
        assert abs(sum(rec[:3])-1)<1e-5 and 1<=rec[6]<=3 and max(rec[3:6])<50
        assert abs(math.hypot(*rec[10:13])-1)<.001
        assert all(0<=q<=1 for q in rec[-2:])
    body=get(m,236,'i')[0];mod=body+get(m,body+12,'i')[0]
    assert get(m,mod+80,'i')[0]==n
    lod=get(x,32,'i')[0]
    for _ in range(2):lod+=get(x,lod+4,'i')[0]
    mat_count,ofs=get(x,lod,'ii');assert mat_count==2
    tris=0
    for i in range(mat_count):
        mesh=mod+get(m,mod+76,'i')[0]+116*i
        mat,rev,verts,first=get(m,mesh,'4i')
        assert mat==i and mesh+rev==mod and first+verts<=n
        record=lod+ofs+9*i
        count,g0=get(x,record,'ii')
        for q in range(count):
            g=record+g0+25*q
            nv,vo,ni,io,ns,so,flags=get(x,g,'6iB')
            assert ns==1 and ni%3==0 and flags==2
            assert max(get(x,g+io,str(ni)+'H'))<nv
            strip=g+so
            num,idx,nverts,base,weights,kind,changes,co=get(x,strip,'4iHBii')
            assert (num,idx,nverts,base,kind)==(ni,0,nv,0,1)
            remap=dict(get(x,strip+co+j*8,'ii') for j in range(changes))
            for j in range(nv):
                a,b,c,w,k,*bones=get(x,g+vo+j*9,'4BH3b')
                assert k<verts
                assert list(get(v,start+(first+k)*48+12,str(w)+'B'))==[remap[h] for h in bones[:w]]
            tris+=ni//3
    assert tris==sum(len(o[3]) for o in json.loads((root/'source'/(name+'.json')).read_text())[1])
    print(name,n,'vertices,',tris,'triangles OK')
if __name__=='__main__':
    for name in ('ct_focus','t_chill'):check(name)
