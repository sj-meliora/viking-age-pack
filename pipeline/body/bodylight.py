"""bodylight.py: 원본에서 몸에 드는 빛을 법선의 함수로 재서, 몸의 텍스처 자리에 각도별 빛의 지도로 적는다

    MODELS=<폴더> python3 pipeline/body/bodylight.py <설정.json> <작업 폴더> <glb> <고른 빛 폴더>[,<낮의 폴더>] <목의 지도.png> <나갈 지도.png> [입혀 찍은 지도의 .json] [same]

원본은 어느 각도에서나 화면의 오른쪽 위에서 빛이 든다. 화면의 왼쪽을 향한 살(60도)은 정면을 향한 살보다 1.0~1.3단(2의 거듭제곱) 어둡고, 그래서 팔과 어깨가 둥글어 보인다. 게임의 살은 그 차이가 0.1~0.3단뿐이라
납작해 보였다(12-29에 잼). 이 빛은 카메라에 붙어 있어서 텍스처에 새기면 다른 각도에서 띠가 된다. 얼굴과 목은 이미 보는 각도마다 배율을 곱하는 지도(turn.gdshaderinc)를 쓰므로, 같은 지도를 몸 전체로 넓힌다. 게임의 코드는 바꾸지 않는다.
  1. 앞과 왼쪽 옆의 원본을 같은 칸의 게임 그림과 견줘, 밝기의 비를 카메라에서 본 법선의 2차식으로 맞춘다(색마다). 법선으로 설명되지 않는 그늘(겨드랑이, 팔이 드리운 그늘)은 들어가지 않는다.
  2. 다섯 층(-78, -42, 0, 42, 78도)마다 살의 법선을 그 카메라로 돌려 식의 값을 적는다. 사이의 각도는 앞과 옆의 식을 이어서 쓰고, 오른쪽은 왼쪽을 뒤집는다. 식으로 적으므로 이음매나 얼룩이 생기지 않는다.
     우리가 더한 굴곡(쇄골, 견갑골)도 법선이 다르므로 이 빛을 받아 드러난다.
  2-1. 팔은 식을 따로 더한다. 몸통이 빛을 가려서, 같은 방향을 향한 살이라도 오른팔의 안쪽은 0.3~0.6단 어둡고 왼팔의 안쪽은 0.3단 밝다(12-29에 잼). 재지 못한 방향(가슴 밑처럼 아래를 향한 살)은 잰 범위의 끝 값을 쓴다. 식을 늘려 쓰면 가슴 밑이 붉은 띠가 되었다.
  2-2. 낮의 폴더도 주면 고른 빛과 낮의 가운데에 맞춘다. 고른 빛에만 맞추면 낮에는 왼팔의 안쪽이 0.4단 어둡고 오른팔의 안쪽이 0.4단 밝게 남았다.
  3. 목은 원래의 지도(neckturn.py)를 그대로 두고, 목의 축에서 멀어지면 서서히 몸의 빛으로 넘어간다.
찍은 모델에 이 스크립트가 만든 지도를 이미 입혔으면 그 지도의 .json을 마지막에 준다. 찍은 그림에는 이미 옮긴 빛이 들어 있어서, 남은 차이만 재면 지도가 약해진다. 화소마다 옮긴 빛을 더해 전체의 빛으로 되돌린 뒤에 맞춘다(12-29).
마지막에 same을 적으면 다시 재지 않고 .json의 식을 새 메시의 법선에 다시 적기만 한다. 지도는 살의 법선으로 만들므로, 메시의 모양을 고친 뒤에는 반드시 다시 적어야 한다. 가슴 밑의 홈을 메운 뒤에 다시 적지 않아서, 평평해진 살에 옛 그늘이 초승달로 남았다(12-29).
나가는 파일: 지도와, 식의 계수를 적은 같은 이름의 .json(bodyscore.py가 더한 굴곡의 명암을 셈할 때 쓴다).
설정의 body_light: strength 옮기는 몫, limit [어둡게, 밝게] 한도(2의 거듭제곱), tint 빛깔(rgb와 밝기의 차이)의 한도, back 켜면 뒤에서 본 층을 여섯째로 더한다(게임의 turn.gdshaderinc가 여섯 층을 읽을 때에만 켠다), size 한 층의 크기, side 카메라를 이보다 비스듬히 보는 살은 이 값으로 본다(법선의 앞쪽 성분), neck [안, 밖] 목의 축에서 이 거리(m) 안은 목의 지도만, 밖은 몸의 빛만 쓴다.
"""
import json, os, sys
import cv2
import numpy as np
from PIL import Image
from scipy import ndimage as nd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bodyscore as B
import common as C
import judge as J
import views as VW

