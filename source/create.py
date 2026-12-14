import bpy as b, math, os, json
from math import *
from mathutils import Vector as V, Euler
from pathlib import Path
os.chdir(Path(__file__).parent)
b.ops.wm.read_factory_settings(use_empty=True)
sc=b.context.scene
img=b.data.images.load(os.path.abspath('faces.png'))
img.pack()
materials={}
def mat(c):
 if c in materials:return materials[c]
 m=b.data.materials.new(c);materials[c]=m;m.use_nodes=True
 p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Roughness'].default_value=.73
 if c=='faces':
  t=m.node_tree.nodes.new('ShaderNodeTexImage');t.image=img;m.node_tree.links.new(t.outputs[0],p.inputs[0])
 else:
  rgb=[(int(c[i:i+2],16)/255)**2.2 for i in (0,2,4)]+[1]
  p.inputs[0].default_value=rgb;m.diffuse_color=rgb
 return m
def mesh(name,verts,faces,c,uv=None,sm=True):
 d=b.data.meshes.new(name);d.from_pydata(verts,[],faces);d.update()
 o=b.data.objects.new(name,d);col.objects.link(o);d.materials.append(mat(c))
 for f in d.polygons:f.use_smooth=sm
 if uv:
  u=d.uv_layers.new()
  for l in d.loops:u.data[l.index].uv=uv[l.vertex_index]
 parts.append((o,bone))
 return o
def sp(v,p):return copysign(abs(v)**p,v)
def rings(name,rows,c,n=16,p=.78,rot=(0,0,0),ctr=(0,0,0)):
 vv=[];M=Euler(rot).to_matrix()
 for z,w,d,x,y in rows:
  for i in range(n):
   a=2*pi*i/n;vv.append(M@V((x+w*sp(sin(a),p),y-d*sp(cos(a),p),z))+V(ctr))
 ff=grid(len(rows),n);ff.extend([list(reversed(range(n))),list(range(len(vv)-n,len(vv)))])
 return mesh(name,vv,ff,c)
def grid(h,n):return [(j*n+i,j*n+(i+1)%n,(j+1)*n+(i+1)%n,(j+1)*n+i) for j in range(h-1) for i in range(n)]
def oval(x,y,z,w,d,h,c,r=(0,0,0),p=.88,n=16):
 return rings('Form',[(h*sp(sin(a),p),w*sp(cos(a),p),d*sp(cos(a),p),0,0) for a in [-1.52,-1.15,-.76,-.38,0,.38,.76,1.15,1.52]],c,n,p,r,(x,y,z))
def box(x,y,z,w,d,h,c,bev=.18,r=(0,0,0)):
 M=Euler(r).to_matrix()
 vv=[M@V((i*w/2,j*d/2,k*h/2))+V((x,y,z)) for k in (-1,1) for i,j in [(-1,-1),(1,-1),(1,1),(-1,1)]]
 o=mesh('Panel',vv,grid(2,4)+[(3,2,1,0),(4,5,6,7)],c,sm=False)
 if bev:
  m=o.modifiers.new('Edges','BEVEL');m.width=min(bev,min(w,d,h)*.42);m.segments=2
 return o
def line(a,b1,r,c):
 a,b1=V(a),V(b1);h=(b1-a).length/2
 rings('Trim',[(-h,r,r,0,0),(h,r,r,0,0)],c,8,1,(b1-a).to_track_quat('Z','Y').to_euler(),(a+b1)/2)
