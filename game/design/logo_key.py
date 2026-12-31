"""초록 바탕으로 뽑은 로고에서 바탕을 지운다. 쓰는 법: python3 game/design/logo_key.py <그림> <나갈 PNG>"""
import sys,numpy as np
from PIL import Image
from scipy import ndimage as nd
a=np.asarray(Image.open(sys.argv[1]).convert('RGB')).astype(float)/255
r,g,b=a[...,0],a[...,1],a[...,2]
sp=np.clip(g-np.maximum(r,b),0,1); al=np.clip(1-(sp-.06)/.62,0,1)
lab,n=nd.label(al>.5); sz=np.asarray(nd.sum(al>.5,lab,range(1,n+1)))
keep=nd.binary_dilation(np.isin(lab,1+np.flatnonzero(sz>sz.max()*.004)),iterations=3)  # 떨어진 글자는 남기고, 귀퉁이의 작은 표시와 티는 지운다
al*=keep
g2=np.minimum(g,np.maximum(r,b))
o=np.dstack([r,g2,b,al]); im=Image.fromarray((o*255).round().astype('uint8'),'RGBA'); im=im.crop(im.getchannel('A').getbbox()); im.save(sys.argv[2]); print(im.size,n)
