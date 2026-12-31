"""underchin.py: 아래에서 올려다볼 때 턱 밑에 드러나는 얼룩과 각진 경계를 지운다. 얼굴 메시의 턱 밑을 목의 색으로 서서히 잇는다

    python3 pipeline/body/underchin.py <설정.json> <찍은 glb> <아래에서 찍은 폴더> <지금 살 텍스처.png> <나갈 png>
    python3 pipeline/body/underchin.py --light <설정.json> <찍은 glb> <아래에서 찍은 폴더> <지금 살의 빛 지도.png> <나갈 png>
    python3 pipeline/body/underchin.py --clean <설정.json> <glb> <지금 살의 빛 지도.png> <나갈 png>
    python3 pipeline/body/underchin.py --speck <설정.json> <glb> <지금 살의 빛 지도.png> <나갈 png>
    python3 pipeline/body/underchin.py --keep <설정.json> <승인된 폴더> <고친 폴더> <나갈 폴더>

먼저 --clean으로 얼룩을 걷고, 그 판을 아래에서 찍은 다음, 위의 명령으로 목의 색에 잇는다. 텍스처는 하나라서 모든 각도의 평균으로만 맞출 수 있다. 그 판을 다시 찍고 --light를 하면, 각도마다 남은 차이를 그 각도의 빛 지도에 넣는다.

원본의 그림과 영상은 모두 얼굴의 높이에서 본 것이라서 턱 밑은 보이지 않는다. 그래서 그 자리의 텍스처는 둘레의 값이 번진 얼룩이고, 얼굴 메시가 들쭉날쭉한 삼각형으로 끝나는 자리에서 목과 색이 달라 조각처럼 보였다(사용자, 12-31: "턱 밑에 얼룩").
  1. 아래에서 찍은 그림(cams/lady-under.json)에서 얼굴 메시와 목(몸 메시)이 맞닿은 선을 찾는다.
  2. 턱 밑의 목표 색: 맞닿은 선에서는 목의 색, reach만큼 떨어지면 지금 얼굴의 넓은 색이고, 그 사이는 고르게 이어진다. 그래서 잔 얼룩도 함께 사라진다. 살결(grain보다 가는 것)은 그대로 둔다.
  3. (목표 / 게임의 색)을 텍스처에 펼쳐 각도마다 평균해서 되돌린다. 아래를 보는 살만 고치므로 얼굴의 높이에서 본 모습은 바뀌지 않는다.
--clean: 턱 밑의 각도별 빛 지도를, 턱선 가까이의 밑면(기울기 from~flat[0])에서 가까운 값(spread mm)으로 고르게 메운다. 얼굴의 높이에서 보이지 않는 이 자리에 보랏빛과 파란빛의 큰 얼룩이 있었다. 빛깔은 tint(단)만큼만 남긴다. roof [[앞뒤 자리, 밑면이 끝나는 높이](m, 묶인 자세), ...]의 밑이고 flat [고치기 시작하는, 다 고치는] 기울기(법선의 -y)를 넘는 살만 고친다.
범위를 넓게 잡지 않는다: 처음에 기울기 0.2부터 텍스처까지 고쳤더니 입술의 아래와 턱의 앞면, 눈높이에서 본 턱선까지 바뀌었다(사용자, 12-31: "왜 기껏 잡아놓은 얼굴이 뭉개지는거냐 또"). 고친 뒤에는 facelock.py로 파일과 눈높이의 화면을 함께 확인한다.
keep {down 고친 것을 그대로 쓰기 시작하는, 다 쓰는 기울기, front 그 앞뒤 범위(m), speck 얼룩만 지우기 시작하는, 다 지우는 기울기, near 그 앞뒤 범위(m), size 넓은 밝기로 보는 둘레(mm)}: --keep이 눈높이의 턱선을 지키는 값. chinseam.py도 down과 front를 쓴다.
speck [둘레의 크기(mm), 고치기 시작하는, 다 고치는 차이(단), 고치기 시작하는, 다 고치는 기울기]: --speck이 튀는 점을 찾는 값.
hue(ln, 있으면): --light가 바꾸는 빛깔의 한도(없으면 tint).
ring(mm, 있으면): 고치는 자리의 안쪽에 남은 얼룩을 목표에 넣지 않도록, 목표 색을 둘레 ring만큼의 턱선 살과 맞닿은 목의 색만으로 잇는다.
설정 under_chin: down 텍스처를 고치는 기울기(1이면 똑바로 아래), deep --light가 고치는 기울기(down보다 좁게 잡는다. 같게 잡았더니 눈높이에서 본 왼쪽 턱선이 facelock.py의 한도를 넘었다), hold 빛 지도의 층을 지금 값에 붙잡는 정도(--light. 크면 덜 바뀐다), swing 층이 놓인 각도(lady-day.json의 look.turn_at과 같게), inset 얼굴의 가장자리에서 재지 않는 폭(화소. 목과 겹친 자리에서 다른 면의 색을 읽으면 고칠수록 어긋난다), soft 고치는 배율을 고르게 하는 폭(텍스처의 화소), views [이름, ...], reach(mm), broad 얼굴의 넓은 색을 재는 폭(mm), grain(mm), near 목의 색을 고르게 하는 폭(mm), down [고치기 시작하는 아래쪽 기울기, 다 고치는 기울기](법선의 -y), most 한 번에 바꾸는 한도(log). 값은 Claude가 정했다(12-31)
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, bodyscore as B, bodypaint as BP

st = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))


def below(P, o, lift):
    """턱의 밑면이면 1, 그 위의 lift(m)에 걸쳐 0으로 줄어든다. 턱선은 턱 끝에서 귀로 갈수록 높아지므로, 앞뒤 자리마다 밑면이 끝나는 높이(roof)를 쓴다"""
    a = np.array(o["roof"]); y = np.interp(P[:, 2], a[:, 0], a[:, 1]); return st((y + lift - P[:, 1]) / lift) * st((P[:, 2] - a[0, 0]) / .012)


def facing(P, nn, o, width=.006):
    """아래를 보는 정도(법선의 -y). 턱의 밑면에서는 둘레 width(m)의 평균을 쓴다. 삼각형 하나의 법선이 튀면 그 삼각형만 고쳐지지 않고 밝은 조각으로 남는다"""
    d = -nn[:, 1].copy(); i = np.flatnonzero(below(P, o, .012) > 0); j = i[np.random.default_rng(0).permutation(len(i))[:6000]]; e, k = cKDTree(P[j]).query(P[i].astype(np.float32), k=48); g = np.exp(-(e / width) ** 2 / 2); d[i] = (d[j][k] * g).sum(1) / g.sum(1); return d


def under(P, d, k):
    """턱의 밑면에서 고친 것을 남기는 무게: 아래를 보는 정도 d가 down을 지나고, 귀 아래의 턱선(뒤)이 아닌 곳(front, m)"""
    return st((d - k["down"][0]) / (k["down"][1] - k["down"][0])) * st((P[:, 2] - k["front"][0]) / (k["front"][1] - k["front"][0]))


def weights(P, d, k):
    """[고친 그림을 그대로 쓰는 무게, 얼룩만 지우는 무게]"""
    a = under(P, d, k); return np.stack([a, (1 - a) * st((d - k["speck"][0]) / (k["speck"][1] - k["speck"][0])) * st((P[:, 2] - k["near"][0]) / (k["near"][1] - k["near"][0]))])


def keep(cfg_path, old, new, dst):
    """승인된 얼굴(old 폴더)의 턱선을 지킨다. 똑바로 아래를 보는 밑면에서는 고친 그림을 그대로 쓰고(under), 눈높이에서도 보이는 자리에서는 턱 앞쪽의 얼룩만 지운 채 넓은 밝기는 승인된 값으로 두며, 나머지는 승인된 그림으로 되돌린다"""
    o = C.config(cfg_path)["under_chin"]; K = o["keep"]; size = K["size"]; gl = J.Glb(old + "/lady-swim.glb"); skin = next(p for p in gl.prims if p["name"] == "skin"); q = next(q for m in gl.g["meshes"] for q in m["primitives"] if gl.g["materials"][q["material"]]["name"] == "skin"); uv = J.HD.accessor(gl.g, gl.b, q["attributes"]["TEXCOORD_0"]).astype(float); nrm = J.HD.accessor(gl.g, gl.b, q["attributes"]["NORMAL"]).astype(float); t0 = skin["tri"]; rng = np.random.default_rng(0)
    for f in ("lady-skin.png", "lady-turn-skin.png"):
        A = np.asarray(Image.open(old + "/" + f)); E = np.asarray(Image.open(new + "/" + f)); n = A.shape[1]; k_ = A.shape[0] // n; a, b = (x[..., :3].astype(float).reshape(k_, n, n, 3) for x in (A, E)); (r, c), k, w = BP.texels(uv, t0, n); t = t0[k]; nn = (nrm[t] * w[..., None]).sum(1); nn /= np.linalg.norm(nn, axis=1, keepdims=True); P = (skin["pos"][t] * w[..., None]).sum(1); u = below(P, o, .013) > 0; r, c, P, d = r[u], c[u], P[u], facing(P, nn, o)[u]; out = E.copy(); raw = out[..., :3].reshape(k_, n, n, 3)
        to = (lambda x: np.log(B.lin(x / 255.) + 1e-3)) if k_ == 1 else (lambda x: x); back = (lambda x: B.srgb(np.clip(np.exp(x) - 1e-3, 0, 1)) * 255) if k_ == 1 else (lambda x: x); a_ = to(a[:, r, c]); D = to(b[:, r, c]) - a_; full, part = weights(P, d, K)
        s_ = rng.choice(len(P), min(len(P), 12000), replace=False); tree = cKDTree(P[s_]); g, i = tree.query(P[s_], k=min(400, len(s_)), distance_upper_bound=size / 1000)
        for l in range(k_): X = np.concatenate([D[l, s_], np.full((1, 3), np.nan)]); m = np.nanmedian(X[i], 1); g2, j = tree.query(P, k=24); h = np.exp(-(g2 / (size / 2500)) ** 2 / 2) + 1e-9; m = (m[j] * h[..., None]).sum(1) / h.sum(1)[:, None]; raw[l, r, c] = np.clip(np.round(back(a_[l] + D[l] * full[:, None] + (D[l] - m) * part[:, None])), 0, 255)
        on = np.zeros((n, n), bool); (rr, cc), _, _ = BP.texels(uv, t0, n); on[rr, cc] = True; hm = np.zeros((n, n), bool); hm[r, c] = True; g = nd.distance_transform_edt(~on, return_indices=True); pad = (g[0] > 0) & (g[0] < 4 * n / 512) & hm[tuple(g[1])]; raw[:, pad] = raw[:, g[1][0][pad], g[1][1][pad]]; out[..., :3] = raw.reshape(A[..., :3].shape); Image.fromarray(out).save(dst + "/" + f); print(f, "고친 그림을 그대로 쓴 몫 %.2f, 얼룩만 지운 몫 %.2f" % (full.mean(), part.mean()))


def light(o, views, r, c, down, far, P0, mesh, tex, out):
    """각도마다 남은 차이를 빛 지도의 층에 나눠 넣는다. 층의 무게는 게임(shaders/turn.gdshaderinc)과 같다"""
    n = len(mesh); T = np.asarray(Image.open(tex).convert("RGB")).astype(float); V = T.reshape(-1, n, n, 3); x, y = o.get("swing", [42.4, 78]); A = np.zeros((len(views), len(V))); R, M = [], []
    for j, (yaw, ratio, m) in enumerate(views):
        a = abs(yaw); i = a / x if a < x else 1 + min((a - x) / (y - x), 1); i = 2 + np.sign(yaw) * i; k = int(min(i, 3)); A[j, k] = 1 - (i - k); A[j, k + 1] = i - k
        F = np.zeros((n, n, 4)); F[r, c, :3], F[r, c, 3] = ratio * m[:, None], m; F = np.stack([nd.gaussian_filter(F[..., b], o.get("soft", 9) * n / 2048) for b in range(4)], -1); R.append(F[r, c, :3] / np.maximum(F[r, c, 3:], 1e-6)); M.append(F[r, c, 3])
    R, M = np.stack(R, 1), np.stack(M, 1); w = M / np.maximum(M.max(1, keepdims=True), 1e-6); G = np.einsum("vi,tv,vj->tij", A, w, A) + o.get("hold", .15) * np.eye(len(V)); X = np.linalg.solve(G, np.einsum("vi,tv,tvb->tib", A, w, R))
    g = X.mean(-1, keepdims=True); u = o.get("hue", o["tint"]); X = g + np.clip(X - g, -u, u); X = np.clip(X, -o["most"], o["most"]) * (down * below(P0, o, .012) * st((o["reach"] * 1.6 - far) / (o["reach"] * .6)))[:, None, None]
    D = np.zeros((len(V), n, n, 3)); D[:, r, c] = X.transpose(1, 0, 2); on = np.zeros((n, n), bool); on[r, c] = True; e = nd.distance_transform_edt(~on, return_indices=True); pad = ~mesh & (e[0] < 4); D[:, pad] = D[:, e[1][0][pad], e[1][1][pad]]
    Image.fromarray(np.clip(np.round(V + D / np.log(2) * 127 / o.get("stops", 2)), 0, 255).astype(np.uint8).reshape(T.shape)).save(out); print("각도", [round(v[0]) for v in views], "층마다 가장 크게(ln)", np.abs(D).max((1, 2, 3)).round(2), "저장", out)


def main(cfg_path, glb, shots, tex, out, lamp=False):
    o = C.config(cfg_path)["under_chin"]; gl = J.Glb(glb); im = np.asarray(Image.open(tex).convert("RGB")).astype(float); N = im.shape[1]; views = []; yaws = json.load(open(os.path.join(shots, "cams.json"))); skin = next(p for p in gl.prims if p["name"] == "skin")
    q = next(q for m in gl.g["meshes"] for q in m["primitives"] if gl.g["materials"][q["material"]]["name"] == "skin"); uv = J.HD.accessor(gl.g, gl.b, q["attributes"]["TEXCOORD_0"]).astype(float); nrm = J.HD.accessor(gl.g, gl.b, q["attributes"]["NORMAL"]).astype(float); (r, c), k, w = BP.texels(uv, skin["tri"], N); w0 = w; t = skin["tri"][k]; nn = (nrm[t] * w[..., None]).sum(1); nn /= np.linalg.norm(nn, axis=1, keepdims=True); P0 = (skin["pos"][t] * w[..., None]).sum(1)
    mesh = np.zeros((N, N), bool); mesh[r, c] = True; d_ = facing(P0, nn, o); lo, hi = o.get("deep", o["down"]) if lamp else o["down"]; use = np.flatnonzero((d_ > lo) & (P0[:, 1] < o.get("below", 1.497))); r, c, nn, t, w = r[use], c[use], nn[use], t[use], w[use]; down = st((d_[use] - lo) / (hi - lo)); acc, tot = np.zeros((len(use), 3)), np.zeros(len(use)); far = np.full(len(use), 1e3); ring = None
    if "ring" in o: i = np.flatnonzero((down * below(P0[use], o, .012)) > .02); off = np.setdiff1d(np.arange(len(P0)), use[i]); e = cKDTree(P0[use[i]]).query(P0[off], distance_upper_bound=o["ring"] / 1000)[0]; off = off[np.isfinite(e) & (e > .001)]; off = off[np.random.default_rng(1).permutation(len(off))[:2500]]; ring = (skin["tri"][k[off]], w0[off])
    for v in o["views"]:
        G = B.Game(gl, os.path.join(shots, "noon-%s.png" % v)); L = np.log(B.lin(G.im / 255.) + 1e-3); here = G.z < 1e5; face = here & (G.real == 99); neck = here & ~np.isin(G.real, (99, 100, 101)); P = (G.X["skin"][t] * w[..., None]).sum(1); mm = G.f / np.median(G.z[face]) / 1000
        blur = lambda m, s, I=L: np.stack([nd.gaussian_filter(I[..., a] * m, s * mm) for a in range(3)], -1) / np.maximum(nd.gaussian_filter(m.astype(float), s * mm), 1e-4)[..., None]
        yy, xx = np.nonzero(face & nd.binary_dilation(neck, iterations=2)); ray = np.stack([(xx - G.w / 2) / G.f, -(yy - G.h / 2) / G.f, -np.ones(len(xx))], 1) * G.z[yy, xx][:, None]; Q = ray @ G.c[:, :3].T + G.c[:, 3]; low = Q[:, 1] < np.percentile(P[:, 1], 99) + .01; Q, yy, xx = Q[low], yy[low], xx[low]                                     # 맞닿은 선의 자리
        inner = nd.binary_erosion(neck, iterations=max(1, int(1.5 * mm))); C0 = blur(inner, 1.5); ok = nd.gaussian_filter(inner.astype(float), 1.5 * mm) > .02; e = nd.distance_transform_edt(~ok, return_distances=False, return_indices=True); edge = C0[e[0][yy, xx], e[1][yy, xx]]                                                # 맞닿은 선 바로 너머 목의 색
        j = np.random.default_rng(0).permutation(len(Q))[:1500]; Q, edge = Q[j], edge[j]; d, i = cKDTree(Q).query(P.astype(np.float32), k=min(48, len(Q))); g = np.exp(-(d - d[:, :1]) / (o["near"] / 1000)); side = (edge[i] * g[..., None]).sum(1) / g.sum(1)[:, None]; dist = d[:, 0] * 1000; far = np.minimum(far, dist)
        p, z = G.project(P); at = [p[:, 1], p[:, 0]]; seen = (np.abs(z - nd.map_coordinates(np.where(here, G.z, 9.), at, order=0, mode="nearest")) < .004) & nd.map_coordinates(nd.binary_erosion(face, iterations=o.get("inset", 3)), at, order=0, mode="constant"); s = lambda I: np.stack([nd.map_coordinates(I[..., a], at, order=1, mode="nearest") for a in range(3)], -1); a = st(dist / o["reach"])[:, None]
        want = side * (1 - a) + s(blur(face, o["broad"])) * a
        if ring:          # 고치는 자리의 안쪽 값은 쓰지 않고, 둘레(위의 턱선과 아래의 목)의 색을 가까운 것일수록 무겁게 섞어 고르게 잇는다
            Pr = (G.X["skin"][ring[0]] * ring[1][..., None]).sum(1); pr, zr = G.project(Pr); ar = [pr[:, 1], pr[:, 0]]; ok = (np.abs(zr - nd.map_coordinates(np.where(here, G.z, 9.), ar, order=0, mode="nearest")) < .004) & nd.map_coordinates(nd.binary_erosion(face, iterations=o.get("inset", 3)), ar, order=0, mode="constant"); V_ = blur(face, 2.); Cr = np.stack([nd.map_coordinates(V_[..., b], ar, order=1, mode="nearest") for b in range(3)], -1)[ok]; j = np.random.default_rng(2).permutation(len(Q))[:max(200, ok.sum())]
            S_, K_ = np.r_[Pr[ok], Q[j]], np.r_[Cr, edge[j]]
            for a0 in range(0, len(P), 4000): q_ = P[a0:a0 + 4000]; g = 1 / (((q_[:, None] - S_[None]) ** 2).sum(-1) * 1e6 + 4) ** 1.5; want[a0:a0 + 4000] = g @ K_ / g.sum(1, keepdims=True)
        ratio = np.clip(want - s(blur(face, o["grain"])), -o["most"], o["most"]); eye = G.c[:, 3] - P; eye /= np.linalg.norm(eye, axis=1, keepdims=True); m = seen * np.clip((nn @ np.eye(3) * eye).sum(1), 0, 1) ** 2 * st((o["reach"] * 1.6 - dist) / (o["reach"] * .6)); acc += ratio * m[:, None]; tot += m; views.append((yaws[v]["yaw"], ratio, m))
        near = seen & (dist < 6); print("%s: 1 mm에 %.1f화소, 경계의 색 차이 %s" % (v, mm, np.round((side - s(blur(face, o["grain"])))[near].mean(0), 2)), "크기 %.2f" % np.abs((side - s(blur(face, o["grain"])))[near]).mean())
    if lamp: return light(o, views, r, c, down, far, np.asarray(P0)[use], mesh, tex, out)
    F = np.zeros((N, N, 4)); F[r, c, :3], F[r, c, 3] = acc, tot; F = np.stack([nd.gaussian_filter(F[..., a], o.get("soft", 9)) for a in range(4)], -1); have = F[..., 3] > 1e-3; e = nd.distance_transform_edt(~have, return_distances=False, return_indices=True); D = (F[..., :3] / np.maximum(F[..., 3:], 1e-6))[e[0], e[1]]; K = np.zeros((N, N)); K[r, c] = down * below(np.asarray(P0)[use], o, .012) * st((o["reach"] * 1.6 - far) / (o["reach"] * .6)); all_ = np.zeros((N, N), bool); all_[r, c] = True
    e = nd.distance_transform_edt(~all_, return_indices=True); pad = ~mesh & (e[0] < 5); K[pad] = K[e[1][0][pad], e[1][1][pad]]; new = B.srgb(np.clip((B.lin(im / 255.) + 1e-3) * np.exp(D * K[..., None]) - 1e-3, 0, 1)) * 255; keep(tex, np.clip(np.where(K[..., None] > 0, new, im) + .5, 0, 255).astype(np.uint8), out); print("고친 화소 %d개, 가장 크게 %.2f, 저장 %s" % ((K > .02).sum(), np.abs(D * K[..., None]).max(), out))


if __name__ == "__main__": clean(*sys.argv[2:6]) if sys.argv[1] == "--clean" else speck(*sys.argv[2:6]) if sys.argv[1] == "--speck" else keep(*sys.argv[2:6]) if sys.argv[1] == "--keep" else main(*sys.argv[2:7], lamp=True) if sys.argv[1] == "--light" else main(*sys.argv[1:6])