def head(t):
 # Row samples in source UV space, running from chin to crown
 cx=[456,1324][t];k=.021
 widths=[[18,74,130,185,225,238,245,249,250,257,280,302,306,298,275,229,155,60],[20,85,145,205,235,244,249,250,252,268,277,286,276,258,229,192,132,48]][t]
 ys=[870,855,818,767,715,670,610,550,490,420,360,300,245,190,140,100,66,47]
 dep=[40,109,170,229,263,288,310,323,329,334,335,327,307,280,240,191,133,56]
 vv=[];uv=[];n=64
 for q in range(2*len(ys)-1):
  j=q//2
  def ler(arr):return arr[j] if not q%2 else (arr[j]+arr[j+1])*.5
  Y=ler(ys);w=ler(widths);d=ler(dep)
  for i in range(n):
   a=2*pi*i/n;co=cos(a);si=sin(a);x=w*si
   def g(x0,y0,dx,dy):return exp(-((abs(x)-x0)/dx)**2-((Y-y0)/dy)**2)
   f=90*g(0,585-30*t,58,51)+43*g(0,531-26*t,44,106)+23*g(0,699-20*t,110,56)-24*g(115,454-21*t,75,43)+17*g(120,402-28*t,98,36)+20*g(160,562,79,63)
   shift=-195*max(0,(Y-640)/230)**1.6
   yy=shift-d*sp(co,.82)-max(0,co)*f
   vv.append((x*k,yy*k-.9,62.2+(874-Y)*k))
   u=x;v=Y
   if co<0:
    m=min(1,-co*3)
    hair=Y<(465 if t else 510)+160*(-co)
    u=x*(1-m)+m*(x*.62 if hair else copysign(189+17*sin(Y/46),si))
    v=Y*(1-m)+m*((80+Y*(.10 if t else .22)) if hair else min(Y,718))
   if Y>600: u*=1-m*max(0,(Y-690)/225) if co<0 else 1
   if Y<160:v=max(v,79+abs(u)*.31) if not t else max(v,68+abs(u)*.22)
   uv.append(((cx+u*.941)/1774,1-v/887))
 mesh('Portrait',vv,grid(2*len(ys)-1,n)+[list(reversed(range(n))),list(range(len(vv)-n,len(vv)))],'faces',uv)
 for s in (-1,1):
  oval(5.36*s,-.93,69.5,1.14,.72,2.1,skin,(0,s*.14,0))
  oval(5.75*s,-1.55,69.5,.57,.21,1.33,'a95947',(0,s*.14,0))
 if not t:
  for s in (-1,1):
   oval(6.32*s,-.91,69.9,1.19,2.27,2.88,dark,p=.68)
   oval(6.99*s,-.91,69.9,.82,1.9,2.42,gear,p=.62)
   box(7.7*s,-.94,70,.35,1.9,2.4,black)
   line((7*s,-.9,71),(6.28*s,-.9,76.1),.34,dark)
   line((6.28*s,-.9,76.1),(3.55*s,-.9,79.18),.34,dark)
   line((3.55*s,-.9,79.18),(0,-.9,79.94),.34,dark)
  line((-6.88,-2.17,69),(-6.3,-7,65),.16,black);line((-6.3,-7,65),(-3.43,-8.12,65.1),.16,black)
  oval(-3.28,-8.1,65.1,.94,.52,.52,dark)
