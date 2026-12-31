"""undersuit.py: 비키니 아랫도리의 밑면을 고친다. 낮은 뒤에서 보면 천이 찢긴 듯한 살색 조각과 세로 줄무늬가 보였다(사용자, 12-31 밤: "왼쪽 엉덩이의 사타구니 쪽 뭐가 깨지고")

    python3 pipeline/body/undersuit.py <설정.json> <glb> <나갈 glb> <지금 몸 텍스처.png> <나갈 텍스처.png>

까닭은 둘이었다. 두 단계로 고친다.
  1. 모양: 밑면 가운데의 점 몇 개가 40 cm 위의 몸속 한 점에 모여 있어서, 밑면이 몸속으로 늘어난 깔때기였다. 둘레의 점은 그대로 두고, 그 점들을 둘레에서 고르게 이은 자리로 옮긴다. 뼈의 무게와 법선도 둘레의 값에서 잇는다.
  2. 색: 앞뒤 그림에 보이지 않는 자리라 bottompaint.py가 옛 텍스처를 그대로 두었다. 밑면은 두 허벅지 사이의 좁은 골이라, 가장자리를 기준 자세의 높이 하나로 정할 수 있다. 앞과 뒤의 깨끗한 가장자리의 높이를 좌우 평균해서 매끈하게 잇고, 그 위는 모두 천, 아래는 모두 살로 칠한다. 그래서 좌우가 같다.
설정 under_suit: stuck [가운데에서의 폭, 아래, 위, 앞뒤의 폭](m, 몸속에 모인 점을 찾는 상자), along [뒤 끝, 앞 끝](앞뒤 자리, m. 이 사이를 다시 칠한다), blend 양 끝에서 지금 그림으로 옮겨 가는 폭(m), side 가운데에서의 폭(m), top 다시 칠하는 가장 높은 곳(m), edge [[앞뒤 자리, 가장자리의 높이], ...](m), soft 가장자리의 부드러움(mm), wash 가장자리 밑의 살을 새로 메우는 폭(mm), wide 천과 살의 색을 읽는 폭(mm). 값은 Claude가 정했다
"""
import copy, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.interpolate import PchipInterpolator
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, bodyscore as B, bodypaint as BP
from bottompaint import near_mean, ease
from haircurtain import write


