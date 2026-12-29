"""skingrain.py: 몸의 살에 사진 같은 고운 결을 더한다

    python3 pipeline/body/skingrain.py <설정.json> <glb> <지금 몸 텍스처.png> <나갈 텍스처.png>

그림에서 옮긴 살은 얼룩을 펴면서 가는 결까지 사라져, 게임에서 보면 뿌옇게 문지른 것 같았다. 재 보니 원본의 절반이 안 됐다(12-29, 굵기 0.6~5 mm).
원본의 결을 그대로 옮기면 점과 주근깨도 따라온다(사용자: "피부 점은 넣지 마"). 그래서 같은 굵기와 세기의 잡음을 새로 만든다.
  1. 굵기마다 잡음을 공간의 칸(0.5 mm)에 만들고, 묶은 자세의 자리로 읽는다. 텍스처의 조각이 나뉜 자리에서도 결이 이어진다.
  2. 잡음의 분포를 고르게 눌러서(tanh) 점처럼 튀는 곳이 없게 한다. 어두운 곳은 조금 더 붉게 한다.
수영복은 빼고, 목에서는 얼굴의 결(neckgrain.py)로 넘어가게 서서히 줄인다.
설정: skin_grain = {bands: [[가는 쪽, 넓은 쪽(mm, 가우스의 폭), 세기(2의 거듭제곱)]], red: 붉은 기의 세기의 비, neck: 목의 축에서 [안, 밖](m), seed}
"""
import os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, bodyscore as B, bodypaint as BP

N3, CELL = 128, .5                                                                    # 잡음의 칸 수와 칸의 크기(mm). 64 mm마다 되풀이된다


def noise(P, bands, rng):
    """자리 P(mm)에서 읽은 잡음. 두 방향으로 돌려 읽어 되풀이가 보이지 않게 한다"""
    out = np.zeros(len(P))
    for lo, hi, amp in bands:
        v = rng.standard_normal((N3,) * 3); v = nd.gaussian_filter(v, lo / CELL, mode="wrap") - nd.gaussian_filter(v, hi / CELL, mode="wrap"); v = np.tanh(v / v.std() * .7); v /= v.std()
        for i in range(2): R = np.linalg.qr(rng.standard_normal((3, 3)))[0]; out += amp * .7071 * nd.map_coordinates(v, (P @ R / CELL + 37 * i).T, order=1, mode="grid-wrap")
    return out


def main(cfg_path, glb, tex, out):
    cfg = C.config(cfg_path); o = cfg["skin_grain"]; gl = J.Glb(glb); p = next(p for p in gl.prims if p["name"] == "limb"); prim = next(q for me in gl.g["meshes"] for q in me["primitives"] if gl.g["materials"][q["material"]]["name"] == "limb"); uv = J.HD.accessor(gl.g, gl.b, prim["attributes"]["TEXCOORD_0"]).astype(float)
    im = np.asarray(Image.open(tex)).astype(float); N = len(im); (r, c), k, w = BP.texels(uv, p["tri"], N); t = p["tri"][k]; P = (p["pos"][t] * w[..., None]).sum(1); rng = np.random.default_rng(o.get("seed", 5))
    suit = np.zeros((N, N), bool); suit[r, c] = B.suit(im[r, c, :3][None].astype(np.uint8))[0]; away = np.clip((nd.distance_transform_edt(~suit)[r, c] - 2) / 4, 0, 1); at = lambda n: np.linalg.inv(gl.ibm[gl.jname.index(n)])[:3, 3]; ax, hd = at("neck"), at("head"); u = np.clip((P - ax) @ (hd - ax) / ((hd - ax) @ (hd - ax)), 0, 1); m = away * np.clip((np.linalg.norm(P - ax - u[:, None] * (hd - ax), axis=1) - o["neck"][0]) / (o["neck"][1] - o["neck"][0]), 0, 1)
    q = P * 1000 * 172 / 168; L = noise(q, o["bands"], rng); red = noise(q, o["bands"], rng) * o["red"] - .35 * L; d = np.stack([L + .5 * red, L - .5 * red, L - .5 * red], -1) * m[:, None]
    new = im.copy(); new[r, c, :3] = BP.to_srgb(np.clip(B.lin(im[r, c, :3] / 255.) * np.exp2(d), 0, 1)) * 255; has = np.zeros((N, N), bool); has[r, c] = True; e = nd.distance_transform_edt(~has, return_indices=True); pad = (e[0] > 0) & (e[0] < 9); new[pad] = new[tuple(e[1][:, pad])]
    Image.fromarray(np.clip(np.round(new + rng.uniform(-.5, .5, new.shape[:2])[..., None] * has[..., None]), 0, 255).astype(np.uint8)).save(out); print("살의 결: 밝기의 편차 %.4f단, 붉은 기의 편차 %.4f단, 고친 칸 %d, 나간 파일 %s" % (L[m > .9].std(), red[m > .9].std(), (m > 0).sum(), out))


if __name__ == "__main__": main(*sys.argv[1:5])
