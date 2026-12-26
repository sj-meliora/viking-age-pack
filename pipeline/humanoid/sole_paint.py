"""완성된 옷 GLB의 신발 바닥을 다시 칠한다: python3 sole_paint.py <들어갈.glb> <나올.glb>

outfit_export.py는 밑창을 거의 검은 가죽(38, 27, 22)으로 굽는다. 서 있을 때에는 보이지 않지만, 걷거나 뛰면 뒤에서 보는 화면에
발바닥이 새까만 구멍처럼 보인다. 흙길을 디딘 뒤집어 꿰맨 신의 바닥처럼, 닳고 흙이 묻은 갈색 가죽으로 바꾼다. (Claude가 정한 결정)
- 자리: 선 자세에서 바닥에 붙고 아래를 보는 삼각형. 옆의 4 mm 테는 땅과 닿는 선으로 남긴다.
- 색: 발의 앞쪽 볼과 뒤꿈치는 닳아서 밝고, 오목한 곳과 둘레는 흙이 끼어 어둡다. 색 그림 말고는 바꾸지 않는다.
"""
import io, json, struct, sys
import numpy as np
from PIL import Image

BASE = (98, 68, 49)    # 흙이 밴 가죽
WORN = (122, 92, 68)  # 닳은 볼과 뒤꿈치
DIRT = (68, 50, 37)    # 오목한 곳에 낀 흙

DT = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
NC = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def read(path):
    b = open(path, "rb").read()
    n = struct.unpack("<I", b[12:16])[0]
    return json.loads(b[20:20 + n]), b[28 + n:28 + n + struct.unpack("<I", b[20 + n:24 + n])[0]]


def acc(j, B, i):
    a = j["accessors"][i]; v = j["bufferViews"][a["bufferView"]]; t = DT[a["componentType"]]; c = NC[a["type"]]
    o = v.get("byteOffset", 0) + a.get("byteOffset", 0); w = np.dtype(t).itemsize * c; s = v.get("byteStride", w)
    r = np.frombuffer(B, np.uint8, a["count"] * s - (s - w), o)
    r = np.stack([r[k * s:k * s + w] for k in range(a["count"])]) if s != w else r.reshape(a["count"], w)
    r = r.copy().view(t).reshape(a["count"], c)
    return r.astype(float) / np.iinfo(t).max if a.get("normalized") else r


def noise(x, y, size, seed):
    g = np.random.default_rng(seed).random((64, 64)); x = x / size + 20; y = y / size + 20
    i, k = np.floor(x).astype(int), np.floor(y).astype(int); u, v = x - i, y - k
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v); q = lambda a, b: g[a % 64, b % 64]
    return (q(i, k) * (1 - u) + q(i + 1, k) * u) * (1 - v) + (q(i, k + 1) * (1 - u) + q(i + 1, k + 1) * u) * v


