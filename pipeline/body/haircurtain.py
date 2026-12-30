"""haircurtain.py: 등으로 흘러내린 머리카락의 아래쪽을, 가로세로가 고른 새 메시로 바꾼다. 다 만든 GLB에서 glb.py가 hairlens 다음에 부른다

    python3 pipeline/body/haircurtain.py <설정.json> <glb> <나갈 glb>

옛 메시는 점이 고르지 않고 옆 가장자리가 구겨져 있어서, 원본의 가닥을 옮기면 45도에서 찢긴 조각처럼 보였다. 텍스처의 가로(u)는 몸의 왼쪽에서 오른쪽으로, 세로(v)는 위에서 아래로 이어져 있으므로 그 자리를 그대로 쓰는 격자를 새로 만든다.
격자의 위쪽은 옛 메시의 자리를 그대로 따라가 이음매가 보이지 않고, 아래로 갈수록 등에 얹힌 도톰한 면으로 바뀐다. 가닥마다 조금씩 솟아(relief) 옆에서 본 윤곽도 고르지 않다. 안쪽에 좌우를 뒤집은 얇은 면(under)을 하나 더 두어, 가닥 사이로 안쪽의 머리카락이 비치게 한다.
설정 hair.curtain: v [시작, 바뀌기 시작, 다 바뀜, 끝](텍스처의 세로), drop 이 세로보다 아래의 옛 삼각형을 뺀다, lining [세로, 높이 cm] 텍스처의 세로가 이보다 위인 짙은 안감을 이 높이에서 끝낸다(가닥 사이로 비치지 않게), rows와 cols 격자의 칸 수, high [[v, 높이 cm], ...], wide [[높이 cm, 반폭 cm], ...] 그림의 머리카락이 다 들어오는 폭, deep [[높이 cm, 더할 두께 cm], ...], edge와 power 옆으로 줄어드는 모양(hairlens와 같음), gap 살에서 띄우는 거리(m), relief 가닥이 솟는 높이(m), face [몫, 위로 드는 정도] 옆 가장자리의 법선을 뒤쪽으로 돌리는 정도(그대로 두면 옆을 보는 끝 가닥만 어둡다), under {v, in 두께의 몫, narrow 폭의 몫, tip 맨 위에서 폭을 더 줄이는 몫(그대로 두면 윗모서리가 어깨 뒤로 삐져나온다), up 올리는 높이 cm}
높이와 폭의 cm는 게임의 크기(키 172 cm)이고, 가로의 +는 뒤에서 볼 때의 오른쪽이다.
"""
import json, os, struct, sys
import numpy as np
from scipy.interpolate import LinearNDInterpolator, NearestNDInterpolator, RegularGridInterpolator
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judge as J
from hairback import K, Picture
from hairlay import HX, HY, scatter, surface, smooth
from hairlens import fill
from shoulderfit import step

KIND = {5126: np.float32, 5123: np.uint16, 5125: np.uint32, 5121: np.uint8}; WIDE = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def read(g, b, i):
    a = g["accessors"][i]; v = g["bufferViews"][a["bufferView"]]; o = v.get("byteOffset", 0) + a.get("byteOffset", 0); n = WIDE[a["type"]]; t = KIND[a["componentType"]]; return np.frombuffer(bytes(b[o:o + a["count"] * n * t().nbytes]), t).reshape(-1, n)


