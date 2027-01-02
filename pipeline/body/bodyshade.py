"""bodyshade.py: 살의 방향으로 설명되지 않는 그늘과 윤기(어깨 앞의 오목한 그늘, 빗장뼈 위의 그늘, 어깨뼈 끝 밑의 윤기)를 각도별 빛의 지도에 더한다

    MODELS=<폴더> python3 pipeline/body/bodyshade.py <설정.json> <작업 폴더> <glb> <고른 빛 폴더>,<낮의 폴더> <지금 지도.png> <나갈 지도.png>

bodylight.py는 빛을 살의 방향(법선)만으로 적는다. 그래서 같은 방향을 향한 살이라도 옆의 살에 가려 어두운 자리와, 어깨의 꼭대기에 맺히는 넓은 윤기는 담지 못했다. 12-29에 재니 그늘진 쪽 어깨의 바깥 가장자리는
원본이 가슴 가운데보다 0.9~1.6단(2의 거듭제곱) 어두운데 게임은 0.4~0.6단만 어두웠고, 옆에서 본 삼각근의 앞쪽은 원본이 1단쯤 더 어두웠다. 가까이서 보면 상체가 넓은 판처럼 우람해 보인 까닭의 하나다.
이 차이는 보는 각도마다 다르므로 텍스처에 새기지 않고, 게임이 이미 읽는 각도별 지도(turn.gdshaderinc)의 층마다 따로 더한다. 게임의 코드는 바꾸지 않는다.
  1. 앞, 왼쪽 옆, 뒤의 원본을 같은 칸의 게임 그림(고른 빛과 낮의 가운데)과 견줘 화소마다 남은 차이를 읽는다. 원본의 팔은 게임의 팔 자리로 옮겨 놓고 읽는다(armfit.py). 우리가 더한 뼈의 굴곡이 만든 명암은 빼고 견준다.
  2. 화소의 값을 지도의 점마다 읽고, 보이지 않는 곳은 둘레에서 이어 온다(먼 곳은 0).
  3. 정면의 층은 앞의 값, 옆의 층은 옆의 값(오른쪽은 왼쪽을 뒤집은 값), 뒤의 층은 뒤의 값, 사이의 층은 앞과 옆을 잘 보인 만큼 섞은 값을 더한다.
이미 지도를 입힌 모델을 찍은 그림에서 남은 차이를 읽으므로, 찍고 돌리기를 되풀이하면 원본에 가까워진다. bodylight.py를 다시 돌리면 더한 것이 지워지므로 이것도 다시 돌린다.
설정의 body_shade: step 한 번에 더하는 몫, limit [어둡게, 밝게] 한도(2의 거듭제곱), fine 읽는 굵기(mm), warm 밝기가 1단 변할 때 살의 rgb가 변하는 몫(원본의 어깨에서 잰 값. 그늘에 똑같은 몫을 주면 살이 잿빛 얼룩으로 보인다), tint 그 빛깔에서 더 벗어나는 한도, face 살이 카메라를 보는 정도가 앞의 값이면 몫 0, 뒤의 값이면 1, apart 팔과 몸통의 경계에서 이만큼(mm, [팔 쪽, 몸통 쪽])은 읽지 않는다,
calm [굵기, 거리](mm) 그 경계에서 이 거리 안은 더 굵게 읽는다, neck [아래, 위] 이 높이(m, 묶은 자세)부터 위의 목은 고치지 않는다(목은 neckturn.py의 지도가 맡는다), low [아래, 위] 이 높이(m) 아래는 고치지 않는다(다리), day 한낮의 차이를 믿는 몫(나머지는 고른 빛), soft 지도에서 부드럽게 하는 정도(칸, 한 칸은 4.6 mm쯤), skip [{at 묶은 자세의 자리(m, 왼쪽), r [안, 밖](m)}] 읽지 않고 둘레의 값으로 메울 자리(겨드랑이의 주름).
"""
import json, os, shutil, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import armfit as AF
import bodypaint as BP
import bodyscore as B
import common as C
import judge as J
import views as VW
from reliefpaint import Low

Y = np.array([.2126, .7152, .0722]); ease = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))


