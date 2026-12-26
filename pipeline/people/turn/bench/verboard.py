# 버전마다 같은 틀로 놓는다: 원본 | 저녁 | 밤 | 아침 | 낮 | 지금
import numpy as np, cv2, sys
from PIL import Image,ImageDraw,ImageFont
L="/tmp/claude-0/s/486261554514/scratchpad/lady3d/"; F=lambda s: ImageFont.truetype("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",s)
V=[("v097","어제 19시 보고","게임에 넣기 전"),("v100","어젯밤 01시","0.1.100"),("v102","오늘 08시 보고","0.1.102"),("n46","오늘 11시","0.1.103"),("n50","지금","0.1.104")]
gL,gR=np.load(L+"gL.npz"),np.load(L+"gR.npz"); S=[("photo",gL["0"],"n49g"),("photo40",gL["1"],"n49g"),("photo78",gL["2"],"n49g"),("a-46",gR["1"],"n49g")]
def rd(p): return cv2.cvtColor(cv2.imread(p),cv2.COLOR_BGR2RGB)
W=400; rows=[]
for sh,ref,src in S:
    h=ref.shape[1]//2; cur=ref[:,h:2*h]; full=rd(L+src+"/a/noon-%s.png"%sh); g=cv2.cvtColor(full,cv2.COLOR_RGB2GRAY); best=None
    for s in np.linspace(.7,1.6,46):                          # 지금 판의 조각이 원래 그림의 어느 자리, 어느 크기인지 찾아 모든 버전에 같은 틀을 쓴다
        t=cv2.resize(cv2.cvtColor(cur,cv2.COLOR_RGB2GRAY),None,fx=s,fy=s,interpolation=cv2.INTER_AREA)
        if t.shape[0]>=g.shape[0] or t.shape[1]>=g.shape[1]: continue
        m=cv2.matchTemplate(g,t,cv2.TM_CCOEFF_NORMED); _,v,_,p=cv2.minMaxLoc(m)
        if best is None or v>best[0]: best=(v,s,p,t.shape)
    v,s,(x,y),(th,tw)=best; print(sh,"맞은 정도 %.3f 배율 %.2f 자리 %d,%d"%(v,s,x,y)); row=[ref[:,:h]]
    for d,_,_ in V:
        im=rd(L+d+"/a/"+sys.argv[2]+"-%s.png"%sh); row.append(im[y:y+th,x:x+tw])
    rows.append([Image.fromarray(q).resize((W,round(W*th/tw)),Image.LANCZOS) for q in row])
o=Image.new("RGB",((W+4)*6-4,64+sum(r[0].height+4 for r in rows)),"white"); d=ImageDraw.Draw(o)
for i,(a,b) in enumerate([("원본","사진과 영상")]+[(b,c) for _,b,c in V]): d.text((i*(W+4)+8,4),a,fill=(20,20,20),font=F(26)); d.text((i*(W+4)+8,36),b,fill=(110,110,110),font=F(20))
y=64
for r in rows:
    for i,im in enumerate(r): o.paste(im,(i*(W+4),y))
    y+=r[0].height+4
o.save(L+sys.argv[1],quality=92); print(o.size)
from scipy import ndimage as nd; from skimage.color import rgb2lab
print("살의 색 차이(ΔE, 넓게 번지게 한 뒤 가운데값 / 큰 쪽 10%)")
for (sh,_,_),r in zip(S,rows):
    q=[rgb2lab(np.asarray(im)) for im in r]; a=q[0]; m=(a[...,1]>7)&(a[...,2]>6)&(a[...,2]<24)&(a[...,0]>45); m=nd.binary_erosion(nd.binary_opening(m,iterations=3),iterations=6); m[int(m.shape[0]*.9):]=False
    g=[nd.gaussian_filter(v,(5,5,0)) for v in q]; print("%-8s"%sh,int(m.sum()),"  ".join("%s %.1f/%.1f"%(V[i][2],np.median(e),np.percentile(e,90)) for i,e in enumerate(np.linalg.norm(g[k]-g[0],axis=-1)[m] for k in range(1,6))))