def main(src, dst):
    j, B = read(src)
    m = next(m for m in j["meshes"] if m["name"] == "shoes"); p = m["primitives"][0]
    P = acc(j, B, p["attributes"]["POSITION"]).astype(float); UV = acc(j, B, p["attributes"]["TEXCOORD_0"]).astype(float)
    F = acc(j, B, p["indices"]).reshape(-1, 3).astype(int)
    mat = j["materials"][p["material"]]; im = j["textures"][mat["pbrMetallicRoughness"]["baseColorTexture"]["index"]]["source"]
    bv = j["bufferViews"][j["images"][im]["bufferView"]]; o = bv.get("byteOffset", 0)
    A = np.asarray(Image.open(io.BytesIO(B[o:o + bv["byteLength"]])).convert("RGB")).astype(float); H, W = A.shape[:2]
    n = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    low = P[F][:, :, 1].max(1) < P[:, 1].min() + 0.006
    sole = low & (np.abs(n[:, 1]) > 0.45)
    X = np.full((H, W, 2), np.nan)
    for t in F[sole]:
        q = UV[t] * (W, H) - 0.5; lo = np.maximum(np.floor(q.min(0)).astype(int) - 1, 0); hi = np.minimum(np.ceil(q.max(0)).astype(int) + 2, (W, H))
        x, y = np.meshgrid(np.arange(lo[0], hi[0]), np.arange(lo[1], hi[1]))
        d = (q[1, 0] - q[0, 0]) * (q[2, 1] - q[0, 1]) - (q[2, 0] - q[0, 0]) * (q[1, 1] - q[0, 1])
        if abs(d) < 1e-9: continue
        a = ((x - q[0, 0]) * (q[2, 1] - q[0, 1]) - (q[2, 0] - q[0, 0]) * (y - q[0, 1])) / d
        b = ((q[1, 0] - q[0, 0]) * (y - q[0, 1]) - (x - q[0, 0]) * (q[1, 1] - q[0, 1])) / d
        k = (a > -0.02) & (b > -0.02) & (a + b < 1.02)
        w = P[t[0]] + a[..., None] * (P[t[1]] - P[t[0]]) + b[..., None] * (P[t[2]] - P[t[0]])
        X[y[k], x[k]] = w[k][:, [0, 2]]
    out = A.copy(); M = ~np.isnan(X[..., 0]); dark = M & (A.max(2) < 60)  # 구운 밑창의 색만 바꾸고 테는 남긴다
    for s in (-1, 1):  # 두 짝을 따로: 발의 앞뒤와 좌우의 자리를 0~1로
        k = M & (np.sign(X[..., 0]) == s)
        if not k.any(): continue
        x, z = X[k].T; c = np.cov(np.stack([x, z])); e = np.linalg.eigh(c)[1][:, 1]; e *= np.sign(e[1]) or 1
        l = x * e[0] + z * e[1]; g = x * e[1] - z * e[0]; l = (l - l.min()) / np.ptp(l); g = (g - np.median(g)) / (np.ptp(g) / 2)
        worn = np.exp(-((l - 0.72) / 0.13) ** 2 - (g / 0.62) ** 2) + 0.9 * np.exp(-((l - 0.11) / 0.10) ** 2 - (g / 0.42) ** 2)
        big, mid, fine = noise(x, z, 0.035, 1), noise(x, z, 0.012, 2), noise(x, z, 0.004, 3)
        worn = np.clip(worn * (0.55 + 0.9 * big), 0, 1)[:, None]
        dirt = np.clip((0.55 - big) * 1.5 + (0.5 - mid) * 1.3 + 0.25 * (1 - worn[:, 0]), 0, 0.85)[:, None]
        col = np.array(BASE) * (1 - worn) + np.array(WORN) * worn
        col = (col * (1 - dirt) + np.array(DIRT) * dirt) * (0.90 + 0.20 * fine[:, None])
        out[k] = np.where(dark[k][:, None], col, out[k])
    print("%s: 바닥 삼각형 %d, 화소 %d, 색의 평균 %s -> %s" % (src.split("/")[-1], sole.sum(), dark.sum(), A[dark].mean(0).round(), out[dark].mean(0).round()))
    f = io.BytesIO(); Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8)).save(f, "PNG", optimize=True)
    N = b""; blob = f.getvalue(); at = j["images"][im]["bufferView"]
    for i, v in enumerate(j["bufferViews"]):  # 그림의 크기가 달라지므로 모든 조각을 다시 잇는다
        d = blob if i == at else B[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]]
        N += b"\0" * (-len(N) % 4); v["byteOffset"] = len(N); v["byteLength"] = len(d); N += d
    N += b"\0" * (-len(N) % 4); j["buffers"][0]["byteLength"] = len(N)
    J = json.dumps(j, separators=(",", ":"), ensure_ascii=False).encode(); J += b" " * (-len(J) % 4)
    open(dst, "wb").write(struct.pack("<4sII", b"glTF", 2, 28 + len(J) + len(N)) + struct.pack("<I4s", len(J), b"JSON") + J + struct.pack("<I4s", len(N), b"BIN\0") + N)


if __name__ == "__main__":
    main(*sys.argv[1:3])
