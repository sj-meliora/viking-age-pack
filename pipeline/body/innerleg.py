"""innerleg.py: 다리 안쪽의 조각난 살색을 고르게 편다

    python3 pipeline/body/innerleg.py <설정.json> <glb> <텍스처.png> <나갈 텍스처.png>

다리 안쪽은 세 그림 어디에도 보이지 않아서, 그림에서 칠한 살과 메운 살이 들쭉날쭉한 선으로 만난다(seam.py는 색을 이었지만 무늬의 경계는 남겼다).
걸을 때 옆에서 보면 이 경계가 살색 조각으로 보인다. 안쪽을 보는 살의 넓은 명암과 빛깔은 메시 위에서 편 값으로 바꾸고, 가는 결은 같은 다리의 바깥쪽에서 잰 세기의 고른 결로 채운다.
한쪽 허벅지에만 수영복의 천 색이 샅 아래로 흘러내린 자국도 살로 메운다.
설정의 inner_leg: facing 안쪽을 보는 정도 [고치기 시작, 다 고침], spread 펴는 거리(m), top 이 높이(m, 묶은 자세) 위는 고치지 않는다 [시작, 끝], grain 이보다 가는 결을 바꾼다(mm), share 결의 세기(바깥쪽에 견준 몫), cloth 이 높이보다 아래의 천 색은 살로 메운다. 값은 Claude가 정했다.
"""
import os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bodypaint as BP
import bodyscore as B
import common as C
import judge as J


def main(cfg_path, glb, tex, out):
    o = C.config(cfg_path)["inner_leg"]; gl = J.Glb(glb); im = np.asarray(Image.open(tex)).copy(); size = im.shape[0]; p = next(p for p in gl.prims if p["name"] == "limb")
    prim = next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb")
    uv = J.HD.accessor(gl.g, gl.b, prim["attributes"]["TEXCOORD_0"]).astype(float); (r, c), k, w = BP.texels(uv, p["tri"], size); pos, tri = p["pos"], p["tri"]
    key = np.unique(np.round(pos * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel(); n = key.max() + 1; q = np.zeros((n, 3)); q[key] = pos; nrm = np.zeros((n, 3)); fn = np.cross(pos[tri[:, 1]] - pos[tri[:, 0]], pos[tri[:, 2]] - pos[tri[:, 0]])
    [np.add.at(nrm, key[tri[:, i]], fn) for i in range(3)]; nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
    leg = np.zeros(n); names = [i for i, x in enumerate(gl.jname) if x.split(".")[0] in ("thigh", "shin")]; leg[key] = np.where(np.isin(p["j"], names), p["w"], 0).sum(1)
    side = np.sign(q[:, 0]); face = -nrm[:, 0] * side; ss = lambda x, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1)); m = ss(face, *o["facing"]) * ss(leg, .2, .6) * (1 - ss(q[:, 1], *o["top"]))
    v = key[tri][k]; mt = np.einsum("nk,nk->n", w, m[v]); X = np.einsum("nk,nkd->nd", w, q[v]); L = np.maximum(B.lin(im[r, c, :3] / 255.), 1e-3); navy = np.zeros((size, size), bool); navy[r, c] = True; navy &= B.suit(im[..., :3])
    drip = navy[r, c] & (X[:, 1] < o["cloth"]) & (mt > .05); bad = nd.binary_dilation(navy, iterations=5)[r, c]; F = np.log2(L); h = w * (~bad)[:, None]; cw = np.bincount(v.ravel(), h.ravel(), n); A = np.stack([np.bincount(v.ravel(), (h * F[:, i:i + 1]).ravel(), n) for i in range(3)], 1) / np.maximum(cw, 1e-9)[:, None]
    vi = np.nonzero(cw > 2)[0]; tree = cKDTree(q[vi]); new = A.copy(); s = o["spread"]
    for i in np.nonzero(m > 0)[0]:
        j = vi[tree.query_ball_point(q[i], 2.5 * s)]; j = j[side[j] == side[i]]; g = np.exp(-((q[j] - q[i]) ** 2).sum(1) / (2 * s * s)) * np.clip(nrm[j] @ nrm[i] + .3, 0, 1) * np.minimum(cw[j], 200); new[i] = g @ A[j] / max(g.sum(), 1e-9) if len(j) else A[i]
    low = np.einsum("nk,nkd->nd", w, new[v]); on = np.zeros((size, size)); on[r, c] = 1; e = np.linalg.norm(np.diff(X, axis=0), axis=1)[(np.diff(c) == 1) & (mt[1:] > 0)]; px = np.median(e) * 1000; sg = o["grain"] / px       # 화소 하나의 길이(mm)
    def fine(a): z = np.zeros((size, size)); z[r, c] = a; return (z - nd.gaussian_filter(z, sg) / np.maximum(nd.gaussian_filter(on, sg), .05))[r, c]
    Y = F.mean(1); outer = (np.einsum("nk,nk->n", w, (ss(-face, .3, .6) * ss(leg, .2, .6))[v]) > .9) & ~bad; std = fine(Y)[outer].std()                                                                # 바깥쪽 살의 결의 세기
    rng = np.random.default_rng(7); z = nd.gaussian_filter(rng.standard_normal((size, size)), .9) - nd.gaussian_filter(rng.standard_normal((size, size)), 2.2) * .5; z = (z / z.std() * std * o.get("share", 1))[r, c, None]
    keep = bad & ~drip & (X[:, 1] > o["cloth"] - .01); t = np.where(keep, 0, mt); dm = np.zeros((size, size), bool); dm[r, c] = drip; near = nd.binary_dilation(dm, iterations=7)[r, c]; t = np.where(near & ~keep, np.maximum(t, 1), t)[:, None]
    G = F * (1 - t) + (low + z) * t; a = im[..., :3].astype(float); a[r, c] = BP.to_srgb(np.clip(2 ** G, 0, 1)) * 255; inside = on > 0; d, ix = nd.distance_transform_edt(~inside, return_indices=True); pad = (d > 0) & (d < 9); a[pad] = a[tuple(ix[:, pad])]
    im[..., :3] = np.clip(np.round(a), 0, 255); Image.fromarray(im).save(out); print("고른 화소 %d개, 화소 하나 %.2f mm, 결의 세기 %.3f, 살로 메운 천 색 %d개, 나간 파일 %s" % ((t > .01).sum(), px, std, drip.sum(), out))


if __name__ == "__main__": main(*sys.argv[1:5])
