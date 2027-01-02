"""gownglb.py: 무늬를 입힌 드레스(gowntex.py의 mesh.npz)를 다 만든 몸의 glb에 입힌다 (Claude가 정한 방법)

    python3 pipeline/body/gownglb.py <설정.json> <드레스 npz> <gowntex 폴더> <몸 glb> <몸 살 텍스처.png> <나갈 폴더> [이름=lady-swim]

- 천은 재질이 cloth인 면으로 몸의 메시에 더한다. 게임은 재질의 이름으로 천의 그림(lady-cloth*.png)을 찾으므로 게임의 코드를 고치지 않는다.
- 윗옷의 뼈의 무게는 T 자세에서 가장 가까운 살의 값을 둘레와 섞어 쓴다. T 자세에서는 팔과 몸통이 떨어져 있어서 겨드랑이에서 다른 살의 값이 섞이지 않는다.
- 치마는 골반의 뼈를 따른다(서 있는 모습). 걸을 때의 치마는 gownmove.py가 만든다.
- 옷에 가린 살과 목 뒤로 묶는 수영복 끈의 메시를 빼고, 살의 그림에 칠해진 끈은 둘레의 살로 메운다.
- 두 동작에서 두 팔을 조금 바깥으로 벌린다(gown.arms). 손이 퍼지는 치마에 묻히지 않게 하는 드레스의 자세다.
설정: gown.wear {smooth 무게를 섞는 거리(m), tuck 목선과 소매 끝에서 옷 안쪽으로 살을 남길 깊이(m), legs 살을 남길 다리의 높이(m), strap 끈을 메우는 값}
"""
import copy, json, os, sys
import numpy as np
from PIL import Image
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as R

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judge as J
from gown import arms_out, dense, neck, step
from haircurtain import read, write


def parts(T, n):
    """이어진 조각의 번호"""
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components
    return connected_components(sp.coo_matrix((np.ones(2 * len(T)), (np.r_[T[:, 0], T[:, 1]], np.r_[T[:, 1], T[:, 2]])), (n, n)), directed=False)[1]


def strap_cut(pos, T):
    """목 뒤로 묶는 끈의 삼각형: 몸과 떨어진 얇은 조각 가운데 목과 가슴 위에 있는 것"""
    _, inv = np.unique(np.round(pos * 1e5).astype(np.int64), axis=0, return_inverse=True); inv = inv.ravel(); c = parts(inv[T], inv.max() + 1)[inv[T[:, 0]]]; big = np.bincount(c).argmax(); out = np.zeros(len(T), bool)
    for k in np.unique(c):
        q = pos[T[c == k]].reshape(-1, 3)
        if k != big and q[:, 1].max() > 1.3: out |= c == k
    return out


def strap_heal(D, img, pos, uv, T):
    """살의 그림에 칠해진 남색 끈을 둘레의 살로 메운다"""
    from bodypaint import texels
    O = D["strap"]; n = img.shape[0]; b = pos[T]; T = T[(b[..., 1].min(1) > O["from"])]; (r, c), k, w = texels(uv, T, n); at = np.einsum("nk,nkc->nc", w, pos[T[k]]); a = img[r, c, :3] / 255.; lin = np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4); dark = (lin[:, 0] < lin[:, 2] * O["blue"]) & (np.abs(at[:, 0]) < O["wide"]); tree = cKDTree(at[dark]); d, _ = tree.query(at, workers=4); bad = (d < O["grow"]) & (np.abs(at[:, 0]) < O["wide"] + .01); good = ~bad & (d < O["reach"]); print("끈을 메운 화소 %d" % bad.sum())
    X = np.log2(lin[good] + .002); g = cKDTree(at[good]); d, i = g.query(at[bad], k=48, workers=4); s = np.maximum(d[:, :1], .002); q = np.exp(-.5 * (d / (s * 1.6)) ** 2); q /= q.sum(1, keepdims=True); new = np.einsum("nk,nkc->nc", q, X[i]); rng = np.random.default_rng(3); new += rng.normal(0, O["grain"], (len(new), 1)); v = np.clip(2 ** new - .002, 0, 1); v = np.where(v <= .0031308, v * 12.92, 1.055 * v ** (1 / 2.4) - .055); img = img.copy(); img[r[bad], c[bad], :3] = np.round(v * 255); return img


