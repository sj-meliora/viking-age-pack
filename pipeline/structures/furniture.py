"""롱하우스 안에 두는 가구와 전리품을 Blender 스크립트로 만들어 하나씩 GLB로 내보낸다.

쓰는 법:
    python3 pipeline/structures/furniture.py <out_dir> [이름,이름,...]

만드는 것 (<out_dir>):
- <이름>.glb: 물체 하나. 1 = 1 m, 위가 +Y, 쓰는 쪽(사람이 다가가는 쪽)이 +Z다. 원점은 바닥에 닿는 면의 가운데다.
  벽에 거는 것(전리품 거치대)은 원점이 벽면 위의 바닥 높이에 있고, 벽에서 +Z 쪽으로 나온다.
  거치대에 거는 것(방패, 검)은 원점이 거는 점이다.
- furniture.blend: 모든 물체를 한 줄로 늘어놓은 Blender 파일 (그림을 굽는 데 쓴다).
- furniture.json: 물체마다 삼각형 수, 크기, 게임이 쓰는 충돌 상자, 쓰는 자리, 거치대의 거는 점.
- tex/: furniture_tex.py가 그린 텍스처.

물체 (Claude가 정한 결정, pipeline/structures/README.md에 이유를 적었다):
- bed: 상자 침대. 2.0 × 1.0 m. 머리 쪽 기둥 끝을 짐승 머리 모양으로 깎았다. 짚 매트리스(리넨 자루), 베개,
  꼭두서니 빛 양모 담요, 발치의 양털 가죽.
- table: 가대(trestle) 식탁. 1.8 × 0.75 m, 높이 0.74 m. 판자 세 장을 A자 다리 두 벌에 얹었다.
- bench: 긴 의자. 1.6 × 0.32 m, 높이 0.45 m. 두꺼운 판자를 V자로 파낸 판자 다리에 얹었다 (참고 그림 work-training.jpg).
- loot-rack: 벽에 다는 전리품 거치대. 판자 네 장의 뒤판과 나무 못. 방패 하나, 검 하나, 양옆의 빈 못 둘을 건다.
- shield: 둥근 방패. 지름 0.84 m. 붉은색과 크림색의 소용돌이(참고 그림), 쇠 꼭지, 가죽 테두리.
- sword: 검. 길이 0.92 m. 홈이 있는 날, 쇠 날밑과 손잡이 끝, 가죽을 감은 손잡이.
삼각형은 묶음의 소품 예산(300~1,500) 안에 둔다.
"""
import json
import math
import os
import random
import sys

import bpy
from mathutils import Vector, noise as mnoise

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import furniture_tex  # noqa: E402
import longhouse as lh  # noqa: E402  (Part, box, log, plate, to_object, material을 다시 쓴다)
from longhouse import Part, box, log, plate, mul  # noqa: E402

R = random.Random(5)
lh.R.seed(5)


def rnd(a, b):
    return R.uniform(a, b)


def tint(base=1.0, var=0.06):
    b = base * (1 + rnd(-var, var))
    return (b, b, b, 1.0)


WOOD_TEX = (1.0, 2.0)  # oak 텍스처 한 장 = 1 m × 2 m
WHITE = (1.0, 1.0, 1.0, 1.0)


def grid_surface(part, nu, nv, pos, uvf, col=WHITE, flip=False):
    """(i/nu, j/nv) -> 위치인 함수 pos로 격자 면을 만든다. uvf는 같은 인자로 uv를 준다."""
    ids = [[part.v(pos(i / nu, j / nv)) for i in range(nu + 1)] for j in range(nv + 1)]
    for j in range(nv):
        for i in range(nu):
            q = [ids[j][i], ids[j][i + 1], ids[j + 1][i + 1], ids[j + 1][i]]
            uv = [uvf(i / nu, j / nv), uvf((i + 1) / nu, j / nv), uvf((i + 1) / nu, (j + 1) / nv), uvf(i / nu, (j + 1) / nv)]
            c = col(i / nu, j / nv) if callable(col) else col
            if flip:
                q, uv = q[::-1], uv[::-1]
            part.face(q, uv, [c] * 4)
    return ids


