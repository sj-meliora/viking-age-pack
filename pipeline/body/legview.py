"""legview.py: 다리 안쪽을 빛 없이 그림만 입혀 그리고, 색이 갑자기 갈리는 정도를 잰다.

    python3 pipeline/body/legview.py <나갈 그림> <이름>=<glb>,<limb.png> ...

두 다리가 서로 가려서 세 그림 어디에도 다리 안쪽이 보이지 않는다. 게임에서는 걸을 때에만 드러나고 빛의 색이 섞여서, 그림의 흠인지 빛의 흠인지 가리기 어렵다.
그래서 다른 다리를 감추고 그림만 본다. 재는 값은 안쪽을 보는 살에서 가로로 이웃한 두 칸(1.4 mm)의 색 차이다(95%, 99%, 5%를 넘는 칸의 몫).
"""
import json, struct, sys
import numpy as np
from PIL import Image, ImageDraw


def limb(path):
    """몸(재질 limb)의 점, 법선, 텍스처 자리, 삼각형"""
    b = open(path, "rb").read(); n = struct.unpack("<I", b[12:16])[0]; g = json.loads(b[20:20 + n]); B = b[28 + n:]

    def acc(i):
        a = g["accessors"][i]; v = g["bufferViews"][a["bufferView"]]; k = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
        return np.frombuffer(B, {5126: "<f4", 5123: "<u2", 5125: "<u4"}[a["componentType"]], a["count"] * k, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, k)
    for m in g["meshes"]:
        for q in m["primitives"]:
            if g["materials"][q["material"]].get("name") == "limb":
                A = q["attributes"]; return acc(A["POSITION"]).astype(float), acc(A["NORMAL"]).astype(float), acc(A["TEXCOORD_0"]).astype(float), acc(q["indices"]).reshape(-1, 3)
    raise SystemExit("limb 재질이 없다: " + path)


def draw(G, tex, side, s=700, box=(0.10, 0.84, -0.15, 0.15)):
    """side -1: 오른다리, 1: 왼다리. 그림과, 칸마다 면이 안쪽을 보는 정도를 돌려준다"""
    P, N, U, T = G; y0, y1, z0, z1 = box; im = np.asarray(Image.open(tex).convert("RGB")).astype(float); K = im.shape[0]
    W, H = int((z1 - z0) * s), int((y1 - y0) * s); Z = np.full((H, W), -9.0); O = np.full((H, W, 3), 255.0); F = np.zeros((H, W))
    T = T[(P[T, 0] * side > 0).all(1) & (P[T, 1] < y1 + 0.05).any(1) & (P[T, 1] > y0 - 0.05).any(1)]
    X = (P[:, 2] - z0) * s if side < 0 else (z1 - P[:, 2]) * s; Y = (y1 - P[:, 1]) * s; D = -P[:, 0] * side
    for t in T:
        x, y = X[t], Y[t]; a0, a1 = int(max(x.min(), 0)), int(min(x.max() + 1, W - 1)); b0, b1 = int(max(y.min(), 0)), int(min(y.max() + 1, H - 1))
        det = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
        if a1 < a0 or b1 < b0 or abs(det) < 1e-9: continue
        gx, gy = np.meshgrid(np.arange(a0, a1 + 1) + 0.5, np.arange(b0, b1 + 1) + 0.5)
        l0 = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / det; l1 = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / det
        L = np.stack([l0, l1, 1 - l0 - l1], -1); d = L @ D[t]; m = (L >= -1e-6).all(-1) & (d > Z[b0:b1 + 1, a0:a1 + 1])
        if not m.any(): continue
        u = np.clip(((L @ U[t])[m] * K).astype(int), 0, K - 1); Z[b0:b1 + 1, a0:a1 + 1][m] = d[m]
        O[b0:b1 + 1, a0:a1 + 1][m] = im[u[:, 1], u[:, 0]]; F[b0:b1 + 1, a0:a1 + 1][m] = (L @ N[t, 0])[m] * -side
    return O, F


def edge(O, F):
    ok = (F > 0.5) & (O.sum(-1) < 765) & (O[..., 2] < O[..., 0]); a = ok[:, 1:] & ok[:, :-1]; lg = np.log(np.maximum(O, 4))
    d = 100 * np.abs(lg[:, 1:] - lg[:, :-1]).max(-1)[a]; return np.percentile(d, 95), np.percentile(d, 99), 100 * (d > 5).mean()


if __name__ == "__main__":
    tiles = []
    for a in sys.argv[2:]:
        name, r = a.split("=", 1); glb, tex = r.rsplit(",", 1); G = limb(glb)
        for side in (-1, 1):
            O, F = draw(G, tex, side); print("%s %s: 이웃한 칸의 색 차이 95%% %.1f%%, 99%% %.1f%%, 5%%를 넘는 칸 %.1f%%" % (name, "오른다리" if side < 0 else "왼다리", *edge(O, F)))
            tiles.append(Image.fromarray(np.clip(O * 1.25, 0, 255).astype(np.uint8)))
    w, h = tiles[0].size; o = Image.new("RGB", ((w + 4) * len(tiles), h), "white")
    for k, t in enumerate(tiles): o.paste(t, (k * (w + 4), 0))
    o.save(sys.argv[1])