black='141a20';dark='242c34';steel='77838c';white='eeeacc';gold='fcb944'
def body(t):
 global bone
 web='584531' if t else '253446'; edge='a98658' if t else '557495'
 leather='18191d';rubber='0c0d0f'; laces='434449';metal='9d917b'
 bone='Pelvis'
 oval(0,0,37.4,7.63,4.59,4.78,pants,p=.68)
 bone='Spine'
 if t:
  # Smooth cross sections of the abdomen, front overhang and recessed navel
  rows=[(36.8,7.6,4.92,5.25),(37.38,8.35,5.1,6.12),(37.69,9,5.3,7.98),(38.16,9.73,5.57,9.5),(39,10.48,5.82,10.66),(40,11.06,5.96,11.35),(41,11.33,6.05,11.71),(41.53,11.39,6.06,11.79),(41.84,11.39,6.06,11.8),(42.04,11.38,6.06,11.79),(42.24,11.36,6.05,11.77),(42.49,11.33,6.04,11.74),(42.86,11.26,6.02,11.65),(43.5,11.09,5.95,11.4),(44.5,10.72,5.78,10.78),(45.5,10.21,5.56,9.84),(46.5,9.51,5.39,8.49),(47.5,8.91,5.23,6.78),(49,8.46,4.7,5.25)]
  n=80;vv=[]
  for z,w,back,front in rows:
   for i in range(n):
    a=2*pi*i/n;x=w*sin(a);y=(back-front)/2-(back+front)*cos(a)/2
    if cos(a)>0:
     r=(x/.58)**2+((z-42.04)/.35)**2
     y+=.73*exp(-r)-.096*exp(-((r-2)/1.44)**2)
    vv.append((x,y,z))
  mesh('Belly',vv,grid(len(rows),n)+[list(reversed(range(n))),list(range(len(vv)-n,len(vv)))],skin)
  oval(0,-11.22,42.04,.36,.19,.19,'a95947',n=12)
 else:
  rings('Waist',[(38,6.7,4.2,0,0),(41,7.27,4.45,0,0),(44,7.3,4.61,0,0),(49,8.7,4.8,0,0)],skin)
  for s in [-1,1]:
   for z in [41,43.23,45.46]:
    oval(s*1.89,-4.18,z,1.81,.93,1.38,skin,(0,-s*.05,0),.79,12)
   oval(5.15*s,-2.36,44,2.1,1.7,4.35,skin,(0,s*.32,0))
 bone='Spine2'
 rings('Chest',[(45,7.37,4.58,0,0),(51,9.37,5.05,0,0),(55,10,5.19,0,0),(57,9.5,4.07,0,0),(60,3.8,3,0,0)],skin)
 oval(0,0,60.9,3.74,3.39,5,skin)
 for s in [-1,1]:
  oval(5.5*s,0,57.4,5.43,3.52,2.45,skin,(0,s*.36,0))
  oval(5*s,-3.1,54.1,5.2,2.51,3.37,skin,(0,s*.08,0))
 first_vest=len(parts)
 rings('Plate carrier',[(45.2,8.31,5.61,0,0),(46,8.75,5.96,0,0),(52,9.1,6.15,0,0),(54.8,8.62,6.11,0,0),(56.7,6.28,5.64,0,0)],gear,20,.48)
 box(0,5.87,51,13.8,2.8,12,web,.75)
 for z in [46.7,48.6,50.5,52.4,54.3]:box(0,7.32,z,12.81,.56,1,gear)
 for s in [-1,1]:
  box(5.62*s,0,57.84,3.62,10.26,3.89,web,.77,(0,s*.19,0))
  box(5.62*s,-5.24,56,3.06,1.89,5.22,web,.33,(0,s*.12,0))
  box(5.62*s,-6.27,56.6,2.83,.68,1.92,black,.19)
  for z in [55.99,57.21]:box(5.62*s,-6.62,z,2.46,.21,.33,edge,.06)
  box(5.62*s,-6.68,56.6,.68,.39,1.16,gear)
  for z in [46.6,48.3,50,51.7]:box(8.63*s,0,z,1,9.27,.99,web)
 for z in [46.4,47.9,49.4,50.9,52.4,53.9]:box(0,-6.08,z,14,.62,.86,web)
 # Belarus shoulder-to-chest patch, raised sewn frame & diamond weave
 box(0,-6.54,54.08,7.17,.54,3.86,black,.24)
 box(0,-6.84,54.08,6.76,.18,3.49,edge,.07)
 box(.45,-6.98,54.61,5.56,.16,2.14,'d20d31',.02)
 box(.45,-6.98,53,5.56,.16,1.08,'008342',.02)
 box(-2.78,-6.98,54.08,.9,.16,3.22,'fff6ec',.02)
 for z in [52.88,53.68,54.48,55.28]:
  box(-2.78,-7.08,z,.51,.055,.51,'d20d31',0,(0,.785,0))
  box(-2.78,-7.12,z,.2,.04,.2,white,0,(0,.785,0))
  for x in [-3.15,-2.41]:box(x,-7.08,z,.11,.08,.23,'d20d31',0)
 for x in [-3.38,0,3.38]:
  box(x,-6.63,48.15,3.28,2.54,6.29,black,.41)
  box(x,-7.37,48.17,3.2,1.83,6.09,gear,.34)
  box(x,-8.25,49.67,3.16,.65,2.9,web,.22)
  box(x,-8.58,49.34,.94,.33,3.67,gear,.12)
  box(x,-8.85,48.04,1.17,.55,1.42,black)
  box(x,-9.17,48.06,.62,.14,.53,edge,.05)
  for z in [45.84,46.6]:box(x,-8.35,z,2.87,.21,.28,web,.06)
 # Radio with coiled lead and first aid pouch
 box(-6.9,-6.03,49.84,3.04,2.81,7.62,web,.43)
 box(-6.9,-6.45,52.66,2.72,2.25,4.44,black,.32)
 line((-7.86,-6.34,54.71),(-8.66,-6.34,59.86),.17,black)
 for z in [51.64,52.17,52.7,53.23]:box(-6.89,-7.66,z,1.99,.23,.22,gear,.07)
 box(-6.23,-7.69,54,.43,.28,.31,'5fc477',.09)
 for z in [47.12,49.41]:box(-6.89,-7.52,z,3.04,.49,.93,gear)
 box(6.91,-6.22,48.95,3.42,3.06,6.68,web,.56)
 box(6.91,-7.59,48.77,3.23,1.16,5.6,gear,.34)
 box(6.91,-8.22,49.42,2.73,.24,2.73,'862431')
 for w,h in [(1.89,.63),(.63,1.89)]:box(6.91,-8.38,49.42,w,.18,h,white,.04)
 box(6.91,-8.24,46.68,2.86,.34,.54,web)
 if t:
  for z,w,d,h,r in [(57.86,5,5.9,1.11,-.16),(58.91,6.29,5.98,1.36,.14),(60.1,5.7,5.6,1.41,-.13),(61.16,5.36,5.42,1.16,.1)]:
   oval(0,-1,z,w,d,h,'982423' if z in (57.86,60.1) else 'bf3327',(0,r,0),.78,24)
   oval(0,-1,z+.41,w+.06,d+.08,.28,'e86a45',(0,r,0),.86,24)
 else:
  line((-2.67,-3,60.4),(0,-5.93,57.16),.109,steel)
  line((2.67,-3,60.4),(0,-5.93,57.16),.109,steel)
  for x in [-.42,.42]:box(x,-6.23,57.25,.78,.28,1.48,steel,.14,(0,x*.8,0))
 if t:
  for obj,bn in parts[first_vest:]:
   for v in obj.data.vertices:
    x,y,z=v.co
    amount=min(1,max(0,(53-z)/8))
    v.co=(x*(1+.11*amount),y*(1+.24*amount) if y<0 else y,z+amount*2.39)
 first_belt=len(parts)
 bone='Pelvis'
 rings('Belt',[(38.7,7.89,5.12,0,0),(40.8,7.89,5.12,0,0)],black,20,.62)
 box(0,-5.21,39.75,3.96,.89,2.29,steel)
 box(0,-5.72,39.75,3.16,.32,1.69,black)
 for x in [-.94,0,.94]:box(x,-5.91,39.75,.39,.19,.96,edge,.06,(0,.38,0))
 for s,side in [(-1,'R_'),(1,'L_')]:
  box(5.86*s,-3.98,39.7,3.24,2.58,3.94,gear,.33)
  box(5.86*s,-5.29,40.5,3.25,.71,1.55,web)
  box(5.86*s,-5.72,40.13,.77,.39,.74,black)
  bone=side+'Thigh'
  rings('Quadriceps',[(17.9,2.38,2.27,5.63*s,-.62),(19.8,2.91,3.1,5.59*s,-.52),(21,3.38,3.62,5.51*s,-.51),(24,4.25,4.2,5.32*s,-.39),(28,4.46,4.51,4.95*s,0),(32,4.21,4.41,4.53*s,0)],skin)
  oval(6.89*s,-2.05,25.39,2.57,2.42,5.92,skin,(0,.08*s,0))
  oval(3.43*s,-2.26,23.96,2.14,2.16,4.61,skin,(0,.19*s,0))
  oval(5.12*s,-3.27,26.2,2.22,1.64,5.07,skin,(0,-.12*s,0))
  rings('Shorts',[(27.61,4.88,5.32,5.14*s,0),(29,5.06,5.44,5.08*s,0),(33,4.8,5.1,4.71*s,0),(37,4.22,4.65,4.1*s,0),(39,3.66,4.3,3.88*s,0)],pants,16,.68)
  for z in [28,28.85]:rings('Hem',[(z,5.13,5.51,5.13*s,0),(z+.38,5.13,5.51,5.13*s,0)],trim,16,.68)
  box(9.28*s,-1,33,2.56,6.09,6.18,trim,.55)
  box(9.94*s,-1,34.66,2.04,6.16,2.02,pants,.34)
  box(8.56*s,-4.07,33.08,2.97,1.21,5.44,trim,.34,(0,0,.34*s))
  box(8.56*s,-4.76,34.46,2.95,.49,1.74,pants,.16,(0,0,.34*s))
  box(8.56*s,-5.09,34,.69,.34,.64,black)
  line((3.86*s,-4.81,38),(6.6*s,-4.86,34.82),.14,trim)
  bone=side+'Calf'
  rings('Calf',[(5,2.27,2.43,6.24*s,0),(8,2.66,2.77,6.2*s,0),(10,3.35,3.3,6.15*s,.51),(13,3.94,3.96,6.02*s,.73),(15,3.82,3.83,5.88*s,.51),(18.14,2.89,3.04,5.61*s,-.49),(20,2.53,2.77,5.6*s,-.55)],skin)
  oval(5.59*s,-2.72,19.1,2.18,1.36,2.52,skin)
  oval(7.43*s,.94,13.82,2.82,3.31,4.94,skin,(0,-s*.14,0))
  oval(4.44*s,.94,14.06,2.68,3.63,4.45,skin,(0,s*.15,0))
  oval(6.36*s,-1.69,12.88,1.99,1.51,4.74,skin,(0,-s*.08,0))
  bone=side+'Foot';x=6.2*s
  oval(x,0,5.36,3.27,3.61,3.12,leather,p=.55)
  oval(x,0,7.8,3.61,3.86,1.04,rubber,p=.57)
  box(x,-2.21,2.83,7.26,11.44,4.53,leather,1.55)
  box(x,-5.68,3.03,7.31,5.19,3.63,'202126',1.33)
  box(x,-2.26,1.42,7.6,12.36,1.22,rubber,.47)
  box(x,-2.26,2,7.51,12.22,.42,'37373b',.18)
  for i in range(6):box(x,-7.52+2.03*i,.62,7.57,1.61,1.22,rubber,.22)
  box(x,-3.84,6.14,3.66,1.52,4.61,rubber,.61,(-.29,0,0))
  for i in range(4):
   z=4.46+i*.94;y=-5.51+i*.29
   for a in [-1,1]:
    box(x+a*1.81,y,z,.61,.41,.61,metal,.15)
    line((x+a*1.8,y-.29,z),(x-a*1.8,y-.05,z+.78),.145,laces)
  bone=side+'UpperArm'
  oval(10.64*s,.08,54.73,5.04,4.76,5.13,skin,(0,-.29*s,0))
  oval(13.45*s,.83,49.87,3.98,4.01,6.08,skin,(0,-.35*s,0))
  oval(13.14*s,-2.21,50.02,3.54,3.22,5.42,skin,(0,-.33*s,0))
  oval(11.62*s,-2.11,55.03,3.86,3.04,4.24,skin,(0,-.37*s,0))
  bone=side+'Forearm'
  oval(15*s,0,44.82,3.13,3.27,3.72,skin)
  rings('Forearm',[(34,2.26,2.35,17.33*s,-2.52),(36,2.57,2.62,16.98*s,-2),(39,3.36,3.28,16.54*s,-1.53),(42.7,3.78,3.81,15.78*s,-.51),(45,2.94,3.17,15*s,0)],skin)
  oval(17.33*s,-1.61,41.44,2.69,2.93,5.14,skin,(.15,-.29*s,0))
  oval(17.33*s,-2.52,34.8,2.69,2.88,1.56,black,p=.57)
  box(17.33*s,-5.25,34.72,3.24,1.08,1.41,web)
  for i in [-1,0,1]:box((17.33+i*.71)*s,-5.88,34.73,.34,.17,.74,edge,.04,(0,.3,0))
  bone=side+'Hand'
  oval(17.53*s,-3,31.9,2.32,2.82,3.13,black,p=.64)
  for i in range(4):
   oval(17.67*s,-4.91+i*1.31,29.8+.23*i,1.39,.76,2.17,skin if t else dark,(0,s*.26,0),.72,10)
  oval(16.03*s,-5,31.68,1.21,1.25,2.17,dark,(.27,s*.39,0))
 if t:
  for obj,bn in parts[first_belt:]:
   if bn=='Pelvis':
    for v in obj.data.vertices:
     x,y,z=v.co
     v.co=(x*1.14,y*1.25,z-3.23)
   elif obj.name.startswith('Shorts'):
    for v in obj.data.vertices:
     if v.co.z>36:v.co.z=36+(v.co.z-36)*.34
  for v in parts[0][0].data.vertices:
   v.co.z=35+(v.co.z-37.4)*.51
 bone='Head1';head(t)
 for obj,bn in parts:
  if bn=='Head1':
   for vert in obj.data.vertices:vert.co=(vert.co-V((0,0,65)))*1.14+V((0,0,64.4))
