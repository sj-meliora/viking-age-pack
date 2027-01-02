"""earshade.py: 귀 바로 뒤의 머리카락과 살의 그늘을 원본 영상에 맞춘다 (Claude가 정한 방법)

    FRAMES=<영상의 장 폴더> python3 pipeline/body/earshade.py <설정.json> <모델 폴더> <그 모델을 원본의 카메라로 찍은 폴더> <나갈 폴더> [설정의 이름, 기본 ear_shade]

원본은 귀 바로 뒤가 거의 검은 그늘이라, 머리카락과 살의 경계가 그 속에 묻힌다. 모델은 그 자리가 탁한 갈색이라 찢긴 듯한 가장자리가 다 드러난다.
원본 영상과 같은 카메라로 찍은 게임의 그림에서, 두 그림을 귀를 뺀 채로 흐려서(blur mm) 색마다의 밝기의 차이를 구하고, 화소마다 맨 앞에 보이는 면을 깊이로 정확히 찾아 그 텍스처에 차이를 적는다. 넓은 색만 옮기므로 원본의 머리카락 모양이 겹쳐 찍히지 않는다. 귀의 그림(island)에는 쓰지 않는다.
설정 ear_shade: plain 고친 살이 shade의 밝기보다 [이만큼(단) 밝은 데서부터, 이 폭에 걸쳐] 색을 shade의 것으로 바꾼다, shots 쓸 그림(원본 영상의 카메라. facescore.py의 cams와 같은 꼴), ear 귀의 가운데(m, 왼쪽), box 그림에서 볼 크기(mm), behind [이보다 앞(m)은 고치지 않음, 그 뒤로 풀리는 폭(m)], island 귀의 그림이 놓인 자리 {오른쪽, 왼쪽: [u0, u1, v0, v1]}, near 부위마다 [그대로 다 고치는 거리, 그 밖에서 풀리는 폭](귀의 윤곽에서 잰 mm), range 부위마다 [가장 어둡게, 가장 밝게](단), hue 부위마다 색이 밝기에서 더 벗어날 수 있는 폭(단), edge 살에서 [고칠 높이의 위쪽 한도(m), 뒤쪽 한도(m), 풀리는 폭(m)](얼굴의 잠금이 허락한 자리 안에 머물게 한다), shade 살을 이보다 밝게 두지 않는 그늘의 색 {오른쪽, 왼쪽}(sRGB. 원본에서 머리카락이 덮은 자리의 살이 밝은 색으로 칠해지지 않게 한다), calm 그늘 속에서 가는 무늬를 남기는 몫, spread 텍스처에 쓸 때 흐리는 폭(칸), reach 부위마다 보이지 않은 이웃 칸으로 이어 칠할 거리(칸)
"""
import json, os, shutil, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
import cv2
import bodyscore as B, closing as K

LUM = np.array([.2126, .7152, .0722]); KIND = {1: "skin", 2: "limb", 3: "hair"}; FILE = {1: "lady-skin.png", 2: "lady-swim-limb.png", 3: "lady-hair.png"}


