"""neckturn.py: 고개를 돌릴 때 목에 지는 그늘을 원본(도는 영상)에서 재서, 몸의 텍스처 자리에 각도별 빛의 지도로 적는다.

    python3 pipeline/body/neckturn.py <설정.json> <모델.glb> <낮에 찍은 폴더> <지도.png> [--start]

0.1.102의 얼굴과 목은 카메라의 각도에 따라 밝기를 곱하는 지도(turn.gdshaderinc, pipeline/people/turn/angle.py)를 받는다. 몸을 새로 만들면서 목은 몸의 텍스처로 옮겨 왔고, 그 지도를 받지 못해
옆을 볼 때 원본보다 훨씬 밝고 납작했다. 여기서는 facescore.py와 같은 카메라로 찍은 그림에서, 같은 화소의 영상과 게임의 목을 견주어 그 차이를 목의 자리에 적는다.
- 얼굴의 노출과 색조를 먼저 맞춘다(facescore.py의 "목의 색"과 같은 셈). 그래서 얼굴과 목이 원본처럼 이어진다.
- 찍을 때 쓴 지도(지도.png)가 있으면 그 위에 더한다. 두 번쯤 되풀이하면 멈춘다. --start는 처음부터 다시 잰다.
- 영상에 보이는 자리에서만 새 값을 정하고, 턱 밑처럼 보이지 않는 자리는 그 값을 이어서 다시 채운다. 전에는 보이지 않는 자리에도 더할 값을 쌓아서, 되풀이할수록 한계까지 어두워져 턱 밑에 톱니 같은 그늘이 졌다(12-28).
설정: neck_turn = {shots: 다섯 층(오른쪽 옆, 오른쪽, 정면, 왼쪽, 왼쪽 옆)에 쓸 그림의 이름, z: 지도가 옅어지는 높이(m, 묶인 자세), size, soft: 밝기가 번지는 폭(mm), soft_tint: 색조가 번지는 폭(mm, 없으면 soft), tint: 색조를 옮기는 몫, step, limit(2의 거듭제곱), range: 지도의 한 칸이 뜻하는 폭(게임의 look.neck_turn과 같아야 한다)}. 값은 Claude가 정했다
필요한 파일: facescore.py와 같다(MODELS)
"""
import json, os, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facescore as F
from paint import raster; [sys.modules.pop(k, None) for k in ("paint", "common", "head", "shape")]                                     # pipeline/people에도 같은 이름의 모듈이 있어서, 여기 것은 쓰고 나서 비워 둔다


