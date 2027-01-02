"""clay.py: 칠과 머리카락을 뺀 회색 모형으로 어깨 둘레의 모양만 다섯 방향에서 견준다. 게임을 켜지 않아서 1분이면 나온다

  python3 pipeline/body/clay.py <나갈 그림> "이름=모델.glb" "이름=모델.glb"

빛은 GLB에 적힌 법선(게임이 쓰는 것)으로 계산한다. 점의 자리에서 법선을 새로 재서 그리면, 게임에서 보이는 울퉁불퉁함이 그림에서는 사라진다(12-30에 겪은 일)
"""
import sys, os, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import judge as J
from shoulderfit import view
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as nd
f=ImageFont.truetype("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",22); mm=.42/1000
VIEW=[("앞",0,4,(-.215,.215,1.30,1.475)),("앞 45도(오른쪽)",-45,8,(-.2,.2,1.30,1.475)),("옆(오른쪽)",-90,6,(-.2,.2,1.29,1.475)),("뒤 45도(위에서)",-130,26,(-.215,.215,1.25,1.475)),("뒤",180,8,(-.215,.215,1.25,1.475))]
def shot(X,T,N,yaw,pitch,box):
    a,p=np.radians(yaw),np.radians(pitch); x=np.array([np.cos(a),0,-np.sin(a)]); z=np.array([np.sin(a)*np.cos(p),np.sin(p),np.cos(a)*np.cos(p)]); y=np.cross(z,x); c=np.array([0,1.38,0]); P=(X-c)@np.c_[x,y,z]; P[:,1]+=1.38
    q=P[T]; keep=(q[...,1].max(1)>box[2]-.02)&(q[...,1].min(1)<box[3]+.02)&(q[...,0].max(1)>box[0]-.02)&(q[...,0].min(1)<box[1]+.02); t=T[keep]; q=P[t]; w,h=int((box[1]-box[0])/mm),int((box[3]-box[2])/mm)
    e1,e2=q[:,1]-q[:,0],q[:,2]-q[:,0]; ar=np.abs(e1[:,0]*e2[:,1]-e1[:,1]*e2[:,0])/2; n=np.maximum((ar/mm**2*4).astype(int)+6,6); i=np.repeat(np.arange(len(t)),n); r=np.random.default_rng(0).random((len(i),2)); s=r.sum(1)>1; r[s]=1-r[s]; b=np.c_[1-r.sum(1),r]
    pp=(q[i]*b[...,None]).sum(1); nn=(N[t][i]*b[...,None]).sum(1)@np.c_[x,y,z]; u=((pp[:,0]-box[0])/mm).astype(int); v=((box[3]-pp[:,1])/mm).astype(int); ok=(u>=0)&(u<w)&(v>=0)&(v<h)&(nn[:,2]>-.05); u,v,pp,nn=u[ok],v[ok],pp[ok],nn[ok]; o=np.argsort(pp[:,2]); im=np.zeros((h,w,3)); m=np.zeros((h,w),bool); im[v[o],u[o]]=nn[o]; m[v,u]=True
    im=np.dstack([nd.median_filter(im[...,k],3) for k in range(3)]); im/=np.maximum(np.linalg.norm(im,axis=-1,keepdims=True),1e-6); l=np.array([-.6,.68,.42]); l/=np.linalg.norm(l); H=l+[0,0,1.]; H/=np.linalg.norm(H); k=np.clip(im@l,0,1)*.62+.3*np.clip(im@H,0,1)**12+.14*np.clip(im[...,2],0,1)+.06; c=np.stack([k*1.0,k*.985,k*.96],-1); c[~nd.binary_closing(m,iterations=2)]=1; return Image.fromarray((np.clip(c,0,1)**.8*255).astype(np.uint8))
def skinned(gl,W,p):
    for me in gl.g["meshes"]:
        for q in me["primitives"]:
            if gl.g["materials"][q["material"]]["name"]==p["name"]:
                v=np.array(view(gl,bytearray(gl.b),q["attributes"]["POSITION"]))
                if len(v)==len(p["pos"]) and np.allclose(v,p["pos"],atol=1e-6): n=np.array(view(gl,bytearray(gl.b),q["attributes"]["NORMAL"]))
    A=np.einsum("nk,nkij->nij",p["w"],((W[0][gl.joints])@gl.ibm)[p["j"]])[:,:3,:3]; N=np.einsum("nij,nj->ni",A,n); return N/np.maximum(np.linalg.norm(N,axis=1,keepdims=True),1e-9)
rows=[]
for a in sys.argv[2:]:
    nm,g=a.split("="); gl=J.Glb(g); W=gl.sample("idle")[1][[0]]; Xs,Ts,Ns=[],[],[]; b=0
    for n in ("limb","skin"):
        L=next(p for p in gl.prims if p["name"]==n); X=gl.skin(W,L)[0]; T=L["tri"]; N=skinned(gl,W,L); Xs.append(X); Ts.append(T+b); Ns.append(N); b+=len(X)
    X,T,N=np.concatenate(Xs),np.concatenate(Ts),np.concatenate(Ns); rows.append([(nm+", "+t,shot(X,T,N,y,p,bx)) for t,y,p,bx in VIEW])
W=1030; G=10; f=ImageFont.truetype("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",30); H=[max(r[k][1].height for r in rows)+46 for k in range(len(VIEW))]; o=Image.new("RGB",(W*2+G,sum(H)),"white"); d=ImageDraw.Draw(o); y=0
for k in range(len(VIEW)):
    for j,r in enumerate(rows): t,im=r[k]; o.paste(im,(j*(W+G)+(W-im.width)//2,y+42)); d.text((j*(W+G)+8,y+4),t,fill=(0,0,0),font=f)
    y+=H[k]
o.save(sys.argv[1],quality=93); print(o.size)
for a in sys.argv[2:]:
    n,g=a.split("="); gl=J.Glb(g); L=next(p for p in gl.prims if p["name"]=="limb"); X=gl.skin(gl.sample("idle")[1][[0]],L)[0]; m=(X[:,1]>1.28)&(X[:,1]<1.42); print(n,"어깨 폭 cm",round((X[m,0].max()-X[m,0].min())*100*172/168,1))