def weights(D, body, tri, j, w, P, nb):
    """드레스의 점(T 자세)마다 가까운 살의 무게를 섞어 네 개까지"""
    full = np.zeros((len(body), nb)); [np.add.at(full, (np.arange(len(body)), j[:, k]), w[:, k]) for k in range(j.shape[1])]; X, _, I, B = dense(body, np.ones_like(body), tri, .006); d, i = cKDTree(X).query(P, k=80, workers=4); s = D["smooth"]; q = np.exp(-.5 * (np.maximum(d - d[:, :1], 0) / s) ** 2); q /= q.sum(1, keepdims=True); out = np.zeros((len(P), nb))
    for k in range(80): out += q[:, k, None] * np.einsum("nc,ncb->nb", B[i[:, k]], full[I[i[:, k]]])
    return out


def top4(W):
    o = np.argsort(-W, 1)[:, :4]; w = np.take_along_axis(W, o, 1); w[w < .004] = 0; return o, w / w.sum(1, keepdims=True)


def add(g, new, d, kind, wide, target=34962, norm=False):
    """자료를 하나 더한다"""
    i = len(g["accessors"]); g["bufferViews"].append({"buffer": 0, "byteOffset": 0, "byteLength": 0, "target": target}); g["accessors"].append({"bufferView": len(g["bufferViews"]) - 1, "componentType": kind, "count": len(d), "type": wide, **({"normalized": True} if norm else {}), **({"min": [0], "max": [0]} if wide == "VEC3" else {})}); new[i] = d; return i


def open_arms(g, gl, new, deg):
    """두 동작의 팔의 회전을 바꿔 쓴다"""
    for name, a in gl.anims.items():
        t = None
        for c in a["channels"]:
            s = a["samplers"][c["sampler"]]; k = read(g, gl.b, s["input"]).reshape(-1)
            if t is None or len(k) > len(t): t = k
        times, W = gl.sample(name); fps = 30; W2 = arms_out(gl, W, deg); child = [gl.joints[gl.jname.index(b + "." + s)] for b in deg for s in "LR"]
        for i in child:
            p = gl.parent[i]; L = np.linalg.inv(W2[:, p]) @ W2[:, i]; q = R.from_matrix(L[:, :3, :3]).as_quat(); ch = next(c for c in a["channels"] if c["target"]["node"] == i and c["target"]["path"] == "rotation"); s = a["samplers"][ch["sampler"]]; k = read(g, gl.b, s["input"]).reshape(-1); idx = np.clip(np.round(k * fps).astype(int), 0, len(times)); idx = np.where(idx >= len(times), 0, idx); q = q[idx]; q *= np.sign((q * np.r_[q[:1], q[:-1]]).sum(1, keepdims=True) + 1e-12).cumprod(0); old = read(g, gl.b, s["output"]); new[s["output"]] = q.astype(old.dtype) if old.dtype.kind == "f" else q