def front(gl, png, box, alpha):
    """화면의 한 상자에서 화소마다 맨 앞의 면을 깊이로 찾는다. 머리카락의 투명한 화소는 건너뛴다"""
    d = json.load(open(png[:-4] + ".json")); w, h = Image.open(png).size; full = lambda r: np.vstack([np.array(r).reshape(3, 4), [0, 0, 0, 1]]); nm = lambda n: n.replace(".", "_") if n.replace(".", "_") in d["bones"] else n
    c = np.array(d["camera"]).reshape(3, 4); f = h / 2 / np.tan(np.radians(d["fov"]) / 2); W = np.stack([full(d["bones"][nm(n)]) if nm(n) in d["bones"] else np.eye(4) for n in gl.jname]) @ gl.ibm
    x0, y0, x1, y1 = box; H, Wd = y1 - y0, x1 - x0; Z = np.full((H, Wd), 1e3); who = np.zeros((H, Wd), np.uint8); uv = np.full((H, Wd, 2), -1.); at = np.full((H, Wd, 3), 9.); face = np.zeros((H, Wd))
    for p in gl.prims:
        k = K.WHO.get(p["name"], 0)
        if not k or p["name"] == "lash": continue
        X = np.einsum("nk,nkij,nj->ni", p["w"] / p["w"].sum(1, keepdims=True), W[p["j"]], np.c_[p["pos"], np.ones(len(p["pos"]))])[:, :3]; q = (X - c[:, 3]) @ c[:, :3]; z = -q[:, 2]; s = np.stack([w / 2 + f * q[:, 0] / z - x0, h / 2 - f * q[:, 1] / z - y0], 1); t = p["tri"]; a = s[t]; zz = z[t]
        ok = (a[..., 0].max(1) >= 0) & (a[..., 0].min(1) < Wd) & (a[..., 1].max(1) >= 0) & (a[..., 1].min(1) < H) & (zz.min(1) > .05); U = gl.uv[p["name"]]; n = np.cross(q[t[:, 1]] - q[t[:, 0]], q[t[:, 2]] - q[t[:, 0]]); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
        for i in np.nonzero(ok)[0]:
            A, E, C = a[i]; D = (E[0] - A[0]) * (C[1] - A[1]) - (E[1] - A[1]) * (C[0] - A[0])
            if abs(D) < 1e-6 or (k < 3 and D > 0): continue                                # 살은 뒷면을 그리지 않는다
            xa, xb = max(int(np.ceil(a[i][:, 0].min())), 0), min(int(np.floor(a[i][:, 0].max())), Wd - 1); ya, yb = max(int(np.ceil(a[i][:, 1].min())), 0), min(int(np.floor(a[i][:, 1].max())), H - 1)
            if xa > xb or ya > yb: continue
            gx, gy = np.meshgrid(np.arange(xa, xb + 1), np.arange(ya, yb + 1)); w1 = ((gx - A[0]) * (C[1] - A[1]) - (gy - A[1]) * (C[0] - A[0])) / D; w2 = ((E[0] - A[0]) * (gy - A[1]) - (E[1] - A[1]) * (gx - A[0])) / D; w0 = 1 - w1 - w2; m = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
            if not m.any(): continue
            de = 1 / (w0 / zz[i][0] + w1 / zz[i][1] + w2 / zz[i][2]); b = np.stack([w0 / zz[i][0], w1 / zz[i][1], w2 / zz[i][2]], -1) * de[..., None]; u = b @ U[t[i]]
            if k == 3: e = np.clip((u % 1 * len(alpha)).astype(int), 0, len(alpha) - 1); m &= alpha[e[..., 1], e[..., 0]] > 110
            sl = (slice(ya, yb + 1), slice(xa, xb + 1)); m &= de < Z[sl]
            if not m.any(): continue
            Z[sl][m] = de[m]; who[sl][m] = k; uv[sl][m] = u[m]; at[sl][m] = (b @ p["pos"][t[i]])[m]; face[sl][m] = abs(n[i][2])
    return dict(who=who, z=Z, uv=uv, at=at, face=face, mm=f / max(Z[who == 1].min(), .1) / 1000 if (who == 1).any() else f / 1000)


def spot(gl, png, p, half):
    """몸의 점 p(묶은 자세, m)가 그림에 찍힌 자리와, 그 둘레의 상자"""
    d = json.load(open(png[:-4] + ".json")); w, h = Image.open(png).size; M = np.vstack([np.array(d["bones"]["head"]).reshape(3, 4), [0, 0, 0, 1]]) @ gl.ibm[gl.jname.index("head")]; c = np.array(d["camera"]).reshape(3, 4); f = h / 2 / np.tan(np.radians(d["fov"]) / 2); q = ((M @ np.r_[p, 1])[:3] - c[:, 3]) @ c[:, :3]; x, y = w / 2 - f * q[0] / q[2], h / 2 + f * q[1] / q[2]; r = half / 1000 * f / -q[2]
    return [int(max(x - r, 0)), int(max(y - r, 0)), int(min(x + r, w)), int(min(y + r, h))]


