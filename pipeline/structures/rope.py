"""감긴 밧줄: 줄 무늬의 그림과, 그 그림을 입히는 띠. (#22, Claude가 정한 결정)

쓰는 법:
    python3 pipeline/structures/rope.py <out_dir>        # pipeline/results/farm 에 rope.png, rope_nrm.png

줄을 한 바퀴마다 각기둥으로 만들면(굵기 2.5 cm) 몇 걸음만 떨어져도 줄과 틈이 화소보다 가늘어져서, 걸을 때 무늬가 일렁인다.
폰에서 사용자가 찾았다. 그래서 감긴 줄은 통째로 매끈한 띠 하나로 만들고, 줄과 꼬임은 그림(색과 노멀)에 둔다. 그림은 멀어지면
밉맵이 고르게 섞어 주어서 일렁이지 않는다.
그림은 가로가 줄의 길이, 세로가 감긴 줄 여섯 바퀴다. 네 변이 이어진다. 한 변은 실제로 SPAN(m)이다.
"""
import math
import os
import sys

SPAN = 0.20   # 그림 한 변의 실제 길이 (m). 줄 하나의 굵기는 3.3 cm
TURNS = 6
WEAR = (1.06, 0.80, 0.98, 0.62, 0.92, 0.70)  # 바퀴마다 때 탄 정도. 줄의 틈이 녹는 거리에서도 감긴 줄로 보이게 한다


def tex(out, n=512, seed=5):
    import numpy as np
    from PIL import Image
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:n, 0:n] / n

    def noise(fx, fy, k):
        """이어지는 잡음: 주기가 정수인 물결을 여럿 더한다."""
        o = np.zeros((n, n))
        for _ in range(k):
            a, b = rng.integers(max(1, fx // 2), fx + 1), rng.integers(-fy, fy + 1)
            o += np.cos(2 * math.pi * (a * x + b * y) + rng.uniform(0, 2 * math.pi))
        return o / math.sqrt(k / 2)
    wob = 0.05 * noise(3, 0, 4)  # 줄이 곧지 않고 조금 굽는다
    t = y * TURNS + wob
    row = np.floor(t).astype(int) % TURNS
    v = (t % 1.0) * 2 - 1                          # 줄의 단면에서 -1..1
    body = np.sqrt(np.clip(1 - (v * 0.97) ** 2, 0, 1))
    # 세 가닥의 꼬임: 줄을 따라 비스듬한 골. 단면의 가장자리로 갈수록 더 눕는다
    ph = np.array(rng.uniform(0, 1, TURNS))[row]
    s = (x * 11 + ph + 0.42 * np.arcsin(np.clip(v, -1, 1)) / (math.pi / 2)) % 1.0
    lay = np.sin(math.pi * s) ** 0.6
    fib = 0.5 * noise(60, 40, 26) + 0.5 * noise(120, 60, 26)
    h = body * (0.80 + 0.20 * lay) + 0.012 * fib
    # 색: 바랜 삼. 골과 줄 사이는 어둡다
    ao = np.clip(0.16 + 0.84 * body ** 0.8, 0, 1) * (0.70 + 0.30 * lay)
    tone = np.array(WEAR)[row] * (1 + 0.05 * noise(5, 3, 8)) * (1 + 0.06 * fib)
    base = np.array([0.200, 0.146, 0.086])        # 선형 색. 말뚝의 바랜 나무보다 누렇고 어둡다
    c = np.clip(base[None, None] * (ao * tone)[..., None], 0, 1)
    srgb = np.where(c < 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)
    Image.fromarray((srgb * 255 + 0.5).astype(np.uint8)).save(os.path.join(out, "rope.png"), optimize=True)
    d = 0.5 * SPAN / TURNS * h                     # 실제 높이 (m)
    px = SPAN / n
    gx = (np.roll(d, -1, 1) - np.roll(d, 1, 1)) / (2 * px)
    gy = (np.roll(d, -1, 0) - np.roll(d, 1, 0)) / (2 * px)
    m = np.stack([-gx, gy, np.ones_like(gx)], -1)  # 초록은 위쪽이 밝다 (glTF, Godot)
    m[..., :2] = np.clip(m[..., :2], -1.6, 1.6)
    m /= np.linalg.norm(m, axis=-1, keepdims=True)
    Image.fromarray(((m * 0.5 + 0.5) * 255 + 0.5).astype(np.uint8)).save(os.path.join(out, "rope_nrm.png"), optimize=True)


def _lathe(part, prof, uvs, c, col, sides):
    """(반지름, 높이)의 줄을 세로축으로 돌린다. 옆으로는 한 바퀴의 길이만큼 그림이 되풀이된다."""
    from mathutils import Vector
    R = max(p[0] for p in prof)
    rep = max(1, round(math.tau * R / SPAN))
    c = Vector(c)
    ids = [[part.v(c + Vector((r * math.cos(math.tau * i / sides), r * math.sin(math.tau * i / sides), z))) for i in range(sides)] for r, z in prof]
    for j in range(len(prof) - 1):
        for i in range(sides):
            k = (i + 1) % sides
            q = [ids[j][i], ids[j][k], ids[j + 1][k], ids[j + 1][i]]
            u0, u1 = rep * i / sides, rep * (i + 1) / sides
            part.face(q, [(u0, uvs[j]), (u1, uvs[j]), (u1, uvs[j + 1]), (u0, uvs[j + 1])], [col] * 4)


def sleeve(part, c, r, h, col=(1, 1, 1, 1), sides=14, th=0.022):
    """기둥에 여러 바퀴 감은 줄. c는 아래 끝의 가운데, r은 기둥의 반지름, h는 감긴 높이, th는 줄이 튀어나온 두께."""
    e = min(th * 0.7, h * 0.2)
    prof = [(r - 0.004, -0.004), (r + th * 0.8, e * 0.25), (r + th, e), (r + th * 1.05, h * 0.5), (r + th, h - e), (r + th * 0.8, h - e * 0.25), (r - 0.004, h + 0.004)]
    s = [0.0]
    for a, b in zip(prof[:-1], prof[1:]):
        s.append(s[-1] + math.dist(a, b))
    turns = max(1, round((s[-1]) / (SPAN / TURNS)))  # 끝이 줄 사이의 틈에 오게 한다
    _lathe(part, prof, [q / s[-1] * turns / TURNS for q in s], c, col, sides)


def heap(part, c, r, w, h, col=(1, 1, 1, 1), sides=18):
    """바닥에 감아 둔 줄: 바깥 반지름 r, 폭 w, 높이 h의 고리."""
    prof = [(r, 0.0), (r + 0.006, h * 0.55), (r - 0.012, h), (r - w * 0.5, h * 1.06), (r - w + 0.010, h * 0.98), (r - w, h * 0.5), (r - w + 0.004, 0.0)]
    s = [0.0]
    for a, b in zip(prof[:-1], prof[1:]):
        s.append(s[-1] + math.dist(a, b))
    turns = max(2, round(s[-1] / (SPAN / TURNS)))
    _lathe(part, prof, [q / s[-1] * turns / TURNS for q in s], c, col, sides)


if __name__ == "__main__":
    tex(sys.argv[1])
