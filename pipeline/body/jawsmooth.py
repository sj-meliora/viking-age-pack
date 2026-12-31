"""jawsmooth.py: 게임에서 찍은 그림에 보이는 턱의 줄만 골라, 그 줄을 만드는 텍스처의 칸을 고친다. 채점은 jawlines.py가 한다

    python3 pipeline/body/jawsmooth.py <설정.json> <기준 모델 폴더> <지금 모델 폴더> <나갈 폴더> <지도 폴더> <찍은 폴더,찍은 폴더,...>
    python3 pipeline/body/jawsmooth.py fine <위와 같음>          # 점수가 멈춘 뒤, 얇은 선만(설정 jaw_smooth의 fine). 한 번 할 때마다 even도 한다
    python3 pipeline/body/jawsmooth.py even <설정.json> <기준 폴더> <지금 폴더> <나갈 폴더>          # 다 되풀이한 뒤에 한 번

줄은 얼굴의 살 텍스처, 목의 텍스처, 두 메시가 맞닿은 선의 색 차이가 겹쳐 만든다. 텍스처만 따로 펴면(jawclean.py) 맞닿은 선에 새 줄이 생겼다. 그래서 화면에서 바로 재서 되돌린다.
  1. 그림마다 줄의 세기의 지도(jawlines.py의 lines)를 만들고, 센 자리에서만 둘레(broad mm)와의 차이를 되돌릴 양으로 삼는다. 얼굴과 목을 한 장의 살로 보고 재므로, 맞닿은 선의 양쪽이 가운데 값에서 만난다.
  2. 텍스처의 칸마다 보이는 그림들의 값을 카메라를 보는 정도로 평균해서 더한다. 다시 찍고 되풀이한다.
턱의 띠(jaw_lines의 band, 목은 neck mm) 밖의 칸은 읽지도 쓰지도 않는다. broad보다 넓은 명암은 그대로다.
설정 jaw_smooth: from [되돌리기 시작하는, 다 되돌리는] 줄의 세기, gain 한 번에 되돌리는 몫, edge 띠의 끝에서 풀리는 폭(mm), taper 귀, 머리카락, 윤곽에서 떨어지며 다 되돌리게 되는 폭(mm. 그 옆에서는 둘레를 한쪽만 보고 재므로, 끊어서 되돌리면 귀 밑에 둥근 경계가 새로 생겼다), facing 카메라를 보는 정도를 무게로 쓸 때의 거듭제곱(작으면 비스듬한 그림에만 보이는 줄도 고친다), ear 귀에서 이만큼(mm) 안은 처음 그림 그대로 두고, 둘째 값까지 풀어 준다(귓불 밑의 그늘은 줄이 아니다), even 튀는 칸을 가릴 때 보는 둘레(mm)와 stray 그 세기의 문턱(2의 거듭제곱), least 무게의 합의 아래 끝(보인 그림이 적은 칸은 이만큼 덜 고친다), limit 처음 그림에서 멀어질 수 있는 가장 큰 정도(2의 거듭제곱). 값은 Claude가 정했다
"""
import json, os, sys
import multiprocessing as mp
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, bodyscore as B, bodypaint as BP, jawlines as JL
from chinseam import part, st

TEX = {"skin": "lady-skin.png", "limb": "lady-swim-limb.png"}


def screen(gl, d, h, w, prim):
    """묶은 자세의 점들이 화면의 어디에 놓이는지"""
    full = lambda r: np.vstack([np.array(r).reshape(3, 4), [0, 0, 0, 1]]); nm = lambda n: n.replace(".", "_") if n.replace(".", "_") in d["bones"] else n; c = np.array(d["camera"]).reshape(3, 4); f = h / 2 / np.tan(np.radians(d["fov"]) / 2); W = np.stack([full(d["bones"][nm(n)]) if nm(n) in d["bones"] else np.eye(4) for n in gl.jname]) @ gl.ibm
    X = np.einsum("nk,nkij,nj->ni", prim["w"] / prim["w"].sum(1, keepdims=True), W[prim["j"]], np.c_[prim["pos"], np.ones(len(prim["pos"]))])[:, :3]; q = (X - c[:, 3]) @ c[:, :3]; return np.stack([w / 2 - f * q[:, 0] / q[:, 2], h / 2 + f * q[:, 1] / q[:, 2]], 1)


KEEP = {}


def settings(g, fine):
    c = C.config(g); q = c["jaw_smooth"]; return dict(c, jaw_smooth={**q, **(q["fine"] if fine else {})})


def ready(g, base, maps, cells, fine):
    """일꾼마다 모델과 칸을 한 번만 읽는다"""
    cv2.setNumThreads(1); gl = J.Glb(base); KEEP.update(cfg=settings(g, fine), gl=gl, S=JL.seam(gl), maps=maps, cells=cells)


