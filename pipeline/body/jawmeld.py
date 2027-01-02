"""jawmeld.py: 옆에서 볼 때 귓불 밑에서 턱까지 얼굴과 목의 메시가 갈리는 선을 없애고, 오른쪽 뒷목의 누런 자국을 둘레의 살로 메운다

    python3 pipeline/body/jawmeld.py <설정.json> <모델 폴더> <나갈 폴더> [그 설정의 look이 든 json]

얼굴의 메시는 귓불 밑에서 턱까지 열린 가장자리로 끝나고, 그 뒤로는 목의 메시가 보인다. 완전한 옆모습에서는 두 쪽의 밝기가 오른쪽에서 0.6단까지, 법선이 17도까지 달라서 가장자리가 그대로 선으로 보인다(사용자, 01-01: "오른쪽 얼굴에서는 뒷목이랑 귀밑에서 턱으로 이어지는 라인 확인해줘. 왼쪽도").
밖으로 드러난 살만 모아 이웃한 점을 잇고, 메시 안에서는 지금의 결을 지키면서 메시가 갈리는 자리에서는 두 색이 같아지도록 푼다(그림을 이어 붙일 때 쓰는 기울기의 방정식). 얼굴은 각도별 명암 지도만 조금 고치고, 나머지는 목이 맡는다.
설정 jaw_meld: box [가장 낮은, 가장 높은](m), rear와 front 고치는 가장 뒤와 가장 앞(m), side 옆을 보는 정도(법선의 옆 성분), step 점의 간격(mm), seam 메시가 갈리는 자리로 보는 거리(mm), face와 neck 바꾸는 폭(mm), stiff 얼굴을 덜 바꾸는 정도, calm 선에서 이 거리(mm) 안의 결은 옅게 한다, bend 목의 법선을 얼굴에 맞추는 폭(mm), most 이보다 크게 어긋난 법선은 따르지 않는 각(도), nape 메울 자국의 상자 [[뒤, 앞], [아래, 위]](m, 오른쪽), free 얼굴의 텍스처를 고쳐도 되는, 목에 맞닿은 선에서의 거리(mm), hair 얼굴의 메시에서는 이보다 앞(m)만 메운다(뒤는 머리카락이다), hue 메우는 자리의 색의 기를 앞의 목 쪽으로 끌어당기는 세기, dark 둘레보다 이만큼(단) 짙은 점은 머리카락으로 보고 메우는 데 쓰지 않는다, lit 게임의 빛이 살의 방향(옆, 위, 앞)에 따라 밝아지는 정도(단). 목보다 빛을 더 받는 귓불 밑의 자락을 그만큼 어둡게 한다
"""
import copy, json, os, shutil, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy import sparse as sp
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "people")]
import common as C, judge as J, bodypaint as BP
from chinseam import part, st, write
from facelock import ears, jaw
from jawtone import flesh

FILES = (("skin", "lady-skin.png", "lady-turn-skin.png"), ("limb", "lady-swim-limb.png", "lady-swim-turn-neck.png"))
unit = lambda v: v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-9)


def lit(G, o):
    """게임의 빛이 살의 방향에 따라 더 밝아지는 정도(단). 낮, 늦은 오후, 아침, 저녁의 그림에서 잰 평균이다"""
    k = o.get("lit", (0, 0, 0)); return np.abs(G[:, 0]) * k[0] + G[:, 1] * k[1] + G[:, 2] * k[2]


def bil(I, u):
    h, w = I.shape[:2]; return np.stack([nd.map_coordinates(I[..., c].astype(float), [u[:, 1] * h - .5, u[:, 0] * w - .5], order=1, mode="nearest") for c in range(3)], 1)