def cushion(part, cx, cy, z0, lx, ly, hz, nu=8, nv=4, bulge=0.4, lump=0.012, seed=0, tex=0.5, col=WHITE, round_=0.6):
    """속을 채운 자루(매트리스, 베개). 바닥은 z0, 윗면은 가운데가 부푼다. 옆면은 둥글게 처진다.
    바닥면은 만들지 않는다(보이지 않는다)."""
    def top(u, v):
        x = cx + (u - 0.5) * lx
        y = cy + (v - 0.5) * ly
        e = min(u, 1 - u, v, 1 - v) * 2  # 가장자리 0, 가운데 1
        k = (1 - (1 - min(1.0, e * 2.2)) ** 2)
        z = z0 + hz * (round_ + (1 - round_) * k) + hz * bulge * k * 0.3
        z += lump * mnoise.noise(Vector((x * 6 + seed, y * 6, seed * 0.3)))
        # 가장자리는 안으로 조금 말려 들어간다
        sx = (u - 0.5) * 2
        sy = (v - 0.5) * 2
        x -= sx * 0.02 * (1 - k) * lx
        y -= sy * 0.02 * (1 - k) * ly
        return (x, y, z)
    ids = grid_surface(part, nu, nv, top, lambda u, v: (u * lx / tex, v * ly / tex), col)
    # 옆면: 윗면의 가장자리 고리에서 바닥까지
    ring = [ids[0][i] for i in range(nu + 1)] + [ids[j][nu] for j in range(1, nv + 1)] + \
           [ids[nv][i] for i in range(nu - 1, -1, -1)] + [ids[j][0] for j in range(nv - 1, 0, -1)]
    dist = 0.0
    prev = None
    for k in range(len(ring)):
        a = ring[k]
        b = ring[(k + 1) % len(ring)]
        pa, pb = Vector(part.V[a]), Vector(part.V[b])
        la = part.v((pa.x + (pa.x - cx) * 0.03 / max(lx, 1e-6), pa.y + (pa.y - cy) * 0.03 / max(ly, 1e-6), z0))
        lb = part.v((pb.x + (pb.x - cx) * 0.03 / max(lx, 1e-6), pb.y + (pb.y - cy) * 0.03 / max(ly, 1e-6), z0))
        seg = (pb - pa).length
        part.face([la, lb, b, a], [(dist / tex, 0), ((dist + seg) / tex, 0), ((dist + seg) / tex, hz / tex), (dist / tex, hz / tex)],
                  [mul(col, 0.8)] * 2 + [col] * 2 if not callable(col) else [WHITE] * 4)
        dist += seg
    return top


# ---------------------------------------------------------------- 침대