def pair(cfg, V, cams, folder, shot, box):
    """같은 카메라의 원본과 게임의 그림을 게임의 화소에 맞춰 자른다"""
    c = cams[shot]; p = V.P[c["video"]][c["frame"]]; g = np.asarray(Image.open(os.path.join(folder, "noon-%s.png" % shot)).convert("RGB")); A = np.array([[1, 0, p[4] - g.shape[1] / 2], [0, 1, p[5] - g.shape[0] / 2]], float); o = cv2.warpAffine(V.image(c["video"], c["frame"]), A, (g.shape[1], g.shape[0]), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
    s = (slice(box[1], box[3]), slice(box[0], box[2])); return o[s], g[s]


def zone(o, m, side):
    """귀와, 귀의 뒤와 밑에서 고칠 몫(0~1)"""
    u = m["uv"]; r = o["island"]["right" if side < 0 else "left"]; ear = (m["who"] == 1) & (u[..., 0] > r[0]) & (u[..., 0] < r[1]) & (u[..., 1] > r[2]) & (u[..., 1] < r[3]); lab, n = nd.label(ear); ear = lab == 1 + np.argmax(nd.sum(ear, lab, range(1, n + 1))) if n else ear
    d = nd.distance_transform_edt(~ear) / m["mm"]; w = np.zeros(d.shape)
    for k, name in KIND.items():
        if name not in o["near"]: continue
        a, b = o["near"][name]; w = np.where(m["who"] == k, np.clip(1 - (d - a) / b, 0, 1), w)
    behind = np.clip((o["behind"][0] - m["at"][..., 2]) / o["behind"][1], 0, 1); e = o["edge"]; inside = np.clip((e[0] - m["at"][..., 1]) / e[2], 0, 1) * np.clip((m["at"][..., 2] - e[1]) / e[2], 0, 1); return ear, np.where(ear, 0, w * behind * np.where(m["who"] < 3, inside, 1))


def look(a):
    """그림 한 장에서, 부위마다 고칠 색(단)과 그 무게를 텍스처의 칸으로 모은다"""
    cfg, src, folder, key, shot = a; import facescore as F
    c = json.load(open(cfg)); o = c[key]; gl = K.model(src); V = F.Video(c, os.environ.get("FRAMES", "/tmp/frames")); cams = json.load(open(os.path.join(folder, "cams.json"))); size = {k: Image.open(os.path.join(src, f)).size[0] for k, f in FILE.items()}; alpha = np.asarray(Image.open(os.path.join(src, FILE[3])))[..., 3]
    png = os.path.join(folder, "noon-%s.png" % shot); side = 1 if cams[shot]["yaw"] > 0 else -1; box = spot(gl, png, np.array(o["ear"]) * [side, 1, 1], o["box"]); m = front(gl, png, box, alpha); a, b = pair(c, V, cams, folder, shot, box); ear, w = zone(o, m, side); mm = m["mm"]; out = {}
    keep = ~nd.binary_dilation(ear, iterations=int(round(o["skip"] * mm))); q = keep.astype(np.float32); L = lambda x: np.log2(B.lin(x / 255.) + .002).astype(np.float32); s = o["blur"] * mm; g = lambda x, q: cv2.GaussianBlur(x * q[..., None], (0, 0), s) / np.maximum(cv2.GaussianBlur(q, (0, 0), s), 1e-3)[..., None]; A = g(L(a), q); now = L(b); G = np.zeros(A.shape); flesh = (m["who"] == 1) | (m["who"] == 2)
    for u in (flesh, m["who"] == 3): G[u] = g(now, q * u)[u]                                # 게임의 색은 부위끼리만 섞어서 잰다. 섞이면 살이 머리카락의 반대색으로 물든다
    dark = np.log2(B.lin(np.array(o["shade"]["right" if side < 0 else "left"]) / 255.) + .002); over = np.clip((A @ LUM - dark @ LUM) / .5 + .5, 0, 1) * (m["who"] < 3); C = A + (dark - A) * over[..., None] - G; D = C @ LUM
    for k, name in KIND.items():
        if name not in o["near"]: continue
        i = (m["who"] == k) & (w > 0) & (m["face"] > .12); t = size[k]; x = np.clip((m["uv"][i] % 1 * t).astype(int), 0, t - 1); v = m["face"][i]; e = np.clip(D[i], *o["range"][name])[:, None] + np.clip(C[i] - D[i][:, None], -o["hue"][name], o["hue"][name]); n, r = np.unique(x[:, 1] * t + x[:, 0], return_inverse=True); out[k] = n, np.stack([np.bincount(r, (e[:, q] * w[i]) * v, len(n)) for q in range(3)], -1), np.bincount(r, v, len(n))
    i = (w > .5) & (m["who"] == 3); z = (w > .5) & (m["who"] < 3) & (m["who"] > 0); return shot, out, float(np.abs(D[i]).mean()) if i.any() else 0., float(np.abs(D[z]).mean()) if z.any() else 0.


def main(cfg, src, folder, dst, key="ear_shade"):
    from multiprocessing import Pool
    o = json.load(open(cfg))[key]; T = {k: np.asarray(Image.open(os.path.join(src, f))).copy() for k, f in FILE.items()}; S = {k: (np.zeros((a.shape[0] * a.shape[1], 3)), np.zeros(a.shape[0] * a.shape[1])) for k, a in T.items()}
    with Pool(4) as pool: R = pool.map(look, [(cfg, src, folder, key, n) for n in o["shots"]], 1)
    for shot, out, h, f in R:
        print("%-5s 원본과의 밝기 차이(단): 귀 뒤의 머리카락 %.2f, 살 %.2f" % (shot, h, f))
        for k, (n, s, w) in out.items(): S[k][0][n] += s; S[k][1][n] += w
    S = {k: (s.reshape(T[k].shape[:2] + (3,)), w.reshape(T[k].shape[:2])) for k, (s, w) in S.items()}
    os.makedirs(dst, exist_ok=True); [shutil.copy(os.path.join(src, f), os.path.join(dst, f)) for f in os.listdir(src) if os.path.abspath(src) != os.path.abspath(dst)]
    for k, (s, w) in S.items():
        if KIND[k] not in o["near"]: continue
        r = o["spread"][KIND[k]]; W = nd.gaussian_filter(w, r); soft = lambda x: np.stack([nd.gaussian_filter(x[..., q], r) for q in range(3)], -1); G = soft(s) / np.maximum(W, 1e-9)[..., None]; known = W > o.get("least", .004); far, (i, j) = nd.distance_transform_edt(~known, return_indices=True); G = soft(G[i, j] * np.clip(1.5 - far / o["reach"][KIND[k]], 0, 1)[..., None]); t = T[k]; n = len(t)
        if k == 1:
            v, u = (np.mgrid[:n, :n] + .5) / n; off = np.zeros((n, n), bool)
            for a in o["island"].values(): off |= (u > a[0]) & (u < a[1]) & (v > a[2]) & (v < a[3])
            G *= np.clip((nd.distance_transform_edt(~off) - 2) / 4, 0, 1)[..., None]
        on = np.abs(G).max(-1) > .01; l = np.log2(B.lin(t[..., :3] / 255.) + .002); low = np.stack([nd.gaussian_filter(l[..., q], o["calm"][1]) for q in range(3)], -1); z = np.clip(-(G @ LUM) / o["calm"][2], 0, 1)[..., None] * (1 - o["calm"][0]); new = low + (l - low) * (1 - z) + G
        if KIND[k] == "skin": c = np.mean([np.log2(B.lin(np.array(v) / 255.) + .002) for v in o["shade"].values()], 0); m = (np.clip((c @ LUM + o["plain"][0] - new @ LUM) / o["plain"][1], 0, 1) * np.clip(np.abs(G).max(-1) / .3, 0, 1))[..., None]; new += (c - c @ LUM - new + (new @ LUM)[..., None]) * m      # 그늘만큼 어두운 살은 그늘의 고른 색을 쓴다
        t[on, :3] = np.clip(np.round(B.srgb(np.clip(2 ** new[on] - .002, 0, 1)) * 255), 0, 255); Image.fromarray(t).save(os.path.join(dst, FILE[k])); print("%s: 고친 칸 %d, %.2f ~ %+.2f단" % (FILE[k], on.sum(), G.min(), G.max()))
    print("귀 뒤와 원본의 밝기 차이, 평균: 머리카락 %.2f단, 살 %.2f단" % (np.mean([r[2] for r in R]), np.mean([r[3] for r in R]))); print("저장", dst)


if __name__ == "__main__": main(*sys.argv[1:6])