basis = lambda n: np.stack([np.ones(n.shape[:-1]), n[..., 0], n[..., 1], n[..., 0] ** 2, n[..., 1] ** 2, n[..., 0] * n[..., 1]], -1)
FLIP = np.array([1, -1, 1, 1, 1, -1.])[:, None]                                    # 좌우를 뒤집은 식
Y = np.array([.2126, .7152, .0722]); bend = lambda x: np.stack([np.ones(np.shape(x)), x, np.asarray(x) ** 2], -1)       # 팔은 기둥이라 가로 방향의 2차식으로 충분하다


def field(n, c, L, arm=0.0):
    """카메라에서 본 법선 → 옮길 빛(2의 거듭제곱, rgb). c: at_yaw가 준 식. arm: 팔의 몫(점마다 -1 오른팔 ~ 1 왼팔). 잰 범위 밖을 향한 살은 범위의 끝으로 보고, 빛깔의 차이는 tint 안으로 줄인다"""
    n = n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9); xy = n[..., :2]; r = np.linalg.norm(xy, axis=-1, keepdims=True); most = np.sqrt(1 - L["side"] ** 2); xy = np.where((r > most) | (n[..., 2:] < 0), xy / np.maximum(r, 1e-6) * most, xy)
    c = c if isinstance(c, dict) else {"c": c}; xy = np.clip(xy, *c["reach"]) if "reach" in c else xy; v = basis(np.concatenate([xy, xy[..., :1]], -1)) @ c["c"]
    if "arms" in c: a = np.asarray(arm, float)[..., None] * np.ones(v.shape[:-1] + (1,)); v = v + sum(np.clip(a * k, 0, 1) * (bend(xy[..., 0]) @ q) for k, q in zip((1, -1), c["arms"]))
    if "tint" in L: y = (v @ Y)[..., None]; d = v - y; v = y + L["tint"] * np.tanh(d / L["tint"])
    v = v * L["strength"] * c.get("k", 1.0); lo, hi = L["limit"]; v = np.where(v < 0, lo * np.tanh(v / lo), hi * np.tanh(v / hi)); return v


def at_yaw(coef, yaw):
    """보는 각도의 식. 앞과 왼쪽 옆의 식을 잇고, 오른쪽은 왼쪽을 뒤집는다. 뒤의 식(back)이 있으면 옆에서 뒤로 잇고, 없으면 게임의 셰이더처럼 105도에서 150도 사이에 0으로 줄인다"""
    if abs(yaw) > 90:
        s = at_yaw({k: v for k, v in coef.items() if k != "back"}, 90 if yaw > 0 else -90); t = abs(yaw) / 90 - 1
        if "back" not in coef: u = min(max((abs(yaw) - 105) / 45, 0), 1); return dict(s, k=1 - u * u * (3 - 2 * u))
        b = {"c": np.array(coef["back"]), "reach": np.array(coef["reach"]["back"]), "arms": [np.array(q) for q in coef["arms"]["back"]]}; return {"c": s["c"] * (1 - t) + b["c"] * t, "reach": s["reach"] * (1 - t) + b["reach"] * t, "arms": [i * (1 - t) + j * t for i, j in zip(s["arms"], b["arms"])]}
    t = min(abs(yaw) / 90, 1); g = lambda k: np.array(coef[k]); mix = lambda a, b: a * (1 - t) + b * t; out = {"c": mix(g("front"), g("left") if yaw >= 0 else g("left") * FLIP)}
    if "reach" in coef: a, b = [np.array(coef["reach"][k]) for k in ("front", "left")]; b = b if yaw >= 0 else np.array([[-b[1][0], b[0][1]], [-b[0][0], b[1][1]]]); out["reach"] = mix(a, b)
    if "arms" in coef:                                                             # 옆에서는 가까운 팔만 쟀다. 먼 팔은 앞에서 잰 값을 그대로 쓴다
        L, R = [np.array(q) for q in coef["arms"]["front"]]; N = np.array(coef["arms"]["left"]); out["arms"] = [mix(L, N), R] if yaw >= 0 else [L, mix(R, N * np.array([1, -1, 1.])[:, None])]
    return out


def lsq(x, y, ridge=0.0):
    w = np.ones(len(y))
    for _ in range(6): c = np.linalg.solve((x * w[:, None]).T @ (x * w[:, None]) + ridge * len(y) * np.eye(x.shape[1]), (x * w[:, None] ** 2).T @ y); e = np.abs((y - x @ c).mean(1)); w = 1 / np.sqrt(np.maximum(e / .15, 1))             # 겨드랑이와 가려진 곳처럼 식에서 먼 화소는 몫을 줄인다
    return c, e