def bed():
    """상자 침대. Blender 좌표: x가 길이(머리는 +x), y가 폭(쓰는 쪽은 -y, 게임의 +Z), z가 위."""
    L, W = 2.0, 1.0
    wood = Part("bed_wood", "oak")
    cloth = Part("bed_linen", "linen")
    wool = Part("bed_wool", "wool")
    fur = Part("bed_fleece", "fleece")
    hl, hw = L / 2, W / 2
    post = 0.045  # 기둥의 반폭
    side_top = 0.50
    # 네 기둥: 머리 쪽은 높고 끝에 짐승 머리, 발 쪽은 낮다
    for sx, top in ((1, 1.02), (-1, 0.66)):
        for sy in (-1, 1):
            c = (sx * (hl - post), sy * (hw - post), top / 2)
            box(wood, c, (post, 0, 0), (0, post, 0), (0, 0, top / 2), tint(0.95), grain=2, tex=WOOD_TEX)
            # 기둥 머리: 뭉툭한 꼭대기
            box(wood, (c[0], c[1], top + 0.02), (post * 0.8, 0, 0), (0, post * 0.8, 0), (0, 0, 0.02), tint(1.0), grain=2, tex=WOOD_TEX)
    # 머리 쪽 기둥의 짐승 머리: 안쪽(침대 쪽)을 보고 목을 굽힌다. 목, 머리, 주둥이의 세 토막.
    for sy in (-1, 1):
        x0, y0 = hl - post, sy * (hw - post)
        z = 1.04
        log(wood, (x0, y0, z), (x0 - 0.05, y0, z + 0.12), 0.040, 0.034, tint(1.0), sides=6, segs=1, tex=WOOD_TEX)
        log(wood, (x0 - 0.05, y0, z + 0.12), (x0 - 0.15, y0, z + 0.14), 0.036, 0.026, tint(1.0), sides=6, segs=1, tex=WOOD_TEX)
        log(wood, (x0 - 0.15, y0, z + 0.14), (x0 - 0.23, y0, z + 0.11), 0.024, 0.014, tint(1.0), sides=5, segs=1, tex=WOOD_TEX)
        # 귀
        log(wood, (x0 - 0.06, y0, z + 0.15), (x0 - 0.03, y0 + 0.012 * sy, z + 0.21), 0.012, 0.004, tint(1.0), sides=4, segs=1, tex=WOOD_TEX)
    # 옆판 (긴 쪽), 머리판, 발판: 바닥에서 띄운 두꺼운 판자
    t = 0.028
    for sy in (-1, 1):
        for z0, z1 in ((0.12, 0.31), (0.31, side_top)):
            box(wood, (0, sy * (hw - post), (z0 + z1) / 2), (hl - 2 * post, 0, 0), (0, t, 0), (0, 0, (z1 - z0) / 2 - 0.004),
                tint(0.95), grain=0, tex=WOOD_TEX)
    for sx, top in ((1, 0.86), (-1, 0.56)):
        rows = [(0.12, 0.34), (0.34, top)] if top < 0.7 else [(0.12, 0.34), (0.34, 0.60), (0.60, top)]
        for z0, z1 in rows:
            box(wood, (sx * (hl - post), 0, (z0 + z1) / 2), (t, 0, 0), (0, hw - 2 * post, 0), (0, 0, (z1 - z0) / 2 - 0.004),
                tint(0.95), grain=1, tex=WOOD_TEX)
    # 머리판 위의 가로대: 짐승 머리 사이를 잇는다
    box(wood, (hl - post, 0, 0.90), (0.03, 0, 0), (0, hw - post, 0), (0, 0, 0.03), tint(1.0), grain=1, tex=WOOD_TEX)
    # 바닥판 (매트리스 밑): 보이지 않는 곳이라 한 장
    box(wood, (0, 0, 0.20), (hl - 2 * post, 0, 0), (0, hw - 2 * post, 0), (0, 0, 0.012), tint(0.8), grain=0, tex=WOOD_TEX,
        skip=("-z",))
    # 짚 매트리스: 틀 안을 채우고 옆판보다 조금 낮다
    mx0, mx1 = -hl + post + t + 0.01, hl - post - t - 0.01
    my = hw - post - t - 0.01
    mtop = cushion(cloth, (mx0 + mx1) / 2, 0, 0.212, mx1 - mx0, 2 * my, 0.20, nu=10, nv=5, lump=0.014, seed=1, col=tint(1.0, 0.0))
    mat_top = 0.212 + 0.20 * 1.05
    # 베개: 머리 쪽
    cushion(cloth, mx1 - 0.22, 0, mat_top - 0.03, 0.36, 2 * my - 0.12, 0.11, nu=6, nv=4, lump=0.01, seed=7, bulge=0.8,
            col=tint(1.05, 0.0), round_=0.3)
    # 담요: 발 쪽에서 베개 앞까지 매트리스 위에 덮고, 머리 쪽 끝을 한 번 접었다. 옆은 틀 안으로 처진다.
    bx0, bx1 = mx0 - 0.005, mx1 - 0.44
    by = my + 0.005

    def blanket(u, v, z_add=0.0):
        x = bx0 + (bx1 - bx0) * u
        y = -by + 2 * by * v
        # 매트리스의 윗면(같은 x, y)을 따르고, 두께와 주름만큼 띄운다
        mu = min(max((x - mx0) / (mx1 - mx0), 0.0), 1.0)
        mv = min(max(v, 0.0), 1.0)
        z = mtop(mu, mv)[2] + 0.028 + z_add
        e = min(v, 1 - v) * 2
        k = 1 - (1 - min(1.0, e * 3.0)) ** 2
        z += 0.010 * (0.5 + 0.5 * mnoise.noise(Vector((x * 4.0, y * 4.0, 2.0)))) * k  # 주름 (위로만)
        z += 0.008 * (0.5 + 0.5 * math.sin(x * 9.0 + y * 3.0)) * k
        return (x, y, z)

    grid_surface(wool, 12, 8, blanket, lambda u, v: (v * 2 * by, 0.90 - (1 - u) * (bx1 - bx0)))
    # 접은 끝: 담요의 머리 쪽 끝을 뒤로 한 번 접어 둥근 테를 만든다
    nseg = 8
    ring_prev = None
    # 반 바퀴를 말아 올린 뒤 담요 위에 12 cm를 겹쳐 눕힌다. 그래야 말린 관의 안쪽이 보이지 않는다.
    for k in range(5):
        a = math.pi * min(k, 3) / 3
        pts = []
        for j in range(nseg + 1):
            v = j / nseg
            x, y, z = blanket(1.0, v)
            r = 0.022
            if k < 4:
                pts.append(wool.v((x + r * math.sin(a), y, z + r - r * math.cos(a))))
            else:
                x2, y2, z2 = blanket(1.0 - 0.12 / (bx1 - bx0), v)
                pts.append(wool.v((x2, y2, z2 + 2 * r - 0.004)))
        if ring_prev:
            for j in range(nseg):
                wool.face([ring_prev[j], ring_prev[j + 1], pts[j + 1], pts[j]],
                          [(j / nseg * 2 * by, 0.90 + 0.02 * (k - 1)), ((j + 1) / nseg * 2 * by, 0.90 + 0.02 * (k - 1)),
                           ((j + 1) / nseg * 2 * by, 0.90 + 0.02 * k), (j / nseg * 2 * by, 0.90 + 0.02 * k)], [WHITE] * 4)
        ring_prev = pts
    # 담요의 발 쪽 끝은 발판 안으로 늘어뜨린다
    pts0 = [wool.v(blanket(0.0, j / nseg)) for j in range(nseg + 1)]
    pts1 = [wool.v((blanket(0.0, j / nseg)[0] - 0.012, blanket(0.0, j / nseg)[1], 0.26)) for j in range(nseg + 1)]
    for j in range(nseg):
        wool.face([pts1[j], pts0[j], pts0[j + 1], pts1[j + 1]],
                  [(j / nseg * 2 * by, 0.90 - (bx1 - bx0) - 0.06), (j / nseg * 2 * by, 0.90 - (bx1 - bx0)),
                   ((j + 1) / nseg * 2 * by, 0.90 - (bx1 - bx0)), ((j + 1) / nseg * 2 * by, 0.90 - (bx1 - bx0) - 0.06)],
                  [mul(WHITE, 0.7)] + [WHITE] * 2 + [mul(WHITE, 0.7)])  # 발 쪽(-x)을 본다
    # 양털 가죽: 발치에 비스듬히 펼쳐 둔다. 짐승 가죽 모양의 울퉁불퉁한 윤곽.
    cx, cy, rot = bx0 + 0.42, 0.02, math.radians(12)
    outline = []
    n = 18
    for k in range(n):
        a = math.tau * k / n
        rx, ry = 0.36, 0.30
        # 네 다리 자리가 조금 나온다
        leg = 0.18 * max(0.0, math.cos(2 * (a - math.pi / 4))) ** 8 + 0.18 * max(0.0, math.cos(2 * (a + math.pi / 4))) ** 8
        rr = 1 + leg + 0.08 * math.sin(5 * a + 1.3)
        outline.append((rx * rr * math.cos(a), ry * rr * math.sin(a)))
    # 담요 위를 따르는 동심 고리로 짠다. 가운데는 털이 두툼하고 가장자리로 갈수록 얇아진다.
    def under(x, y):
        u = (x - bx0) / (bx1 - bx0)
        v = (y + by) / (2 * by)
        if 0 <= v <= 1:
            return blanket(min(max(u, 0), 1), v)[2]
        return side_top
    fracs = [0.0, 0.25, 0.5, 0.7, 0.85, 0.95, 1.0]
    rings = []
    for f in fracs:
        thick = 0.006 + 0.030 * (1 - f ** 5)
        row = []
        for k, (ox, oy) in enumerate(outline if f > 0 else outline[:1]):
            lx_, ly_ = ox * f, oy * f
            x = cx + lx_ * math.cos(rot) - ly_ * math.sin(rot)
            y = cy + lx_ * math.sin(rot) + ly_ * math.cos(rot)
            tuft = 0.008 * mnoise.noise(Vector((x * 14.0, y * 14.0, 5.0))) * (1 - f ** 3)
            row.append(fur.v((x, y, under(x, y) + thick + tuft)))
        rings.append(row)
    def fuv(k, f):
        ox, oy = outline[k % n]
        return (0.5 + ox * f, 0.5 + oy * f)
    shade = lambda f: mul(WHITE, 1.0 - 0.15 * f ** 3)
    for k in range(n):
        j = (k + 1) % n
        fur.face([rings[0][0], rings[1][k], rings[1][j]], [(0.5, 0.5), fuv(k, fracs[1]), fuv(j, fracs[1])],
                 [WHITE, shade(fracs[1]), shade(fracs[1])])
    for r in range(1, len(fracs) - 1):
        f0, f1 = fracs[r], fracs[r + 1]
        for k in range(n):
            j = (k + 1) % n
            fur.face([rings[r][k], rings[r + 1][k], rings[r + 1][j], rings[r][j]],
                     [fuv(k, f0), fuv(k, f1), fuv(j, f1), fuv(j, f0)], [shade(f0), shade(f1), shade(f1), shade(f0)])
    # 가죽의 가장자리: 바깥 고리에서 담요까지 내려 붙인다
    for k in range(n):
        j = (k + 1) % n
        a, b = Vector(fur.V[rings[-1][k]]), Vector(fur.V[rings[-1][j]])
        a2 = fur.v((a.x, a.y, under(a.x, a.y) - 0.004))
        b2 = fur.v((b.x, b.y, under(b.x, b.y) - 0.004))
        fur.face([a2, b2, rings[-1][j], rings[-1][k]], [fuv(k, 1.02), fuv(j, 1.02), fuv(j, 1.0), fuv(k, 1.0)],
                 [mul(WHITE, 0.6)] * 2 + [shade(1.0)] * 2)
    info = {
        "size": [L, W, 1.25],
        # 게임의 충돌 상자: 원점 기준의 (x, z) 반폭 (게임 좌표, z는 쓰는 쪽)
        "collide": {"c": [0.0, 0.0], "h": [hl, hw]},
        "use": {"pos": [0.0, hw + 0.45], "yaw": 180, "note": "침대 옆에 서서 침대를 본다"},
    }
    return [wood, cloth, wool, fur], info


