# 두 눈을 크게: 원본 | 앞 | 지금. eye3.py <출력> <앞의 머리글자> <지금의 머리글자>
import sys, numpy as np, cv2
L="/tmp/claude-0/s/486261554514/scratchpad/lady3d/"; out=[]
for f in ("L","R"):
    A,B=np.load(L+sys.argv[2]+f+".npz"),np.load(L+sys.argv[3]+f+".npz")
    for k in "012":
        a,b=A[k],B[k]; h=a.shape[1]//2; y0,y1=int(a.shape[0]*.41),int(a.shape[0]*.53); out.append(np.concatenate([cv2.resize(q[y0:y1,80:520],(880,int(880*(y1-y0)/440)),interpolation=cv2.INTER_CUBIC) for q in (a[:,:h],a[:,h:2*h],b[:,h:2*h])],1))
m=min(o.shape[0] for o in out); cv2.imwrite(L+sys.argv[1],cv2.cvtColor(np.concatenate([o[:m] for o in out]),cv2.COLOR_RGB2BGR),[1,91])
