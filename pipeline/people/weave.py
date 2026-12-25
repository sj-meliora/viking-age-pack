#!/usr/bin/env python3
"""옷감의 올. 옷의 그림(아틀라스)은 1 mm에 한 화소가 채 되지 않아서, 가까이서 보면 천이 얼룩진 종이처럼 보인다. 가까이서 찍은 사진에서
천의 한 조각을 읽어 이음매 없이 이어지는 작은 무늬로 만들고, 옷의 실제 크기에 맞춘 둘째 무늬 좌표(UV2)로 겹쳐 그린다.

무늬의 그림(weave.png): R은 밝기의 비(0.5가 그대로), G와 B는 올의 기울기(0.5가 평평). 셰이더는 cloth.gdshader의 weave
"""
import os

import numpy as np
import scipy.ndimage as nd

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def tile(cfg):
    """사진의 천 조각을 이음매 없는 무늬로: (n, n, 3)의 0~1."""
    from PIL import Image
    o = cfg["weave"]; x, y, w, h = o["patch"]; a = np.asarray(Image.open(os.path.join(ROOT, o["photo"])).convert("RGB")).astype(float)[y:y + h, x:x + w] / 255; l = np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4) @ [.2126, .7152, .0722]
    l = np.log(l + 1e-3); l -= nd.gaussian_filter(l, o["flat"]); l /= np.sqrt(nd.gaussian_filter(l * l, o["flat"])) + 1e-6      # 주름의 그늘과 얼룩은 빼고 올만 남긴다
    b = o["blend"]
    for ax in (0, 1):                                        # 양 끝을 겹쳐 잇는다. 겹친 자리에서 결이 흐려지지 않게 제곱의 합이 1인 몫을 쓴다
        l = np.moveaxis(l, ax, 0); t = np.linspace(0, np.pi / 2, b)[:, None]; l = np.concatenate([l[:b] * np.sin(t) + l[-b:] * np.cos(t), l[b:-b]]); l = np.moveaxis(l, 0, ax)
    n = o["size"]; l = nd.zoom(l, (n / l.shape[0], n / l.shape[1]), order=3, mode="grid-wrap", grid_mode=True); l = np.clip(l, -2.5, 2.5); r = np.exp(l * o["tone"]); r /= r.mean(); g = [nd.sobel(l, axis=k, mode="wrap") / 8 * o["bump"] for k in (1, 0)]
    return np.clip(np.stack([r * .5, .5 - g[0], .5 + g[1]], -1), 0, 1)


def coords(cfg, v, uv, t):
    """옷감인 정점의 둘째 무늬 좌표. 조각마다 그림의 한 화소가 실제로 몇 m인지 재서, 무늬 한 장의 크기로 나눈다. 옷감이 아닌 곳은 0이다."""
    o = cfg["weave"]; W, H = cfg["atlas"]["cloth"]["size"]; p = uv * [W, H]; out = np.zeros((len(v), 2)); k = o["m_per_px"]; x_, y_, w_, h_ = o["patch"]; size = np.array([w_ - o["blend"], h_ - o["blend"]]) * k; rep = []
    d1, d2 = v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]; e1, e2 = p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]; det = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]; ok = np.abs(det) > 1e-3; q = np.where(ok, det, 1)[:, None]; du, dv = (d1 * e2[:, 1:] - d2 * e1[:, 1:]) / q, (d2 * e1[:, :1] - d1 * e2[:, :1]) / q; c = p[t].mean(1)
    for nm in o["parts"]:
        x, y, w, h = cfg["atlas"]["cloth"][nm]; f = ok & (c[:, 0] > x) & (c[:, 0] < x + w) & (c[:, 1] > y) & (c[:, 1] < y + h)
        if not f.any(): continue
        a = np.abs(det[f]); m = [float((np.linalg.norm(g[f], axis=1) * a).sum() / a.sum()) for g in (du, dv)]; i = np.unique(t[f]); out[i] = 1 + p[i] * m / size; rep.append("%s %.2f %.2f" % (nm, m[0] * 1e3, m[1] * 1e3))
    print("옷감의 올: 한 화소의 크기(mm)", ", ".join(rep), "/ 무늬 한 장", (size * 1e3).round(1).tolist(), "mm"); return out