def main(cfg, glb, shots, dest):
    cfg = json.load(open(cfg)); Q = cfg["neck_turn"]; T = F.Tools(); V = F.Video(cfg, os.path.join(os.path.dirname(os.path.abspath(dest)), "video")); import ingame
    pr, names, inv = ingame.read_glb(glb); L = pr["limb"]; X = L["v"] * 1000; hi = X[:, 1]; w = np.clip((hi / 1000 - Q["z"][0]) / (Q["z"][1] - Q["z"][0]), 0, 1); w = w * w * (3 - 2 * w); on = np.nonzero(w > 0)[0]; s = Q["size"]
    cam = json.load(open(os.path.join(shots, "cams.json"))); old = None if "--start" in sys.argv or not os.path.exists(dest) else (np.asarray(Image.open(dest).convert("RGB"), float).reshape(5, s, s, 3) - 128) / 127 * Q["range"]; five = []
    tid, bary, _ = raster(L["uv"] * s, L["t"], s, s); tree = cKDTree(X[on])
    for i, k in enumerate(Q["shots"]):
        c = cam[k]; p = V.P[c["video"]][c["frame"]]; a = V.image(c["video"], c["frame"]); png = os.path.join(shots, "noon-%s.png" % k); g = np.asarray(Image.open(png).convert("RGB")); A = np.array([[1, 0, p[4] - g.shape[1] / 2], [0, 1, p[5] - g.shape[0] / 2]], float)
        b = cv2.warpAffine(g, A, (a.shape[1], a.shape[0]), borderMode=cv2.BORDER_REPLICATE); pa = T.points(a); HA, HB = F.head(T, a, pa), F.head(T, b, pa); mm = p[3]; la, lb = F.lin(a), F.lin(b); f = nd.binary_erosion(HA["face"] & HB["face"], iterations=4); K = np.median(la[f], 0) / np.median(lb[f], 0)
        yy = np.arange(a.shape[0])[:, None]; low = yy > pa[152][1] - 20 * mm; neck = [nd.binary_erosion(H["skin"] & ~H["face"] & low, iterations=3).astype(float) for H in (HA, HB)]; blue = (lb[..., 2] > lb[..., 0] * 1.02) & (yy > pa[152][1]); m = neck[0] * neck[1] * ~nd.binary_dilation(blue, iterations=int(7 * mm))      # 수영복의 끈은 영상에 없으므로 셈에서 뺀다
        B = lambda x, sg: np.stack([nd.gaussian_filter(x[..., j] * m, sg) for j in range(3)], -1) / np.maximum(nd.gaussian_filter(m, sg), 1e-3)[..., None]
        D = np.log2((B(la, 3 * mm) + 2e-3) / (B(lb * K, 3 * mm) + 2e-3)); z = ingame.Shot(png); q = z.project(z.pose(names, inv, L)); u = q[:, :2] @ A[:, :2].T + A[:, 2]
        t = L["t"]; e1, e2 = q[t[:, 1], :2] - q[t[:, 0], :2], q[t[:, 2], :2] - q[t[:, 0], :2]; n = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]; fr = np.zeros(len(q)); np.add.at(fr, t.ravel(), np.repeat(np.sign(n), 3)); flip = np.sign(np.median(n[np.all(q[t][..., 2] < np.median(q[on, 2]) - 20, 1) & np.isin(t, on).all(1)]))
        x, y = np.clip(u[:, 0].astype(int), 0, a.shape[1] - 1), np.clip(u[:, 1].astype(int), 0, a.shape[0] - 1); ok = (m[y, x] > 0) & (fr * flip > 0); v = D[y, x]; have = on[ok[on]]
        W = lambda v3: v3.mean(1, keepdims=True)
        if old is not None:                                                         # 보이는 자리의 새 값: 지금 지도의 값에 남은 차이를 더한다
            tx, ty = np.clip((L["uv"][have] * s).astype(int), 0, s - 1).T; was = nd.gaussian_filter(old[i], (1, 1, 0))[ty, tx]
        else: was = np.zeros((len(have), 3))
        new = np.clip(was + Q["step"] * v[have], -Q["limit"], Q["limit"])
        dist, near = cKDTree(X[have]).query(X[on], k=min(160, len(have))); val = np.zeros_like(X); mix = lambda soft, y: (lambda g: (y[near] * g[..., None]).sum(1) / g.sum(1)[:, None])(np.exp(-(dist / soft) ** 2 / 2) + 1e-9 * np.exp(-dist / 60))
        val[on] = mix(Q["soft"], W(new)) + mix(Q.get("soft_tint", Q["soft"]), new - W(new)) * Q.get("tint", 1.0)
        lay = np.zeros((s, s, 3)); h = tid >= 0; tri = t[tid[h]]; lay[h] = (val[tri] * w[tri][..., None] * bary[h][..., None]).sum(1); print("%s: 영상과 겹쳐 보인 점 %d개, 남은 차이(2의 거듭제곱) 가운데 %.2f, %.2f~%.2f, 새 값 %.2f~%.2f" % (k, len(have), np.median(v[have].mean(1)), *np.percentile(v[have].mean(1), [5, 95]), *np.percentile(val[on].mean(1), [1, 99]))); five.append(lay)
    out = np.array(five); h = tid >= 0; e = nd.distance_transform_edt(~h, return_indices=True); out = out[:, e[1][0], e[1][1]] * (e[0] < 4)[None, ..., None]                         # 텍스처의 조각 밖으로 몇 칸 넓혀서 이음매를 막는다
    out = np.clip(out, -Q["limit"], Q["limit"]); Image.fromarray((128 + 127 * np.clip(out / Q["range"], -1, 1)).round().astype(np.uint8).reshape(5 * s, s, 3)).save(dest); print("저장", dest)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]; main(*a[:4])
