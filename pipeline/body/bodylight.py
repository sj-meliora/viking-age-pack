"""bodylight.py: 원본에서 몸에 드는 빛을 법선의 함수로 재서, 몸의 텍스처 자리에 각도별 빛의 지도로 적는다

    MODELS=<폴더> python3 pipeline/body/bodylight.py <설정.json> <작업 폴더> <glb> <고른 빛 폴더> <목의 지도.png> <나갈 지도.png> [입혀 찍은 지도의 .json]

원본은 어느 각도에서나 화면의 오른쪽 위에서 빛이 든다. 화면의 왼쪽을 향한 살(60도)은 정면을 향한 살보다 1.0~1.3단(2의 거듭제곱) 어둡고, 그래서 팔과 어깨가 둥글어 보인다. 게임의 살은 그 차이가 0.1~0.3단뿐이라
납작해 보였다(12-29에 잼). 이 빛은 카메라에 붙어 있어서 텍스처에 새기면 다른 각도에서 띠가 된다. 얼굴과 목은 이미 보는 각도마다 배율을 곱하는 지도(turn.gdshaderinc)를 쓰므로, 같은 지도를 몸 전체로 넓힌다. 게임의 코드는 바꾸지 않는다.
  1. 앞과 왼쪽 옆의 원본을 같은 칸의 게임 그림과 견줘, 밝기의 비를 카메라에서 본 법선의 2차식으로 맞춘다(색마다). 법선으로 설명되지 않는 그늘(겨드랑이, 팔이 드리운 그늘)은 들어가지 않는다.
  2. 다섯 층(-78, -42, 0, 42, 78도)마다 살의 법선을 그 카메라로 돌려 식의 값을 적는다. 사이의 각도는 앞과 옆의 식을 이어서 쓰고, 오른쪽은 왼쪽을 뒤집는다. 식으로 적으므로 이음매나 얼룩이 생기지 않는다.
     우리가 더한 굴곡(쇄골, 견갑골)도 법선이 다르므로 이 빛을 받아 드러난다.
  3. 목은 원래의 지도(neckturn.py)를 그대로 두고, 목의 축에서 멀어지면 서서히 몸의 빛으로 넘어간다.
찍은 모델에 이 스크립트가 만든 지도를 이미 입혔으면 그 지도의 .json을 마지막에 준다. 찍은 그림에는 이미 옮긴 빛이 들어 있어서, 남은 차이만 재면 지도가 약해진다. 옮긴 빛에 남은 차이를 더해 전체의 빛으로 되돌린다(12-29).
나가는 파일: 지도와, 식의 계수를 적은 같은 이름의 .json(bodyscore.py가 더한 굴곡의 명암을 셈할 때 쓴다).
설정의 body_light: strength 옮기는 몫, limit [어둡게, 밝게] 한도(2의 거듭제곱), size 한 층의 크기, side 카메라를 이보다 비스듬히 보는 살은 이 값으로 본다(법선의 앞쪽 성분), neck [안, 밖] 목의 축에서 이 거리(m) 안은 목의 지도만, 밖은 몸의 빛만 쓴다.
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


def field(n, c, L):
    """카메라에서 본 법선 → 옮길 빛(2의 거듭제곱, rgb)"""
    n = n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9); xy = n[..., :2]; r = np.linalg.norm(xy, axis=-1, keepdims=True); most = np.sqrt(1 - L["side"] ** 2); xy = np.where((r > most) | (n[..., 2:] < 0), xy / np.maximum(r, 1e-6) * most, xy)
    v = basis(np.concatenate([xy, xy[..., :1]], -1)) @ c * L["strength"]; lo, hi = L["limit"]; v = np.where(v < 0, lo * np.tanh(v / lo), hi * np.tanh(v / hi)); return v


def at_yaw(coef, yaw):
    t = min(abs(yaw) / 90, 1); front, left = np.array(coef["front"]), np.array(coef["left"]); return front * (1 - t) + (left if yaw >= 0 else left * FLIP) * t


def fit(A, ok, G, mm):
    lum = [np.log2(np.maximum(np.stack([nd.gaussian_filter(B.lin(x[..., i] / 255.) * ok, 2 * mm) for i in range(3)], -1) / np.maximum(nd.gaussian_filter(ok.astype(float), 2 * mm), 1e-3)[..., None], 2e-3)) for x in (A, G.flat)]
    x = basis(G.n[ok].astype(float)); y = (lum[0] - lum[1])[ok]; w = np.ones(len(y))
    for _ in range(6): c = np.linalg.lstsq(x * w[:, None], y * w[:, None], rcond=None)[0]; e = np.abs((y - x @ c).mean(1)); w = 1 / np.sqrt(np.maximum(e / .15, 1))             # 겨드랑이와 가려진 곳처럼 식에서 먼 화소는 몫을 줄인다
    c[0] -= (x @ c).mean(0); return c, e


def main(cfg_path, work, glb, studio, neck_map, out, worn=None):
    import bodypaint as BP
    cfg = C.config(cfg_path); L = cfg["body_light"]; gl = J.Glb(glb); rise = VW.rise_of(glb); plain = B.plain_of(work, gl); pics = {k: (v[0], B.holes_open(v[0], v[1], v[3][0])) + v[2:] for k, v in VW.pictures(cfg, work, "down").items()}; coef = {}
    for shot, view in (("b0", "front"), ("b90", "left")):
        G = B.Game(gl, os.path.join(studio, "noon-%s.png" % shot), plain); G.ground = np.array(G.d["camera"]).reshape(3, 4)[1, 3] - json.load(open(os.path.join(studio, "cams.json")))[shot]["feet"][2]
        A, bodyA, hairA, mm = B.original(cfg, pics, work, view, G, rise); dx = B.sway(bodyA, hairA, G.body, G.hair, mm); A, bodyA, hairA = [np.roll(a, dx, 1) for a in (A, bodyA, hairA)]
        ok = nd.binary_erosion(bodyA & G.body, iterations=max(2, int(4 * mm))) & ~nd.binary_dilation(hairA | G.hair | B.suit(A) | B.suit(G.im), iterations=max(2, int(6 * mm))) & (G.real > 0) & (G.real < 98)
        coef[view], e = fit(A, ok, G, mm)
        if worn: W = json.load(open(worn)); coef[view] = coef[view] + np.array(W[view]) * W["light"]["strength"]
        Y = [.2126, .7152, .0722]; g = lambda *n: float(field(np.array(n, float), coef[view], dict(L, strength=1.0, limit=[-9, 9])) @ Y)
        print(view, "원본/게임의 빛: 정면 %+.2f 왼쪽 60도 %+.2f 오른쪽 60도 %+.2f 위 %+.2f 아래 %+.2f, 식에서 벗어난 정도 %.2f" % (g(0, 0, 1), g(-.87, 0, .5), g(.87, 0, .5), g(0, .87, .5), g(0, -.87, .5), np.median(e)))
        if view == "front": base = G
    p = next(p for p in gl.prims if p["name"] == "limb"); prim = next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb"); uv = J.HD.accessor(gl.g, gl.b, prim["attributes"]["TEXCOORD_0"]).astype(float); size = L["size"]
    X = base.X["limb"]; t = p["tri"]; key = np.unique(np.round(p["pos"] * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel(); fn = np.cross(X[t[:, 1]] - X[t[:, 0]], X[t[:, 2]] - X[t[:, 0]]); vn = np.zeros((key.max() + 1, 3)); [np.add.at(vn, key[t[:, i]], fn) for i in range(3)]; vn = vn[key]
    (r, c), k, w = BP.texels(uv, t, size); idx = {n: i for i, n in enumerate(gl.jname)}; neck, head = [np.linalg.inv(gl.ibm[idx[n]])[:3, 3] for n in ("neck", "head")]; u = np.clip((p["pos"] - neck) @ (head - neck) / ((head - neck) @ (head - neck)), 0, 1); lo, hi = L["neck"]
    f = np.clip((hi - np.linalg.norm(p["pos"] - neck - u[:, None] * (head - neck), axis=1)) / (hi - lo), 0, 1); f = f * f * (3 - 2 * f)                 # 목의 축에서 먼 정도. 전에는 목의 지도가 어깨 위까지 번져서 톱니 같은 선으로 끊겼다
    old = np.asarray(Image.open(neck_map).convert("RGB")).astype(float); s0 = old.shape[1]; layers = []; look = cfg["neck_turn"]["range"]; yaws = [-L["at"][1], -L["at"][0], 0, L["at"][0], L["at"][1]]
    for i, yaw in enumerate(yaws):
        a = np.radians(yaw); R = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]]); cam = R @ base.c[:, :3]; v = field(vn @ cam, at_yaw(coef, yaw), L); m = np.zeros((size, size, 3)); f2 = np.zeros((size, size)); on = np.zeros((size, size), bool)
        m[r, c] = np.einsum("nk,nkd->nd", w, v[t[k]]); f2[r, c] = np.einsum("nk,nk->n", w, f[t[k]]); on[r, c] = True; j = nd.distance_transform_edt(~on, return_indices=True)[1]; m, f2 = m[j[0], j[1]], f2[j[0], j[1]]
        n0 = cv2.resize(old[i * s0:(i + 1) * s0].astype(np.float32), (size, size), interpolation=cv2.INTER_LINEAR); layers.append((n0 - 128) * f2[..., None] + m / look * 127 * (1 - f2)[..., None])
    im = np.clip(np.round(np.concatenate(layers) + 128), 1, 255).astype(np.uint8); Image.fromarray(im).save(out)
    json.dump({"note": "bodylight.py가 잰 식의 계수. basis: 1, x, y, x*x, y*y, x*y (카메라에서 본 법선, 줄은 rgb)", "light": L, "front": coef["front"].tolist(), "left": coef["left"].tolist()}, open(os.path.splitext(out)[0] + ".json", "w"), ensure_ascii=False, indent=1); print("나간 파일", out, im.shape)


if __name__ == "__main__": main(*sys.argv[1:8])