def one(f):
    """그림 한 장: 칸마다 되돌릴 양과 무게"""
    cfg, gl, S, maps, cells = (KEEP[k] for k in ("cfg", "gl", "S", "maps", "cells")); o, q = cfg["jaw_lines"], cfg["jaw_smooth"]; m = JL.lay(gl, S, f, maps); ok, use, _, s = JL.mask(m, dict(o, inset=.8), cfg["ear_rim"]["at"])
    if ok.sum() < 400: return None
    raw = np.asarray(Image.open(f).convert("RGB")); im = cv2.resize(raw, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR); e, _ = JL.lines(im, use, o); u = use.astype(float); blur = lambda x, mm: cv2.GaussianBlur(x * u[..., None], (0, 0), mm * JL.PX) / np.maximum(cv2.GaussianBlur(u, (0, 0), mm * JL.PX), 1e-3)[..., None]
    L = np.log2(np.maximum(B.lin(im / 255.), 2e-3)); D = blur(L, q.get("broad", o["broad"])) - blur(L, .35); D *= (st((nd.maximum_filter(e, 5) - q["from"][0]) / (q["from"][1] - q["from"][0])) * use * st((nd.distance_transform_edt(use) / JL.PX - .5) / q["taper"]))[..., None]; g_ = lambda x, i=cv2.INTER_LINEAR: cv2.resize(x, None, fx=s, fy=s, interpolation=i); who, at, face = g_(m["who"], cv2.INTER_NEAREST), g_(m["at"], cv2.INTER_NEAREST), g_(m["face"], cv2.INTER_NEAREST); d = json.load(open(f[:-4] + ".json")); out = {}
    for i, n in enumerate(("skin", "limb")):
        p = next(p for p in gl.prims if p["name"] == n); X, t, w = cells[n]; P = (screen(gl, d, raw.shape[0], raw.shape[1], p)[t] * w[..., None]).sum(1) * s; h_, w_ = who.shape; x, y = np.round(P[:, 0]).astype(int), np.round(P[:, 1]).astype(int); inn = (x >= 0) & (y >= 0) & (x < w_) & (y < h_); x, y = np.clip(x, 0, w_ - 1), np.clip(y, 0, h_ - 1); see = inn & (who[y, x] == i + 1) & (np.linalg.norm(at[y, x] - X, axis=1) < .0025) & use[y, x]
        z = np.where(see, np.clip(face[y, x], 0, 1) ** q["facing"], 0); out[n] = (np.stack([nd.map_coordinates(D[..., k], [P[:, 1], P[:, 0]], order=1, mode="nearest") for k in range(3)], 1) * z[:, None], z)
    return out


def main(g, base, now, dst, maps, folders, fine=False):
    cfg = settings(g, fine); o, q = cfg["jaw_lines"], cfg["jaw_smooth"]; glb = os.path.join(base, "lady-swim.glb"); gl = J.Glb(glb); S = cKDTree(JL.seam(gl)); cells, put, tex = {}, {}, {}
    for n, w0 in (("skin", o["band"]), ("limb", o["neck"])):
        im = np.asarray(Image.open(os.path.join(now, TEX[n]))); _, s, T = part(gl, n); p = next(p for p in gl.prims if p["name"] == n); (r, c), t, w = BP.texels(s["TEXCOORD_0"].astype(float), p["tri"], len(im)); X = (p["pos"].astype(float)[p["tri"][t]] * w[..., None]).sum(1); near = (X[:, 1] > 1.36) & (X[:, 1] < 1.56) & (np.abs(X[:, 0]) < .13); i = np.flatnonzero(near); d = S.query(X[i])[0] * 1000; j = d < w0 - .5; i, d = i[j], d[j]
        if n == "skin" and im.shape[2] == 4: j = im[r[i], c[i], 3] < 140; i, d = i[j], d[j]
        full = np.zeros(im.shape[:2], bool); full[r, c] = True; cells[n] = (X[i], p["tri"][t[i]], w[i]); far_ear = np.min([np.linalg.norm(X[i] - np.array(e) / 1000, axis=1) for e in cfg["ear_rim"]["at"]], 0) * 1000; put[n] = (r[i], c[i], st((w0 - .5 - d) / q["edge"]), full, st((far_ear - q["ear"][0]) / (q["ear"][1] - q["ear"][0]))[:, None]); tex[n] = im.copy()
    fs = [os.path.join(a, f) for a in folders.split(",") for f in sorted(os.listdir(a)) if f.startswith("noon") and f.endswith(".png") and "warm" not in f and any(k in f for k in o["shots"])]
    with mp.get_context("spawn").Pool(3, ready, (g, glb, maps, cells, fine)) as pool: got = [x for x in pool.imap_unordered(one, fs) if x]
    os.makedirs(dst, exist_ok=True)
    for n in cells:
        num, den = sum(x[n][0] for x in got), sum(x[n][1] for x in got); D = num / np.maximum(den, q["least"])[:, None] * q["gain"]; r, c, h, full, gate = put[n]; im = tex[n]; b0 = np.asarray(Image.open(os.path.join(base, TEX[n])))[r, c, :3]; lg = lambda v: np.log2(np.maximum(B.lin(v / 255.), 1e-4)); L0 = lg(b0); new = np.clip(lg(im[r, c, :3]) + D * h[:, None] - L0, -q["limit"] * gate, q["limit"] * gate) + L0; v = np.clip(np.round(B.srgb(np.clip(2. ** new, 0, 1)) * 255), 0, 255); same = (np.abs(D).max(1) < 1e-3) & ((np.abs(lg(im[r, c, :3]) - L0) <= q["limit"] * gate + 1e-6).all(1)); v[same] = im[r[same], c[same], :3]; im[r, c, :3] = v
        hit = np.zeros(full.shape, bool); hit[r, c] = ~same; far, at = nd.distance_transform_edt(~full, return_indices=True); pad = ~full & (far < 5) & hit[tuple(at)]; im[pad, :3] = im[at[0][pad], at[1][pad], :3]; Image.fromarray(im).save(os.path.join(dst, TEX[n])); print("%s: 고친 칸 %d, 고친 양(2의 거듭제곱) 90%% %.3f, 가장 큰 %.3f, 그림 %d장" % (n, (~same).sum(), np.percentile(np.abs(D).max(1), 90), np.abs(D * h[:, None]).max(), len(got)))


