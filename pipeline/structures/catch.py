"""낚아 올리는 물고기(대구, 검정대구)와 활석 추를 만든다 (#62, Claude가 정한 결정). Blender 없이 numpy로만 만든다.

쓰는 법: python3 pipeline/structures/catch.py <출력 폴더>   # catch.glb, catch.png

물고기는 길이 1 m로 만들고 게임이 줄인다. 머리가 +z, 등이 +y다. 배와 등의 윤곽, 지느러미의 자리는 대구(Gadus morhua)와
검정대구(Pollachius virens)의 생김새를 보고 어림한 값이다: 대구는 턱 밑의 수염, 휘어진 옅은 옆줄, 얼룩, 거의 곧은 꼬리.
검정대구는 곧은 흰 옆줄, 얼룩 없는 짙은 등과 은빛 배, 갈라진 꼬리. 둘 다 등지느러미 셋과 뒷지느러미 둘이다.
"""
import json
import os
import struct
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

T = np.array([0, .012, .035, .07, .12, .18, .25, .32, .40, .48, .56, .64, .72, .79, .86])
SPEC = {
    "cod": dict(
        top=[.001, .022, .038, .053, .070, .085, .094, .095, .089, .078, .064, .050, .037, .028, .024],
        bot=[.001, .026, .044, .062, .082, .100, .112, .113, .102, .083, .063, .046, .034, .027, .024],
        wide=[.001, .026, .043, .056, .066, .074, .079, .077, .069, .058, .045, .033, .022, .014, .009],
        dorsal=[(.30, .43, .088, .30), (.455, .64, .062, .22), (.665, .80, .050, .22)], anal=[(.49, .64, .052, .28), (.67, .80, .045, .25)],
        tail=(.080, .012), pec=(.235, .125), pel=(.19, .085), barbel=True),
    "saithe": dict(
        top=[.001, .018, .032, .046, .062, .076, .084, .086, .082, .073, .061, .048, .035, .025, .020],
        bot=[.001, .026, .042, .058, .074, .088, .096, .095, .086, .071, .055, .041, .030, .022, .020],
        wide=[.001, .021, .034, .045, .055, .062, .066, .064, .058, .049, .039, .029, .020, .012, .008],
        dorsal=[(.31, .42, .066, .30), (.45, .64, .054, .22), (.665, .80, .044, .22)], anal=[(.46, .64, .050, .25), (.67, .80, .040, .25)],
        tail=(.092, .050), pec=(.235, .105), pel=(.20, .055), barbel=False),
}
SEG = 14


def smooth(xs, t):
    from scipy.interpolate import PchipInterpolator
    return PchipInterpolator(T, xs)(t)


