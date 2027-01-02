"""lidmatch.py: 완전한 옆에서 본 눈꺼풀의 색(밝은 눈꺼풀, 그 위의 쌍꺼풀 선)을 원본의 옆얼굴 사진에 맞춘다 (사용자, 01-01: "옆에서 본 아이라인은 또 왜저러냐")

    python3 pipeline/body/lidmatch.py <설정.json> <모델 폴더> <그림 폴더> <나갈 폴더> <look이 든 json> [맞추는 몫 왼눈,오른눈]

원본의 도는 영상은 79도에서 끝나서 완전한 옆의 눈꺼풀은 맞춘 적이 없다. 사진과 게임의 그림에서 눈꺼풀의 가장자리를 따라 간 몫(t)과 가장자리에서 떨어진 거리(d, mm)로 같은 자리를 찾고(거리마다 가장자리를 따라 평균을 내서 얼룩이 옮지 않게 한다), 관자놀이 쪽의 살에 견준 색의 차이를 옆의 명암 지도(±78도 층)에 더한다. 정면과 45도의 층은 건드리지 않는다.
설정 lid_match: photo 원본 사진, hem 사진 속 윗눈꺼풀의 가장자리(눈머리에서 눈꼬리로, 화소), scale 사진의 배율(화소/mm), shots 쓸 그림, fold 쌍꺼풀 선의 높이 [사진, 게임의 왼눈, 오른눈](mm. 높이가 달라서 그 밑의 눈꺼풀만 늘려 맞추고, 선의 굵기는 사진대로 둔다), crease 사진의 굵기대로 두는 선의 아래쪽 폭(mm), share 맞추는 몫 [왼눈, 오른눈](0이면 그 눈은 두고 간다), window 고칠 거리 [왼눈, 오른눈]마다 [시작, 다 고치는 자리, 다 고치는 자리의 끝, 끝](mm. 오른눈의 쌍꺼풀 선은 원래의 그림이 좋아서 그 밑만 고친다), ends 가장자리의 양 끝에서 서서히 시작하는 폭, most 한 번에 바꾸는 한도(단), ref 견줄 살의 거리 [가까운, 먼](mm). 값은 Claude가 정했다
"""
import json, os, shutil, sys
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree
import bodyscore as B, closing as K
from sideeye import step

TS, DS = np.linspace(0, 1, 61), np.arange(.2, 12.3, .2)


def along(p, n):
    """꺾은선을 고른 간격의 점 n개로, 그리고 바깥(위)을 보는 수직 방향"""
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; s /= s[-1]; u = np.linspace(0, 1, n); q = np.stack([np.interp(u, s, p[:, i]) for i in (0, 1)], 1); q = np.stack([gaussian_filter(q[:, i], n / 20, mode="nearest") for i in (0, 1)], 1); T = np.gradient(q, axis=0); N = np.stack([T[:, 1], -T[:, 0]], 1); N /= np.linalg.norm(N, axis=1, keepdims=True); return q, N * np.sign(-N[:, 1:2])


def grid(L, p, mm, ok, ref):
    """가장자리의 몫(t)과 거리(d)의 칸마다 살에 견준 색(단)"""
    q, N = along(p, len(TS)); X = q[:, None] + N[:, None] * (DS * mm)[None, :, None]; v = np.stack([map_coordinates(L[..., i], [X[..., 1], X[..., 0]], order=1, mode="nearest") for i in range(3)], -1); w = map_coordinates(ok.astype(float), [X[..., 1], X[..., 0]], order=1, mode="constant") > .99; k = w & (TS[:, None] > .45) & (TS[:, None] < .93) & (DS > ref[0]) & (DS < ref[1]); v = v - np.median(v[k], 0); f = lambda a: gaussian_filter(a, (1.2, .8)); n = np.maximum(f(w.astype(float)), 1e-3); return np.stack([f(np.where(w, v[..., i], 0)) / n for i in range(3)], -1), f(w.astype(float))