def main(cfg, gown, folder, glb, skin, dst, name="lady-swim"):
    G = json.load(open(cfg))["gown"]; D = G["wear"]; z = np.load(gown); M = np.load(folder + "/mesh.npz"); gl = J.Glb(glb); g = copy.deepcopy(gl.g); gl.g, new = g, {}; os.makedirs(dst, exist_ok=True)
    mesh = next(m for m in g["meshes"] for p in m["primitives"] if g["materials"][p["material"]]["name"] == "limb"); q = next(p for p in mesh["primitives"] if g["materials"][p["material"]]["name"] == "limb"); at = q["attributes"]; O = {k: read(g, gl.b, i).copy() for k, i in at.items()}; T = read(g, gl.b, q["indices"]).reshape(-1, 3).astype(int); pos = O["POSITION"].astype(float); body = z["body_t"]; nb = len(gl.joints)
    j, w = O["JOINTS_0"].astype(int), O["WEIGHTS_0"].astype(float); w /= w.sum(1, keepdims=True); strap = strap_cut(pos, T); img = np.asarray(Image.open(skin)); Image.fromarray(strap_heal(D, img, pos, O["TEXCOORD_0"].astype(float), T[~strap])).save(dst + "/%s-limb.png" % name)
    # 옷에 가린 살
    L = gl.jname; arm = np.isin(j[np.arange(len(j)), w.argmax(1)], [i for i, n in enumerate(L) if n.split(".")[0] in ("upper_arm", "upper_arm_twist", "forearm", "forearm_twist", "hand", "thumb", "index", "middle", "ring", "pinky")]); nu = int(z["upper"]); up = z["t_pose"]; al = z["al"]; end = G["sleeve"]["end"]; far = al > end - .02; lim = np.median(np.abs(up[far][:, 0])); ins = np.abs(body[:, 0]) < lim - D["tuck"][1]; tr = ins & (np.abs(body[:, 0]) > .17) & (body[:, 1] > 1.1); nk = neck(G["neck"], *pos.T, "inner") < -D["tuck"][0]; trunk = ~arm & nk & (pos[:, 1] > D["legs"]); hide = trunk | (arm & ins) | tr; shoe = M["V"][M["part"] == 7]; hide |= (pos[:, 1] < (shoe[:, 1].max() - .012 if len(shoe) else -9)); keep = ~hide[T].all(1) & ~strap; print("살의 삼각형 %d → %d (끈 %d)" % (len(T), keep.sum(), strap.sum())); use, inv = np.unique(T[keep], return_inverse=True)
    for k, i in at.items(): new[i] = O[k][use]
    new[q["indices"]] = inv.astype(np.uint32).reshape(-1, 1); g["accessors"][q["indices"]].update(componentType=5125)
    # 천
    P, V = M["P"], M["V"]; part = M["part"]; W = weights(D, body, T[~strap], j, w, P, nb); hip = np.zeros(nb); hip[L.index("hips")] = 1; low = step((D["hips"][1] - V[:, 1]) / (D["hips"][1] - D["hips"][0]))[:, None] * np.isin(part, (0, 4, 5, 6))[:, None]; low = np.where((part == 6)[:, None] & (V[:, 1:2] > 1.2), 0, low); W = W * (1 - low) + hip * low
    for p in (5, 6):                                                                  # 허리띠와 장식은 휘지 않게 한 덩어리로 움직인다
        for m in ((part == p) & (V[:, 1] < 1.2), (part == p) & (V[:, 1] >= 1.2)):
            if m.any(): W[m] = W[m].mean(0)
    b = G["belt"]; on = np.isin(part, (5, 6)) & (V[:, 1] < 1.2); W[on] = W[on & (part == 5)].mean(0); k = np.isin(part, (0, 2, 4)) | (part == 1); k &= np.linalg.norm(V[:, [0, 2]], axis=1) < .25; f = (1 - step(np.maximum(b["from"] - V[:, 1], V[:, 1] - b["to"]) / D.get("bind", .03)))[:, None] * (k & (W[:, [i for i, n in enumerate(L) if "arm" in n]].sum(1) < .05))[:, None]; W = W * (1 - f) + W[on][0] * f      # 띠 밑의 천은 띠와 함께 움직여서, 걸을 때 띠 밖으로 나오지 않는다
    T2 = M["T"]; N = M["N"]; fn = np.cross(V[T2[:, 1]] - V[T2[:, 0]], V[T2[:, 2]] - V[T2[:, 0]]); flip = (fn * N[T2].mean(1)).sum(1) < 0; print("뒤집은 삼각형 %d / %d" % (flip.sum(), len(T2))); T2 = np.where(flip[:, None], T2[:, ::-1], T2); o, ww = top4(W); wv = M["wv"] / D["weave"]; wv = np.where(np.isin(part, D["woven"])[:, None], wv + 10 + np.ceil(-min(0, wv.min())), 0); mat = len(g["materials"]); g["materials"].append({"name": "cloth", "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": .8}, "doubleSided": True})
    a = {"POSITION": add(g, new, V.astype(np.float32), 5126, "VEC3"), "NORMAL": add(g, new, (N / np.linalg.norm(N, axis=1, keepdims=True)).astype(np.float32), 5126, "VEC3"), "TEXCOORD_0": add(g, new, M["UV"].astype(np.float32), 5126, "VEC2"), "TEXCOORD_1": add(g, new, wv.astype(np.float32), 5126, "VEC2"), "JOINTS_0": add(g, new, o.astype(np.uint8), 5121, "VEC4"), "WEIGHTS_0": add(g, new, ww.astype(np.float32), 5126, "VEC4")}; mesh["primitives"].append({"attributes": a, "indices": add(g, new, T2.reshape(-1, 1).astype(np.uint32), 5125, "SCALAR", 34963), "material": mat})
    open_arms(g, gl, new, G["arms"]); write(g, gl.b, new, dst + "/%s.glb" % name); print("저장", dst + "/%s.glb" % name, "%.1f MB" % (os.path.getsize(dst + "/%s.glb" % name) / 1e6))


if __name__ == "__main__": main(*sys.argv[1:8])
