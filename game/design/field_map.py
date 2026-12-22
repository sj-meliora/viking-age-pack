"""다섯 식구가 한 해 먹을 곡식에서 밭의 넓이를 정하고, 밭을 넣은 농장의 배치안을 지도로 그린다. (#19)

쓰는 법:
    python3 game/design/field_map.py <out.jpg>

넓이의 계산 (Claude가 정한 결정. 바이킹 시대의 기록에서 바로 읽은 값이 아니라 가정이고, 아래의 상수를 바꾸면 다시 셈한다):
- 식구 다섯이 하루에 쓰는 열량의 합에서, 곡식으로 채우는 몫을 뺀 나머지는 생선, 돼지, 젖, 채소로 본다.
- 밭은 거름을 주며 해마다 심는다고 본다(묵히는 밭을 따로 두지 않는다). 순수확은 다음 해의 씨앗을 뺀 값이다.
좌표는 초안(farm_map.py)과 같은 x 동쪽, y 북쪽(m)이다. 개울 동쪽의 밭 자리는 지금의 땅을 고르게 다듬은 제안이다.
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "pipeline/terrain"))
sys.path.insert(0, os.path.join(ROOT, "pipeline/structures"))
import farm_layout as L  # noqa: E402
import fjord as F  # noqa: E402

KCAL = {"아버지": 3200, "어머니": 2500, "아이 (1.5 m)": 2200, "아이 (1.3 m)": 1700, "아이 (1.1 m)": 1350}  # 하루
CASES = {"낮게": (0.35, 2900, 130), "고름": (0.40, 2800, 100), "높게": (0.50, 2700, 80)}  # 곡식의 몫, kcal/kg, 순수확 kg/1,000 m²


def need(case):
    share, kk, net = CASES[case]
    kg = sum(KCAL.values()) * 365 * share / kk
    return kg, kg / net * 1000


FIELDS = [  # 이름, 작물, 꼭짓점. 밭 사이의 1.6 m는 갈지 않고 남긴 두둑이다.
    ("집 밭", "barley", [(20, 9.6), (41.2, 8.9), (41.0, 29.2), (30, 30.3), (20, 30.6)]),
    ("집 밭", "barley", [(27, -14), (42, -10.4), (41.4, 6.4), (27, 6.9)]),
    ("개울 건너 보리밭", "barley", [(70, 3.2), (97.4, 4.6), (97.8, 59), (84, 59.6), (70, 56.4)]),
    ("개울 건너 보리밭", "barley", [(99, 4.8), (122.4, 6.4), (122.8, 59.6), (99.4, 59)]),
    ("개울 건너 보리밭", "barley", [(124, 6.6), (145, 8.6), (145.4, 61.4), (124.4, 59.8)]),
    ("개울 건너 귀리밭", "oats", [(146.6, 8.8), (169, 12.8), (181.2, 23), (182, 49), (171, 61.4), (147, 61.4)]),
]
EAST_FENCE = [(68.5, 1.5), (97, 2.8), (123, 4.8), (147, 7), (170, 11.5), (183, 22), (184, 49.5), (172, 63), (145, 63), (98, 60.5), (83, 61), (68.5, 57.5)]
BRIDGE = [(43, 8.4), (50, 9.5), (57.6, 11), (64, 12.5), (68.5, 13.5)]
LANES = [[(68.5, 13.5), (75, 30), (98, 31), (123, 32), (147, 33.5), (172, 35)]]


def area(p):
    return abs(sum(p[i - 1][0] * p[i][1] - p[i][0] * p[i - 1][1] for i in range(len(p)))) / 2


def bench(X, Y):
    """개울 동쪽을 밭으로 고르게 다듬은 땅 (제안): 남쪽과 서쪽으로 약 5도 기운다."""
    g = F.ground(X, Y)
    t = 2.6 + 0.085 * (Y - 2) + 0.045 * (np.minimum(X, 150) - 68) + 0.02 * np.maximum(X - 150, 0)
    ys = 2 + 0.06 * (X - 68)
    k = F.ss(62, 70, X) * (1 - F.ss(182, 196, X)) * F.ss(-10, 0, Y - ys) * (1 - F.ss(60, 68, Y))
    return g * (1 - k) + t * k


def main(out):
    S = 7
    x0, x1, y0, y1 = -56.0, 194.0, -38.0, 72.0
    xs, ys = np.arange(x0, x1, 0.5), np.arange(y1, y0, -0.5)
    X, Y = np.meshgrid(xs + 0.25, ys - 0.25)
    g = bench(X, Y)
    gy, gx = np.gradient(g, 0.5)
    gy = -gy
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    n = np.stack([-gx, -gy, np.ones_like(g)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    lit = np.clip(n @ (np.array([-0.5, 0.5, 0.75]) / np.linalg.norm([-0.5, 0.5, 0.75])), 0, 1)[..., None]
    base = np.array([142, 156, 92.0]) * np.ones(g.shape + (3,))
    base[(g > 0) & (g < 0.9)] = (172, 168, 156)
    wood = F.ss(14, 26, slope)[..., None] * (Y > 30)[..., None]
    base = base * (1 - wood) + np.array([84, 108, 70]) * wood
    img = base * (0.45 + 0.75 * lit)
    img[g <= 0] = np.array([78, 108, 126]) + np.clip(g[g <= 0], -8, 0)[:, None] * 4
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).resize((int((x1 - x0) * S), int((y1 - y0) * S)), Image.BICUBIC)
    top, bot = 96, 250
    W, H = im.width, im.height + top + bot
    cv = Image.new("RGB", (W, H), (248, 246, 240))
    cv.paste(im, (0, top))
    d = ImageDraw.Draw(cv, "RGBA")
    ft = lambda s: ImageFont.truetype("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", s)
    P = lambda p: ((p[0] - x0) * S, (y1 - p[1]) * S + top)

    def label(p, s, size=24, fill=(30, 28, 24), bg=(255, 253, 246, 225)):
        x, y = P(p)
        b = d.multiline_textbbox((x, y), s, font=ft(size), anchor="mm", align="center", spacing=5)
        d.rounded_rectangle([b[0] - 8, b[1] - 6, b[2] + 8, b[3] + 6], 6, fill=bg)
        d.multiline_text((x, y), s, font=ft(size), fill=fill, anchor="mm", align="center", spacing=5)

    # 개울
    sy = np.arange(-30, 74, 1.0)
    d.line([P((float(F.stream_x(y)), y)) for y in sy], fill=(96, 140, 160, 255), width=20, joint="curve")
    # 길
    for p in L.PATHS:
        d.line([P(q) for q in L.smooth(p["pts"])], fill=(196, 172, 128, 255), width=max(6, int(p["width"] * S)), joint="curve")
    for q in [BRIDGE] + LANES:
        d.line([P(v) for v in L.smooth(q)], fill=(196, 172, 128, 255), width=11, joint="curve")
    # 밭
    col = {"barley": ((214, 178, 84), (184, 146, 58)), "oats": ((206, 200, 140), (172, 166, 104))}
    tot = {}
    for nm, crop, p in FIELDS:
        m = Image.new("L", cv.size, 0)
        ImageDraw.Draw(m).polygon([P(q) for q in p], fill=255)
        t = Image.new("RGB", cv.size, col[crop][0])
        td = ImageDraw.Draw(t)
        for k in range(-H, W, 13):
            td.line([(k, 0), (k + H * 0.12, H)], fill=col[crop][1], width=4)
        for lane in LANES:
            ImageDraw.Draw(m).line([P(v) for v in L.smooth(lane)], fill=0, width=18, joint="curve")
        cv.paste(t, (0, 0), m)
        a = float((np.asarray(m) > 0).sum()) / S / S
        tot[(nm, crop)] = tot.get((nm, crop), 0) + a
    d = ImageDraw.Draw(cv, "RGBA")
    # 초안의 밭 (빨간 점선 대신 빨간 테두리)
    for c, w, h in (((36, 6), 20, 14), ((34, 24), 16, 10)):
        a = math.radians(4)
        q = [(c[0] + u * math.cos(a) - v * math.sin(a), c[1] + u * math.sin(a) + v * math.cos(a))
             for u, v in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
        d.line([P(v) for v in q + q[:1]], fill=(200, 40, 30, 255), width=4)
    # 울타리
    for f in L.FENCES.values():
        d.line([P(q) for q in f["pts"] + f["pts"][:1]], fill=(84, 56, 34, 255), width=5)
    d.line([P(q) for q in EAST_FENCE + EAST_FENCE[:1]], fill=(84, 56, 34, 255), width=5)
    # 다리
    d.line([P((54.4, 10.3)), P((61, 11.7))], fill=(110, 76, 46, 255), width=16)
    # 건물과 마당의 일터 (초안의 자리)
    for (cx, cy), (w, h), c in (((0, 14), (16.24, 6.24), (92, 70, 52)), ((16, 19), (4.5, 3.2), (122, 96, 70)), ((18, -9), (3.2, 3.2), (122, 96, 70)),
                                ((21, 4), (9, 7), (178, 156, 118)), ((-17, -2.5), (11.4, 7.4), (110, 84, 58)), ((-25, 14), (9.4, 7.4), (120, 98, 74))):
        d.rectangle([*P((cx - w / 2, cy + h / 2)), *P((cx + w / 2, cy - h / 2))], fill=c + (255,), outline=(50, 36, 26, 255), width=2)
    x, y = P((-10, 5))
    d.ellipse([x - 8, y - 8, x + 8, y + 8], fill=(200, 40, 30, 255), outline=(255, 255, 255, 255), width=2)

    kg, a_need = need("고름")
    lo, hi = need("낮게")[1], need("높게")[1]
    A = sum(tot.values())
    home = sum(v for (n_, _), v in tot.items() if n_ == "집 밭")
    label((0, 21), "롱하우스")
    label((-10, 1.2), "처음 자리", 20)
    label((-17, -9.4), "텃밭", 20)
    label((-25, 7.4), "돼지우리", 20)
    label((-38, 27), "풀밭과\n건초더미", 20)
    label((-12, 41), "양 방목지", 22)
    label((16, 23.4), "창고", 18)
    label((21, -1.8), "수련장", 18)
    label((18, -12.6), "훈제막", 18)
    label((31.5, 21), f"집 밭 (보리)\n{round(home, -1):,.0f} m²", 24)
    label((108, 45), f"개울 건너 보리밭\n{round(tot[('개울 건너 보리밭', 'barley')], -1):,.0f} m²", 30)
    label((164, 45), f"개울 건너 귀리밭\n{round(tot[('개울 건너 귀리밭', 'oats')], -1):,.0f} m²", 28)
    label((57.8, 5.6), "다리", 22)
    label((58, 44), "개울", 20)
    label((6, -33), "피요르드", 26, (240, 246, 248), (60, 88, 106, 190))
    # 자
    xa, ya = P((160, -31))
    d.line([(xa, ya), (xa + 20 * S, ya)], fill=(255, 255, 255, 255), width=6)
    d.text((xa + 10 * S, ya - 20), "20 m", font=ft(22), fill=(255, 255, 255), anchor="mm")
    d.text((24, 20), "다섯 식구가 먹을 밭: 배치안 (위에서 본 지도, 위쪽이 북쪽)", font=ft(38), fill=(30, 28, 24))
    d.text((W - 24, 40), "빨간 테두리: 초안의 밭 440 m²", font=ft(26), fill=(190, 40, 30), anchor="rm")
    y = top + im.height + 24
    rows = [f"다섯 식구가 하루에 쓰는 열량 {sum(KCAL.values()):,} kcal 가운데 40%를 곡식으로, 60%를 생선, 돼지, 젖, 채소로 채운다고 보았다.",
            f"한 해에 곡식 약 {round(kg, -1):,.0f} kg이 들고, 1,000 m²에서 씨앗을 빼고 100 kg을 거둔다고 보면 약 {round(a_need, -2):,.0f} m²가 필요하다. (가정에 따라 {round(lo, -2):,.0f}~{round(hi, -2):,.0f} m²)",
            f"배치안의 밭은 약 {round(A, -1):,.0f} m²다. 초안(440 m²)의 {A / 440:.0f}배이고, 필요한 곡식의 {A / a_need * 100:.0f}%를 거둔다. 초안의 밭으로는 {440 / a_need * 100:.0f}%였다.",
            "집, 마당, 처음 자리, 해변은 그대로 두고, 개울 동쪽의 완만한 땅을 고르게 다듬어 밭으로 쓴다. 통나무 다리로 건너간다."]
    for r in rows:
        d.text((24, y), r, font=ft(27), fill=(40, 38, 32))
        y += 50
    cv.save(out, quality=92)
    inside = np.zeros(g.shape, bool)
    m = Image.new("L", (g.shape[1], g.shape[0]), 0)
    for nm, _, p in FIELDS:
        ImageDraw.Draw(m).polygon([((q[0] - x0) * 2, (y1 - q[1]) * 2) for q in p], fill=255)
    inside = np.asarray(m) > 0
    print(json.dumps(dict(need_kg=round(kg), need_m2=round(a_need), low=round(lo), high=round(hi), total=round(A),
                          by={f"{a}/{b}": round(v) for (a, b), v in tot.items()}, fence_east_m=round(sum(math.dist(EAST_FENCE[i - 1], EAST_FENCE[i]) for i in range(len(EAST_FENCE)))),
                          east_inside_m2=round(area(EAST_FENCE)), slope_p50=round(float(np.percentile(slope[inside], 50)), 1),
                          slope_p95=round(float(np.percentile(slope[inside], 95)), 1), cut_max=round(float(np.abs(g - F.ground(X, Y))[inside].max()), 1)), ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
