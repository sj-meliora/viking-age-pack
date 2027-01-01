"""sideeye.py: 완전한 옆모습의 눈을 원본 옆얼굴(inputs/people/lady-head-left.png)에 맞춘다. 정면과 비스듬한 각도의 눈은 그대로 둔다
(사용자, 01-01: "옆에서 본 아이라인은 또 왜저러냐..")

    python3 pipeline/body/sideeye.py <설정.json> <모델 폴더> <나갈 폴더> [look json]

원본의 옆모습에서는 윗눈꺼풀의 가장자리에 가늘고 짙은 선이 있고, 그 위의 눈꺼풀은 둘레의 살과 밝기가 같다. 게임에서는 오른쪽에 선이 없고, 왼쪽은 눈꺼풀 전체가 갈색 띠로 어두웠다.
  선(line): 눈꺼풀의 가장자리에서 곧게 앞으로 내민 얇은 띠를 겹친다. 앞에서는 띠의 날만 보여서 보이지 않고, 옆에서 볼 때에만 선으로 보인다.
  속눈썹(dense): 가닥은 두 띠를 십자로 겹친 것이다. 그 가운데 옆을 보는 띠만 더 겹쳐서, 옆에서 본 속눈썹을 짙게 한다.
  휘어짐(bend, arc): 가닥의 끝은 그대로 두고, 눈꺼풀에서 수평으로 나오다가 끝에서만 들리던 것을 처음부터 고르게 들리게 한다. 끝의 높이가 같아서 정면의 눈은 거의 그대로다.
  눈꺼풀(lid): 옆에서 볼 때의 명암 지도(±78도 층)에서만, 눈꺼풀의 밝기를 원본의 옆모습에 맞춘다.
설정 side_eye: line {layers 겹치는 수, reach 앞으로 내미는 길이(mm), back 뒤로 들어가는 길이(mm), thin 겹칠수록 짧아지는 몫, lift 위로 올리는 높이(mm), from과 to 눈머리에서 눈꼬리까지의 몫, soft 양 끝에서 좁아지는 몫},
dense 옆을 보는 띠를 더 겹치는 수, upper 눈마다 윗속눈썹의 수, bend 고르게 드는 정도(0~1), arc 드는 곡선의 지수, short 앞으로 뻗은 길이의 배율,
lid {at 눈꺼풀의 가장자리에서 잰 거리(mm), left와 right 그 거리마다 더할 밝기(단), from과 to, soft, eye_uv 눈알의 그림이 있는 자리}. 값은 Claude가 정했다
"""
import json, os, shutil, struct, sys
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree
from lashes import read, get, put, curve

step = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((np.asarray(x, float) - a) / (b - a), 0, 1))
prim = lambda j, n: next(p for m in j["meshes"] for p in m["primitives"] if j["materials"][p["material"]]["name"] == n)


def hems(v):
    """눈꺼풀 선의 안쪽 줄: 눈머리에서 눈꼬리로. {쪽: (점의 번호, 자리)}"""
    half = len(v) // 2; out = {}
    for a in (0, half):
        i = np.arange(a, a + 44, 2); p = v[i]; i = i if abs(p[0, 0]) < abs(p[-1, 0]) else i[::-1]; out[int(np.sign(p[:, 0].mean()))] = (i, v[i])
    return out


def line(j, b, o):
    q = prim(j, "lash"); A = q["attributes"]; D = {k: get(j, b, i) for k, i in A.items()}; v = D["POSITION"].astype(float); T = get(j, b, q["indices"]).reshape(-1, 3).astype(int); H = hems(v); e = o["line"]; s = np.linspace(e["from"], e["to"], 24); k = np.interp(s, [e["from"], e["from"] + e["soft"], e["to"] - e["soft"], e["to"]], [0, 1, 1, .15]); new = {c: [x] for c, x in D.items()}; tris = [T]; n = len(v)
    for side, (i, p) in H.items():
        R = curve(p, s) + [0, e["lift"] / 1000, 0]; own = np.repeat(i[np.clip(np.round(s * (len(i) - 1)).astype(int), 0, len(i) - 1)], 2)
        for l in range(e["layers"]):
            a = e["reach"] * k * (1 - l / e["layers"] * e["thin"]); X = np.stack([R - np.outer(e["back"] * k, [0, 0, .001]), R + np.outer(a, [0, 0, .001])], 1) + [side * l * 2e-5, 0, 0]; r = np.arange(len(s) - 1)[:, None] * 2; tris.append(np.concatenate([r + [0, 1, 3], r + [0, 3, 2]]) + n); n += 2 * len(s)
            for c in D: new[c].append(X.reshape(-1, 3).astype(D[c].dtype) if c == "POSITION" else D[c][own])
    half = len(v) // 2; up = o["upper"]; X = new["POSITION"][0] = new["POSITION"][0].copy()
    for a in (0, half):
        for g in range(up * 2):
            i = a + 44 + 10 * g + np.arange(10).reshape(5, 2); m = X[i].mean(1); r = np.linalg.norm((m - m[0])[:, [0, 2]], axis=1); X[i, 1] += (o["bend"] * ((m[4, 1] - m[0, 1]) * (r / r[4]) ** o["arc"] - (m[:, 1] - m[0, 1])))[:, None]
            X[i, 2] += ((o["short"] - 1) * (m[:, 2] - m[0, 2]))[:, None]
    half = len(v) // 2; up = o["upper"]; f = np.concatenate([np.arange(a + 44 + 20 * g + 10, a + 44 + 20 * g + 20) for a in (0, half) for g in range(up)]); h = T[np.isin(T, f).all(1)]; tris += [h] * o["dense"]
    for c, i in A.items(): put(j, b, i, np.concatenate(new[c]))
    put(j, b, q["indices"], np.concatenate(tris).reshape(-1, 1)); print("속눈썹: 면 %d → %d" % (len(T), sum(map(len, tris)))); return {sd: p for sd, (i, p) in H.items()}