def main(cfg, src, shots, dst, day, share=None):
    c = json.load(open(cfg)); o = c["lid_match"]; o["share"] = [float(v) for v in share.split(",")] if share else o["share"]; k2 = json.load(open(day))["look"]["turn_at"][2]; a = np.asarray(Image.open(o["photo"]).convert("RGB")) / 255.; log = lambda x: np.log2(B.lin(x) + .002); G, _ = grid(log(a), np.array(o["hem"], float), o["scale"], np.ones(a.shape[:2], bool), o["ref"]); K.ready(cfg, {"m": src}); gl = K.KEEP["gl"]["m"]; f = os.path.join(src, "lady-turn-skin.png"); M = np.asarray(Image.open(f).convert("RGB")).astype(float); w = M.shape[1]; L = M.reshape(-1, w, w, 3); S_, C_ = np.zeros((2, w, w, 3)), np.zeros((2, w, w)); r = c["side_eye"]["lid"]["eye_uv"]
    for name in o["shots"]:
        if not o["share"]["-" in name]: continue
        png = os.path.join(shots, "noon-%s.png" % name); m = K.maps(gl, png); im = np.asarray(Image.open(png).convert("RGB")) / 255.; side = -1 if "-" in name else 1; uv = m["uv"]; eye = (uv[..., 0] > r[0]) & (uv[..., 0] < r[2]) & (uv[..., 1] > r[1]) & (uv[..., 1] < r[3]); ok = (m["who"] == 1) & ~eye & (m["at"][..., 0] * side > 0); p = m["lash"][gl.hem[side]].astype(float); mm = float(m["mm"]); g, have = grid(log(im), p, mm, ok, o["ref"]); z = (TS > .35) & (TS < .93); f0, f1, lw = o["fold"][0], o["fold"][1 if side > 0 else 2], o["crease"]; a_ = np.where(DS < f1 - lw, DS * (f0 - lw) / (f1 - lw), DS - f1 + f0); G1 = np.stack([np.interp(a_, DS, G[z][..., i].mean(0)) for i in range(3)], 1); h = (have[z] > .3)[..., None]; g1 = (g[z] * h).sum(0) / np.maximum(h.sum(0), 1)
        D = np.clip(G1 - g1, -o["most"], o["most"]) * o["share"][side < 0] * (step(*o["window"][side < 0][:2], DS) * (1 - step(*o["window"][side < 0][2:], DS)))[:, None]; D = D[None] * (step(0, o["ends"], TS) * (1 - step(1 - o["ends"], 1, TS)))[:, None, None]
        lum = np.array([.2126, .7152, .0722]); k = slice(1, 32, 4); print("%-5s 살에 견준 밝기(단), 거리 0.4~6 mm | 원본 %s | 게임 %s" % (name, " ".join("%+.1f" % v for v in (G1 @ lum)[k]), " ".join("%+.1f" % v for v in (g1 @ lum)[k])))
        q, N = along(p, 200); y, x = np.nonzero(ok); near = (np.abs(x - q[:, 0].mean()) < 25 * mm) & (np.abs(y - q[:, 1].mean()) < 25 * mm); y, x = y[near], x[near]; d, i = cKDTree(q).query(np.stack([x, y], 1)); up = ((np.stack([x, y], 1) - q[i]) * N[i]).sum(1) > 0; d = d / mm; z = up & (d < 1.25 * o["fold"][1 if side > 0 else 2]); y, x, d, i = y[z], x[z], d[z], i[z]; v = np.stack([map_coordinates(D[..., e], [i / 199 * (len(TS) - 1), np.clip((d - DS[0]) / .2, 0, len(DS) - 1)], order=1) for e in range(3)], 1); t = (uv[y, x] * w).astype(int); e = 0 if side < 0 else 1; np.add.at(S_[e], (t[:, 1], t[:, 0]), v); np.add.at(C_[e], (t[:, 1], t[:, 0]), 1)
    for e, k in ((0, 0), (1, 4)):
        if not C_[e].any(): continue
        n = gaussian_filter(C_[e], .5); z = n > .05 * np.median(C_[e][C_[e] > 0]); v = np.stack([gaussian_filter(S_[e][..., i], .5) for i in range(3)], -1) / np.maximum(n, 1e-6)[..., None]; L[k][z] = np.clip(np.round(L[k][z] + v[z] / k2 * 127), 0, 255); print("고친 지도의 칸 %d, 한도에 걸린 칸 %.1f%%" % (z.sum(), 100 * ((L[k][z] <= 0) | (L[k][z] >= 255)).any(1).mean()))
    os.makedirs(dst, exist_ok=True)
    for n in os.listdir(src):
        if os.path.abspath(src) != os.path.abspath(dst): shutil.copy(os.path.join(src, n), os.path.join(dst, n))
    Image.fromarray(M.astype(np.uint8)).save(os.path.join(dst, "lady-turn-skin.png"))


if __name__ == "__main__": main(*sys.argv[1:7])