def even(g, base, now, dst):
    """되풀이가 끝난 뒤, 처음 그림에서 바뀐 양이 둘레와 다른 칸만 둘레의 가운데 값으로 바꾼다. 비스듬한 그림에서만 보인 칸 몇 개가 혼자 다르게 바뀌어 작은 점으로 남기 때문이다. 모든 칸을 고르게 하면 줄을 지운 만큼이 흐려져서 점수가 2점 내려간다"""
    cfg = C.config(g); o, q = cfg["jaw_lines"], cfg["jaw_smooth"]; gl = J.Glb(os.path.join(base, "lady-swim.glb")); lg = lambda v: np.log2(np.maximum(B.lin(v / 255.), 1e-4)); os.makedirs(dst, exist_ok=True)
    for n in TEX:
        im, b0 = [np.asarray(Image.open(os.path.join(d, TEX[n]))).copy() for d in (now, base)]; _, s, T = part(gl, n); p = next(p for p in gl.prims if p["name"] == n); (r, c), t, w = BP.texels(s["TEXCOORD_0"].astype(float), p["tri"], len(im)); X = (p["pos"].astype(float)[p["tri"][t]] * w[..., None]).sum(1); i = np.flatnonzero((X[:, 1] > 1.36) & (X[:, 1] < 1.56) & (np.abs(X[:, 0]) < .13)); full = np.zeros(im.shape[:2], bool); full[r, c] = True
        r, c, X = r[i], c[i], X[i] * 1000; D = lg(im[r, c, :3].astype(float)) - lg(b0[r, c, :3].astype(float)); hit = (im[r, c, :3] != b0[r, c, :3]).any(1); d, k = cKDTree(X).query(X[hit], 24, distance_upper_bound=4 * q["even"], workers=-1); far = ~np.isfinite(d); k[far] = 0
        m = np.nanmedian(np.where(far[..., None], np.nan, D[k]), 1); stray = np.abs(D[hit] - m).max(1) > q["stray"]; r, c, m = r[hit][stray], c[hit][stray], m[stray]; v = np.clip(np.round(B.srgb(np.clip(2. ** (lg(b0[r, c, :3].astype(float)) + m), 0, 1)) * 255), 0, 255); old = im[r, c, :3].astype(float); im[r, c, :3] = v
        h2 = np.zeros(full.shape, bool); h2[r, c] = True; e, at = nd.distance_transform_edt(~full, return_indices=True); pad = ~full & (e < 5) & h2[tuple(at)]; im[pad, :3] = im[at[0][pad], at[1][pad], :3]; Image.fromarray(im).save(os.path.join(dst, TEX[n])); g_ = np.abs(v - old).max(1); print("%s: 바뀐 칸 %d, 그 가운데 둘레와 다르게 바뀌어 되돌린 칸 %d, 바뀐 값 50/99/최대 %.0f/%.0f/%.0f" % (n, hit.sum(), stray.sum(), *np.percentile(g_, (50, 99, 100))))


if __name__ == "__main__": even(*sys.argv[2:6]) if sys.argv[1] == "even" else main(*sys.argv[2:8], True) if sys.argv[1] == "fine" else main(*sys.argv[1:7])