def rig():
 bones={'Pelvis':((0,0,37),(0,0,41),None),'Spine':((0,0,41),(0,0,47),'Pelvis'),'Spine2':((0,0,47),(0,0,59),'Spine'),'Head1':((0,-.9,65),(0,-.9,76),'Spine2')}
 for s,p in [(-1,'R_'),(1,'L_')]:
  for ns,pts,parent in [(['Thigh','Calf','Foot'],[(3.9*s,0,37),(5.3*s,-.6,19),(6*s,0,4),(6*s,-6,3)],'Pelvis'),(['UpperArm','Forearm','Hand'],[(10.64*s,0,55),(15*s,0,44),(17.33*s,-2.5,34),(17.67*s,-3,28)],'Spine2')]:
   for i,name in enumerate(ns):bones[p+name]=(pts[i],pts[i+1],parent);parent=p+name
 ar=b.data.armatures.new(title);root=b.data.objects.new(title,ar);col.objects.link(root);b.context.view_layer.objects.active=root
 b.ops.object.mode_set(mode='EDIT')
 for name,(a,d,parent) in bones.items():
  e=ar.edit_bones.new(name);e.head=a;e.tail=d
  if parent:e.parent=ar.edit_bones[parent]
 b.ops.object.mode_set(mode='OBJECT')
 dg=b.context.evaluated_depsgraph_get();data=[]
 for o,bn in parts:
  d=o.evaluated_get(dg).data;d.calc_loop_triangles()
  data.append([bn,d.materials[0].name,[list(v.co) for v in d.vertices],[list(a.vertices) for a in d.loop_triangles], [list(l.uv) for l in d.uv_layers[0].data] if d.uv_layers else [],[list(a.loops) for a in d.loop_triangles] if d.uv_layers else [],[list(v.normal) for v in d.vertices]])
 with open(title+'.json','w') as f:json.dump([bones,data],f,separators=(',',':'))
 b.ops.object.select_all(action='DESELECT')
 for o,bn in parts:
  o.select_set(True);b.context.view_layer.objects.active=o
  if o.modifiers:
   d=b.data.meshes.new_from_object(o.evaluated_get(dg));o.modifiers.clear();o.data=d
  g=o.vertex_groups.new(name=bn);g.add(list(range(len(o.data.vertices))),1,'REPLACE')
 b.ops.object.join();o=b.context.object;o.name=title+'_mesh';o.parent=root;mod=o.modifiers.new('Rig','ARMATURE');mod.object=root
 root.select_set(True)
 root.scale=(.0254,)*3
 b.ops.export_scene.gltf(filepath=os.path.abspath(title+'.glb'),use_selection=True,export_animations=False)
 root.location.x=(t-.5)*1.124;root.rotation_euler.z=.09*(1-2*t)
