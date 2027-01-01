"""facelock.py: 승인된 얼굴을 잠근다. 허락한 자리 밖에서 얼굴이 바뀐 판이면 멈춘다

    python3 pipeline/body/facelock.py <설정.json> <승인된 폴더> <새 폴더> [나갈 그림.png]
    python3 pipeline/body/facelock.py --mend <설정.json> <승인된 폴더> <새 폴더>
    python3 pipeline/body/facelock.py --shots <설정.json> <새 glb> <승인된 판을 찍은 폴더> <새 판을 찍은 폴더> <나갈 그림.png> <보기> ...

한 곳을 고치는 스크립트가 다른 곳까지 건드려서, 맞춰 놓은 얼굴이 여러 번 뭉개졌다(사용자, 12-31: "왜 기껏 잡아놓은 얼굴이 뭉개지는거냐 또"). 그래서 얼굴에 관한 것을 모두 견준다.
  - 얼굴의 메시(재질 skin과 lash의 점, 법선, 텍스처의 자리, 가중치): 허락한 자리 밖에서 하나라도 다르면 멈춘다.
  - 두 모델 파일(수영복 차림, 옷 입은 모델)의 자료가 형식에 맞지 않으면 멈춘다. 옷 입은 모델은 뼈의 무게를 정수로 담아서, 실수로 쓰면 게임에서 얼굴이 터진다(12-31 오후).
  - 살 텍스처(윤기의 칸까지)와 살의 각도별 빛 지도: 얼굴의 메시가 쓰는 화소 가운데 허락한 자리 밖이 바뀌었으면 멈춘다.
--mend: 새 폴더의 텍스처와 빛 지도에서, 허락한 자리 밖의 얼굴을 승인된 화소로 되돌려 저장한다. 여러 번 고치는 동안 가장자리로 조금씩 번진 것을 없앤다. 메시가 바뀌었으면 되돌리지 않고 멈춘다.
--shots: 눈높이에서 찍은 두 그림(cams/lady.json이나 lady-under.json의 s90 등)의 얼굴을 화소마다 견준다. 파일에서는 허락한 자리만 바뀌었어도 눈높이의 화면이 달라질 수 있기 때문이다(턱 밑을 고르다가 턱선이 밝아졌다). 얼굴에서 pixel(255단계)보다 다른 화소의 비율이 share를 넘으면 멈춘다. 허락한 귀의 자리는 뺀다. 턱의 밑면(underchin.py가 고친 그림을 쓰는 자리)은 따로 재서, 평균 색이 tone(255단계)보다 달라졌으면 멈춘다. 얼룩은 지우되 턱의 밝기는 지키기 위해서다. 그림에는 얼굴에서 바뀐 화소를 빨강, 턱의 밑면에서 바뀐 화소를 노랑으로 칠한다.
설정 face_lock.allow: {"under_chin": true} 턱의 밑면(under_chin.roof와 flat), {"ear_right": true} 오른쪽 귀(ear_video의 옛 칸 uv에서 reach화소 안의 점과 면, 새 칸, 그리고 hollow). {"ears": true} 두 귀와 귀의 바로 뒤, {"lobe_tuck": true} lobetuck.py가 목 안으로 들이는 귓불 밑의 자락(점과 법선), {"chin_edge": true} 턱 밑의 아래 가장자리(2 mm까지), {"side_eye": true} 윗눈꺼풀 둘레의 빛 지도와 속눈썹의 면, {"jaw_line": true} 목과 맞닿은 선에서 jaw_tone.face의 거리 안(빛 지도)과 chin_seam.open의 거리 안(가림 값). chin_seam을 썼으면 턱 밑면의 법선과 가림 값도 허락한다. edge는 허락한 자리의 가장자리로 보는 폭(m). 값은 Claude가 정했다(12-31)
"""
import os, sys
import cv2, numpy as np
from PIL import Image
from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, bodypaint as BP, bodyscore as B, underchin as U