def write(g, b, new, dst):
    """자료마다 다시 이어 붙여 쓴다. new {자료 번호: 새 배열}"""
    out, views = bytearray(), []
    for i, a in enumerate(g["accessors"]):
        d = np.ascontiguousarray(new[i] if i in new else read(g, b, i)); old = g["bufferViews"][a["bufferView"]]; views.append({**{k: v for k, v in old.items() if k == "target"}, "buffer": 0, "byteOffset": len(out), "byteLength": d.nbytes}); a.update(bufferView=i, count=len(d)); a.pop("byteOffset", None)
        if "min" in a: a["min"], a["max"] = d.min(0).tolist(), d.max(0).tolist()
        out += d.tobytes(); out += b"\0" * (-len(out) % 4)
    g["bufferViews"] = views; g["buffers"] = [{"byteLength": len(out)}]; j = json.dumps(g, ensure_ascii=False, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4)
    open(dst, "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(j) + 8 + len(out)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(out), 0x004E4942) + bytes(out))


def curtain(src, dst, D, locks):
    U = locks["uv"][0]          # 흘러내린 머리카락이 쓰는 텍스처의 가로 폭
    gl = J.Glb(src); g = gl.g; q = next(q for m in g["meshes"] for q in m["primitives"] if g["materials"][q["material"]]["name"] == "hair"); at = q["attributes"]; O = {k: read(g, gl.b, i).copy() for k, i in at.items()}; T = read(g, gl.b, q["indices"]).reshape(-1, 3).astype(int); uv = O["TEXCOORD_0"]
    W = gl.sample("idle")[1]; B = (W[np.linspace(0, len(W) - 1, 9).astype(int)[:-1]][:, gl.joints] @ gl.ibm).mean(0); mat = lambda w, j: np.einsum("nk,nkij->nij", w / w.sum(1, keepdims=True), B[j]); stand = lambda A, p: np.einsum("nij,nj->ni", A[:, :3], np.c_[p, np.ones(len(p))])
    A = mat(O["WEIGHTS_0"], O["JOINTS_0"]); X = stand(A, O["POSITION"]); N = np.einsum("nij,nj->ni", A[:, :3, :3], O["NORMAL"]); limb = next(p for p in gl.prims if p["name"] == "limb"); skin = stand(mat(limb["w"], limb["j"]), limb["pos"])
    flow = (uv[T][:, :, 0].max(1) < U) & (uv[T][:, :, 1].max(1) < .945); k = np.unique(T[flow]); k = k[np.unique(np.round(uv[k] * 1e5).astype(int), axis=0, return_index=True)[1]]; NB = g["skins"][0]["joints"].__len__(); full = np.zeros((len(k), NB)); [np.add.at(full, (np.arange(len(k)), O["JOINTS_0"][k, c]), O["WEIGHTS_0"][k, c]) for c in range(4)]
    col = O["COLOR_0"][k] if "COLOR_0" in O else np.ones((len(k), 4)); old = np.concatenate([X[k], N[k], col, full], 1); f1, f2 = LinearNDInterpolator(uv[k], old), NearestNDInterpolator(uv[k], old); look = lambda p: (lambda a, b: np.where(np.isfinite(a), a, b))(f1(p), f2(p))
    back = surface(scatter(skin, limb["tri"]), True); back = smooth(np.stack([fill(back[i]) if np.isfinite(back[i]).sum() > 3 else np.full(len(HY), np.nan) for i in range(len(HX))])); back = np.stack([fill(back[:, j]) for j in range(len(HY))], 1); skinat = RegularGridInterpolator((HX, HY), back, bounds_error=False, fill_value=None); behind = lambda x, y: skinat(np.c_[np.clip(x, HX[0], HX[-1]), np.clip(y, HY[0], HY[-1])])
    H = scatter(X, T[flow]); e = -H[:, 2] - behind(H[:, 0], H[:, 1]); deep = np.full(len(HY), np.nan)
    for j, y in enumerate(HY):
        m = (np.abs(H[:, 1] - y) < .01) & (np.abs(H[:, 0]) < .05) & (e > .005)
        if m.sum() > 50: deep[j] = np.percentile(e[m], 60)
    deep = gaussian_filter1d(fill(deep), 2.0) + np.interp(HY * K, *np.array(sorted(D["deep"]), float).T) / K
    pic = Picture(locks["back"], locks["tall"]); Y = gaussian_filter(np.where(pic.A > .3, pic.D, 0), .35 * pic.s * locks["back"]["up"]); Y = np.clip(Y / max(2 * Y[pic.A > .5].std(), 1e-6), -1, 1)

    def sheet(v0, v1, rows, inner):
        v, t = np.meshgrid(np.linspace(v0, v1, rows + 1), np.linspace(.008, .992, D["cols"] + 1), indexing="ij"); v, t = v.ravel(), t.ravel(); o = look(np.c_[t * U, v]); s = step((v - D["v"][1]) / (D["v"][2] - D["v"][1])); h = np.interp(v, *np.array(D["high"], float).T) + (inner["up"] if inner else 0); wide = np.interp(h, *np.array(sorted(D["wide"]), float).T); r = (2 * t - 1) * wide
        o_ = pic.o; bump = map_coordinates(Y, [((pic.tall - h) * pic.s + o_["top"] - o_["box"][1]) * o_["up"], (r * pic.s + o_["mid"] - o_["box"][0]) * o_["up"]], order=1, cval=0); x, y = -r / K, h / K; L = 1 - (1 - D["edge"]) * np.abs(2 * t - 1) ** D["power"]; thick = np.interp(y, HY, deep) * L
        if inner: x = x * inner["narrow"] * (inner["tip"] + (1 - inner["tip"]) * step((v - v0) / .1)); thick = thick * inner["in"]; s = np.ones_like(s)
        P = np.c_[x, y, -(behind(x, y) + D["gap"] + thick + (0 if inner else D["relief"] * bump * np.clip(L * 1.5, 0, 1)))]; out = o[:, 3:6] / np.maximum(np.linalg.norm(o[:, 3:6], axis=1, keepdims=True), 1e-9); P = (o[:, :3] + out * .0015) * (1 - s[:, None]) + P * s[:, None]; n = D["cols"] + 1; i = (np.arange(rows)[:, None] * n + np.arange(D["cols"])[None]).ravel(); F = np.concatenate([np.c_[i, i + n, i + 1], np.c_[i + 1, i + n, i + n + 1]])
        c = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]])
        if np.median(c[:, 2]) > 0: F = F[:, ::-1]; c = -c
        M = np.zeros_like(P); [np.add.at(M, F[:, a], c) for a in range(3)]; M /= np.maximum(np.linalg.norm(M, axis=1, keepdims=True), 1e-12); M = M + np.array([0, D["face"][1], -1.0]) * D["face"][0] * np.clip(np.abs(2 * t - 1) * 2 - .6, 0, 1)[:, None]; M /= np.maximum(np.linalg.norm(M, axis=1, keepdims=True), 1e-12); M = out * (1 - s[:, None]) + M * s[:, None]; M /= np.maximum(np.linalg.norm(M, axis=1, keepdims=True), 1e-12)
        w = np.clip(o[:, 10:], 0, None); jj = np.argsort(-w, 1)[:, :4]; ww = np.take_along_axis(w, jj, 1); ww /= ww.sum(1, keepdims=True); jj = np.where(ww > 0, jj, 0); R = np.linalg.inv(mat(ww, jj)); rest = stand(R, P); return {"POSITION": rest, "NORMAL": np.einsum("nij,nj->ni", R[:, :3, :3], M), "TEXCOORD_0": np.c_[(1 - t if inner else t) * U, v], "JOINTS_0": jj, "WEIGHTS_0": ww, "COLOR_0": o[:, 6:10]}, F

    keep = ~(flow & (uv[T][:, :, 1].min(1) > D["drop"])) & ~((uv[T][:, :, 0].min(1) >= U) & (uv[T][:, :, 1].max(1) < D["lining"][0]) & (X[T][:, :, 1].min(1) * K < D["lining"][1])); T = T[keep]; used = np.unique(T); re = np.full(len(uv), -1); re[used] = np.arange(len(used)); T = re[T]; parts = [{k: a[used] for k, a in O.items()}]; tris, n = [T], len(used); u = D["under"]
    for s, F in (sheet(D["v"][0], D["v"][3], D["rows"], None), sheet(u["v"][0], u["v"][1], u["rows"], u)): parts.append(s); tris.append(F + n); n += len(s["POSITION"])
    R = np.linalg.norm(parts[1]["NORMAL"], axis=1, keepdims=True); parts[1]["NORMAL"] /= R; parts[2]["NORMAL"] /= np.linalg.norm(parts[2]["NORMAL"], axis=1, keepdims=True); new = {at[k]: np.concatenate([p[k] for p in parts]).astype(O[k].dtype) for k in at}; new[q["indices"]] = np.concatenate(tris).astype(np.uint32).reshape(-1, 1); write(g, gl.b, new, dst)
    print("머리카락의 아래쪽을 새 메시로 바꿈: 점 %d → %d, 삼각형 %d → %d" % (len(uv), n, len(keep), sum(map(len, tris))))


if __name__ == "__main__":
    c = json.load(open(sys.argv[1]))["hair"]; curtain(sys.argv[2], sys.argv[3], c["curtain"], c["locks"])