def tilted_box(part, p0, p1, hx, hn, col, grain=2, tex=WOOD_TEX, side=(1, 0, 0)):
    """p0에서 p1까지 기운 각목. hx는 side 방향의 반폭, hn은 그와 수직인 반폭."""
    p0, p1 = Vector(p0), Vector(p1)
    az = (p1 - p0) / 2
    ax = Vector(side).normalized() * hx
    ay = az.cross(ax).normalized() * hn
    box(part, (p0 + p1) / 2, ax, ay, az, col, grain=grain, tex=tex)


# ---------------------------------------------------------------- 식탁

def table():
    """가대 식탁. Blender 좌표: x가 길이, y가 폭(쓰는 쪽은 -y), z가 위. 판자 세 장을 A자 다리 두 벌에 얹었다."""
    L, W, H = 1.8, 0.75, 0.74
    wood = Part("table_wood", "oak")
    tt = 0.04  # 상판 두께
    # 상판: 판자 세 장. 길이와 끝이 조금씩 다르다
    bw = W / 3
    for k in range(3):
        y = -W / 2 + bw * (k + 0.5)
        dx = rnd(-0.015, 0.015)
        box(wood, (dx, y, H - tt / 2), (L / 2 + rnd(-0.01, 0.01), 0, 0), (0, bw / 2 - 0.003, 0), (0, 0, tt / 2), tint(1.0),
            grain=0, tex=WOOD_TEX)
    # 가대 두 벌: 상판 밑의 가로대, 벌어진 다리 둘, 아래 가로대
    for sx in (-1, 1):
        x = sx * 0.62
        zb = H - tt  # 가로대의 윗면
        box(wood, (x, 0, zb - 0.025), (0.03, 0, 0), (0, W / 2 - 0.03, 0), (0, 0, 0.025), tint(0.95), grain=1, tex=WOOD_TEX)
        for sy in (-1, 1):
            tilted_box(wood, (x, sy * 0.30, 0.0), (x, sy * 0.15, zb - 0.05), 0.028, 0.022, tint(0.95))
        box(wood, (x, 0, 0.26), (0.022, 0, 0), (0, 0.255, 0), (0, 0, 0.03), tint(0.95), grain=1, tex=WOOD_TEX)
    # 두 가대를 잇는 긴 버팀대: 가로대를 꿰뚫고 나와 쐐기로 죈다
    box(wood, (0, 0, 0.26), (0.62 + 0.09, 0, 0), (0, 0.022, 0), (0, 0, 0.026), tint(0.9), grain=0, tex=WOOD_TEX)
    for sx in (-1, 1):
        box(wood, (sx * 0.68, 0, 0.26), (0.012, 0, 0), (0, 0.034, 0), (0, 0, 0.045), tint(1.05), grain=2, tex=WOOD_TEX)
    info = {
        "size": [L, W, H],
        "collide": {"c": [0.0, 0.0], "h": [L / 2, W / 2]},
        "use": {"pos": [0.0, W / 2 + 0.45], "yaw": 180, "note": "식탁 앞에 서서 식탁을 본다"},
    }
    return [wood], info