def fit(A, ok, G, mm, worn, yaw, day=None):
    """몸 전체의 식과, 팔마다 남은 차이의 식. worn: 찍은 모델이 입은 빛(없으면 None). 찍은 그림에 이미 든 빛을 화소마다 되돌려 더한다. day: 낮의 그림. 고른 빛에서 잰 차이와 낮에 잰 차이의 가운데를 쓴다(다리는 낮에 풀이 가려서 고른 빛만 쓴다)"""
    lum = [np.log2(np.maximum(np.stack([nd.gaussian_filter(B.lin(x[..., i] / 255.) * ok, 2 * mm) for i in range(3)], -1) / np.maximum(nd.gaussian_filter(ok.astype(float), 2 * mm), 1e-3)[..., None], 2e-3)) for x in (A, G.flat) + (() if day is None else (day,))]
    if day is not None: gap = [np.where(ok[..., None], lum[0] - q, 0) for q in lum[1:]]; gap = [q - np.median(q[ok], 0).mean() for q in gap]; leg = (G.real == B.LEG)[..., None]; lum = [np.where(leg, gap[0], (gap[0] + gap[1]) / 2), 0 * lum[1]]
    n = G.n[ok].astype(float); y = (lum[0] - lum[1])[ok]; limb = np.isin(G.real, B.ARM + [1])[ok]; col = np.nonzero(ok)[1]; mid = np.median(np.nonzero(G.body)[1]); a = np.where(limb, np.where((col > mid) == (yaw == 0), 1, -1) if yaw != 90 else 1, 0)       # 앞 그림에서는 화면의 오른쪽, 뒤 그림에서는 왼쪽이 인물의 왼팔이다
    if worn: y = y + field(n, at_yaw(worn, yaw), worn["light"], a)
    x = basis(n); c, _ = lsq(x, y); c[0] -= (x @ c).mean(0); reach = np.percentile(n[:, :2], (1, 99), axis=0); rest = y - y.mean(0) - x @ c; arms = []
    for k in (1, -1) if yaw != 90 else (1,): q = a == k; arms.append(lsq(bend(np.clip(n[q, 0], *reach[:, 0])), rest[q], .02)[0])
    e = np.abs((rest - sum((a == k)[:, None] * (bend(np.clip(n[:, 0], *reach[:, 0])) @ q) for k, q in zip((1, -1), arms))).mean(1)); return c, reach, arms if yaw != 90 else arms[0], np.abs(rest.mean(1)), e