def points(gl, name, tex, o, sg):
    """한쪽 옆(sg)에서 상자 안에 드는 텍스처의 화소"""
    _, s, T = part(gl, name); P, N, U = (s[k].astype(float) for k in ("POSITION", "NORMAL", "TEXCOORD_0")); A = np.asarray(Image.open(tex)); n = A.shape[1]; lo, hi = o["box"]; c = P[T]
    T = T[(c[..., 1].max(1) > lo - .01) & (c[..., 1].min(1) < hi + .01) & (c[..., 2].max(1) > o["rear"] - .01) & (c[..., 2].min(1) < o["front"] + .01) & ((c[..., 0] * sg).min(1) > .012)]; (r, q), t, w = BP.texels(U, T, n); f = lambda Z: (Z[T[t]] * w[..., None]).sum(1); X, G = f(P), unit(f(N))
    return dict(r=r, c=q, X=X * 1000, G=G, u=np.stack([(q + .5) / n, (r + .5) / n], 1), a=A[r, q].astype(float), flesh=A[r, q, 3] < 140 if name == "skin" and A.shape[2] == 4 else np.ones(len(r), bool), name=name)


def hidden(a, b, tb):
    """a의 점이 b의 면에 가려졌는가"""
    d, i = tb.query(a["X"], k=6); v = b["X"][i] - a["X"][:, None]; h = (v * a["G"][:, None]).sum(2); side = np.linalg.norm(v - h[..., None] * a["G"][:, None], axis=2); return ((h > .0) & (side < .9) & (h < 9)).any(1)


def thin(X, step):
    return np.unique(np.round(X / step).astype(int), axis=0, return_index=True)[1]


def tone(q, L, K, yaws, k2):
    return np.stack([np.log2(flesh(q["a"][:, :3], q["G"], q["u"][:, 0], y, K, q["name"] == "limb")) + (bil(L[k], q["u"]) - 128) / 127 * k2 for k, y in enumerate(yaws)], 1)


def bend(gl, F, B, o):
    """목의 법선을, 메시가 갈리는 자리에서 얼굴의 법선과 같아지도록 서서히 돌린다"""
    q, l, _ = part(gl, "limb"); P, N = l["POSITION"].astype(float) * 1000, l["NORMAL"].astype(float).copy(); far = 0
    for sg in (-1, 1):
        f, b = F[sg], B[sg]; m = b["X"][b["see"]]; d, i = cKDTree(m).query(f["X"][f["see"]]); at = np.flatnonzero(f["see"])[d < o["seam"]]; at = at[thin(f["X"][at], 1.5)]; Q = f["X"][at]; g = lambda X, V: unit((V[cKDTree(X).query(Q, k=40)[1]]).mean(1)); n1, n2 = g(f["X"][f["see"]], f["G"][f["see"]]), g(m, b["G"][b["see"]]); ok = ((n1 * n2).sum(1) > np.cos(np.radians(o["most"]))) & (n2[:, 0] * sg > .35); Q, D = Q[ok], (n1 - n2)[ok]          # 귓불처럼 돌아선 살은 따르지 않는다
        k = np.flatnonzero((P[:, 0] * sg > 12) & (np.abs(P[:, 1] / 1000 - 1.48) < .06)); e, j = cKDTree(Q).query(P[k], k=24); h = st((o["bend"] - e[:, 0]) / o["bend"]) * st((o["front"] * 1000 - P[k, 2]) / 12); w = np.exp(-(e / np.maximum(5, e[:, :1])) ** 2 / 2); new = unit(N[k] + (D[j] * w[..., None]).sum(1) / w.sum(1)[:, None] * h[:, None]); far = max(far, np.degrees(np.arccos(np.clip((new * N[k]).sum(1), -1, 1))).max()); N[k] = np.where(h[:, None] > 0, new, N[k])
    print("목의 법선을 돌린 각: 가장 크게 %.0f도" % far); return q["attributes"]["NORMAL"], N.astype(l["NORMAL"].dtype)