for t,title in enumerate(['ct_focus','t_chill']):
 col=b.data.collections.new(title);sc.collection.children.link(col);parts=[]
 skin,gear,coat,trim,pants=[('cd8065','3d5066','365882','233c5c','2f4d70'),('c07a61','827050','995637','524236','877258')][t]
 body(t);rig()
col=sc.collection
def aim(o,p):o.rotation_euler=(V(p)-o.location).to_track_quat('-Z','Y').to_euler()
b.ops.object.camera_add(location=(0,-8,1.58));cam=b.context.object;sc.camera=cam;cam.data.type='ORTHO';cam.data.ortho_scale=2.56;aim(cam,(0,0,1.07))
for loc,en,size,color in [((-3,-4,4.7),355,3,(1,.86,.75)),((2,-3,2.4),160,3,(.76,.86,1)),((0,1,3.8),220,2,(.82,.91,1))]:
 b.ops.object.light_add(type='AREA',location=loc);l=b.context.object;l.data.energy=en;l.data.shape='DISK';l.data.size=size;l.data.color=color;aim(l,(0,0,1.25))
sc.world=b.data.worlds.new('Studio');sc.world.color=(.19,.22,.28)
b.ops.mesh.primitive_plane_add(size=200,location=(0,0,-.006));b.context.object.data.materials.append(mat('53616d'))
sc.render.engine='CYCLES';sc.cycles.samples=5;sc.cycles.use_denoising=False;sc.render.resolution_x=1200;sc.render.resolution_y=1120;sc.render.resolution_percentage=55
sc.render.filepath='//lineup.png'
import bpy as b
s=b.context.scene
s.render.resolution_percentage=100
s.cycles.samples=36
s.cycles.max_bounces=1
s.cycles.use_adaptive_sampling=True
s.cycles.adaptive_threshold=.055
s.cycles.adaptive_min_samples=6
s.cycles.sample_clamp_indirect=1.5
s.world.cycles.sampling_method='NONE'
s.world.color=(.27,.31,.38)
s.render.image_settings.color_mode='RGB'
b.ops.wm.save_as_mainfile(filepath=os.path.abspath('Duo.blend'))
b.ops.render.render(write_still=True)

