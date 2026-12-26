"""달리는 카메라에서 물의 무늬가 제자리에 붙어 있는지 잰다 (#29, Claude가 정한 결정).
카메라의 자리(cams.json)로 물의 면(y=0)을 다음 프레임에 겹쳐 놓고, 겹친 뒤에도 남는 밝기의 차이를 거리별로 낸다.
무늬가 물에 붙어 있으면 작고, 거리에 따라 바뀌며 부글거리면 크다. 비친 그림은 물의 면을 따라 움직이지 않으므로,
무늬를 끈 판(--wparam=sheen_k:0)과 함께 재서 늘어난 몫만 본다.
쓰는 법: boil.py <세로 시야각(도)> <구간 폴더>..."""
import json
import sys

import cv2
import numpy as np

fov = float(sys.argv[1])
for d in sys.argv[2:]:
    cams = json.load(open(d + "/cams.json"))
    cams = cams if isinstance(cams, list) else cams["frames"]
    out = {}
    for a, b in zip(cams[:-1], cams[1:]):
        A, B = (cv2.cvtColor(cv2.imread(d + "/%03d.png" % c["i"]), cv2.COLOR_BGR2GRAY).astype(np.float32) for c in (a, b))
        m = d + "/m%03d.png" % (a["i"] // 3 * 3)
        mk = cv2.imread(m)[..., ::-1]
        wat = cv2.erode(((mk[..., 0] < 40) & (mk[..., 1] > 215) & (mk[..., 2] > 215)).astype(np.uint8), np.ones((15, 15)))
        H, W = A.shape
        f = H / 2 / np.tan(np.radians(fov / 2))

        def P(c):  # 물의 면 (x, z, 1) → 화면
            w = np.array(c["fwd"]) / np.linalg.norm(c["fwd"])
            r = np.cross(w, [0, 1, 0]); r /= np.linalg.norm(r)
            u = np.cross(r, w)
            R = np.stack([r, -u, w])
            t = -R @ np.array(c["cam"])
            return np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1]]) @ np.stack([R[:, 0], R[:, 2], t], 1)
        Pa, Pb = P(a), P(b)
        M = Pa @ np.linalg.inv(Pb)
        Aw = cv2.warpPerspective(A, M, (W, H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
        wa = cv2.warpPerspective(wat, M, (W, H), flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP) & wat
        y, x = np.mgrid[0:H, 0:W]
        g = np.linalg.inv(Pb) @ np.stack([x.ravel(), y.ravel(), np.ones(H * W)])
        dist = np.hypot(g[0] / g[2] - b["cam"][0], g[1] / g[2] - b["cam"][2]).reshape(H, W)
        ok = (g[2] / g[2][np.argmax(wa.ravel())] > 0).reshape(H, W) & (wa > 0)
        for lo, hi in ((5, 15), (15, 40), (40, 100), (100, 400)):
            k = ok & (dist >= lo) & (dist < hi)
            if k.sum() > 2000:
                out.setdefault((lo, hi), []).append((np.abs(Aw - B)[k].mean(), np.abs(A - B)[k].mean(), B[k].std()))
    print(d.split("/seq/")[0].split("/")[-1], "  ".join("%d~%d m: 남는 차이 %.2f (겹치기 전 %.2f, 무늬의 세기 %.1f)" % (*k, *np.mean(v, 0)) for k, v in out.items()))
