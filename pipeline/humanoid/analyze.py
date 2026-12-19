"""입력 그림의 윤곽에서 사람의 치수와 관절의 위치를 찾는다.

인물에 따라 달라지는 숫자를 스크립트에 적지 않으려고, 모든 길이는 키에 대한
비율로 다루고 관절은 윤곽의 모양에서 찾는다. Blender 없이 돌아간다.

좌표: x는 인물의 왼쪽이 +, y는 인물의 뒤쪽이 +, z는 위쪽이 +이고 단위는 m다.
"""
import json

import numpy as np
from PIL import Image, ImageDraw


def load_config(path, outfit=None):
    """인물의 설정에서 복장 하나를 골라, 스크립트가 쓰는 한 겹의 설정으로 편다.

    돌려주는 값: name(인물-복장), height, views, parts(몸의 부품 + 복장의 부품), 그 밖의 수치.
    """
    cfg = json.load(open(path))
    if "outfits" not in cfg:  # 이미 편 설정(improve.py가 만든 임시 파일)
        return cfg
    outfit = outfit or next(iter(cfg["outfits"]))
    body = cfg.get("body", {})
    o = body if outfit == "body" else cfg["outfits"][outfit]  # "body"는 옷을 입지 않은 몸
    flat = {k: v for k, v in o.items() if k not in ("comment", "parts")}
    parts = body.get("parts", []) + ([] if outfit == "body" else o.get("parts", []))
    flat.update(name=f'{cfg["name"]}-{outfit}', height=cfg["height"], parts=parts)
    # 뼈대와 모션은 인물에 하나다. 복장들이 같은 뼈대를 쓴다.
    for k in ("rig", "motion"):
        if k in cfg and k not in flat:
            flat[k] = cfg[k]
    return flat


def parts_of(cfg, kind):
    return [p for p in cfg.get("parts", []) if p["type"] == kind]


