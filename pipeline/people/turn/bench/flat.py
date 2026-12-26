# 내보낸 살의 텍스처를 빛 없이 그린다: flat.py <glb> <출력> <yaw,x,y,z,화소/mm;...>
import sys; sys.argv,A=[sys.argv[0],sys.argv[1]],sys.argv
exec(open("/tmp/claude-0/s/486261554514/scratchpad/lady3d/glbeye.py").read().split('if __name__')[0])
gl=GL(); tex=np.asarray(Image.open(L+A[1]+"/lady-skin.png").convert("RGBA")).copy(); tex[...,3]=255; H=tex.shape[0]; r=[]
for q in A[3].split(";"):
    y,x,yy,z,s=map(float,q.split(",")); p=np.array([np.radians(y),0,0,s,640,360.]); o=proj(np.array([[x,yy,z]]),p)[0]; p[4]+=640-o[0]; p[5]+=360-o[1]; Q=proj(P,p); ids,w=gl.ids_of(Q,T)
    # 무게중심 좌표로 그림의 자리를 읽는다
    yy_,xx=np.mgrid[0:ids.shape[0],0:ids.shape[1]]; k=ids>=0; t=T[ids[k]]; a,b,c=(Q[t[:,i],:2] for i in range(3)); pt=np.c_[xx[k]+.5,yy_[k]+.5]; d=(b[:,1]-c[:,1])*(a[:,0]-c[:,0])+(c[:,0]-b[:,0])*(a[:,1]-c[:,1]); d=np.where(np.abs(d)<1e-9,1e-9,d); w0=((b[:,1]-c[:,1])*(pt[:,0]-c[:,0])+(c[:,0]-b[:,0])*(pt[:,1]-c[:,1]))/d; w1=((c[:,1]-a[:,1])*(pt[:,0]-c[:,0])+(a[:,0]-c[:,0])*(pt[:,1]-c[:,1]))/d; u=UV[t[:,0]]*w0[:,None]+UV[t[:,1]]*w1[:,None]+UV[t[:,2]]*(1-w0-w1)[:,None]
    im=np.full(ids.shape+(3,),128,np.uint8); im[k]=tex[np.clip((u[:,1]*H).astype(int),0,H-1),np.clip((u[:,0]*H).astype(int),0,H-1),:3]; im[K[np.maximum(ids,0)]==6]=[40,30,30]
    if len(A)>4: X,Y=map(int,A[4].split(",")); ii=np.full(ids.shape,-1); ii[k]=np.arange(k.sum()); print(q,"그림의 자리",(u[ii[Y,X]]*H).round(0) if ids[Y,X]>=0 else None)
    r.append(im)
Image.fromarray(np.concatenate(r,1)).save(L+A[2],quality=93); print(P[:,2].min(),P[:,2].max(),r[0].shape)