def solve(f, b, Ef, Eb, o, sg):
    """드러난 살의 색을 푼다. 반환: 점의 자리, 법선, 목표의 색, 원래의 색, 얼굴인가, 선까지의 거리"""
    i, j = np.flatnonzero(f["see"]), np.flatnonzero(b["see"]); i, j = i[thin(f["X"][i], o["step"])], j[thin(b["X"][j], o["step"])]; X = np.concatenate([f["X"][i], b["X"][j]]); G = np.concatenate([f["G"][i], b["G"][j]]); E = np.concatenate([Ef[i], Eb[j]]); E = E.reshape(len(E), -1); face = np.arange(len(X)) < len(i)
    d = np.where(face, cKDTree(X[~face]).query(X)[0], cKDTree(X[face]).query(X)[0]); tree = cKDTree(X); g, a = tree.query(X, k=10); wide = np.exp(-(tree.query(X, k=80)[0] / 1.5) ** 2 / 2); _, aa = tree.query(X, k=80); same = face[aa] == face[:, None]; wide = wide * same; low = np.einsum("nk,nkc->nc", wide / wide.sum(1, keepdims=True), E[aa]); fine = E - low
    nape = np.zeros(len(X), bool)
    if sg < 0 and o.get("nape"): (z0, z1), (y0, y1) = np.array(o["nape"]) * 1000; nape = (X[:, 2] > np.where(face, o["hair"] * 1000, z0)) & (X[:, 2] < z1) & (X[:, 1] > y0) & (X[:, 1] < y1); fine[nape] = np.clip(fine[nape], -.04, .04)
    t = np.where(face, .04 + st((d - o["calm"]) / 2) * 9, .04 + .02 * st((d - o["calm"]) / 2) + 9 * st((d - o["neck"] + 4) / 4))[:, None]; fine = np.clip(fine, -t, t)                                                            # 선 곁에서는 살결보다 큰 결(갈리는 선, 밝은 점)을 남기지 않는다
    r = np.repeat(np.arange(len(X)), a.shape[1] - 1); c = a[:, 1:].ravel(); e = g[:, 1:].ravel(); ok = (e < o["seam"]) & ((G[r] * G[c]).sum(1) > .5); r, c, e = r[ok], c[ok], e[ok]
    if nape.any():                                                                                                                         # 머리카락의 갈색이 메우는 자리로 번지지 않게, 둘레보다 짙은 점과는 잇지 않는다
        lum = low.reshape(len(X), -1, 3)[:, 0] @ np.array([.2126, .7152, .0722]); dark = ~nape & (lum < np.median(lum[~face & (X[:, 1] < y0) & (X[:, 2] > z0) & (X[:, 2] < z1)]) - o["dark"]); cut = (nape[r] & dark[c]) | (nape[c] & dark[r]); r, c, e = r[~cut], c[~cut], e[~cut]
    w = 1 / np.maximum(e, .3); cross = face[r] != face[c]; near = np.minimum(d[r], d[c]); keep = st((near - .6) / o["calm"]); keep[nape[r] | nape[c]] = 0
    step = (low[r] - low[c]) * keep[:, None] + fine[r] - fine[c]; step[cross] = 0; n = len(X)                                                                          # 목표로 삼는 이웃한 점의 차이
    hold = np.where(face, o["stiff"] * st(d / o["face"]) + (d >= o["face"]) * 1e4, .002 + (d >= o["neck"]) * 1e4); hold[nape] = np.minimum(hold[nape], 1e-5); ahead = st((X[:, 2] - (o["front"] * 1000 - 14)) / 14); hold += ahead ** 4 * 1e3; hold[X[:, 1] < o["box"][0] * 1000 + 2] = 1e4; off = G[:, 0] * sg < o["side"]; hold[off] += 10
    lum_ = np.array([.2126, .7152, .0722]); split = lambda V: (np.repeat(V.reshape(len(V), -1, 3) @ lum_, 3, 1)); new = np.zeros_like(E)
    for hue in (0, 1):                                                                                                                     # 밝기와 색의 기를 따로 푼다
        take = (lambda V: V - split(V)) if hue else split; H, w_, e_ = hold, w, take(E)
        if hue and nape.any():                                                                                                             # 메우는 자리의 색의 기는 머리카락에 물들지 않은 둘레의 살에서만 가져온다
            in_ = (X[:, 2] > z0 - 6) & (X[:, 2] < z1) & (X[:, 1] > y0) & (X[:, 1] < y1) & (~face | (X[:, 2] > o["hair"] * 1000)); from_ = ~in_ & (X[:, 1] > y0 - 6) & ((X[:, 2] < z0 - 6) | (face & (X[:, 2] < o["hair"] * 1000))); w_ = np.where((in_[r] & from_[c]) | (in_[c] & from_[r]), 0, w); step = step.copy(); step[in_[r] | in_[c]] = 0
            front = ~face & (X[:, 2] > z1) & (X[:, 2] < z1 + 7) & (X[:, 1] > y0) & (X[:, 1] < y1); H = np.where(in_, o["hue"], hold); e_ = take(E).copy(); e_[in_] = np.median(e_[front], 0)                          # 앞의 목의 색의 기 쪽으로 가볍게 끌어당긴다
        L = sp.csr_matrix((w_, (r, c)), (n, n)); L = L + L.T; A = sp.diags(np.asarray(L.sum(1)).ravel() + H) - L; t_ = take(step); R = H[:, None] * e_; np.add.at(R, r, w_[:, None] * t_); np.add.at(R, c, -w_[:, None] * t_); new += splu(A.tocsc()).solve(R)
    return X, G, new, E, face, d, nape


