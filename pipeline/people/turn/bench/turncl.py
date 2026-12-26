# 옷까지 입힌 모형을 영상과 같은 카메라와 빛으로: turncl.py <폴더> <출력> 장,장,...
import sys; sys.path[:0]=["/home/user/viking-age-pack/pipeline/people","/home/user/viking-age-pack/pipeline/people/turn"]
import numpy as np, conf, score, light, eyes, preview, os; from PIL import Image, ImageDraw, ImageFont; from common import GL, frame, proj
L="/tmp/claude-0/s/486261554514/scratchpad/lady3d/"; cfg=conf.load(L+"lady.json"); w=L+sys.argv[1]; out=L+"b8"
P,_,T,UV,K,_=preview.load(cfg,w); K=K.astype(float); c=P[T].mean(1); j=cfg['join']; f0,t0=np.array([0]+j['from']),np.array([0]+j['to']); P=(P-t0)/j['scale']+f0; k=(c[:,2]>1.2)&(np.abs(c[:,0])<.42)&~((K==0)&((c[:,2]<1.352)|(np.abs(c[:,0])>.13))); T,UV,K=T[k],UV[k],K[k]
a=cfg["atlas"]["skin"]; e=np.array(a["eye"],float)/a["size"]; q=(UV.mean(1)-e[:2])/e[2]; ey=(K==0)&(q>0).all(1)&(q<1).all(1); K[ey]=np.where(P[T[ey]][:,:,0].mean(1)>0,3,4); e=tuple(e)
cam=np.load(L+"cam3.npz")["P"]; gl=GL(); Nv=score.normals(P,T); lt=light.Light(out+"/light.npz"); gz=eyes.gaze(out); Nv[K<1]=light.even(cfg,w,P,T[K<1])
for n in ("skin","hair","cloth"):
    a=np.asarray(Image.open(w+"/%s.png"%n).convert("RGBA")).copy()
    if n=="skin": mark=a[...,3]>200
    if n!="hair": a[...,3]=255
    gl.texture(n,a)
r=[]; F=ImageFont.truetype("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",24)
for i in map(int,sys.argv[3].split(",")):
    p=cam[i]; Q=proj(P*1e3,p); im,m=gl.shade(Q,T,UV,K,eye=e,**({} if gz is None else {"gaze":tuple(gz[i])})); tid,bc=gl.ids_of(Q,T,UV,K); y,x=np.nonzero(tid>=0); t=tid[y,x]; b=bc[y,x][...,None]; n=(Nv[t]*b).sum(1); n/=np.linalg.norm(n,axis=1)[:,None]+1e-9; u=(np.clip((UV[t]*b).sum(1),0,.9999)*mark.shape[0]).astype(int); q=np.array(im,"f4"); g=np.where((K[t]<2)[:,None],lt.gain(n,p,i,(K[t]==1)|mark[u[:,1],u[:,0]]),1); q[y,x]=(q[y,x]*g).clip(0,255)
    v=frame(out+"/f",i); X=proj(np.array([[0,-20.,1520.]]),p)[0]; x0,y0=int(X[0])-300,int(X[1])-345; f=lambda z: Image.fromarray(np.asarray(z).astype("u1")).crop((x0,y0,x0+600,y0+690)).resize((480,552),Image.LANCZOS)
    r.append(np.concatenate([np.asarray(f(v)),np.asarray(f(q))]))
o=Image.fromarray(np.concatenate(r,1)); d=ImageDraw.Draw(o)
for t,y in (("영상",8),("모델",560)): d.rectangle((8,y,76,y+36),fill="white"); d.text((16,y+4),t,fill=(20,20,20),font=F)
o.save(L+sys.argv[2],quality=91); print(o.size)
