"""evenpaint.py: 텍스처가 한쪽으로 늘어난 자리(눈썹 밑, 콧방울 옆)의 결을 고르게 한다.

늘어난 자리에서는 한 방향의 화소가 다른 방향보다 훨씬 넓게 펴진다. 그래서 촘촘한 방향에만 남은 가는 결이 살 위에 빗금처럼 보인다.
삼각형마다 화소 하나가 살 위에서 몇 mm인지 두 방향으로 재고, 촘촘한 방향으로만 넓은 방향의 화소만큼 번지게 한다.

  python3 pipeline/body/evenpaint.py <설정.json> <모델.glb> <지금 텍스처.png> <나갈 텍스처.png>

설정(even_paint): box 고칠 자리 [x0, x1, y0, y1], from 이만큼 늘어난 자리부터 고친다(두 방향의 비), full 이 비부터는 온전히 고친다,
width 번지는 폭(넓은 방향의 화소 하나에 대한 비), at 고칠 타원들 [{at [x, y], r [x, y]}] (가장자리의 5분의 1에서 옅어진다)
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facescore as F
sys.path.insert(0, os.path.join(F.ROOT, 'pipeline/people/turn'))


def pitch(glb, n, atlas):
    """화소마다: 촘촘한 방향(텍스처의 x, y), 촘촘한 방향과 넓은 방향의 화소 하나의 길이(mm)"""
    import common, ingame
    from paint import texels
    pr = ingame.read_glb(glb)[0]["skin"]; uv, p = pr["uv"][pr["t"]] * n, pr["v"][pr["t"]] * 1000; c = uv.mean(1); s = n / atlas["size"]
    ok = ~((c[:, 0] > atlas["eye"][0] * s) & (c[:, 1] > atlas["eye"][1] * s)); uv, p = uv[ok], p[ok]; t, _ = texels(common.GL(n, n, 1), uv / n, n)
    e = np.stack([uv[:, 1] - uv[:, 0], uv[:, 2] - uv[:, 0]], 1); q = np.stack([p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]], 1); det = np.linalg.det(e); good = np.abs(det) > 1e-9; e[~good] = np.eye(2)
    J = np.linalg.solve(e, q); G = J @ J.transpose(0, 2, 1); G[~good] = np.eye(2); val, vec = np.linalg.eigh(G)
    return t, np.where((t >= 0)[..., None], vec[t][..., 0], 0), np.sqrt(np.maximum(val[t], 1e-9))


def main(cfg, glb, tex, dest):
    cfg = json.load(open(cfg)); S = cfg["even_paint"]; A = json.load(open(os.path.join(F.ROOT, cfg["face_score"]["character"])))["atlas"]["skin"]
    whole = np.asarray(Image.open(tex).convert("RGBA")).copy(); n = whole.shape[0]; t, way, mm = pitch(glb, n, A); b = S["box"]; cut = np.s_[b[2]:b[3], b[0]:b[1]]
    t, way, mm = t[cut], way[cut], mm[cut]; on = (t >= 0).astype(float); lin = F.lin(whole[cut][..., :3]); sm = lambda x, g: nd.gaussian_filter(x * on, g) / np.maximum(nd.gaussian_filter(on, g), 1e-6)
    ratio = sm(mm[..., 1] / mm[..., 0], 2); c2 = sm(way[..., 0] ** 2 - way[..., 1] ** 2, 2); s2 = sm(2 * way[..., 0] * way[..., 1], 2); a = np.arctan2(s2, c2) / 2; dx, dy = np.cos(a), np.sin(a)
    sig = np.sqrt(np.maximum(ratio ** 2 - 1, 0)) * S["width"]; yy, xx = np.mgrid[:t.shape[0], :t.shape[1]].astype(float); num, den = np.zeros(lin.shape), np.zeros(t.shape)
    for k in np.linspace(-2.5, 2.5, 21):
        at = [yy + dy * sig * k, xx + dx * sig * k]; w = np.exp(-k * k / 2) * nd.map_coordinates(on, at, order=1); num += np.stack([nd.map_coordinates(lin[..., j] * on, at, order=1) for j in range(3)], -1) * np.exp(-k * k / 2); den += w
    z = np.clip((ratio - S["from"]) / (S["full"] - S["from"]), 0, 1) * on; z = z * z * (3 - 2 * z)
    z = z * np.max([np.clip((1 - np.hypot((xx + b[0] - o["at"][0]) / o["r"][0], (yy + b[2] - o["at"][1]) / o["r"][1])) / .2, 0, 1) for o in S["at"]], axis=0)
    out = lin + (num / np.maximum(den, 1e-6)[..., None] - lin) * z[..., None]; out = np.where(out > .0031308, 1.055 * out ** (1 / 2.4) - .055, 12.92 * out)
    res = whole[cut].copy(); res[..., :3] = np.where(z[..., None] > .004, np.clip(out * 255 + .5, 0, 255), res[..., :3]).astype(np.uint8); whole[cut] = res; Image.fromarray(whole).save(dest)
    m = on > 0; print("늘어난 비: 가운데 %.2f, 95%% %.2f, 고친 화소 %d개, 가장 많이 번진 폭 %.1f 화소, 저장 %s" % (np.median(ratio[m]), np.percentile(ratio[m], 95), (z > .5).sum(), (sig * (z > .5)).max(), dest))
    return ratio, on


if __name__ == "__main__": main(*sys.argv[1:5])