def left(A, bodyA, hairA, G, day, mm, o):
    """화소마다 원본 - 게임(2의 거듭제곱, rgb)과 쓸 수 있는 정도(0~1)"""
    hair = nd.binary_dilation(hairA | G.hair, iterations=max(2, int(5 * mm))); cloth = nd.binary_dilation(B.suit(A) | B.suit(G.im), iterations=max(1, int(3 * mm))); ok = nd.binary_erosion(bodyA & G.body, iterations=max(2, int(2.5 * mm))) & ~hair & ~cloth & (G.real > 0) & (G.real < 98)
    arm = np.isin(G.real, B.ARM + [1]); rest = (G.real > 1) & (G.real < 100) & ~arm; deep = np.where(G.z < 1e5, G.z, 0); line = nd.binary_dilation(arm, iterations=2) & nd.binary_dilation(rest, iterations=2) & (nd.grey_dilation(deep, size=3) - nd.grey_erosion(deep, size=3) > .018)
    near = nd.distance_transform_edt(~line) / mm if line.any() else np.full(ok.shape, 1e3); ok &= ~(arm & (near < o["apart"][0])) & ~(rest & (near < o["apart"][1]))      # 팔과 몸통이 맞닿은 곳은 팔의 자리가 몇 mm만 달라도 엉뚱한 살을 읽어서 얼룩이 된다
    A = np.stack([nd.grey_closing(A[..., i], size=max(3, int(5 * mm) | 1)) for i in range(3)], -1); low = Low(ok, mm); F = [np.log2(np.maximum(B.lin(x / 255.), 2e-3)) for x in (A, G.flat, day)]; calm = ease((near - o["apart"][0]) / o["calm"][1])[..., None]; F = [low(f, o["fine"]) * calm + low(f, o["calm"][0]) * (1 - calm) for f in F]
    d = [F[0] - f for f in F[1:]]; d = sum(k * (e - np.median(e[ok] @ Y)) for k, e in zip((1 - o["day"], o["day"]), d)); y = (d @ Y)[..., None]; warm = y * np.array(o["warm"]) / (np.array(o["warm"]) @ Y); d = warm + o["tint"] * np.tanh((d - warm) / o["tint"]); return np.where(ok[..., None], d, 0), ease(nd.distance_transform_edt(ok) / mm / 5)


