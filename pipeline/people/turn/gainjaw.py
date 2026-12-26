#!/usr/bin/env python3
"""턱선 둘레의 되먹인 색의 배율을 살의 겉면을 따라 고르게 한다.

실행: python3 pipeline/people/turn/gainjaw.py <설정.json> <모형 폴더> <gain.npz>      (ingame.py로 되먹인 다음)

게임과 영상의 턱선은 1 mm쯤 어긋나 있어서, 그대로 되먹이면 한쪽의 목의 그늘이 볼에 얼룩으로 남는다. 턱선에서 볼 쪽으로 16 mm부터 목 쪽까지는 넓은 색의 배율만 남긴다.
설정: turn.gainjaw = 고르게 하는 굵기(mm)
"""
import sys

import numpy as np
from scipy.spatial import cKDTree

from common import GL
import conf
import score
from paint import texels

cfg = conf.load(sys.argv[1]); w = sys.argv[2]; sg = float(cfg["turn"].get("gainjaw", 9)); gp = sys.argv[3]
P,T,UV,K,_=score.load(cfg,w); P=P*1e3; sk=np.flatnonzero(K==0); a=dict(np.load(gp)); g=a["skin"].astype(float); n=g.shape[0]; td,bc=texels(GL(n,n,1),UV[sk],n); y,x=np.nonzero(td>=0); X=(P[T[sk[td[y,x]]]]*bc[y,x][...,None]).sum(1)
e=np.load(w+"/edge.npz"); d,j=cKDTree(e["x"]).query(X); h=((X-e["x"][j])*e["down"][j]).sum(1); k=(d<70)&(X[:,2]<1500); y,x,X,h,d=y[k],x[k],X[k],h[k],d[k]; st=lambda u:(lambda q:q*q*(3-2*q))(np.clip(u,0,1)); amt=st((h+16)/8)*st((60-d)/12)
q,i=np.unique((X/2.5).round().astype(int),axis=0,return_inverse=True); i=i.ravel(); m=np.bincount(i).astype(float); V=np.stack([np.bincount(i,X[:,c])/m for c in range(3)],1); C=np.stack([np.bincount(i,g[y,x,c])/m for c in range(3)],1)
r=np.flatnonzero(amt>0); D,I=cKDTree(V).query(X[r],500); W=np.exp(-.5*(D/sg)**2); B=(C[I]*W[...,None]).sum(1)/W.sum(1)[:,None]; o=g[y[r],x[r]]; f=(d[r]<6)&(np.abs(X[r,0]-26)<8); print("얼룩 자리의 배율(1/60단) 전",np.percentile(o[f],[5,50,95],axis=0).round().tolist(),"뒤",B[f].mean(0).round().tolist())
g[y[r],x[r]]=o*(1-amt[r][:,None])+B*amt[r][:,None]; a["skin"]=np.clip(g,-127,127).round().astype("i1"); np.savez_compressed(gp,**a)