class Mesh:
    def __init__(self):
        self.p, self.uv, self.i = [], [], []

    def grid(self, P, UV):
        """P: (행, 열, 3)의 점판을 삼각형으로 잇는다."""
        b, (n, m) = len(self.p), P.shape[:2]
        self.p += list(P.reshape(-1, 3))
        self.uv += list(UV.reshape(-1, 2))
        for r in range(n - 1):
            for c in range(m - 1):
                a = b + r * m + c
                self.i += [(a, a + 1, a + m), (a + 1, a + m + 1, a + m)]

    def normals(self, flat):
        p, i = np.array(self.p), np.array(self.i)
        n = np.zeros_like(p)
        f = np.cross(p[i[:, 1]] - p[i[:, 0]], p[i[:, 2]] - p[i[:, 0]])
        for k in range(3):
            np.add.at(n, i[:, k], f)
        key = np.round(p, 5)  # 같은 자리의 점은 법선을 합친다 (몸의 이음매)
        _, inv = np.unique(key, axis=0, return_inverse=True)
        s = np.zeros((inv.max() + 1, 3))
        body = np.arange(len(p)) < flat
        np.add.at(s, inv.reshape(-1)[body], n[body])
        n[body] = s[inv.reshape(-1)[body]]
        return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def fish(name, row):
    """row: 그림에서 이 물고기의 칸(0이 위 반, 1이 아래 반)."""
    q, m = SPEC[name], Mesh()
    t = np.concatenate([[0, .006, .018], np.linspace(.04, .30, 8), np.linspace(.36, .86, 9)])
    top, bot, wide = (smooth(q[k], t) for k in ("top", "bot", "wide"))
    a = np.linspace(0, 2 * np.pi, SEG + 1)  # 0이 등, pi가 배
    P = np.zeros((len(t), SEG + 1, 3))
    UV = np.zeros((len(t), SEG + 1, 2))
    c, s = np.cos(a), np.sin(a)
    for j in range(len(t)):
        y = np.where(c > 0, np.sign(c) * np.abs(c) ** 0.92 * top[j], -np.abs(c) ** 0.92 * bot[j])
        P[j] = np.stack([np.sign(s) * np.abs(s) ** 0.90 * wide[j], y, np.full(SEG + 1, .5 - t[j])], 1)
        UV[j, :, 0] = .01 + t[j] / .86 * .98
        UV[j, :, 1] = (row + (np.minimum(a, 2 * np.pi - a) / np.pi) * .70 + .01) / 2
    P[..., 1] -= np.interp(t, [0, .3], [.012, 0])[:, None]  # 주둥이가 조금 처진다
    m.grid(P, UV)
    flat = len(m.p)

    def fin(base, tip, u0, k=5):
        """밑동의 줄(base)과 끝의 줄(tip)을 잇는 얇은 지느러미."""
        base, tip = np.array(base, float), np.array(tip, float)
        G = np.stack([base, base * .45 + tip * .55, tip])
        w = np.linspace(0, 1, len(base))
        U = np.stack([np.stack([u0 + w * .22, np.full(len(base), (row + .745 + .24 * v) / 2)], 1) for v in (0, .55, 1)])
        m.grid(G, U)

    def edge(tt, up):
        return smooth(q["top"], tt) if up else -smooth(q["bot"], tt)

    for up, fins in ((True, q["dorsal"]), (False, q["anal"])):
        for n, (t0, t1, h, peak) in enumerate(fins):
            w = np.linspace(0, 1, 7)
            tt = t0 + (t1 - t0) * w
            shape = np.interp(w, [0, peak, 1], [.12, 1, .22]) * h
            y0 = np.array([edge(x, up) for x in tt])
            sg = 1 if up else -1
            fin(np.stack([0 * w, y0 - sg * .006, .5 - tt], 1), np.stack([0 * w, y0 + sg * shape, .5 - tt - .035 * shape / h - .008], 1), .01 + .24 * (n % 3))
    span, fork = q["tail"]
    w = np.linspace(-1, 1, 9)
    fin(np.stack([0 * w, w * .023, np.full(9, .5 - .855)], 1), np.stack([0 * w, w * span, -.5 + fork * (1 - np.abs(w) ** 1.3)], 1), .73)
    for sx in (-1, 1):  # 가슴지느러미와 배지느러미
        t0, L = q["pec"]
        w = np.linspace(-1, 1, 5)
        x0 = smooth(q["wide"], t0) * .96
        fin(np.stack([np.full(5, sx * x0), -.012 + w * .016, .5 - t0 - .004 * (1 - w)], 1),
            np.stack([sx * (x0 + .030 + .006 * w), -.020 + w * .040, .5 - t0 - L * (1 - .25 * np.abs(w) ** 2)], 1), .49)
        t0, L = q["pel"]
        w = np.linspace(-1, 1, 4)
        y0 = -smooth(q["bot"], t0) * .93
        fin(np.stack([sx * (.022 + .010 * w), np.full(4, y0), np.full(4, .5 - t0)], 1),
            np.stack([sx * (.040 + .018 * w), np.full(4, y0 - .034), .5 - t0 - L * (1 - .3 * np.abs(w))], 1), .25)
    if q["barbel"]:
        z, y = .5 - .030, -smooth(q["bot"], .030) - .010
        fin([(-.0022, y, z), (.0022, y, z)], [(-.0008, y - .030, z - .008), (.0008, y - .030, z - .008)], .30)
    return m, flat


