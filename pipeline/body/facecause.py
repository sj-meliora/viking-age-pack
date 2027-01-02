"""facecause.py: 얼굴이 원본과 달라 보이는 까닭을 빛, 모양, 그림으로 나눈다.

    MODELS=<폴더> python3 pipeline/body/facecause.py <설정.json> <낮에 찍은 폴더> [각도들, 쉼표로] [그림을 남길 jpg]

같은 카메라로 찍은 게임의 그림에서 빛(5 mm보다 넓은 명암과 색), 모양(특징점의 자리), 그림(5 mm보다 가는 결: 살의 무늬, 눈, 속눈썹, 가는 음영) 가운데 일부만 원본의 것으로 바꿔 끼운 여덟 장을 만들고,
"같은 사람" 거리(facescore.py의 얼굴 인식)가 줄어드는 양을 섀플리 값으로 나눈다. 셋을 모두 바꾸면 거리가 0.01이 되므로 빠뜨린 것은 없다.
"""
import sys,json,os,itertools,numpy as np,cv2; from math import factorial; from PIL import Image; from scipy import ndimage as nd
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); import facescore as F; from facedetail import warp
cfg=json.load(open(sys.argv[1])); fd=sys.argv[2]; T=F.Tools(); V=F.Video(cfg,os.path.join(fd,"video")); KS=(sys.argv[3] if len(sys.argv)>3 else "y-60,y-40,y-20,y0,y20,y40,y60").split(",")
N="LST"; res={}; tiles=[]
for k in KS:
    c=json.load(open(os.path.join(fd,"cams.json")))[k]; p=V.P[c["video"]][c["frame"]]; a=V.image(c["video"],c["frame"]); g=np.asarray(Image.open(os.path.join(fd,"noon-%s.png"%k)).convert("RGB")); A=np.array([[1,0,p[4]-g.shape[1]/2],[0,1,p[5]-g.shape[0]/2]],float); b=cv2.warpAffine(g,A,(a.shape[1],a.shape[0]),borderMode=cv2.BORDER_REPLICATE); pa=T.points(a); pb=T.points(b); m=p[3]
    if pa is None or pb is None: print(k,"얼굴을 못 찾음"); continue
    ea=T.face(a,pa); lo=lambda x,f:(lambda w:nd.gaussian_filter(x*f[...,None],(5*m,5*m,0))/np.maximum(w,.02)[...,None])(nd.gaussian_filter(f.astype(float),5*m))
    f=(F.head(T,a,pa)["face"]); b0=warp(b,pb,pa); la,lb=[cv2.cvtColor(x,cv2.COLOR_RGB2LAB).astype(float) for x in (a,b0)]; f2=nd.binary_erosion(f,iterations=2); La,Lb=lo(la,f2),lo(lb,f2); w=nd.gaussian_filter(f2.astype(float),1.5*m)[...,None]*1.0; w=np.clip(w*2-1,0,1)
    out={}
    for bits in itertools.product((0,1),repeat=3):                             # 1이면 원본의 것
        L,Sh,Tx=bits; low=La if L else Lb; hi=(la-La) if Tx else (lb-Lb); x=low+hi; back=la if (L and Tx) else lb; x=x*w+back*(1-w); im=cv2.cvtColor(np.clip(x,0,255).astype(np.uint8),cv2.COLOR_LAB2RGB)
        if not Sh: im=warp(im,pa,pb)
        out[bits]=float(np.linalg.norm(T.face(im,pa if Sh else pb)-ea))
        if len(sys.argv)>4: tiles.append((k,bits,im,p))
    sh=[]
    for i in range(3):
        v=0
        for r in itertools.product((0,1),repeat=2):
            o=list(r); o.insert(i,0); z=tuple(o); o[i]=1; n=sum(r); v+=factorial(n)*factorial(2-n)/6*(out[z]-out[tuple(o)])
        sh.append(v)
    res[k]=(out,sh); print("%-5s 그대로 %.2f | 빛만 바꿈 %.2f 모양만 %.2f 그림만 %.2f | 빛+모양 %.2f 빛+그림 %.2f 모양+그림 %.2f 모두 %.2f | 몫: 빛 %.0f%% 모양 %.0f%% 그림 %.0f%%"%(k,out[0,0,0],out[1,0,0],out[0,1,0],out[0,0,1],out[1,1,0],out[1,0,1],out[0,1,1],out[1,1,1],*(100*np.array(sh)/max(sum(sh),1e-6))))
for n,ks in (("오른쪽",["y-60","y-40","y-20"]),("왼쪽",["y20","y40","y60"])):
    ks=[x for x in ks if x in res]
    if ks: s=np.mean([res[x][1] for x in ks],0); print(n,"평균 거리 %.2f, 줄일 수 있는 양: 빛 %.3f 모양 %.3f 그림 %.3f"%(np.mean([res[x][0][0,0,0] for x in ks]),*s))
if len(sys.argv)>4:
    rows=[]
    for k in KS:
        t=[x for x in tiles if x[0]==k]; p=t[0][3]; m=p[3]; r=[]
        for want in ((0,0,0),(1,0,0),(0,1,0),(0,0,1),(1,1,1)):
            im=[x[2] for x in t if x[1]==want][0]; x0,y0,x1,y1=[int(v) for v in (p[4]-85*m,p[5]-110*m,p[4]+85*m,p[5]+90*m)]; r.append(np.asarray(Image.fromarray(im).crop((x0,y0,x1,y1)).resize((340,400))))
        rows.append(np.hstack(r))
    Image.fromarray(np.vstack(rows)).save(sys.argv[4],quality=92)
