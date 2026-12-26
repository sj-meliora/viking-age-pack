# 원본과 게임의 색 차이를 자리마다: dmap.py <행 파일의 머리글자> <출력> <흐림 화소>
import sys, numpy as np, cv2; from scipy import ndimage as nd; from skimage.color import rgb2lab
L="/tmp/claude-0/s/486261554514/scratchpad/lady3d/"; out=[]; sg=float(sys.argv[3])
for f,k in (("L","0"),("L","1"),("L","2"),("R","0"),("R","1"),("R","2")):
    a=np.load(L+sys.argv[1]+f+".npz")[k]; h=a.shape[1]//2; A,B=a[:,:h],a[:,h:2*h]; la,lb=(nd.gaussian_filter(rgb2lab(q),(sg,sg,0)) for q in (A,B)); d=lb-la; y=slice(int(a.shape[0]*.28),int(a.shape[0]*.80))
    c=[np.clip(128+d[y,:,i]*12,0,255).astype(np.uint8) for i in range(3)]; out.append(np.concatenate([A[y],B[y]]+[cv2.applyColorMap(q,cv2.COLORMAP_TWILIGHT_SHIFTED)[...,::-1] if 0 else np.dstack([q,255-np.abs(q.astype(int)-128),255-q]).astype(np.uint8) for q in c],1))
im=np.concatenate(out); print(im.shape); cv2.imwrite(L+sys.argv[2],cv2.cvtColor(cv2.resize(im,None,fx=.72,fy=.72,interpolation=cv2.INTER_AREA),cv2.COLOR_RGB2BGR),[1,90])
