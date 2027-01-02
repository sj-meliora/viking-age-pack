# 게임에서 걷는 동안 땅에 닿은 발이 미끄러지는 거리를 구간(출발, 돌기, 곧게 걷기, 멈춤, 서기)마다 잰다.
#
#   python3 pipeline/body/slip.py <steps.json>
#
# steps.json은 게임의 사본에 slip.patch를 대고 화면 없이 걷게 해서 얻는다(17초). 게임 코드는 다른 세션이 맡아서, 저장소의 게임에는 이 패치를 넣지 않았다(Claude가 정한 결정).
#   mkdir -p <임시>/game && cp -r game/godot <임시>/game/ && cd <임시> && patch -p1 < <저장소>/pipeline/body/slip.patch
#   godot --headless --path game/godot --fixed-fps 60 -- --test=steps --who=lady --out=steps.json "--legs=guest>guest_e,guest>yard"
import sys, json, numpy as np
R=json.load(open(sys.argv[1])); legs=[]
for r in R:
    if not legs or legs[-1][0]["leg"]!=r["leg"]: legs.append([])
    legs[-1].append(r)
for L in legs:
    dt=L[1]["t"]-L[0]["t"]; st=np.array([r["state"]=="walk" for r in L]); yaw=np.unwrap([r["yaw"] for r in L]); w=np.abs(np.gradient(yaw,dt)); n=len(L); end=st.sum()
    J={k:np.array([r["b"][k] for r in L]) for k in L[0]["b"]}; pos=np.array([r["pos"] for r in L]); t=np.arange(n)*dt
    seg=np.where(np.arange(n)>=end,np.where(t-t[min(end,n-1)]<0.4,"멈춤","서기"),np.where(w>0.35,"돌며 걷기","곧게 걷기")); seg[(t<0.35)]="출발"
    print(L[0]["leg"],"걸은 시간 %.1f초, 거리 %.1f m, 방향을 바꾼 각 %.0f도"%(end*dt,np.linalg.norm(np.diff(pos[:,[0,2]],axis=0),axis=1).sum(),np.degrees(np.abs(np.diff(yaw)).sum())))
    V={}; H={}
    for k in ("foot.L","toe.L","foot.R","toe.R"):
        h=J[k][:,1]-pos[:,1]; H[k]=h-np.percentile(h[seg=="곧게 걷기"],1) if (seg=="곧게 걷기").any() else h-h.min(); V[k]=np.r_[0,np.linalg.norm(np.diff(J[k][:,[0,2]],axis=0),axis=1)]/dt
    for s in ("출발","곧게 걷기","돌며 걷기","멈춤","서기"):
        m=seg==s; o=[]
        if not m.any(): continue
        for k in V: c=m&(H[k]<0.008); o.append("%s %3.0f"%(k,1000*V[k][c].mean()) if c.any() else k+"  - ")
        low=np.min([H[k] for k in H],0); tot=[1000*(V[k]*dt)[m&(H[k]<0.008)].sum() for k in V]
        print("  %-6s %.2f초 | 닿은 관절의 빠르기(mm/s): %s | 미끄러진 거리 합(mm): %s | 가장 낮은 관절의 높이 %.0f~%.0f mm"%(s,m.sum()*dt," ".join(o)," ".join("%.0f"%x for x in tot),1000*low[m].min(),1000*low[m].max()))