def sinker():
    """활석 추: 길둥근 돌. 양 끝에 줄을 매는 홈이 있다. 길이 9 cm. 그림은 오른쪽 아래의 작은 칸을 쓴다."""
    m = Mesh()
    t = np.linspace(0, 1, 11)
    r = .019 * np.sqrt(np.maximum(1 - (2 * t - 1) ** 2, 0)) * (1 - .30 * np.exp(-((t - .13) / .045) ** 2) - .30 * np.exp(-((t - .87) / .045) ** 2))
    a = np.linspace(0, 2 * np.pi, 11)
    P = np.stack([np.outer(r, np.cos(a)), np.repeat((t * .09 - .045)[:, None], 11, 1), np.outer(r * .8, np.sin(a))], -1)
    U = np.stack([np.tile(.965 + .03 * a / 6.3, (11, 1)), np.repeat((1.76 + .22 * t)[:, None], 11, 1) / 2], -1)
    m.grid(P, U)
    return m, len(m.p)


def paint(path):
    """512 × 512. 반마다 위 70%가 옆모습(왼쪽이 머리, 위가 등), 아래 25%가 지느러미의 살이다."""
    W, H = 512, 256
    r = np.random.default_rng(620)
    noise = lambda sy, sx, h=H: (lambda x: (x - x.min()) / (x.max() - x.min()))(ndimage.gaussian_filter(r.normal(size=(h, W)), (sy, sx), mode="wrap"))
    out = np.zeros((2 * H, W, 3))
    for row, nm in enumerate(("cod", "saithe")):
        v, u = np.mgrid[0:H, 0:W]
        u, v = (u / W - .01) / .98, (v / H - .01) / .70  # u: 주둥이 0, 꼬리 밑동 1. v: 등 0, 배 1
        cod = nm == "cod"
        big, mid, fine = noise(12, 14), noise(4.5, 5.5), noise(1.1, 1.1)
        back = np.array([.40, .36, .22]) if cod else np.array([.13, .17, .17])
        side = np.array([.58, .54, .39]) if cod else np.array([.46, .50, .49])
        belly = np.array([.80, .78, .70]) if cod else np.array([.80, .81, .79])
        k = np.clip((v - .08) / .42, 0, 1)[..., None]
        k2 = np.clip((v - (.56 if cod else .50)) / .20, 0, 1)[..., None]
        k, k2 = k * k * (3 - 2 * k), k2 * k2 * (3 - 2 * k2)
        c = back * (1 - k) + side * k
        c = c * (1 - k2) + belly * k2
        c *= (.88 + .24 * fine * (1 - .5 * k2[..., 0]) * 1.0)[..., None]
        if cod:  # 등과 옆의 얼룩
            s = np.clip((mid * .65 + big * .35 - .50) * 9, 0, 1) * (1 - k2[..., 0]) * np.clip(v / .06, 0, 1)
            c = c * (1 - .46 * s[..., None]) + np.array([.24, .19, .10]) * .46 * s[..., None]
        line = (.34 + .16 * np.clip((u - .42) / .20, 0, 1) - .06 * np.clip((u - .8) / .2, 0, 1)) if cod else np.full_like(u, .46)
        w = .017 if cod else .013
        ln = np.exp(-((v - line) / w) ** 2) * np.clip((u - .24) / .04, 0, 1)
        c = c * (1 - .75 * ln[..., None]) + np.array([.80, .78, .68] if cod else [.86, .88, .87]) * .75 * ln[..., None]
        # 머리: 아가미 뚜껑의 테, 입, 눈
        ax = (u - .115) / .125
        gill = np.exp(-((np.hypot(ax, (v - .55) / .42) - 1) / .06) ** 2) * (u > .15) * (v > .22) * (v < .97)
        c *= (1 - .50 * gill)[..., None]
        head = np.clip((.20 - u) / .04, 0, 1)[..., None]
        c = c * (1 - .35 * head) + (c.mean(-1, keepdims=True) * np.array([1.05, 1.0, .82])) * .35 * head
        mouth = np.exp(-((v - (.56 + 1.6 * u)) / .022) ** 2) * (u < .075)
        c *= (1 - .72 * mouth)[..., None]
        ey, ex = (v - .36) * .70 * H, (u - .083) * W * .98
        er = np.hypot(ex, ey * 1.0)
        ring = np.clip((10.5 - er) / 1.4, 0, 1)[..., None]
        c = c * (1 - ring) + np.array([.62, .55, .32]) * ring
        pup = np.clip((6.6 - er) / 1.3, 0, 1)[..., None]
        c = c * (1 - pup) + np.array([.015, .015, .02]) * pup
        gl = np.clip((1.9 - np.hypot(ex + 2.2, ey + 2.6)) / 1.0, 0, 1)[..., None]
        c = c * (1 - gl) + .85 * gl
        # 지느러미: 살이 줄줄이 선 얇은 막. 끝으로 갈수록 어둡다
        vv, uu = np.mgrid[0:H, 0:W]
        f = np.clip((vv / H - .745) / .24, 0, 1)
        ray = .5 + .5 * np.cos(uu / W * 2 * np.pi * 62)
        base = (np.array([.42, .37, .24]) if cod else np.array([.20, .23, .22])) * (1.05 - .35 * f)[..., None]
        fc = base * (.72 + .38 * ray + .20 * (fine - .5))[..., None]
        if cod:
            fc *= (1 - .35 * np.clip((mid - .52) * 8, 0, 1))[..., None]
        out[row * H:(row + 1) * H] = np.where((vv / H > .725)[..., None], fc, c)
    yy, xx = np.mgrid[0:2 * H, 0:W]
    st = (xx / W > .955) & (yy / H > 1.73)  # 활석
    out[st] = (np.array([.40, .42, .39]) * (.80 + .4 * noise(2, 2, 2 * H))[..., None])[st]
    Image.fromarray((np.clip(out, 0, 1) * 255).round().astype(np.uint8)).save(path, optimize=True)