# ---------------------------------------------------------------- 긴 의자

def bench():
    """긴 의자. 두꺼운 판자를 V자로 파낸 판자 다리 둘에 얹었다. 다리는 바깥으로 조금 벌어진다."""
    L, D, H = 1.6, 0.32, 0.45
    wood = Part("bench_wood", "oak")
    st = 0.06
    box(wood, (0, 0, H - st / 2), (L / 2, 0, 0), (0, D / 2, 0), (0, 0, st / 2), tint(1.0), grain=0, tex=WOOD_TEX)
    a = math.radians(8)
    th = 0.045
    hd = D / 2 - 0.02
    top = (H - st) / math.cos(a)
    # 다리의 윤곽 (s: 결을 따라 위로, n: 폭). 아래를 V자로 파내어 발이 둘이다
    outline = [(0, -hd), (top, -hd + 0.015), (top, hd - 0.015), (0, hd), (0, 0.05), (0.10, 0.0), (0, -0.05)]
    for sx in (-1, 1):
        x0 = sx * 0.58
        su = Vector((-sx * math.sin(a), 0, math.cos(a)))
        sn = Vector((0, 1, 0))
        out = su.cross(sn).normalized()
        origin = Vector((x0 + sx * 0.03, 0, 0)) - out * (th / 2)
        plate(wood, outline, origin, su, sn, out, th, tint(0.95), tex=WOOD_TEX)
        # 다리가 앉는 판을 꿰뚫고 나온 촉
        box(wood, (x0 - sx * 0.02, 0, H + 0.004), (0.024, 0, 0), (0, 0.04, 0), (0, 0, 0.006), tint(1.1), grain=1, tex=WOOD_TEX,
            skip=("-z",))
    info = {
        "size": [L, D, H],
        "collide": {"c": [0.0, 0.0], "h": [L / 2, D / 2]},
        "use": {"pos": [0.0, D / 2 + 0.35], "yaw": 180, "note": "앉는 자리"},
    }
    return [wood], info


# ---------------------------------------------------------------- 전리품 거치대

RACK_W = 1.6
RACK_SHIELD = (0.0, 1.55)  # (x, 높이): 방패의 가운데
RACK_SWORD = (-0.30, 1.037)  # 검의 날밑 가운데


