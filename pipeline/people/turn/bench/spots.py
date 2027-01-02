"""spots.py: 영주의 아내의 살 텍스처에서 작은 점과 주근깨를 지운 판을 만든다 (후보 1, 사용자가 고르기 전의 비교용).

쓰는 법: python3 pipeline/people/turn/bench/spots.py <살 텍스처.png> <결과.png> [--mask=<지운 자리.png>]

지우는 규칙은 커밋 5666bd3의 export.tone.clear 그대로다(0.1.103에서 다른 고침과 함께 되돌렸다).
그때의 설정을 아래 O에 옮겨 적었다. 내보내기의 마지막 단계였으므로, 내보낸 lady-skin.png에 적용하면 같은 결과가 된다.
둘레의 가운데값보다 어둡거나 붉고, 작고 둥근 자리만 둘레의 색으로 메운다. 가는 털과 살결은 둥글지 않거나 옅어서 남는다.
눈과 코, 입, 귀(keep의 타원)와 머리카락은 둔다. (사용자의 결정: 점과 주근깨를 넣지 않는다)
"""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd

O = {"boxes": [[400, 440, 1096, 1600], [1144, 16, 2032, 456]],
     "keep": [[620, 920, 95, 90], [620, 1125, 95, 90], [848, 1022, 80, 105], [748, 1025, 55, 62], [655, 590, 88, 98], [655, 1458, 88, 98]],
     "hair": 0.75, "size": 21, "red": 0.6, "edge": 0.6, "peak": 1.2, "most": 14, "bright": 52}


def clear(a, o, turn=2, found=None):
    from skimage.color import lab2rgb, rgb2lab
    q = rgb2lab(np.clip(a[..., :3], 0, 1)); w = np.zeros(a.shape[:2], bool)
    for x0, y0, x1, y1 in o["boxes"]: w[y0:y1, x0:x1] = True
    yy, xx = np.mgrid[:a.shape[0], :a.shape[1]]
    for cx, cy, rx, ry in o["keep"]: w &= np.hypot((xx - cx) / rx, (yy - cy) / ry) > 1
    m = np.stack([nd.median_filter(q[..., i], o["size"]) for i in range(3)], -1); e = nd.gaussian_filter(m[..., 0] - q[..., 0], .7) + o["red"] * nd.gaussian_filter(q[..., 1] - m[..., 1], .7)
    w &= (a[..., 3] < o["hair"]) | (m[..., 0] > o["bright"])        # 이마와 관자놀이의 살은 머리카락 칸에 들어 있기도 해서 둘레의 밝기로 가린다
    lab, _ = nd.label(w & (e > o["edge"])); k = np.zeros(a.shape[:2]); n = 0
    for i, s in enumerate(nd.find_objects(lab), 1):
        b = lab[s] == i; h, l = b.shape
        if e[s][b].max() < o["peak"]: continue
        if max(h, l) > o["most"] or b.sum() < .45 * h * l or max(h, l) > 2.2 * min(h, l) + 1:      # 옅은 얼룩과 이어진 점은 진한 가운데만 떼어서 다시 본다
            b = b & (e[s] > .6 * e[s][b].max()); y, x = np.where(b); h, l = np.ptp(y) + 1, np.ptp(x) + 1
            if max(h, l) > o["most"] * .6 or b.sum() < .5 * h * l or max(h, l) > 1.8 * min(h, l) + 1: continue
        k[s] = np.maximum(k[s], b); n += 1
    k = np.clip(nd.gaussian_filter(nd.binary_dilation(k > 0, iterations=3).astype(float), 1.2), 0, 1); print("지운 점 %d개" % n)
    if found is not None: found[:] = np.maximum(found, k)
    b = np.clip(lab2rgb(q + (m - q) * k[..., None]), 0, 1)
    return clear(np.dstack([b, a[..., 3]]), o, turn - 1, found) if turn > 1 else b


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]; mask = next((x.split("=", 1)[1] for x in sys.argv[3:] if x.startswith("--mask=")), None)
    im = Image.open(src); a = np.asarray(im.convert("RGBA"), np.float64) / 255
    found = np.zeros(a.shape[:2])
    rgb = clear(a, O, found=found)
    out = np.dstack([rgb, a[..., 3]]) if im.mode == "RGBA" else rgb
    Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype("u1"), im.mode if im.mode in ("RGBA", "RGB") else "RGBA").save(dst, optimize=True)
    if mask: Image.fromarray((found * 255).astype("u1")).save(mask)