def texels(P, N, U, T, W):
    """텍스처의 칸마다 살의 자리와 법선"""
    out = []
    for t in T:
        u = U[t] * W - .5; lo, hi = np.floor(u.min(0)).astype(int), np.ceil(u.max(0)).astype(int); x, y = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1)); (ax, ay), (bx, by), (cx, cy) = u; s = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
        if abs(s) < 1e-9: continue
        w1 = ((x - ax) * (cy - ay) - (y - ay) * (cx - ax)) / s; w2 = ((bx - ax) * (y - ay) - (by - ay) * (x - ax)) / s; w = np.stack([1 - w1 - w2, w1, w2], -1); k = (w > -1e-6).all(-1); w = w[k]; out.append(np.c_[x[k], y[k], w @ P[t], w @ N[t]])
    a = np.concatenate(out); _, i = np.unique(a[:, :2].astype(int), axis=0, return_index=True); return a[i]


def lid(j, b, o, H, turn, k):
    """게임의 옆모습에서 잰 밝기를 원본의 옆모습에 맞추는 만큼(단)을, 눈꺼풀의 가장자리에서 잰 거리에 따라 옆의 명암 지도에 더한다"""
    q = prim(j, "skin"); A = q["attributes"]; P, N, U = (get(j, b, A[c]).astype(float) for c in ("POSITION", "NORMAL", "TEXCOORD_0")); T = get(j, b, q["indices"]).reshape(-1, 3).astype(int); e = o["lid"]; w = turn.shape[1]; L = turn.copy().reshape(-1, w, w, 3); W = 2048; r = e["eye_uv"]
    for side, p in H.items():
        c = p.mean(0); m = P[T].mean(1); u = U[T].mean(1); eye = (u[:, 0] > r[0]) & (u[:, 0] < r[2]) & (u[:, 1] > r[1]) & (u[:, 1] < r[3]); X = texels(P, N, U, T[(np.linalg.norm(m - c, axis=1) < .03) & ~eye], W); uv = (X[:, :2] + .5) / W; pos = X[:, 2:5]
        s = np.linspace(0, 1, 200); R = curve(p, s); d, i = cKDTree(R).query(pos); d *= 1000; s = s[i]; up = pos[:, 1] > R[i, 1] - .0002
        D = up * np.interp(d, e["at"], e["left" if side > 0 else "right"]) * step(e["from"], e["from"] + e["soft"], s) * (1 - step(e["to"] - e["soft"], e["to"], s)); ix = (uv * w).astype(int); S_, C_ = np.zeros((w, w)), np.zeros((w, w)); np.add.at(S_, (ix[:, 1], ix[:, 0]), D); np.add.at(C_, (ix[:, 1], ix[:, 0]), 1)
        n = gaussian_filter(C_, .5); z = 0 if side < 0 else 4; L[z] = np.clip(np.round(L[z] + np.where(n > 1e-3, gaussian_filter(S_, .5) / np.maximum(n, 1e-6), 0)[..., None] / k * 127), 0, 255); print("쪽 %+d: 눈꺼풀의 칸 %d" % (side, (S_ != 0).sum()))
    return L.reshape(turn.shape)


def main(cfg, src, dst, look=None):
    c = json.load(open(cfg)); o = c["side_eye"]; K = json.load(open(look or os.path.join(src, "lady-day.json")))["look"]; os.makedirs(dst, exist_ok=True); j, b = read(os.path.join(src, "lady-swim.glb"))
    for f in os.listdir(src):
        if os.path.abspath(src) != os.path.abspath(dst): shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    H = line(j, b, o); turn = np.asarray(Image.open(os.path.join(src, "lady-turn-skin.png")).convert("RGB")).astype(float); Image.fromarray(lid(j, b, o, H, turn, K["turn_at"][2]).astype(np.uint8)).save(os.path.join(dst, "lady-turn-skin.png"))
    j["buffers"][0]["byteLength"] = len(b); h = json.dumps(j, separators=(",", ":"), ensure_ascii=False).encode(); h += b" " * (-len(h) % 4); b += b"\0" * (-len(b) % 4); body = struct.pack("<II", len(h), 0x4E4F534A) + h + struct.pack("<II", len(b), 0x004E4942) + bytes(b); open(os.path.join(dst, "lady-swim.glb"), "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body); print("저장", dst)


if __name__ == "__main__": main(*sys.argv[1:5])