def loot_rack():
    """벽에 거는 전리품 거치대. Blender 좌표: x가 폭, 벽면이 y = 0이고 거치대는 -y(게임의 +Z)로 나온다. z가 위.
    세로 판자 다섯 장의 뒤판을 가로 띠장 둘로 묶고, 나무 못을 박았다. 원점은 벽면 위의 바닥 높이다."""
    wood = Part("rack_wood", "oak")
    bt = 0.025  # 뒤판 두께
    n = 5
    pw = RACK_W / n
    z0 = 0.80
    # 윗변은 가운데가 높은 낮은 박공 모양으로 비스듬히 자른다
    ztop = lambda x: 2.22 - 0.16 * abs(x) / (RACK_W / 2)
    for k in range(n):
        xa = -RACK_W / 2 + pw * k + 0.004
        xb = xa + pw - 0.008
        dz = rnd(-0.008, 0.008)
        # 윤곽 (s: 위로, n: x)
        outline = [(0.0, xa), (ztop(xa) - z0 + dz, xa), (ztop(xb) - z0 + dz, xb), (0.0, xb)]
        plate(wood, outline, (0, -bt, z0), Vector((0, 0, 1)), Vector((1, 0, 0)), Vector((0, 1, 0)), bt, tint(0.92), tex=WOOD_TEX)
    # 띠장: 앞에 가로로 둘
    for zc in (0.88, 1.99):
        box(wood, (0, -bt - 0.012, zc), (RACK_W / 2 + 0.03, 0, 0), (0, 0.012, 0), (0, 0, 0.04), tint(0.85), grain=0,
            tex=WOOD_TEX, skip=("+y",))
    # 못: 짧은 나무 못. 앞으로 조금 들려 있다
    def peg(x, z, Ln=0.075):
        log(wood, (x, -bt, z), (x, -bt - Ln, z + 0.012), 0.011, 0.010, tint(1.1), sides=5, segs=1, tex=WOOD_TEX, caps=(False, True))
    sx, sz = RACK_SWORD
    peg(sx + 0.12, sz - 0.037, 0.08)
    peg(sx + 0.60, sz - 0.037, 0.08)
    peg(RACK_SHIELD[0], RACK_SHIELD[1] + 0.08, 0.05)  # 방패 손잡이를 거는 못 (방패에 가려진다)
    for x in (-0.62, 0.62):
        peg(x, 1.80)
    # 게임 좌표 (x, 높이, 벽에서 나온 거리)
    mounts = {
        "shield": {"pos": [RACK_SHIELD[0], RACK_SHIELD[1], 0.065], "item": "shield"},
        "sword": {"pos": [RACK_SWORD[0], RACK_SWORD[1], 0.058], "item": "sword"},
        "spare-left": {"pos": [-0.62, 1.83, 0.07], "item": None, "note": "다음 전리품 (투구, 도끼, 뿔잔)"},
        "spare-right": {"pos": [0.62, 1.83, 0.07], "item": None, "note": "다음 전리품"},
    }
    info = {
        "size": [RACK_W, 0.1, 2.22],
        "wall": True,
        "collide": {"c": [0.0, 0.07], "h": [RACK_W / 2, 0.07]},
        "use": {"pos": [0.0, 0.95], "yaw": 180, "note": "거치대 앞에 서서 전리품을 본다"},
        "mounts": mounts,
    }
    return [wood], info


# ---------------------------------------------------------------- 방패