def mesh(o, glb, out):
    """몸속에 모인 점을 밑면으로 되돌린다"""
    gl = J.Glb(glb); q = next(q for m in gl.g["meshes"] for q in m["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb"); A = {k: J.HD.accessor(gl.g, gl.b, v) for k, v in q["attributes"].items()}; T = J.HD.accessor(gl.g, gl.b, q["indices"]).reshape(-1, 3).astype(int)
    X = A["POSITION"].astype(float).copy(); x, y0, y1, z = o["stuck"]; key = np.unique(A["POSITION"], axis=0, return_inverse=True)[1].ravel(); n = key.max() + 1; at = np.zeros((n, 3)); at[key] = X; bad = (np.abs(at[:, 0]) < x) & (at[:, 1] > y0) & (at[:, 1] < y1) & (np.abs(at[:, 2]) < z)
    E = np.unique(np.sort(np.concatenate([key[T[:, [0, 1]]], key[T[:, [1, 2]]], key[T[:, [2, 0]]]]), 1), axis=0); E = E[(E[:, 0] != E[:, 1]) & (bad[E].any(1))]; ids = np.flatnonzero(bad); k = -np.ones(n, int); k[ids] = np.arange(len(ids)); W = np.zeros((n, len(gl.jname))); w = A["WEIGHTS_0"].astype(float); w /= w.sum(1, keepdims=True); W[key] = 0
    for c in range(4): W[key, A["JOINTS_0"][:, c]] = np.maximum(W[key, A["JOINTS_0"][:, c]], w[:, c])
    M, R = np.zeros((len(ids), len(ids))), np.zeros((len(ids), 3 + W.shape[1]))
    for a, b in np.concatenate([E, E[:, ::-1]]):
        if bad[a]:
            M[k[a], k[a]] += 1
            if bad[b]: M[k[a], k[b]] -= 1
            else: R[k[a]] += np.r_[at[b], W[b]]
    S = np.linalg.solve(M, R); at[ids] = S[:, :3]; hit = bad[key]; X[hit] = at[key[hit]]; jn, wt = A["JOINTS_0"].copy(), A["WEIGHTS_0"].copy(); top = np.argsort(-S[:, 3:], 1)[:, :4]; tw = np.take_along_axis(S[:, 3:], top, 1); tw /= tw.sum(1, keepdims=True); jn[hit] = top[k[key[hit]]]; wt[hit] = tw[k[key[hit]]]
    fn = np.cross(X[T[:, 1]] - X[T[:, 0]], X[T[:, 2]] - X[T[:, 0]]); vn = np.zeros((n, 3)); [np.add.at(vn, key[T[:, i]], fn) for i in range(3)]; vn /= np.linalg.norm(vn, axis=1, keepdims=True) + 1e-12; ring = np.zeros(n, bool); ring[E] = True; N = A["NORMAL"].astype(float).copy(); r = ring[key]; N[r] = vn[key[r]]
    if hit.any(): write(copy.deepcopy(gl.g), gl.b, {q["attributes"][a]: v.astype(A[a].dtype) for a, v in (("POSITION", X), ("NORMAL", N), ("JOINTS_0", jn), ("WEIGHTS_0", wt))}, out)
    elif out != glb: open(out, "wb").write(open(glb, "rb").read())
    print("밑면의 모양: 되돌린 점 %d개(둘레 %d개), 새 높이 %.3f~%.3f m" % (len(ids), len(np.setdiff1d(np.unique(E), ids)), *((S[:, 1].min(), S[:, 1].max()) if len(ids) else (0, 0))))


def main(cfg_path, glb, glb_out, tex, out):
    o = C.config(cfg_path)["under_suit"]; mesh(o, glb, glb_out); gl = J.Glb(glb_out); p = next(p for p in gl.prims if p["name"] == "limb"); q = next(q for m in gl.g["meshes"] for q in m["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb"); uv = J.HD.accessor(gl.g, gl.b, q["attributes"]["TEXCOORD_0"]).astype(float)
    im = np.asarray(Image.open(tex)).astype(float); N = len(im); (r, c), k, w = BP.texels(uv, p["tri"], N); P = (p["pos"].astype(float)[p["tri"][k]] * w[..., None]).sum(1); v = im[r, c, :3]; L = B.lin(v / 255.); suit = v[:, 2] > v[:, 0] - 4
    (z0, z1), e = o["along"], np.array(o["edge"]); y = PchipInterpolator(e[:, 0], e[:, 1], extrapolate=True)(np.clip(P[:, 2], e[0, 0], e[-1, 0])); d = (P[:, 1] - y) * 1000                      # 가장자리에서의 높이(mm, 천 쪽이 +)
    on = (P[:, 2] > z0) & (P[:, 2] < z1) & (np.abs(P[:, 0]) < o["side"]) & (P[:, 1] < o["top"]) & (d > -o["wash"] - 6); i = np.flatnonzero(on); mix = ease(np.minimum(P[i, 2] - z0, z1 - P[i, 2]) / o["blend"]) * ease((o["side"] - np.abs(P[i, 0])) / .004)
    solid = np.zeros((N, N), bool); solid[r, c] = suit; core = nd.binary_erosion(solid | ~np.isin(np.arange(N * N).reshape(N, N), r * N + c), iterations=4)[r, c] & suit; near = (np.abs(P[:, 0]) < .07) & (P[:, 1] > .74) & (P[:, 1] < .88) & (P[:, 2] > z0 - .05) & (P[:, 2] < z1 + .05)
    cloth_ok = near & core & (d > 6) & (P[:, 1] > .812); bare = nd.binary_erosion(~solid, iterations=4)[r, c] & ~suit & near & (d < -o["wash"]); cloth, _ = near_mean(P[cloth_ok], L[cloth_ok], P[i], o["wide"] / 1000.); skin, _ = near_mean(P[bare], L[bare], P[i], o["wide"] / 1000.)
    keep = ease((-d[i] - o["wash"]) / 5.)[:, None]; keep = np.where(suit[i][:, None], 0, keep); under = skin * (1 - keep) + L[i] * keep; a = np.clip(.5 + d[i] / o["soft"], 0, 1)[:, None]; new = under * (1 - a) + cloth * a; got = L[i] * (1 - mix[:, None]) + new * mix[:, None]
    res = im.copy(); res[r[i], c[i], :3] = B.srgb(np.clip(got, 0, 1)) * 255; full = np.zeros((N, N), bool); full[r, c] = True; hit = np.zeros((N, N), bool); hit[r[i], c[i]] = True; f = nd.distance_transform_edt(~full, return_indices=True); pad = (f[0] > 0) & (f[0] < 8) & hit[tuple(f[1])]; res[pad] = res[tuple(f[1][:, pad])]
    Image.fromarray(np.clip(np.round(res), 0, 255).astype(np.uint8)).save(out); now = B.srgb(np.clip(got, 0, 1)) * 255; s2 = now[:, 2] > now[:, 0] - 4; print("밑면: 다시 칠한 칸 %d, 천으로 바뀐 살 %d, 살로 바뀐 천 %d, 저장 %s" % (len(i), (s2 & ~suit[i]).sum(), (~s2 & suit[i]).sum(), out))


if __name__ == "__main__": main(*sys.argv[1:6])