def main(cfg, src, dst, day="pipeline/results/lady/lady-day.json"):
    c_ = C.config(cfg); o = c_["jaw_meld"]; K = json.load(open(day))["look"]; yaws = [-88, -K["turn_at"][0], 0, K["turn_at"][0], 88]; k2 = [K["turn_at"][2], K.get("neck_turn", 1.)]; gl = J.Glb(src + "/lady-swim.glb"); os.makedirs(dst, exist_ok=True)
    for f in os.listdir(src): os.path.abspath(src) != os.path.abspath(dst) and shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    S = [{sg: points(gl, n, src + "/" + t, o, sg) for sg in (-1, 1)} for n, t, _ in FILES]
    for sg in (-1, 1):
        f, b = S[0][sg], S[1][sg]; tf, tb = cKDTree(f["X"]), cKDTree(b["X"]); f["see"] = ~hidden(f, b, tb) & f["flesh"]; b["see"] = ~hidden(b, f, tf); box = lambda q: (q["X"][:, 1] > o["box"][0] * 1000) & (q["X"][:, 1] < o["box"][1] * 1000) & (q["X"][:, 2] > o["rear"] * 1000) & (q["X"][:, 2] < o["front"] * 1000)
        for q in (f, b): q["see"] &= box(q)
    i, N = bend(gl, S[0], S[1], o); write(copy.deepcopy(gl.g), gl.b, {i: N}, dst + "/lady-swim.glb"); gl = J.Glb(dst + "/lady-swim.glb")
    for sg in (-1, 1): S[1][sg]["G"] = points(gl, "limb", src + "/" + FILES[1][1], o, sg)["G"]
    maps = [np.asarray(Image.open(src + "/" + t)) for *_, t in FILES]; L = [m.reshape(-1, m.shape[1], m.shape[1], m.shape[2])[..., :3].astype(float) for m in maps]; tex = [np.asarray(Image.open(src + "/" + t)).astype(float) for _, t, _ in FILES]; new_tex = [t.copy() for t in tex]
    for sg in (-1, 1):
        E = [tone(S[m][sg], L[m], K, yaws, k2[m]) for m in (0, 1)]; X, G, new, old, face, d, nape = solve(S[0][sg], S[1][sg], *E, o, sg); D = (new - old).reshape(len(X), len(yaws), 3); k = 0 if sg < 0 else 4; lum = D[:, k] @ np.array([.2126, .7152, .0722]); print("왼쪽" if sg > 0 else "오른쪽", "점 얼굴 %d, 목 %d | 옆모습에서 바꾼 밝기(단): 얼굴 %.2f~%.2f, 목 %.2f~%.2f" % (face.sum(), (~face).sum(), *np.percentile(lum[face], [1, 99]), *np.percentile(lum[~face], [1, 99])))
        goal = new.reshape(len(X), len(yaws), 3); tree, tm = cKDTree(X), [cKDTree(X[face]), cKDTree(X[~face])]; Dm = [D[face], D[~face]]; gm = [goal[face], goal[~face]]
        for m in (0, 1):
            q = S[m][sg]; e, a = tm[m].query(q["X"], k=6); w = np.exp(-(e / .7) ** 2 / 2) + 1e-12; w /= w.sum(1, keepdims=True); mine = (Dm[m][a] * w[..., None, None]).sum(1); mine *= st((3 - e[:, 0]) / 2)[:, None, None]      # 드러난 살은 그 자리에서 푼 차이를 더한다
            e2, a = tm[1 - m].query(q["X"], k=6); w = np.exp(-(e2 / .9) ** 2 / 2) + 1e-12; w /= w.sum(1, keepdims=True); there = (gm[1 - m][a] * w[..., None, None]).sum(1) - E[m]; Go = unit((G[~face if m == 0 else face][a] * w[..., None]).sum(1)); more = np.clip(lit(q["G"], o) - lit(Go, o), 0, .5) * (m == 0); own = (there @ np.array([.2126, .7152, .0722]))[..., None]; there = own + (there - own) * (1 - np.minimum(more / .3, 1))[:, None, None] - more[:, None, None]                                                        # 가려진 살은 그 위를 덮은 살의 색으로 맞춘다
            s = (~q["see"] & q["flesh"]) * st((4.5 - e2[:, 0]) / 2.5) * st((9 - e[:, 0]) / 5); q["add"] = mine * (1 - s)[:, None, None] + there * s[:, None, None]
            inside = (q["X"][:, 1] > o["box"][0] * 1000) & (q["X"][:, 2] < o["front"] * 1000) & (q["X"][:, 2] > o["rear"] * 1000) & q["flesh"]; q["add"][~inside] = 0; q["goal"] = E[m] + q["add"]
        for m in (0, 1):                                                                                                                  # 각도에 두루 드는 몫은 텍스처가, 나머지는 각도별 지도가 맡는다. 얼굴의 텍스처는 잠금(facelock.py)이 허락하는 귀의 둘레와 목에 맞닿은 선의 곁(free)에서만 고친다
            q = S[m][sg]; h = np.ones(len(q["X"]))
            if m == 0: free = ears(q["X"] / 1000, c_) | (jaw(src + "/lady-swim.glb", q["X"] / 1000, o["free"]) & (q["G"][:, 0] * sg > .3)); h = st(cKDTree(q["X"][~free]).query(q["X"])[0] / 4) * free if free.any() else h * 0
            fl = lambda a: np.log2(flesh(a, q["G"], q["u"][:, 0], yaws[k], K, m == 1)); w = np.array([.6, .3, .1, 0, 0]) if sg < 0 else np.array([0, 0, .1, .3, .6]); both = np.einsum("k,nkc->nc", w, q["add"]) * h[:, None]; base = fl(q["a"][:, :3]); a = q["a"][:, :3].copy()
            for _ in range(6): left = base + both - fl(a); v = np.where(a / 255 <= .04045, a / 255 / 12.92, ((a / 255 + .055) / 1.055) ** 2.4) * 2. ** np.clip(left, -1, 1); a = np.clip(np.where(v <= .0031308, v * 12.92, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - .055) * 255, 0, 255)
            q["h"] = h; on = np.abs(both).max(1) > .004; new_tex[m][q["r"][on], q["c"][on], :3] = a[on]; a[~on] = q["a"][~on, :3]; q["add"] = q["add"] + (base - fl(a))[:, None]
    for m in (0, 1):
        n = L[m].shape[1]; big = Image.open(src + "/" + FILES[m][1]).size[0]; z = big // n; new = L[m].copy(); put = np.zeros((n, n), bool)
        R, Q, V = [np.concatenate([S[m][sg][k] for sg in (-1, 1)]) for k in ("r", "c", "add")]; key = (R // z) * n + Q // z; cnt = np.bincount(key, minlength=n * n); hit = np.flatnonzero(cnt)
        for k in range(len(yaws)):
            v = np.stack([np.bincount(key, V[:, k, c], minlength=n * n)[hit] / cnt[hit] for c in range(3)], 1); new[k][hit // n, hit % n] += v * 127 / k2[m]
        put[hit // n, hit % n] = True; _, s, T = part(gl, FILES[m][0]); every = np.zeros((n, n), bool); (r0, c0), _, _ = BP.texels(s["TEXCOORD_0"].astype(float), T, n); every[r0, c0] = True; g, at = nd.distance_transform_edt(~every, return_indices=True); pad = ~every & (g < 5) & put[tuple(at)]
        out = maps[m].copy().reshape(-1, n, n, maps[m].shape[2])
        for k in range(len(yaws)): new[k][pad] = new[k][at[0][pad], at[1][pad]]; out[k][..., :3] = np.clip(np.round(new[k]), 0, 255)
        Image.fromarray(out.reshape(maps[m].shape)).save(dst + "/" + FILES[m][2]); done = out[..., :3].astype(float)
        for sg in (-1, 1):                                                                                                                 # 지도는 한 칸이 1.5 mm라서 메시의 그림이 갈리는 자리에 가는 선이 남는다. 그 차이는 텍스처가 마저 맡는다
            q = S[m][sg]; w = np.array([.7, .25, .05, 0, 0]) if sg < 0 else np.array([0, 0, .05, .25, .7]); a = new_tex[m][q["r"], q["c"], :3].copy(); on = (np.abs(q["goal"] - tone(q, L[m], K, yaws, k2[m])).max((1, 2)) > .004) & (q["h"] > .01); a0 = a.copy()
            for _ in range(5): left = np.einsum("k,nkc->nc", w, q["goal"] - tone(dict(q, a=a), done, K, yaws, k2[m])) * q["h"][:, None]; v = np.where(a / 255 <= .04045, a / 255 / 12.92, ((a / 255 + .055) / 1.055) ** 2.4) * 2. ** np.clip(left, -1, 1); a = np.clip(np.where(v <= .0031308, v * 12.92, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - .055) * 255, 0, 255)
            new_tex[m][q["r"][on], q["c"][on], :3] = a[on]
        print(FILES[m][2], "바뀐 화소", int((out.reshape(maps[m].shape) != maps[m]).any(-1).sum()))
    for m in (0, 1):
        t, v = tex[m], new_tex[m]; n = len(t); _, s, T = part(gl, FILES[m][0]); every = np.zeros((n, n), bool); (r0, c0), _, _ = BP.texels(s["TEXCOORD_0"].astype(float), T, n); every[r0, c0] = True; g, at = nd.distance_transform_edt(~every, return_indices=True); put = (np.abs(v - t) > .5).any(-1); pad = ~every & (g < 7) & put[tuple(at)]; v[pad, :3] = v[at[0][pad], at[1][pad], :3]; Image.fromarray(np.clip(np.round(v), 0, 255).astype(np.uint8)).save(dst + "/" + FILES[m][1]); print(FILES[m][1], "바뀐 화소", int(put.sum()))


if __name__ == "__main__": main(*sys.argv[1:5])
