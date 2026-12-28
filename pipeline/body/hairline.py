"""hairline.py: 이마의 머리선이 원본(도는 영상)에서 벗어난 양을 재서, 살의 UV를 얼마나 옮길지 적는다.

    MODELS=<폴더> python3 pipeline/body/hairline.py <설정.json> <모델.glb> <찍은 폴더> <나갈 npz>

머리띠 앞의 머리카락은 살 아틀라스에 그려져 있다(0.1.102). 게임에서는 그 머리선이 원본보다 2~4 mm 위에 있어서 이마가 넓어 보였다. 아틀라스는 다른 옷차림도 함께 쓰므로 다시 칠하지 않고,
UV를 옮겨 머리선을 끌어내린다.
- facescore.py와 같은 카메라로 찍은 그림에서, 영상의 머리선 위의 점 A와 거기서 가장 가까운 게임의 머리선 위의 점 B를 짝짓는다. A의 자리가 B의 UV를 가리키게 하면 머리선이 A로 온다.
- 얼굴의 바깥선과 겹친 곳(뒤로 돌아가서 안 보이는 곳)과 9 mm보다 먼 짝은 버린다. 여러 각도의 짝을 모아 두고, 점마다 가까운 짝을 거리로 섞는 일은 head.py의 hair_warp가 한다.
- 이미 옮긴 모델로 다시 재면 나머지를 더한다(add: 앞의 npz).
"""
import json, os, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facescore as F


def hit(q, T, n, pts):
    """화소 pts마다 맨 앞에 보이는 삼각형과 무게중심 좌표. q: 점의 화면 자리와 깊이, n: 앞을 보는 삼각형인가"""
    a, b, c = (q[T[n, i]] for i in range(3)); d = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]); idx = np.nonzero(n)[0]; out = []
    for x, y in pts:
        v = ((x - a[:, 0]) * (c[:, 1] - a[:, 1]) - (y - a[:, 1]) * (c[:, 0] - a[:, 0])) / d; w = ((b[:, 0] - a[:, 0]) * (y - a[:, 1]) - (b[:, 1] - a[:, 1]) * (x - a[:, 0])) / d; u = 1 - v - w
        k = np.nonzero((u >= 0) & (v >= 0) & (w >= 0))[0]
        if not len(k): out.append(None); continue
        z = u[k] * a[k, 2] + v[k] * b[k, 2] + w[k] * c[k, 2]; j = k[z.argmin()]; out.append((idx[j], np.array([u[j], v[j], w[j]])))
    return out


def main(cfg, glb, shots, dest, yaws=("y-60", "y-40", "y-20", "y0", "y20", "y40", "y60"), far=9.0):
    cfg = json.load(open(cfg)); T = F.Tools(); V = F.Video(cfg, os.path.join(os.path.dirname(os.path.abspath(dest)), "video")); import ingame
    pr, names, inv = ingame.read_glb(glb); L = pr["skin"]; X, uv, tri = L["v"], L["uv"], L["t"]; cam = json.load(open(os.path.join(shots, "cams.json"))); pos, shift, face, mms = [], [], [], []
    for k in yaws:
        c = cam[k]; p = V.P[c["video"]][c["frame"]]; a = V.image(c["video"], c["frame"]); png = os.path.join(shots, "noon-%s.png" % k); g = np.asarray(Image.open(png).convert("RGB")); A = np.array([[1, 0, p[4] - g.shape[1] / 2], [0, 1, p[5] - g.shape[0] / 2]], float); mm = p[3]
        b = cv2.warpAffine(g, A, (a.shape[1], a.shape[0]), borderMode=cv2.BORDER_REPLICATE); pa = T.points(a); H = [F.head(T, im, pa) for im in (a, b)]; yy = np.arange(a.shape[0])[:, None]; top = yy < pa[33 if c["yaw"] < 0 else 263][1] + 6 * mm if "yaw" in c else yy < pa[[33, 263], 1].mean() + 6 * mm
        E = [F.edge(nd.gaussian_filter(h["face"].astype(float), 1.0 * mm) > .5) & top & (nd.distance_transform_edt(h["all"]) > 5 * mm) for h in H]; ea, eb = (np.argwhere(e)[:, ::-1].astype(float) for e in E)
        d, j = cKDTree(eb).query(ea); ok = d < far * mm; ea, eb = ea[ok][::4], eb[j[ok]][::4]
        z = ingame.Shot(png); q = z.project(z.pose(names, inv, L)); q = np.c_[q[:, :2] @ A[:, :2].T + A[:, 2], q[:, 2]]; e1, e2 = q[tri[:, 1], :2] - q[tri[:, 0], :2], q[tri[:, 2], :2] - q[tri[:, 0], :2]; n = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
        mid = hit(q, tri, np.abs(n) > 1e-9, [pa[168]])[0][0]; front = n * np.sign(n[mid]) > 1e-6; ha, hb = hit(q, tri, front, ea), hit(q, tri, front, eb); m = 0
        for u, v, r in zip(ha, hb, d[ok][::4]):
            if u is None or v is None: continue
            ua, ub = (w[1] @ uv[tri[w[0]]] for w in (u, v)); t = X[tri[u[0]]]; s = q[tri[u[0]]]
            if np.linalg.norm(ua - ub) > .06: continue
            cos = abs(n[u[0]]) / 2 / (np.linalg.norm(np.cross(t[1] - t[0], t[2] - t[0])) / 2 * 1e6 * mm * mm); pos.append(u[1] @ t); shift.append(ub - ua); face.append(min(cos, 1)); mms.append(r / mm); m += 1
        print("%s: 짝 %d개, 머리선의 차이 가운데 %.1f mm" % (k, m, np.median(mms[-m:]) if m else np.nan))
    np.savez_compressed(dest, pos=np.array(pos, np.float32), shift=np.array(shift, np.float32), face=np.array(face, np.float32)); print("저장", dest, len(pos))


if __name__ == "__main__": main(*sys.argv[1:5])