def sound(path):
    """모델 파일의 자료가 형식에 맞는지: 자료의 길이와 뼈의 무게의 합. 어긋나면 게임에서 메시가 터진다"""
    gl = J.Glb(path); size = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}; n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}; bad = []
    for i, a in enumerate(gl.g["accessors"]):
        v = gl.g["bufferViews"][a["bufferView"]]
        if "byteStride" not in v and not a.get("byteOffset") and v["byteLength"] != a["count"] * n[a["type"]] * size[a["componentType"]]: bad.append("자료 %d의 길이" % i)
    for m in gl.g["meshes"]:
        for q in m["primitives"]:
            if "WEIGHTS_0" in q["attributes"]: w = sum(J.HD.accessor(gl.g, gl.b, q["attributes"][k]).astype(float).sum(1) for k in q["attributes"] if k.startswith("WEIGHTS")); np.abs(w - 1).max() > .02 and bad.append("재질 %s의 뼈 무게" % gl.g["materials"][q["material"]]["name"])
    return bad


def parts(folder):
    gl = J.Glb(folder + "/lady-swim.glb"); o = {}
    for m in gl.g["meshes"]:
        for q in m["primitives"]:
            n = gl.g["materials"][q["material"]]["name"]
            if n in ("skin", "lash"): o[n] = dict({k: J.HD.accessor(gl.g, gl.b, i) for k, i in q["attributes"].items()}, tri=J.HD.accessor(gl.g, gl.b, q["indices"]).reshape(-1, 3).astype(int))
    return o


def ears(P, c):
    """두 귀와 귀의 바로 뒤(ear_rim이 고치는 자리)"""
    o = np.zeros(len(P), bool)
    for a in c["ear_rim"]["at"]: d = P * 1000 - np.array(a, float); o |= (np.abs(d[:, 1]) < 42) & (d[:, 2] > -48) & (d[:, 2] < 22) & (P[:, 0] * np.sign(a[0]) > .044)
    return o


def flap(P, c):
    """귓불 밑에서 목 안으로 들이는 자락(lobetuck.py가 점을 옮길 수 있는 상자). 가장자리의 법선까지 1 mm 넓게 본다"""
    o = c["lobe_tuck"]; return np.any([(np.abs(P - np.array(o["at"]) * [sg, 1, 1]) < np.array(o["size"]) + .001).all(1) for sg in (1, -1)], axis=0)


def jaw(glb, P, reach):
    """얼굴의 메시가 목에 맞닿는 선에서 reach mm 안. 뺨 쪽으로는 이만큼만 바뀔 수 있다"""
    import chinseam as S
    from scipy.spatial import cKDTree
    gl = J.Glb(glb); _, l, T = S.part(gl, "limb"); _, s, F = S.part(gl, "skin"); X, L = s["POSITION"].astype(float), l["POSITION"].astype(float); T = T[(L[T][:, :, 1].max(1) > 1.4) & (L[T][:, :, 1].min(1) < 1.58) & (np.abs(L[T][:, :, 0]).max(1) < .1)]; a, b = np.meshgrid(np.arange(7), np.arange(7)); m = a + b <= 6; w = np.stack([a[m], b[m], 6 - a[m] - b[m]], 1) / 6; G = np.einsum("wk,tkc->twc", w, L[T]).reshape(-1, 3)
    k = F[(X[F][:, :, 1].min(1) < 1.57) & (X[F][:, :, 2].max(1) > -.08)]; Y = np.einsum("wk,tkc->twc", w, X[k]).reshape(-1, 3); Y = Y[cKDTree(G).query(Y)[0] < .0016]; return cKDTree(Y).query(P)[0] * 1000 < reach


def chin_edge(P):
    """턱의 밑에서 목으로 넘어가는 얼굴의 아래 가장자리(earseam.py가 벌어진 틈을 메우며 옮기는 자리)"""
    return (P[:, 1] < 1.468) & (P[:, 2] > .055) & (np.abs(P[:, 0]) < .05)


def lids(P):
    """두 눈의 윗눈꺼풀 둘레(sideeye.py와 lidmatch.py가 고치는 자리)"""
    return (P[:, 1] > 1.532) & (P[:, 1] < 1.566) & (P[:, 2] > .085) & (np.abs(P[:, 0]) > .012) & (np.abs(P[:, 0]) < .056)