class View:
    """그림 한 장. 흰 배경에서 인물의 윤곽을 뽑고, 키에 맞춰 배율을 정한다."""

    def __init__(self, path, height):
        self.path = path
        self.rgb = np.asarray(Image.open(path).convert("RGB")).astype(np.int32)
        # 배경이 완전한 흰색이 아닌 그림(옅은 회색의 사진관 배경)은 가장자리의 밝기를 기준으로 삼는다.
        edge = np.concatenate([self.rgb[:40].reshape(-1, 3), self.rgb[-40:].reshape(-1, 3),
                               self.rgb[:, :40].reshape(-1, 3), self.rgb[:, -40:].reshape(-1, 3)])
        bg = int(np.median(edge.min(axis=1)))
        tinted = bg < 250
        dark = ((bg if tinted else 255) - self.rgb.min(axis=2)) > 28
        # 밝은 천에는 배경과 같은 밝기의 점이 섞여 있다. 그림의 가장자리와 이어진 흰 곳만
        # 배경으로 보고, 인물의 안쪽에 갇힌 흰 곳은 인물로 채운다.
        # 빠르게 하려고 4분의 1 크기에서 배경을 채운다.
        k = 4
        h, w = (dark.shape[0] // k) * k, (dark.shape[1] // k) * k
        solid = dark[:h, :w].reshape(h // k, k, w // k, k).all(axis=(1, 3))
        im = Image.fromarray(np.where(solid, 255, 0).astype(np.uint8)).copy()
        ImageDraw.floodfill(im, (0, 0), 128)
        hole = np.kron(np.asarray(im) == 0, np.ones((k, k), bool))
        self.mask = dark.copy()
        self.mask[:h, :w] |= hole
        if tinted:
            # 그림 구석의 표지나 배경의 얼룩처럼 인물과 떨어진 것은 버린다. 가장 큰 덩어리만 남긴다.
            from scipy import ndimage
            lab, n = ndimage.label(self.mask)
            if n > 1:
                self.mask = lab == (np.bincount(lab.ravel())[1:].argmax() + 1)
        rows = np.where(self.mask.any(1))[0]
        self.top, self.bot = int(rows[0]), int(rows[-1])
        self.S = (self.bot - self.top) / height  # 1 m에 해당하는 픽셀 수
        self.H = height

    def row(self, z):
        return self.bot - z * self.S

    def z(self, row):
        return (self.bot - row) / self.S

    def segs(self, row, minlen=8):
        r = self.mask[int(round(row))]
        d = np.diff(np.concatenate([[0], r.astype(np.int8), [0]]))
        return [(int(a), int(b) - 1) for a, b in zip(np.where(d == 1)[0], np.where(d == -1)[0])
                if b - a >= minlen]

    def walk(self, p, n, maxr, outermost=False):
        """p에서 n 방향으로 윤곽의 끝까지의 거리. 끝을 못 만나면 None."""
        last = 0
        m = self.mask
        for d in range(int(maxr)):
            x, y = int(round(p[0] + n[0] * d)), int(round(p[1] + n[1] * d))
            inside = 0 <= y < m.shape[0] and 0 <= x < m.shape[1] and m[y, x]
            if inside:
                last = d
            elif not outermost:
                return float(d)
        return float(last) if outermost else None


def _smooth(a, k):
    k = max(1, int(k) | 1)
    pad = np.pad(np.asarray(a, float), k // 2, mode="edge")
    return np.convolve(pad, np.ones(k) / k, mode="valid")


def _resample(pts, step):
    pts = np.asarray(pts, float)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    s = np.arange(0, d[-1], step)
    return np.stack([np.interp(s, d, pts[:, 0]), np.interp(s, d, pts[:, 1])], 1)


def analyze_front(v, find_hems=True, head_step=0.8):
    """앞모습에서 몸의 중심선, 머리와 몸통과 다리의 경계, 팔과 다리의 고리를 찾는다.

    find_hems: 옷자락이 있는 복장(튜닉, 치마)일 때에만 밑단을 찾는다.
    """
    hp = v.bot - v.top
    step = 0.011 * hp
    L = {}

    def largest(row):
        return max(v.segs(row, 4), key=lambda s: s[1] - s[0])

    head = [largest(r) for r in range(v.top + 3, v.top + int(0.11 * hp))]
    cx = float(np.median([(a + b) / 2 for a, b in head]))
    whead = max(b - a for a, b in head)

    def central(row):
        sg = v.segs(row, 4)
        for s in sg:
            if s[0] <= cx <= s[1]:
                return s
        return min(sg, key=lambda s: min(abs(s[0] - cx), abs(s[1] - cx)))

    r = v.top + int(0.10 * hp)
    while central(r)[1] - central(r)[0] < 1.3 * whead:
        r += 1
    head_bot = r
    # T 자세: 두 팔을 양옆으로 뻗어서 윤곽의 너비가 키와 비슷하다. 팔이 몸통과 한 줄로 이어져 있어서
    # 겨드랑이를 "윤곽이 세 토막으로 나뉘는 줄"로 찾을 수 없다. 팔의 아랫선이 끝나고 폭이 더 줄지 않는 줄로 찾는다.
    cols = np.where(v.mask.any(0))[0]
    tpose = (cols[-1] - cols[0]) > 0.8 * hp
    if tpose:
        wd = lambda q: central(q)[1] - central(q)[0]
        r = max(range(head_bot, head_bot + int(0.2 * hp)), key=wd)
        d = max(2, int(0.012 * hp))
        while wd(r) > 0.45 * hp or wd(r) > 1.08 * wd(r + d):
            r += 1
    else:
        while len(v.segs(r, 20)) < 3:
            r += 1
    armpit = r
    crotch = None
    for r in range(armpit + int(0.15 * hp), v.bot - int(0.06 * hp)):
        sg = v.segs(r, 20)
        if len(sg) == 2 and abs((sg[0][1] + sg[1][0]) / 2 - cx) < 0.05 * hp:
            crotch = r
            break
    L.update(cx=cx, head_bot=head_bot, armpit=armpit, crotch=crotch, head_width=whead)

    # 머리: 가로 주사선마다 (줄, 중심 x, 반폭)
    rows = np.arange(v.top + 2, head_bot, step * head_step)
    hr = []
    lim_row = head_bot - 0.02 * hp
    lim = (central(lim_row)[1] - central(lim_row)[0]) / 2
    for r in rows:
        a, b = central(r)
        h = (b - a) / 2
        if r > lim_row:  # 어깨로 넘어가는 승모근은 머리에 넣지 않는다.
            h = min(h, lim)
            a, b = cx - h, cx + h
        hr.append((float(r), (a + b) / 2, h))
    L["head_rings"] = hr

    # 몸통: 겨드랑이 위쪽에서는 팔이 붙어 있으므로 폭의 한계를 둔다.
    # 옷의 밑단: 아래로 내려가다가 폭이 갑자기 줄어드는 높이. 옷자락은 여기에서 끊긴다.
    width = lambda q: central(q)[1] - central(q)[0]
    lo, hi = armpit + int(0.15 * hp), (crotch or v.bot - int(0.03 * hp))
    d = max(3, int(0.006 * hp))
    hems, r = [], lo
    while find_hems and r < hi - d:
        if width(r + d) - width(r - d) < -0.015 * hp:
            r = min(range(r - d, min(r + 2 * d, hi - 4)), key=lambda q: width(q + 3) - width(q - 3))
            hems.append(int(r))
            r += 3 * d
        else:
            r += 1
    L["hems"] = hems
    bottom = (hems[-1] - 2) if hems else ((crotch - 4) if crotch else v.bot - int(0.03 * hp))
    a0, b0 = central(armpit + 3)
    half_armpit = (b0 - a0) / 2
    tr = []
    rows = [r for r in np.arange(head_bot, bottom, step)
            if all(abs(r - h) > 0.5 * step for h in hems)]
    for h in hems:  # 밑단의 위아래에 고리를 바짝 붙여 두어 단이 뭉개지지 않게 한다.
        rows += [h - 3] + ([h + 3] if h != hems[-1] else [])
    # 몸통은 좌우 대칭으로 보고 좁은 쪽의 폭을 따른다. 한쪽으로만 튀어나온 것은
    # 허리에 매단 물건으로 보고 따로 적는다.
    extra = {-1: [], 1: []}
    for r in sorted(rows):
        a, b = central(r)
        if r < armpit + 3:
            lim = half_armpit + 0.05 * (armpit - r)
            a, b = max(a, cx - lim), min(b, cx + lim)
        h = min(cx - a, b - cx)
        tr.append((float(r), cx, float(h)))
        extra[-1].append((cx - a) - h)
        extra[1].append((b - cx) - h)
    L["torso_rings"] = tr
    acc = []
    for sg, ex in extra.items():
        run = []
        for i, e in enumerate(ex + [0]):
            if e > 0.012 * hp and tr[i][0] > armpit + 3:
                run.append(i)
                continue
            if run and tr[run[-1]][0] - tr[run[0]][0] > 0.03 * hp:
                acc.append(dict(side=sg, rings=[(tr[j][0], tr[j][2], float(ex[j])) for j in run]))
            run = []
    L["accessories"] = acc
    # 허리띠: 겨드랑이와 밑단 사이에서 폭이 가장 좁은 높이. 그 아래가 다시 넓어질 때에만 있다고 본다.
    end = hems[0] if hems else bottom
    mid = [t for t in tr if armpit + 0.08 * hp < t[0] < end - 0.02 * hp]
    L["belt_row"] = None
    if mid:
        waist = min(mid, key=lambda t: t[2])
        below = [t[2] for t in mid if t[0] > waist[0]]
        if below and max(below) > 1.06 * waist[2]:
            L["belt_row"] = waist[0]

    L["half_armpit"] = float(half_armpit)
    L["tpose"] = bool(tpose)
    L["arms"] = {sd: _arm(v, cx, central, armpit, hp, step, sg, half_armpit, tpose) for sd, sg in (("R", -1), ("L", 1))}
    L["legs"] = {sd: _leg(v, cx, crotch, hp, step, sg) for sd, sg in (("R", -1), ("L", 1))} if crotch else None
    return L


def _arm(v, cx, central, armpit, hp, step, sg, half_armpit, tpose=False):
    pts = []
    if tpose:
        # 가로로 뻗은 팔은 세로줄로 훑는다. 몸통의 기둥 바깥에서 손끝까지 간다.
        x = int(round(cx + sg * (half_armpit + 3)))
        while 0 <= x < v.mask.shape[1]:
            col = v.mask[: armpit + int(0.04 * hp), x]
            d = np.diff(np.concatenate([[0], col.astype(np.int8), [0]]))
            runs = [(a, b - 1) for a, b in zip(np.where(d == 1)[0], np.where(d == -1)[0]) if b - a >= 5]
            if not runs:
                break
            a, b = max(runs, key=lambda q: q[1] - q[0])
            pts.append((x, (a + b) / 2))
            x += sg
        pts = np.array(pts, float)
        pts[:, 1] = _smooth(pts[:, 1], 0.02 * hp)
    for r in ([] if tpose else range(armpit + 2, v.bot)):
        c = central(r)
        arm = [s for s in v.segs(r, 5) if (s[1] < c[0] if sg < 0 else s[0] > c[1])]
        if not arm:
            if pts:
                break
            continue
        pts.append(((min(s[0] for s in arm) + max(s[1] for s in arm)) / 2, r))
    if not tpose:
        pts = np.array(pts, float)
        pts[:, 0] = _smooth(pts[:, 0], 0.02 * hp)
    P = _resample(pts, step)
    T = np.gradient(P, axis=0)
    T /= np.linalg.norm(T, axis=1)[:, None]
    N = np.stack([T[:, 1], -T[:, 0]], 1)
    # 몸의 바깥쪽. 팔을 A 자세에서 T 자세로 들면 바깥쪽 면이 위로 오므로, T 자세에서는 위쪽으로 둔다.
    N *= (np.sign(-N[:, 1]) if tpose else np.sign(N[:, 0] * sg))[:, None]
    maxr = 0.09 * hp
    rad, cen = [], []
    for p, n in zip(P, N):
        do, di = v.walk(p, n, maxr), v.walk(p, -n, maxr)
        if do == 0 or di == 0:  # 중심이 손가락 사이의 틈에 놓인 경우
            do, di = v.walk(p, n, 0.03 * hp, True), v.walk(p, -n, 0.03 * hp, True)
        do = maxr if do is None else do
        if di is None or di > 1.5 * do:
            di = do
        rad.append((do + di) / 2)
        cen.append(p + n * (do - di) / 2)
    rad, cen = np.array(rad), np.array(cen)
    n_ = len(P)
    lo, hi = int(n_ * 0.45), int(n_ * 0.72)
    wrist = lo + int(np.argmin(_smooth(rad, 3)[lo:hi]))
    # 손은 손가락 사이의 틈을 넘어서 가장 바깥까지 잰다.
    for i in range(wrist + 1, n_):
        do = max(v.walk(P[i], N[i], rad[wrist] * 2.4, True), rad[wrist] * 0.5)
        di = max(v.walk(P[i], -N[i], rad[wrist] * 2.4, True), rad[wrist] * 0.5)
        rad[i], cen[i] = (do + di) / 2, P[i] + N[i] * (do - di) / 2
    # 어깨: 겨드랑이 위로 팔의 방향을 따라 올라간다. 바깥쪽 윤곽이 가까워지면 멈춘다.
    t0, n0 = T[:5].mean(0), N[:5].mean(0)
    t0, n0 = t0 / np.linalg.norm(t0), n0 / np.linalg.norm(n0)
    r0 = float(np.median(rad[:5]))
    ext_c, ext_r = [], []
    for k in range(1, int(0.25 * hp / step)):
        q = P[0] - t0 * step * k
        do = v.walk(q, n0, 3 * r0)
        # 팔의 축이 몸통의 기둥 안으로 들어가면 어깨의 끝으로 본다.
        if do is None or do < 0.55 * r0 or abs(q[0] - cx) < half_armpit - 0.3 * r0:
            break
        # 어깨의 근육은 팔보다 굵다. 굵기는 바깥쪽 윤곽까지의 거리를 따른다.
        ext_c.append(q)
        ext_r.append(min(max(do, 0.7 * r0), 1.7 * r0))
    n_ext = len(ext_c)
    cen = np.array(ext_c[::-1] + list(cen))
    rad = np.array(ext_r[::-1] + list(rad))
    nrm = np.array([n0] * n_ext + list(N))
    wrist += n_ext
    shoulder = min(n_ext, 1)
    # 팔이 거의 곧게 뻗어 있으면 윤곽에서 팔꿈치를 찾을 수 없으므로 비율로 정한다.
    elbow = shoulder + int(round(0.53 * (wrist - shoulder)))
    return dict(centers=cen.tolist(), radii=rad.tolist(), normals=nrm.tolist(),
                shoulder=shoulder, elbow=elbow, wrist=wrist)


def _leg(v, cx, crotch, hp, step, sg):
    ankle_row = v.bot - 0.07 * hp
    rings = []
    for r in np.arange(crotch + 3, ankle_row, step):
        side = [s for s in v.segs(r, 10) if ((s[0] + s[1]) / 2 - cx) * sg > 0]
        a, b = max(side, key=lambda s: s[1] - s[0])
        rings.append((float(r), (a + b) / 2, (b - a) / 2))
    rings = np.array(rings)
    rings[:, 1] = _smooth(rings[:, 1], 5)
    rings[:, 2] = _smooth(rings[:, 2], 3)
    toe = [s for s in v.segs(v.bot - 0.018 * hp, 10) if ((s[0] + s[1]) / 2 - cx) * sg > 0]
    toe_x = (toe[0][0] + toe[-1][1]) / 2 if toe else rings[-1][1]
    return dict(rings=rings.tolist(), toe_x=float(toe_x))


def _robust_fit(z, f, sign, thr, deg=5):
    """윤곽에서 바깥으로 튀어나온 것(손, 주머니, 묶은 머리)을 버리면서 매끈한 곡선을 맞춘다."""
    keep = np.ones(len(z), bool)
    for _ in range(6):
        c = np.polyfit(z[keep], f[keep], deg)
        res = (f - np.polyval(c, z)) * sign
        keep = res < thr
    # 곡선은 튀어나온 것을 가려내는 데에만 쓴다. 남은 점은 잰 값을 그대로 두고,
    # 버린 구간만 양옆의 값으로 잇는다. 곡선 자체를 쓰면 배와 골반의 굴곡이 뭉개지고,
    # 몸통의 아래쪽 끝에서 곡선이 흔들려서 다리와 앞뒤로 어긋난다.
    order = np.argsort(z)
    out = np.interp(z, z[order][keep[order]], f[order][keep[order]])
    return _smooth(out, 3)


def near_leg_front(v, facing, zs, min_gap=0.012, back_room=0.065, sigma=1.5):
    """옆모습에서 카메라에 가까운 다리의 앞선(화면의 x, px)을 높이마다 찾는다. 못 찾으면 nan.

    두 다리가 앞뒤로 엇갈려 서 있으면 윤곽의 앞선은 건너편 다리의 앞선이다. 가까운 다리는 건너편 다리를
    가리므로, 그 앞선은 윤곽 안에서 밝기가 가로로 가장 크게 바뀌는 자리로 보인다. 윤곽의 앞선에서
    min_gap(m)보다 뒤, 뒷선에서 back_room(m)보다 앞에서 찾는다. 돌려주는 값의 둘째는 경계의 세기다.
    """
    from scipy.ndimage import gaussian_filter
    g = gaussian_filter(v.rgb.astype(float).mean(2), sigma)
    gx = np.abs(np.gradient(g, axis=1))
    xs, st = [], []
    for z in zs:
        r = int(round(v.row(z)))
        segs = [t for t in v.segs(r) if t[1] - t[0] > 0.03 * v.S]
        if not segs:
            xs.append(np.nan); st.append(0.0); continue
        a, b = segs[0][0], segs[-1][1]
        if facing == "left":  # 화면 왼쪽이 앞
            lo, hi = int(a + min_gap * v.S), int(b - back_room * v.S)
        else:
            lo, hi = int(a + back_room * v.S), int(b - min_gap * v.S)
        if hi <= lo:
            xs.append(np.nan); st.append(0.0); continue
        row = gx[r - 2:r + 3, lo:hi].mean(0)
        xs.append(float(lo + int(np.argmax(row)))); st.append(float(row.max()))
    return np.array(xs), np.array(st)


def analyze_side(v, facing, zs_head, zs_torso, zs_leg=None):
    """옆모습에서 머리와 몸통의 앞쪽 끝과 뒤쪽 끝을 잰다. 돌려주는 값은 y(m)다.

    facing: 얼굴이 향하는 쪽("left" 또는 "right").
    """
    sg = -1.0 if facing == "left" else 1.0  # 화면에서 몸의 앞쪽 방향

    def ext(z):
        row = min(max(v.row(z), v.top + 1), v.bot - 1)
        while not v.segs(row, 1):
            row += 1
        a, b = max(v.segs(row, 1), key=lambda s: s[1] - s[0])
        return max(sg * a, sg * b), min(sg * a, sg * b)  # 앞, 뒤

    thr = 0.008 * (v.bot - v.top)
    tf, tb = np.array([ext(z) for z in zs_torso]).T
    zt = np.asarray(zs_torso)
    tf = _robust_fit(zt, tf, 1, thr)
    tb = _robust_fit(zt, tb, -1, thr)
    f0 = float(np.mean((tf + tb) / 2))
    hf, hb = np.array([ext(z) for z in zs_head]).T
    zh = np.asarray(zs_head)
    ztop, zbot = zh.max(), zh.min()
    upper = zh > zbot + 0.55 * (ztop - zbot)
    skull_back = hb[upper].min()
    centre = float(np.mean((hf[upper] + hb[upper]) / 2))
    neck_back = centre + 0.6 * (skull_back - centre)
    zmid = zbot + 0.55 * (ztop - zbot)
    cap = np.where(zh >= zmid, skull_back, neck_back + (skull_back - neck_back) * (zh - zbot) / (zmid - zbot))
    hb = np.maximum(hb, cap)  # 묶은 머리는 머리의 고리에 넣지 않는다.
    y = lambda f: (-(f - f0) / v.S)
    extra = {}
    if zs_leg is not None:  # 두 다리를 모으고 선 옆모습에서만 쓴다.
        lf, lb = np.array([ext(z) for z in zs_leg]).T
        extra = dict(leg_front=y(_smooth(lf, 5)), leg_back=y(_smooth(lb, 5)))
        nx, ns = near_leg_front(v, facing, zs_leg)
        extra.update(leg_front_near=y(sg * nx), leg_front_near_strength=ns)
    return dict(**extra, head_front=y(hf), head_back=y(hb), torso_front=y(tf), torso_back=y(tb),
                f0=f0, sign=sg)