def shield():
    """둥근 방패. 지름 0.84 m. Blender 좌표: 앞면이 -y(게임의 +Z), 원판은 x-z 평면이다.
    원점은 뒷면의 가운데(거치대의 못에 거는 점)다."""
    R0 = 0.42
    t = 0.01
    face = Part("shield_board", "shield")
    rim = Part("shield_rim", "leather")
    iron = Part("shield_iron", "iron")
    sides = 32
    boss_r, flange_r = 0.075, 0.092

    def fuv(x, z):  # 앞면: 아틀라스의 왼쪽 절반, 1 m = 반 장
        return (0.25 + x * 0.5, 0.5 + z)

    def buv(x, z):  # 뒷면: 오른쪽 절반, 좌우를 뒤집어 판자의 이음매를 맞춘다
        return (0.75 - x * 0.5, 0.5 + z)

    ring = lambda r, y: [(r * math.cos(math.tau * k / sides), y, r * math.sin(math.tau * k / sides)) for k in range(sides)]
    # 앞면: 쇠 꼭지 둘레에서 가장자리까지 고리 두 개 (살짝 볼록하다)
    radii = [flange_r - 0.004, 0.24, R0 - 0.012]
    rings = [[face.v((x, y - 0.002 * (1 - r / R0), z)) for (x, y, z) in ring(r, -t)] for r in radii]
    for a, b in zip(rings[:-1], rings[1:]):
        for k in range(sides):
            j = (k + 1) % sides
            ids = [a[k], b[k], b[j], a[j]]  # 앞(-y)을 본다
            P = [face.V[i] for i in ids]
            face.face(ids, [fuv(p[0], p[2]) for p in P], [WHITE] * 4)
    # 뒷면: 가운데의 손 구멍은 손잡이에 가려지므로 막는다
    bc = face.v((0, 0, 0))
    bring = [face.v(p) for p in ring(R0 - 0.012, 0.0)]
    for k in range(sides):
        j = (k + 1) % sides
        P = [face.V[i] for i in (bc, bring[j], bring[k])]
        face.face([bc, bring[j], bring[k]], [buv(p[0], p[2]) for p in P], [mul(WHITE, 0.95)] * 3)
    # 가죽 테두리: 앞면과 뒷면을 1.5 cm 덮고 가장자리를 감싼다
    prof = [(R0 - 0.016, -t - 0.0025), (R0 - 0.002, -t - 0.002), (R0 + 0.003, -t * 0.5), (R0 - 0.002, 0.002), (R0 - 0.016, 0.0025)]
    rr = [[rim.v((r * math.cos(math.tau * k / sides), y, r * math.sin(math.tau * k / sides))) for k in range(sides)] for r, y in prof]
    circ = math.tau * R0
    for m in range(len(prof) - 1):
        for k in range(sides):
            j = (k + 1) % sides
            u0, u1 = circ * k / sides / 0.25, circ * (k + 1) / sides / 0.25
            rim.face([rr[m][k], rr[m + 1][k], rr[m + 1][j], rr[m][j]], [(u0, m * 0.03), (u0, (m + 1) * 0.03), (u1, (m + 1) * 0.03), (u1, m * 0.03)],
                     [WHITE] * 4)  # 바깥을 본다
    # 쇠 꼭지: 테(flange), 둥근 지붕
    bs = 16
    def bring_(r, y):
        return [iron.v((r * math.cos(math.tau * k / bs), y, r * math.sin(math.tau * k / bs))) for k in range(bs)]
    prof_b = [(flange_r, -t - 0.001), (flange_r - 0.002, -t - 0.006), (boss_r, -t - 0.007)]
    for k in range(1, 5):
        a = math.pi / 2 * k / 5
        prof_b.append((boss_r * math.cos(a), -t - 0.007 - 0.055 * math.sin(a)))
    rings_b = [bring_(r, y) for r, y in prof_b]
    top = iron.v((0, -t - 0.064, 0))
    for m in range(len(rings_b) - 1):
        for k in range(bs):
            j = (k + 1) % bs
            ids = [rings_b[m][k], rings_b[m][j], rings_b[m + 1][j], rings_b[m + 1][k]]
            iron.face(ids, [(iron.V[i][0] / 0.25 + 0.5, iron.V[i][2] / 0.25 + 0.5) for i in ids], [WHITE] * 4)
    for k in range(bs):
        j = (k + 1) % bs
        ids = [rings_b[-1][k], rings_b[-1][j], top]
        iron.face(ids, [(iron.V[i][0] / 0.25 + 0.5, iron.V[i][2] / 0.25 + 0.5) for i in ids], [mul(WHITE, 1.1)] * 3)
    # 꼭지를 박은 징 넷
    for k in range(4):
        a = math.tau * k / 4 + math.pi / 4
        x, z = (flange_r - 0.008) * math.cos(a), (flange_r - 0.008) * math.sin(a)
        box(iron, (x, -t - 0.0045, z), (0.005, 0, 0), (0, 0.0025, 0), (0, 0, 0.005), WHITE, tex=(0.25, 0.25), skip=("+y",))
    # 뒷면의 손잡이: 가로로 걸친 나무 막대 (판자와 같은 아틀라스의 뒷면)
    wood = Part("shield_grip", "oak")
    box(wood, (0, 0.016, 0), (0.20, 0, 0), (0, 0.014, 0), (0, 0, 0.024), tint(0.9), grain=0, tex=WOOD_TEX, skip=("-y",))
    info = {"size": [2 * R0, 0.08, 2 * R0], "hang": "뒷면의 가운데"}
    return [face, rim, iron, wood], info


# ---------------------------------------------------------------- 검

def sword():
    """검. 길이 0.92 m. Blender 좌표: 날은 +x로 뻗고, 날의 넓은 면이 -y(게임의 +Z)를 본다. 원점은 날밑의 가운데다."""
    steel = Part("sword_blade", "steel")
    iron = Part("sword_iron", "iron")
    grip = Part("sword_grip", "leather")
    BL = 0.76
    # 날: 여섯 모의 단면(양쪽 날, 앞뒤의 넓은 면). 끝으로 가며 좁아지고 끝에서 모인다.
    stations = [(0.0, 0.028), (0.25, 0.026), (0.5, 0.024), (0.68, 0.021), (0.73, 0.012)]
    t = 0.0035

    def section(x, w):
        return [(x, 0.0, w), (x, -t, 0.45 * w), (x, -t, -0.45 * w), (x, 0.0, -w), (x, t, -0.45 * w), (x, t, 0.45 * w)]
    rings = [[steel.v(p) for p in section(x, w)] for x, w in stations]
    W0 = stations[0][1]

    def uv(i, x):
        z = steel.V[i][2]
        return (0.5 + z / (2 * W0), 1.0 - x / BL)
    for m in range(len(stations) - 1):
        xa, xb = stations[m][0], stations[m + 1][0]
        for k in range(6):
            j = (k + 1) % 6
            ids = [rings[m][k], rings[m][j], rings[m + 1][j], rings[m + 1][k]]
            steel.face(ids, [uv(ids[0], xa), uv(ids[1], xa), uv(ids[2], xb), uv(ids[3], xb)], [WHITE] * 4)
    tip = steel.v((BL, 0, 0))
    for k in range(6):
        j = (k + 1) % 6
        ids = [rings[-1][k], rings[-1][j], tip]
        steel.face(ids, [uv(ids[0], 0.73), uv(ids[1], 0.73), (0.5, 0.0)], [WHITE] * 3)
    # 날밑: 쇠 막대
    box(iron, (-0.011, 0, 0), (0.011, 0, 0), (0, 0.016, 0), (0, 0, 0.092), WHITE, grain=2, tex=(0.25, 0.25))
    # 손잡이: 가죽을 감았다
    log(grip, (-0.022, 0, 0), (-0.112, 0, 0), 0.0155, 0.0165, mul(WHITE, 0.7), sides=6, segs=3, tex=(0.25, 0.25), caps=(False, False))
    # 손잡이 끝(pommel): 아래 막대와 세 갈래로 둥근 머리
    box(iron, (-0.12, 0, 0), (0.009, 0, 0), (0, 0.017, 0), (0, 0, 0.042), WHITE, grain=2, tex=(0.25, 0.25))
    log(iron, (-0.143, 0, -0.036), (-0.143, 0, 0.036), 0.017, 0.017, WHITE, sides=8, segs=2, bow=0.006, tex=(0.25, 0.25),
        twist=math.pi)
    info = {"size": [0.92, 0.04, 0.19], "hang": "날밑의 가운데"}
    return [steel, iron, grip], info