def main(cfg_path, work, glb, shots, old, out):
    cfg = C.config(cfg_path); o = cfg["body_shade"]; studio, noon = shots.split(","); gl = J.Glb(glb); rise = VW.rise_of(glb); plain = B.plain_of(work, gl); gl = B.light_of(glb, gl); pics = {k: (v[0], B.holes_open(v[0], v[1], v[3][0])) + v[2:] for k, v in VW.pictures(cfg, work, "down").items()}
    im = np.asarray(Image.open(old).convert("RGB")).astype(float); size = im.shape[1]; n = im.shape[0] // size; look = cfg["neck_turn"]["range"]; p = next(p for p in gl.prims if p["name"] == "limb"); prim = next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb")
    uv = J.HD.accessor(gl.g, gl.b, prim["attributes"]["TEXCOORD_0"]).astype(float); (r, c), k, w = BP.texels(uv, p["tri"], size); T = p["tri"][k]; at = lambda V: np.einsum("nk,nkd->nd", w, V[T]); got = {}
    on = np.zeros((size, size)); on[r, c] = 1; low = lambda m: nd.gaussian_filter(m, o["soft"]); full = np.maximum(low(on), 1e-3); rest = at(p["pos"]); away = np.ones(len(r))
    def soft(v): return np.stack([(lambda m: low(m) / full)(np.bincount(r * size + c, v[:, i], size * size).reshape(size, size))[r, c] for i in range(v.shape[1])], 1)      # 지도의 칸에서 부드럽게 한다: 비스듬히 본 살의 가는 결이 다른 각도에서 긁힌 자국처럼 보였다
    for q in o["skip"]: away *= ease((np.linalg.norm(np.c_[np.abs(rest[:, 0]), rest[:, 1:]] - q["at"], axis=1) - q["r"][0]) / (q["r"][1] - q["r"][0]))
    for shot, view in (("u0", "front"), ("u90", "left"), ("u180", "back")):
        G = B.Game(gl, os.path.join(studio, "noon-%s.png" % shot), plain); G.ground = np.array(G.d["camera"]).reshape(3, 4)[1, 3] - json.load(open(os.path.join(studio, "cams.json")))[shot]["feet"][2]
        A, bodyA, hairA, mm = B.original(cfg, pics, work, view, G, rise); dx = B.sway(bodyA, hairA, G.body, G.hair, mm); A, bodyA, hairA = [np.roll(a, dx, 1) for a in (A, bodyA, hairA)]; A, bodyA = AF.fit(A.astype(float), bodyA, G.real, G.z, mm, B.ARM, view == "left")[:2]; A = np.clip(np.round(A), 0, 255).astype(np.uint8)
        d, ok = left(A, bodyA, hairA, G, np.asarray(Image.open(os.path.join(noon, "noon-%s.png" % shot)).convert("RGB")), mm, o); q, z = G.project(at(G.X["limb"])); x, y = np.round(q[:, 0]).astype(int), np.round(q[:, 1]).astype(int); s = (x >= 0) & (x < G.w) & (y >= 0) & (y < G.h); x, y = np.clip(x, 0, G.w - 1), np.clip(y, 0, G.h - 1)
        nz = np.clip(G.n[y, x, 2], 0, 1); s &= np.abs(z - G.z[y, x]) < .006 + .0015 * np.sqrt(1 - nz ** 2) / np.maximum(nz, .1); h = np.where(s, ease((nz - o["face"][0]) / (o["face"][1] - o["face"][0])) * ok[y, x], 0) * away
        g = np.stack([nd.map_coordinates(d[..., i], [np.clip(q[:, 1], 0, G.h - 1), np.clip(q[:, 0], 0, G.w - 1)], order=1) for i in range(3)], -1); far = BP.spread(p, k, w, g, h * 4); h = h[:, None]; got[view] = soft(np.hstack([g * h + at(far) * (1 - h), h])); print("%s 남은 차이(밝기, 단) p5 %+.2f p95 %+.2f, 읽은 점 %d" % (view, *np.percentile((g @ Y)[h[:, 0] > .5], (5, 95)), (h > .5).sum()))
    mirror = cKDTree(rest).query(rest * [-1, 1, 1], workers=-1)[1]; F, L, K = got["front"], got["left"], got["back"]; R = L[mirror]                       # 오른쪽 옆의 원본은 없어서 왼쪽을 뒤집는다
    def mix(a, b): h = np.stack([a[:, 3], b[:, 3]], 1) + .05; h /= h.sum(1, keepdims=True); return a[:, :3] * h[:, :1] + b[:, :3] * h[:, 1:]                              # 사이의 각도는 앞과 옆 가운데 잘 보인 쪽을 더 믿는다
    layers = [R[:, :3], mix(R, F), F[:, :3], mix(F, L), L[:, :3], K[:, :3]][:n]
    keep = ease((o["neck"][1] - rest[:, 1]) / (o["neck"][1] - o["neck"][0])) * ease((rest[:, 1] - o["low"][0]) / (o["low"][1] - o["low"][0]))
    lo, hi = o["limit"]; j = nd.distance_transform_edt(on == 0, return_indices=True)[1]; res = im.copy()
    for i, v in enumerate(layers):
        v = v * o["step"] * keep[:, None]; v = np.where(v < 0, lo * np.tanh(v / lo), hi * np.tanh(v / hi)); m = np.zeros((size, size, 3)); m[r, c] = v; m = m[j[0], j[1]]; res[i * size:(i + 1) * size] += m / look * 127; print("층 %d: 더한 빛 %+.2f ~ %+.2f단" % (i, *np.percentile(m[r, c] @ Y, (2, 98))))
    Image.fromarray(np.clip(np.round(res), 1, 255).astype(np.uint8)).save(out); a, b = [os.path.splitext(q)[0] + ".json" for q in (old, out)]
    if os.path.exists(a) and os.path.abspath(a) != os.path.abspath(b): shutil.copy(a, b)
    print("나간 파일", out)


if __name__ == "__main__": main(*sys.argv[1:7])