def write(path, items):
    buf, views, acc, meshes, nodes = bytearray(), [], [], [], []

    def add(a, ct, ty, target, mm=False):
        while len(buf) % 4:
            buf.append(0)
        views.append(dict(buffer=0, byteOffset=len(buf), byteLength=a.nbytes, target=target))
        buf.extend(a.tobytes())
        x = dict(bufferView=len(views) - 1, componentType=ct, count=a.size if ty == "SCALAR" else len(a), type=ty)
        if mm:
            x["min"], x["max"] = a.min(0).tolist(), a.max(0).tolist()
        acc.append(x)
        return len(acc) - 1

    for k, (nm, (m, flat)) in enumerate(items.items()):
        p, uv, i = np.array(m.p, "<f4"), np.array(m.uv, "<f4"), np.array(m.i, "<u2")
        at = dict(POSITION=add(p, 5126, "VEC3", 34962, True), NORMAL=add(m.normals(flat).astype("<f4"), 5126, "VEC3", 34962), TEXCOORD_0=add(uv, 5126, "VEC2", 34962))
        meshes.append(dict(name=nm, primitives=[dict(attributes=at, indices=add(i.reshape(-1), 5123, "SCALAR", 34963), material=0)]))
        nodes.append(dict(name=nm, mesh=k))
        print(f"{nm}: 삼각형 {len(i)}, 크기 {np.ptp(p, axis=0).round(3).tolist()}")
    js = dict(asset=dict(version="2.0", generator="viking-age-pack catch.py"), scene=0, scenes=[dict(nodes=list(range(len(nodes))))], nodes=nodes, meshes=meshes,
              materials=[dict(name="catch", doubleSided=True, pbrMetallicRoughness=dict(metallicFactor=0, roughnessFactor=.35))], accessors=acc, bufferViews=views)
    while len(buf) % 4:
        buf.append(0)
    js["buffers"] = [dict(byteLength=len(buf))]
    j = json.dumps(js, separators=(",", ":")).encode()
    j += b" " * (-len(j) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + len(buf)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(buf), 0x004E4942) + bytes(buf))


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    paint(os.path.join(out, "catch.png"))
    write(os.path.join(out, "catch.glb"), {"cod": fish("cod", 0), "saithe": fish("saithe", 1), "sinker": sinker()})