OBJECTS = {"bed": bed, "table": table, "bench": bench, "loot-rack": loot_rack, "shield": shield, "sword": sword}

MATS = {
    # 이름: (색, 노멀, 거칠기, 반사, 금속성)
    "oak": ("oak-color.jpg", "oak-normal.png", 0.72, 0.3, 0.0),
    "linen": ("linen-color.jpg", "linen-normal.jpg", 0.95, 0.15, 0.0),
    "wool": ("wool-color.jpg", "wool-normal.jpg", 0.97, 0.12, 0.0),
    "fleece": ("fleece-color.jpg", "fleece-normal.jpg", 0.98, 0.1, 0.0),
    "iron": ("iron-color.jpg", "iron-normal.jpg", 0.62, 0.5, 0.45),
    "steel": ("blade-color.jpg", "blade-normal.jpg", 0.32, 0.5, 1.0),
    "leather": ("leather-color.jpg", "leather-normal.jpg", 0.7, 0.3, 0.0),
    "shield": ("shield-color.jpg", "shield-normal.jpg", 0.75, 0.3, 0.0),
}


def make_materials(tex_dir):
    out = {}
    for name, (c, n, rough, spec, metal) in MATS.items():
        m = lh.material(name, tex_dir, c, n, rough=rough, spec=spec)
        m.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = metal
        out[name] = m
    return out


def export_one(name, obs, out):
    bpy.ops.object.select_all(action="DESELECT")
    for ob in obs:
        ob.select_set(True)
    path = os.path.join(out, f"{name}.glb")
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
        export_image_format="AUTO", export_vertex_color="ACTIVE", export_normals=True, export_tangents=False,
    )
    return path


def main(out, names):
    os.makedirs(out, exist_ok=True)
    tex_dir = os.path.join(out, "tex")
    furniture_tex.make_all(tex_dir)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = make_materials(tex_dir)
    info = {}
    xoff = 0.0
    for name in names:
        parts, meta = OBJECTS[name]()
        obs = []
        tris = {}
        for p in parts:
            if not p.F:
                continue
            ob = lh.to_object(p, mats[p.mat])
            obs.append(ob)
            tris[p.name] = sum(len(f[0]) - 2 for f in p.F)
        root = bpy.data.objects.new(name, None)
        bpy.context.scene.collection.objects.link(root)
        for ob in obs:
            ob.parent = root
        glb = export_one(name, obs + [root], out)
        # .blend에서는 한 줄로 늘어놓는다
        root.location.x = xoff
        xoff += meta["size"][0] + 0.8
        xs = [v[0] for p in parts for v in p.V]
        ys = [v[1] for p in parts for v in p.V]
        zs = [v[2] for p in parts for v in p.V]
        meta.update({"tris": tris, "tris_total": sum(tris.values()),
                     "bbox": [[round(min(xs), 3), round(min(ys), 3), round(min(zs), 3)], [round(max(xs), 3), round(max(ys), 3), round(max(zs), 3)]],
                     "glb_mb": round(os.path.getsize(glb) / 1e6, 2)})
        info[name] = meta
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "furniture.blend"))
    path = os.path.join(out, "furniture.json")
    old = json.load(open(path)) if os.path.exists(path) else {}
    old.update(info)
    with open(path, "w") as f:
        json.dump(old, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: (v["tris_total"], v["glb_mb"]) for k, v in info.items()}, ensure_ascii=False))


if __name__ == "__main__":
    out = sys.argv[1]
    names = sys.argv[2].split(",") if len(sys.argv) > 2 else list(OBJECTS)
    main(out, names)