def main(cfg_path, work, glb, studio, neck_map, out, worn=None, same=None):
    import bodypaint as BP
    cfg = C.config(cfg_path); L = cfg["body_light"]; studio, _, noon = studio.partition(","); gl = J.Glb(glb); rise = VW.rise_of(glb); plain = B.plain_of(work, gl); pics = {k: (v[0], B.holes_open(v[0], v[1], v[3][0])) + v[2:] for k, v in VW.pictures(cfg, work, "down").items()}; coef = {"reach": {}, "arms": {}}; worn = json.load(open(worn)) if worn else None
    if same: L = worn["light"]; coef = {k: {a: np.array(b) for a, b in v.items()} if isinstance(v, dict) else np.array(v) for k, v in worn.items() if k in ("front", "left", "back", "reach", "arms")}; base = B.Game(gl, os.path.join(studio, "noon-b0.png"), plain)
    for shot, view in (("b0", "front"), ("b90", "left")) + ((("b180", "back"),) if L.get("back") else ()) if not same else ():
        G = B.Game(gl, os.path.join(studio, "noon-%s.png" % shot), plain); G.ground = np.array(G.d["camera"]).reshape(3, 4)[1, 3] - json.load(open(os.path.join(studio, "cams.json")))[shot]["feet"][2]
        A, bodyA, hairA, mm = B.original(cfg, pics, work, view, G, rise); dx = B.sway(bodyA, hairA, G.body, G.hair, mm); A, bodyA, hairA = [np.roll(a, dx, 1) for a in (A, bodyA, hairA)]
        ok = nd.binary_erosion(bodyA & G.body, iterations=max(2, int(4 * mm))) & ~nd.binary_dilation(hairA | G.hair | B.suit(A) | B.suit(G.im), iterations=max(2, int(6 * mm))) & (G.real > 0) & (G.real < 98)
        yaw = {"front": 0, "left": 90, "back": 180}[view]; coef[view], coef["reach"][view], coef["arms"][view], e0, e = fit(A, ok, G, mm, worn, yaw, np.asarray(Image.open(os.path.join(noon, "noon-%s.png" % shot)).convert("RGB")) if noon else None); g = lambda *n: float(field(np.array(n, float), {"c": coef[view], "reach": coef["reach"][view]}, dict(L, strength=1.0, limit=[-9, 9])) @ Y)
        print(view, "원본/게임의 빛: 정면 %+.2f 왼쪽 60도 %+.2f 오른쪽 60도 %+.2f 위 %+.2f 아래 %+.2f, 식에서 벗어난 정도 %.3f, 팔을 따로 맞추면 %.3f" % (g(0, 0, 1), g(-.87, 0, .5), g(.87, 0, .5), g(0, .87, .5), g(0, -.87, .5), e0.mean(), e.mean()))
        for k, c in zip(("왼팔", "오른팔") if yaw != 90 else ("왼팔",), coef["arms"][view] if yaw != 90 else [coef["arms"][view]]): print("   %s의 남은 차이: 화면 왼쪽을 향한 살 %+.2f, 정면 %+.2f, 화면 오른쪽을 향한 살 %+.2f" % (k, *(bend(np.array([-.8, 0, .8])) @ c @ Y)))
        if view == "front": base = G
    p = next(p for p in gl.prims if p["name"] == "limb"); prim = next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb"); uv = J.HD.accessor(gl.g, gl.b, prim["attributes"]["TEXCOORD_0"]).astype(float); size = L["size"]
    X = base.X["limb"]; t = p["tri"]; key = np.unique(np.round(p["pos"] * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel(); fn = np.cross(X[t[:, 1]] - X[t[:, 0]], X[t[:, 2]] - X[t[:, 0]]); vn = np.zeros((key.max() + 1, 3)); [np.add.at(vn, key[t[:, i]], fn) for i in range(3)]; vn = vn[key]
    (r, c), k, w = BP.texels(uv, t, size); idx = {n: i for i, n in enumerate(gl.jname)}; neck, head = [np.linalg.inv(gl.ibm[idx[n]])[:3, 3] for n in ("neck", "head")]; u = np.clip((p["pos"] - neck) @ (head - neck) / ((head - neck) @ (head - neck)), 0, 1); lo, hi = L["neck"]
    f = np.clip((hi - np.linalg.norm(p["pos"] - neck - u[:, None] * (head - neck), axis=1)) / (hi - lo), 0, 1); f = f * f * (3 - 2 * f)                 # 목의 축에서 먼 정도. 전에는 목의 지도가 어깨 위까지 번져서 톱니 같은 선으로 끊겼다
    share = lambda sd: sum((p["w"] * (p["j"] == idx[n])).sum(1) for n in gl.jname if n.endswith(sd) and n.startswith(("upper_arm", "forearm", "hand", "thumb", "index", "middle", "ring", "little", "pinky"))) / p["w"].sum(1); arm = share(".L") - share(".R")
    old = np.asarray(Image.open(neck_map).convert("RGB")).astype(float); s0 = old.shape[1]; layers = []; look = cfg["neck_turn"]["range"]; yaws = [-L["at"][1], -L["at"][0], 0, L["at"][0], L["at"][1]] + ([180] if L.get("back") else [])
    for i, yaw in enumerate(yaws):
        a = np.radians(yaw); R = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]]); cam = R @ base.c[:, :3]; v = field(vn @ cam, at_yaw(coef, yaw), L, arm); m = np.zeros((size, size, 3)); f2 = np.zeros((size, size)); on = np.zeros((size, size), bool)
        m[r, c] = np.einsum("nk,nkd->nd", w, v[t[k]]); f2[r, c] = np.einsum("nk,nk->n", w, f[t[k]]); on[r, c] = True; j = nd.distance_transform_edt(~on, return_indices=True)[1]; m, f2 = m[j[0], j[1]], f2[j[0], j[1]]
        n0 = cv2.resize(old[i * s0:(i + 1) * s0].astype(np.float32), (size, size), interpolation=cv2.INTER_LINEAR) if i < 5 else np.full((size, size, 3), 128.0); layers.append((n0 - 128) * f2[..., None] + m / look * 127 * (1 - f2)[..., None])
    im = np.clip(np.round(np.concatenate(layers) + 128), 1, 255).astype(np.uint8); Image.fromarray(im).save(out)
    json.dump({"note": "bodylight.py가 잰 식의 계수. basis: 1, x, y, x*x, y*y, x*y (카메라에서 본 법선, 줄은 rgb)", "light": L, **json.loads(json.dumps({k: coef[k] for k in ("front", "left", "back", "reach", "arms") if k in coef}, default=lambda a: a.tolist()))}, open(os.path.splitext(out)[0] + ".json", "w"), ensure_ascii=False, indent=1); print("나간 파일", out, im.shape)


if __name__ == "__main__": main(*sys.argv[1:9])
