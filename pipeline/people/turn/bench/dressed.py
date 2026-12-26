# 색을 입힌 옷 입은 모형을 그림 세 장과 같은 카메라로 그린다: dressed.py <폴더> <출력> [full|top|hem]
import sys; sys.path[:0]=["/home/user/viking-age-pack/pipeline/people","/home/user/viking-age-pack/pipeline/people/turn"]
import numpy as np, conf; from PIL import Image; import raster as R, cloth_texture as CT, preview, pose; from common import GL
L="/tmp/claude-0/s/486261554514/scratchpad/lady3d/"; cfg=conf.load("/home/user/viking-age-pack/pipeline/characters/lady.json"); w=L+sys.argv[1]; P,nm,T,UV,K,_=preview.load(cfg,w)
tp=pose.Tpl("/home/user/viking-age-pack/pipeline/templates/makehuman/body-lady.npz"); n=len(tp.v); hw=tp.w[:,[i for i,q in enumerate(tp.bones) if q.startswith(("wrist","meta","finger"))]].sum(1)>.5
c=P[T].mean(1); body=(T.max(1)<n)&(K==0); ok=~body|((c[:,2]>1.352)&(np.abs(c[:,0])<.13)); ok[body]|=hw[T[body]].all(1)&(np.abs(c[body][:,0])>.655); T,UV,K=T[ok],UV[ok],K[ok].astype(float)
W,H=2304,1728; gl=GL(W,H)
for q in ("skin","hair","cloth"):
    a=np.asarray(Image.open(w+"/%s.png"%q).convert("RGBA")).copy()
    if q!="hair": a[...,3]=255
    gl.texture(q,a)
N=R.vnormals(P,T)
class A: cam=cfg["cloth"]["camera"]
box={"full":((330,80,1974,1680),(900,80,1400,1680)),"top":((850,90,1460,720),(930,90,1390,720)),"hem":((880,1330,1430,1680),(930,1330,1390,1680)),"cuff":((1690,370,1990,560),(1050,330,1350,520)),"chest":((1020,330,1300,560),(1010,330,1290,560)),"feet":((1000,1500,1310,1690),(960,1500,1270,1690)),"face":((1070,130,1240,340),(1030,130,1200,340)),"neck":((1020,250,1290,440),(1010,250,1280,440)),"ends":((1000,400,1300,620),(1070,400,1370,620)),"mid":((1000,240,1300,460),(1070,240,1370,460))}[sys.argv[3] if len(sys.argv)>3 else "full"]; o=[]; sc={"full":.62,"top":1.25,"hem":1.25}.get(sys.argv[3] if len(sys.argv)>3 else "full",2.3)
for v in ("front","left","back"):
    q=R.project(CT.Views.persp(A,P,v),v,W,H,1.68); q[:,2]*=300; im,m=gl.shade(q,T,UV,K,bg=(246,246,246),gaze=(0,0,0,0),eye=(0,0,-1)); ph=np.asarray(Image.open(cfg["cloth"]["images"][v]).convert("RGB")); b=box[v=="left"]
    tid,bc=gl.ids_of(q,T,UV,K); nn=(N[T[np.maximum(tid,0)]]*bc[...,None]).sum(2); d=np.array({"front":[0,-1,0],"left":[1,0,0],"back":[0,1,0]}[v],float); s=np.where((tid>=0)&(np.abs(im.astype(int)-246).max(-1)>1),.80+.20*np.clip(np.abs(nn@d),0,1),1)[...,None]; im=(np.clip(im*s,0,255)).astype("u1") if (sys.argv+[0]*5)[4]!="flat" else im
    f=lambda a: np.asarray(Image.fromarray(a[b[1]:b[3],b[0]:b[2]]).resize((int((b[2]-b[0])*sc),int((b[3]-b[1])*sc)),Image.LANCZOS)); o.append(np.concatenate([f(ph),f(im)]))
Image.fromarray(np.concatenate(o,1)).save(L+sys.argv[2],quality=90); print("삼각형",len(T))
