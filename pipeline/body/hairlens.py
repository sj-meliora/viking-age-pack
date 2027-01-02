"""hairlens.py: 등으로 흘러내린 머리카락의 단면을 빈 상자에서, 가운데가 도톰하고 양옆이 등에 닿는 모양으로 바꾼다. 다 만든 GLB에서 glb.py가 hairlay 다음에 부른다

    python3 pipeline/body/hairlens.py <설정.json> <glb> <나갈 glb>

서 있는 자세에서 가로로 잘라 보니 어깨 아래의 머리카락은 두께 2~3 mm의 뒷판이 등에서 5 cm 떠 있고 양옆이 직각으로 꺾여 닫힌 빈 상자였다. 그래서 굴껍데기처럼 붕 떠 보였다(사용자, 12-30).
높이마다 살의 뒤 끝에서 잰 깊이를 뒷판의 깊이로 나눈 몫 f와 가로 자리로 바꾸고, 가운데는 그대로 두며 옆으로 갈수록 깊이를 줄인다. 옆벽(f가 1에서 0으로 가는 자리)은 spread만큼 옆으로 펴서 살에 비스듬히 닿게 한다.
옮긴 거리는 점마다 뼈의 회전으로 되돌려 쉬는 자세에 적는다.
설정 hair.lens: on [이 높이부터 아래로, 다 바꾸는 높이](m), edge 옆 끝에서 남길 두께의 몫, power 옆으로 줄어드는 모양(클수록 가운데가 넓게 도톰하다), spread 옆벽을 펴는 폭(m), gap 살에서 띄우는 거리(m), width [[높이, 반폭](m), ...] 높이마다 좁힐 반폭(없으면 폭을 그대로 둔다)
"""
import json, os, struct, sys
import numpy as np
from scipy.interpolate import RegularGridInterpolator
from scipy.ndimage import gaussian_filter, gaussian_filter1d
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judge as J
from shoulderfit import view, step
from hairlay import HX, HY, scatter, surface, smooth


def fill(a):
    k = np.isfinite(a); return np.interp(np.arange(len(a)), np.nonzero(k)[0], a[k])


def lens(src, dst, D):
    gl = J.Glb(src); b = bytearray(gl.b); W = gl.sample("idle")[1]; B = (W[np.linspace(0, len(W) - 1, 9).astype(int)[:-1]][:, gl.joints] @ gl.ibm).mean(0); prim = {p["name"]: p for p in gl.prims}
    A = {n: np.einsum("nk,nkij->nij", prim[n]["w"] / prim[n]["w"].sum(1, keepdims=True), B[prim[n]["j"]]) for n in ("limb", "hair", "strand")}; X = {n: np.einsum("nij,nj->ni", A[n][:, :3], np.c_[prim[n]["pos"], np.ones(len(prim[n]["pos"]))]) for n in A}
    back = surface(scatter(X["limb"], prim["limb"]["tri"]), True); back = smooth(np.stack([fill(back[i]) if np.isfinite(back[i]).sum() > 3 else np.full(len(HY), np.nan) for i in range(len(HX))])); back = np.stack([fill(back[:, j]) for j in range(len(HY))], 1); at = lambda P: RegularGridInterpolator((HX, HY), back, bounds_error=False, fill_value=None)(np.c_[np.clip(P[:, 0], HX[0], HX[-1]), np.clip(P[:, 1], HY[0], HY[-1])])
    H = scatter(X["hair"], prim["hair"]["tri"]); e = -H[:, 2] - at(H); half, deep = np.full(len(HY), np.nan), np.full(len(HY), np.nan)
    for j, y in enumerate(HY):
        k = (np.abs(H[:, 1] - y) < .01) & (e > -.01)
        if k.sum() > 200: half[j] = np.percentile(np.abs(H[k, 0]), 98); m = k & (np.abs(H[:, 0]) < .6 * half[j]); deep[j] = np.percentile(e[m], 60) if m.sum() > 50 else np.nan
    half, deep = gaussian_filter1d(fill(half), 1.5), gaussian_filter1d(fill(deep), 2.0); on = lambda y: step((D["on"][0] - y) / (D["on"][0] - D["on"][1])); print("  높이(m) 반폭 깊이(cm): " + ", ".join("%.2f %.1f %.1f" % (HY[j], half[j] * 100, deep[j] * 100) for j in range(12, len(HY) - 4, 4)))
    for me in gl.g["meshes"]:
        for q in me["primitives"]:
            n = gl.g["materials"][q["material"]]["name"]
            if n not in ("hair", "strand"): continue
            P = X[n]; w, T = np.interp(P[:, 1], HY, half), np.maximum(np.interp(P[:, 1], HY, deep), .01); e = -P[:, 2] - at(P); f = e / T; u = np.clip(np.abs(P[:, 0]) / w, 0, 1.15); t = on(P[:, 1]) * step((f + .3) / .3); side = step((u - .72) / .28)
            g = np.interp(P[:, 1], *np.array(D["width"]).T) / w if "width" in D else 1.0; g = 1 + (np.clip(g, .35, 1.1) - 1) * t
            x = P[:, 0] * g + np.sign(P[:, 0]) * D["spread"] * np.clip(1 - f, 0, 1) * side; L = 1 - (1 - D["edge"]) * np.clip(u, 0, 1) ** D["power"]; Q = P.copy(); Q[:, 0] = x; z = -(at(Q) + D["gap"] + np.maximum(e, 0) * L); m = np.c_[x - P[:, 0], np.zeros(len(P)), z - P[:, 2]] * t[:, None]; m[P[:, 1] > D["on"][0]] = 0
            i = q["attributes"]["POSITION"]; V = view(gl, b, i); assert len(V) == len(P); V += np.einsum("nij,nj->ni", np.linalg.inv(A[n][:, :3, :3]), m).astype(np.float32); a = gl.g["accessors"][i]
            if "min" in a: a["min"], a["max"] = V.min(0).tolist(), V.max(0).tolist()
            T3 = prim[n]["tri"]; N = view(gl, b, q["attributes"]["NORMAL"]); key = np.unique(np.round(prim[n]["pos"] * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel(); g = np.cross(V[T3[:, 1]] - V[T3[:, 0]], V[T3[:, 2]] - V[T3[:, 0]]).astype(float); G = np.zeros((key.max() + 1, 3)); [np.add.at(G, key[T3[:, c]], g) for c in range(3)]
            G = (G / np.maximum(np.linalg.norm(G, axis=1, keepdims=True), 1e-12))[key]; k = np.clip(np.linalg.norm(m, axis=1) / .004, 0, 1)[:, None]; r = N * (1 - k) + G * k; N[:] = r / np.maximum(np.linalg.norm(r, axis=1, keepdims=True), 1e-12)
            print("%s 단면을 바꿈: 앞으로 %.0f mm, 옆으로 %.0f mm까지" % ({"hair": "머리카락의", "strand": "잔머리의"}[n], m[:, 2].max() * 1000, np.abs(m[:, 0]).max() * 1000))
    j = json.dumps(gl.g, ensure_ascii=False, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4); b += b"\0" * (-len(b) % 4)
    open(dst, "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(j) + 8 + len(b)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(b), 0x004E4942) + bytes(b))


if __name__ == "__main__":
    lens(sys.argv[2], sys.argv[3], json.load(open(sys.argv[1]))["hair"]["lens"])