def main(cfg_path, old, new, out=None, mend=False):
    c = C.config(cfg_path); L = c["face_lock"]; A, E = parts(old), parts(new); bad = []
    for f in ("lady-swim.glb", "lady-day.glb"):
        if os.path.exists(new + "/" + f): e = sound(new + "/" + f); print("%s의 자료: %s" % (f, ", ".join(e) or "형식에 맞음")); bad += ["%s의 %s" % (f, x) for x in e]
    s = A["skin"]; uv = s["TEXCOORD_0"].astype(float); P0, N0 = s["POSITION"].astype(float), s["NORMAL"].astype(float); show = None; free = {k: np.zeros(len(P0), bool) for k in s}; v = c.get("ear_video") if L["allow"].get("ear_right") else None; near = lambda x, y, k=1.: np.hypot(x - v["uv"][0] * k, y - v["uv"][1] * k)          # free: 바뀌어도 되는 점
    if v: ear = near(uv[:, 0] * 2048, uv[:, 1] * 2048) < v.get("reach", 192); [free[k].__setitem__(ear, True) for k in ("POSITION", "NORMAL")]
    if L["allow"].get("under_chin") and "chin_seam" in c: u = U.below(P0, c["under_chin"], .012) > 0; free["NORMAL"] |= u; free["COLOR_0"] |= u
    if L["allow"].get("ears"): m_ = ears(P0, c); [free[k].__setitem__(m_, True) for k in ("POSITION", "NORMAL", "COLOR_0")]
    if L["allow"].get("lobe_tuck"): m_ = flap(P0, c); [free[k].__setitem__(m_, True) for k in ("POSITION", "NORMAL")]
    if L["allow"].get("jaw_line") and "open" in c["chin_seam"]: free["COLOR_0"] |= jaw(old + "/lady-swim.glb", P0, c["chin_seam"]["open"][1] + 3)
    if L["allow"].get("chin_edge"):
        m_ = chin_edge(P0); d_ = np.abs(E["skin"]["POSITION"][:len(P0)].astype(float) - P0).max(1)[m_].max(initial=0); free["POSITION"] |= m_; free["NORMAL"] |= m_
        if d_ > .002: bad.append("턱 밑의 가장자리가 %.1f mm 옮겨짐" % (d_ * 1000))
    if L["allow"].get("jaw_slope"):                                                                          # 귀 밑의 벽을 비탈로 편 자리(jawslope.py): 그 상자 안에서 most mm까지만
        q = c["jaw_slope"]; B_, f_ = np.array(q["box"]), q["edge"]; X_ = np.abs(P0 * [1, 0, 0]) + P0 * [0, 1, 1]; m_ = ((X_ > B_[:, 0] - f_) & (X_ < B_[:, 1] + f_)).all(1); d_ = np.linalg.norm(E["skin"]["POSITION"][:len(P0)].astype(float) - P0, axis=1)[m_].max(initial=0); free["POSITION"] |= m_; free["NORMAL"] |= m_
        if d_ > q["most"] / 1000 + .002: bad.append("귀 밑의 비탈이 %.1f mm 옮겨짐" % (d_ * 1000))
    lash = L["allow"].get("side_eye") and len(A["lash"]["POSITION"]) < len(E["lash"]["POSITION"])          # 속눈썹의 면을 더한 판: 더한 점이 모두 눈의 둘레에 있으면 된다
    if lash: print("메시 lash: 점 %d → %d개" % (len(A["lash"]["POSITION"]), len(E["lash"]["POSITION"]))); lids(E["lash"]["POSITION"].astype(float)).all() or bad.append("메시 lash가 눈 밖으로 나감")
    for n in A:
        if n == "lash" and lash: continue
        for k in A[n]:
            a, b = A[n][k].astype(float), E[n][k].astype(float); m = n == "skin" and k != "tri" and len(b) >= len(a)
            if m and v: b = b[:len(a)]          # 뒤에 더한 점은 새 귀의 것이다. 어느 면이 옮겨 갔는지는 tri에서 본다
            if n == "skin" and k == "tri" and v and a.shape == b.shape:
                w = (a != b).any(1); t = b[w]; moved = E["skin"]["POSITION"][t.astype(int)] if len(t) else np.zeros((0, 3, 3)); ok = (t >= len(P0)).all() and ear[a[w].astype(int)].all() and (len(t) == 0 or np.abs(moved - E["skin"]["POSITION"][a[w].astype(int)]).max() < 1e-5)
                if not ok: bad.append("메시 skin의 면")
                continue
            if a.shape != b.shape: bad.append("메시 %s의 %s(개수)" % (n, k)); continue
            x = np.abs(a - b).reshape(len(a), -1).max(1); d = x > 1e-5; w = d & ~free[k] & (x > {"NORMAL": .03, "COLOR_0": 3 / 255 * max(1, a.max() > 1.5 and 255)}.get(k, 0)) if m else d          # 허락한 자리와 이웃한 점의 법선은 1.7도 안에서 따라 돈다
            if d.any(): print("메시 %s의 %s: 바뀐 점 %d개, 그 가운데 허락한 자리 밖 %d개" % (n, k, d.sum(), w.sum()))
            if w.any(): bad.append("메시 %s의 %s" % (n, k))
    for f, layers in (("lady-skin.png", 1), ("lady-turn-skin.png", 0)):
        a, b = [np.asarray(Image.open(d + "/" + f)).astype(int) for d in (old, new)]
        if a.shape != b.shape: bad.append("%s의 칸 %s → %s" % (f, a.shape, b.shape)); continue
        n = a.shape[1]; k = len(a) // n; d = np.abs(a - b).reshape(k, n, n, -1).max(3); (r, q), t, w = BP.texels(uv, s["tri"], n); t = s["tri"][t]; P = (P0[t] * w[..., None]).sum(1); nn = (N0[t] * w[..., None]).sum(1); nn /= np.linalg.norm(nn, axis=1, keepdims=True); ok = np.zeros(len(P), bool)
        if L["allow"].get("under_chin"): o = c["under_chin"]; ok |= (U.below(P, o, L["edge"]) > 0) & (U.facing(P, nn, o) > L["down"])
        if v:
            k_ = n / 2048; ok |= near(q, r, k_) < v.get("reach", 192) * k_ + 1
            for h in v["hollow"]: ok |= (q >= h[0] * k_ - 1) & (q <= h[1] * k_ + 1) & (r >= h[2] * k_ - 1) & (r <= h[3] * k_ + 1)
        if L["allow"].get("ears"): ok |= ears(P, c)
        if L["allow"].get("side_eye") and not layers: ok |= lids(P)
        if L["allow"].get("jaw_line") and not layers: ok |= jaw(old + "/lady-swim.glb", P, c["jaw_tone"]["face"][1] + 3)
        if L["allow"].get("jaw_meld") and layers: ok |= jaw(old + "/lady-swim.glb", P, c["jaw_meld"]["free"] + .5) & (np.abs(nn[:, 0]) > .25)          # 옆에서 본 턱선의 곁(jawmeld.py)
        hit = d[:, r, q] > L["least"]; wrong = hit & ~ok; print("%s: 바뀐 화소 %d개, 그 가운데 허락한 자리 밖 %d개(가장 크게 %d/255)" % (f, hit.any(0).sum(), wrong.any(0).sum(), d[:, r, q][wrong].max(initial=0)))
        if mend and wrong.any():
            raw = np.asarray(Image.open(new + "/" + f)).copy(); was = np.asarray(Image.open(old + "/" + f)); w = wrong.any(0)
            for i in range(k): raw[i * n + r[w], q[w]] = was[i * n + r[w], q[w]]
            Image.fromarray(raw).save(new + "/" + f); print("%s: 허락한 자리 밖 %d화소를 승인된 값으로 되돌림" % (f, w.sum()))
        elif wrong.any(0).sum() > L.get("few", 0): bad.append("%s의 허락하지 않은 화소 %d개" % (f, wrong.any(0).sum()))
        if out and layers: show = b[..., :3].astype(np.uint8).copy(); show[r[hit.any(0)], q[hit.any(0)]] = (60, 200, 90); show[r[wrong.any(0)], q[wrong.any(0)]] = (230, 40, 40)
    if out and show is not None: Image.fromarray(show).resize((1024, 1024)).save(out)
    if bad: sys.exit("얼굴이 바뀌었다. 이 판은 쓰지 않는다: " + ", ".join(bad))
    print("얼굴은 허락한 자리(%s) 밖에서 바뀌지 않았다" % ", ".join(k for k, v in L["allow"].items() if v))


