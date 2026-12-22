"""물의 화소마다 1.5 Hz보다 빠르게 바뀌는 밝기의 크기(0~255의 RMS)를 재고, 그 지도를 그림으로 남긴다 (#29, Claude가 정한 결정).
edge.py는 가장자리의 위치를 재므로, 비친 무늬가 옅어지면 흔들리지 않아도 값이 커진다. 물의 색이나 대비를 바꾼 판은 이것과 함께 본다.
쓰는 법: shimmer.py <지도 이름의 앞부분> <구간 폴더> [구간 폴더...]"""
import sys
import numpy as np
from PIL import Image
N=30; f=np.fft.rfftfreq(N,1/30.)
def load(d):
    mk=np.asarray(Image.open(d+"/m000.png").convert("RGB")); wat=(mk[...,0]<40)&(mk[...,1]>215)&(mk[...,2]>215)
    fr=np.stack([np.asarray(Image.open(f"{d}/{i:03d}.png").convert("L"),dtype=np.float32) for i in range(N)])
    r=fr-fr.mean(0); t=np.arange(N)-14.5; r-= (r*t[:,None,None]).sum(0)/(t**2).sum()*t[:,None,None]
    F=np.fft.rfft(r*np.hanning(N)[:,None,None],axis=0); hp=np.sqrt(2*(np.abs(F[f>=1.5])**2).sum(0)/N/(np.hanning(N)**2).sum())
    return hp,wat
for d in sys.argv[2:]:
    hp,w=load(d); v=hp[w]; print(d[-60:],"water px",w.sum(),"hp mean %.3f p90 %.3f p99 %.3f  >2: %.2f%%"%(v.mean(),np.percentile(v,90),np.percentile(v,99),100*(v>2).mean()))
    for r0,r1 in ((200,300),(300,400),(400,500),(500,600),(600,800)):
        ww=w[r0:r1]; 
        if ww.sum()>500: print("   rows",r0,r1,"mean %.3f p99 %.3f"%(hp[r0:r1][ww].mean(),np.percentile(hp[r0:r1][ww],99)))
    Image.fromarray(np.clip(hp*40,0,255).astype(np.uint8)).resize((1170,540)).save(sys.argv[1]+"-"+d.split("/seq/")[0].split("/")[-1]+".png")