def shots(cfg_path, glb, old, new, out, *views):
    c = C.config(cfg_path); L = c["face_lock"]; gl = J.Glb(glb); q = next(q for m in gl.g["meshes"] for q in m["primitives"] if gl.g["materials"][q["material"]]["name"] == "skin"); uv = J.HD.accessor(gl.g, gl.b, q["attributes"]["TEXCOORD_0"]).astype(float) * 2048; skin = next(p for p in gl.prims if p["name"] == "skin"); t = skin["tri"]; bad, tiles = [], []
    e = c["ear_video"]; ear = t[(np.hypot(uv[t, 0] - e["uv"][0], uv[t, 1] - e["uv"][1]) < e.get("reach", 192)).any(1) | (np.abs(uv[t] - e["at"]).max(2) < 200).any(1)]
    P = skin["pos"]; N = J.HD.accessor(gl.g, gl.b, q["attributes"]["NORMAL"]).astype(float); free = np.zeros(len(P))          # 턱의 밑면: 고친 그림을 쓰는 무게(underchin.keep과 같다)
    if L["allow"].get("under_chin") and "keep" in c["under_chin"]: u = c["under_chin"]; free = U.weights(P, U.facing(P, N, u), u["keep"]).sum(0) * (U.below(P, u, .013) > 0)
    if L["allow"].get("jaw_line"): free = np.maximum(free, jaw(glb, P, c["jaw_tone"]["face"][1] + 4))
    if L["allow"].get("ears"): ear = t[ears(P, c)[t].any(1)]
    for v in views:
        G = B.Game(gl, "%s/noon-%s.png" % (new, v)); a = np.asarray(Image.open("%s/noon-%s.png" % (old, v)).convert("RGB")).astype(float); m = np.zeros(G.real.shape, np.uint8); p = G.project(G.X["skin"])[0]
        if L["allow"].get("ear_right") or L["allow"].get("ears"): cv2.fillPoly(m, [np.round(x).astype(np.int32) for x in p[ear]], 1)
        chin = np.zeros(G.real.shape, np.uint8); low = t[free[t].max(1) > .02]; cv2.fillPoly(chin, [np.round(x).astype(np.int32) for x in p[low]], 1) if len(low) else None; chin = nd.binary_dilation(chin > 0, iterations=3)
        real = nd.binary_erosion(np.isin(G.real, (99, 101)), iterations=3) & ~nd.binary_dilation(m > 0, iterations=4); face = real & ~chin; chin &= real; D = np.stack([nd.gaussian_filter(G.im[..., k].astype(float) - a[..., k], 1.5) for k in range(3)], -1); d = np.abs(np.stack([nd.gaussian_filter(G.im[..., k].astype(float) - a[..., k], 1.5) for k in range(3)], -1)).max(-1); share = (d[face] > L["pixel"]).mean(); n = "%s: 얼굴의 화소 %d개, 평균 차이 %.2f, %d보다 다른 화소 %.2f%%, 가장 크게 %.0f" % (v, face.sum(), d[face].mean(), L["pixel"], share * 100, d[face].max()); print(n)
        if chin.any(): tone = np.abs(D[chin].mean(0)).max(); print("    턱의 밑면: 화소 %d개, 평균 색의 차이 %.1f, 가장 크게 %.0f" % (chin.sum(), tone, d[chin].max())); tone > L["tone"] and bad.append(v + "(턱의 밑면)")
        if share > L["share"]: bad.append(v)
        y, x = np.nonzero(face); b = (max(0, x.min() - 20), max(0, y.min() - 20), min(G.w, x.max() + 20), min(G.h, y.max() + 20)); g = G.im.copy(); w = face & (d > L["pixel"]); g[chin & (d > L["pixel"])] = (240, 190, 40); g[w] = (230, 40, 40); tiles.append(np.hstack([np.asarray(Image.fromarray(i).crop(b).resize((420, 420), Image.LANCZOS)) for i in (a.astype(np.uint8), G.im, g)]))
    Image.fromarray(np.vstack(tiles)).save(out)
    if bad: sys.exit("눈높이에서 본 얼굴이 바뀌었다. 이 판은 쓰지 않는다: " + ", ".join(bad))
    print("눈높이에서 본 얼굴은 바뀌지 않았다")


if __name__ == "__main__": shots(*sys.argv[2:]) if sys.argv[1] == "--shots" else main(*sys.argv[2:5], mend=True) if sys.argv[1] == "--mend" else main(*sys.argv[1:5])
