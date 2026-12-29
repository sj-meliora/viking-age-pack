"""미니맵의 후보 셋을 실제 게임 화면에 얹은 시안 (#89).

쓰는 법: python3 game/design/minimap_options.py <화면 폴더> [out.jpg]
화면 폴더에는 1600x720으로 구운 play.png(집, --test=shots --only=play)와 sea.png(원해, --test=seafilm --at=-190:-420:-170)가 있어야 한다.
버튼과 상태 글자는 게임이 그린 그대로다. 미니맵만 그려 얹는다. 지도는 pipeline/terrain/minimap.py가 구운 그림이다.
"""
import json
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
TERR = os.path.join(HERE, "..", "..", "pipeline", "results", "terrain")
FARM = os.path.join(HERE, "..", "..", "pipeline", "results", "farm", "farm.json")
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
S = 3            # 이만큼 크게 그려서 줄인다
SIZE = 184       # 미니맵의 지름 (화면의 높이가 720일 때). S24+에서 약 18 mm
AT = (18, 72)    # 왼쪽 위: 상태 글자의 바로 아래
SEA = (-190.0, -420.0, -170.0)  # 원해의 배: x, z, 뱃머리의 각(도, 180이 북쪽). 화면을 구울 때의 --at과 같다
INK, RED, GOLD = (28, 26, 24), (226, 78, 46), (255, 214, 92)

font = lambda s: ImageFont.truetype(FONT, s)  # noqa: E731
load = lambda *p: json.load(open(os.path.join(*p)))  # noqa: E731


class Scene:
    """한 화면: 지도 그림과 그 범위, 주인공(배)의 자리와 방향, 카메라의 방향, 표시."""

    def __init__(self, chart, box, at, head, cam, reach, marks):
        self.chart, self.box, self.at, self.head, self.cam, self.reach, self.marks = chart, box, at, head, cam, reach, marks


def rot(v, a):
    c, s = math.cos(a), math.sin(a)
    return v[0] * c - v[1] * s, v[0] * s + v[1] * c


def arrow(d, p, f, r, col):
    n = (-f[1], f[0])
    q = [(p[0] + f[0] * a + n[0] * b, p[1] + f[1] * a + n[1] * b) for a, b in ((r, 0), (-r * .75, r * .72), (-r * .35, 0), (-r * .75, -r * .72))]
    d.polygon(q, fill=col)
    d.line(q + q[:2], fill=(255, 255, 255), width=round(r * .16), joint="curve")


def house(d, p, r):
    d.polygon([(p[0] - r, p[1]), (p[0], p[1] - r), (p[0] + r, p[1])], fill=(255, 255, 255), outline=INK, width=S)
    d.rectangle([p[0] - r * .68, p[1], p[0] + r * .68, p[1] + r * .8], fill=(255, 255, 255), outline=INK, width=S)


def disc(sc, turn):
    """동그란 지도. turn: 화면을 보는 쪽이 위로 오게 돌린다."""
    n = SIZE * S
    ca = (-math.sin(sc.cam), -math.cos(sc.cam))  # 카메라가 보는 쪽 (x, z)
    a = -math.atan2(ca[0], -ca[1]) if turn else 0.0
    mpp = 2 * sc.reach / n
    inv = lambda x, y: tuple(sc.at[i] + v for i, v in enumerate(rot(((x - n / 2) * mpp, (y - n / 2) * mpp), -a)))  # noqa: E731
    kx, kz = sc.chart.width / sc.box[2], sc.chart.height / sc.box[3]
    o, ex, ey = inv(0, 0), inv(1, 0), inv(0, 1)
    f = lambda q: ((q[0] - sc.box[0]) * kx, (q[1] - sc.box[1]) * kz)  # noqa: E731
    o, ex, ey = f(o), f(ex), f(ey)
    m = sc.chart.transform((n, n), Image.AFFINE, (ex[0] - o[0], ey[0] - o[0], o[0], ex[1] - o[1], ey[1] - o[1], o[1]), Image.BICUBIC)
    lay = m.convert("RGBA")
    over = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(over)
    c = n / 2
    v = rot(ca, a)
    b = math.degrees(math.atan2(v[1], v[0]))
    d.pieslice([c - n * .36, c - n * .36, c + n * .36, c + n * .36], b - 26, b + 26, fill=(255, 255, 255, 74))
    lay = Image.alpha_composite(lay, over)
    d = ImageDraw.Draw(lay)
    for kind, x, z in sc.marks:
        q = rot(((x - sc.at[0]) / mpp, (z - sc.at[1]) / mpp), a)
        l, lim = math.hypot(*q), c - 13 * S
        if l > lim:
            if kind not in ("home", "flock"):
                continue
            q = (q[0] * lim / l, q[1] * lim / l)  # 멀리 있는 집은 테두리에 붙여 방향을 알린다
        q = (q[0] + c, q[1] + c)
        if kind == "home":
            house(d, q, 8 * S)
        elif kind == "boat":
            d.ellipse([q[0] - 5 * S, q[1] - 5 * S, q[0] + 5 * S, q[1] + 5 * S], fill=(120, 74, 42), outline=(255, 255, 255), width=S)
        elif kind == "flock":
            d.arc([q[0] - 9 * S, q[1] - 9 * S, q[0] + 9 * S, q[1] + 9 * S], 0, 360, fill=(255, 255, 255), width=2 * S)
        else:
            d.ellipse([q[0] - 4.5 * S, q[1] - 4.5 * S, q[0] + 4.5 * S, q[1] + 4.5 * S], fill=GOLD, outline=INK, width=S)
    arrow(d, (c, c), rot((math.sin(sc.head), math.cos(sc.head)), a), 11 * S, RED)
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).ellipse([2 * S, 2 * S, n - 2 * S, n - 2 * S], fill=240)
    lay.putalpha(mask)
    d = ImageDraw.Draw(lay)
    d.ellipse([S, S, n - S, n - S], outline=(20, 20, 18, 190), width=4 * S)
    d.ellipse([3 * S, 3 * S, n - 3 * S, n - 3 * S], outline=(255, 255, 255, 235), width=2 * S)
    u = rot((0, -1), a)
    q = (c + u[0] * (c - 11 * S), c + u[1] * (c - 11 * S))
    d.ellipse([q[0] - 10 * S, q[1] - 10 * S, q[0] + 10 * S, q[1] + 10 * S], fill=(28, 26, 24, 235), outline=(255, 255, 255), width=S)
    d.text(q, "N", fill=(255, 255, 255), font=font(14 * S), anchor="mm")
    return lay.resize((SIZE, SIZE), Image.LANCZOS)


def band(sc, w=430, h=46):
    """방위 띠: 보는 쪽 100도의 방위와 표시만."""
    im = Image.new("RGBA", (w * S, (h + 14) * S))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w * S - 1, h * S], 10 * S, fill=(20, 22, 22, 120))
    look = math.degrees(math.atan2(-math.sin(sc.cam), math.cos(sc.cam)))  # 북쪽 0, 동쪽 90
    x = lambda b: w * S * (0.5 + ((b - look + 180) % 360 - 180) / 100)  # noqa: E731
    names = {0: "북", 45: "북동", 90: "동", 135: "남동", 180: "남", 225: "남서", 270: "서", 315: "북서"}
    for b in range(0, 360, 15):
        if 14 * S < x(b) < (w - 14) * S:
            if b in names:
                d.text((x(b), 15 * S), names[b], fill=(255, 255, 255), font=font(17 * S), anchor="mm")
            else:
                d.line([x(b), 10 * S, x(b), 20 * S], fill=(255, 255, 255, 170), width=2 * S)
    for kind, mx, mz in sc.marks:
        q = x(math.degrees(math.atan2(mx - sc.at[0], -(mz - sc.at[1]))))
        if not 14 * S < q < (w - 14) * S:
            continue
        if kind == "home":
            house(d, (q, 36 * S), 7 * S)
        else:
            col = {"boat": (150, 96, 58), "flock": (120, 186, 214)}.get(kind, GOLD)
            d.ellipse([q - 5 * S, 30 * S, q + 5 * S, 40 * S], fill=col, outline=(255, 255, 255), width=S)
    d.polygon([(w * S / 2 - 6 * S, (h + 11) * S), (w * S / 2 + 6 * S, (h + 11) * S), (w * S / 2, (h + 2) * S)], fill=RED)
    return im.resize((w, h + 14), Image.LANCZOS)


def main(src, out):
    t, farm = load(TERR, "terrain.json"), load(FARM)
    hm, sea = load(TERR, "home-map.json"), load(TERR, "offshore.json")
    boat = next(a for a in farm["beach"] if a["name"] == "boat")
    marks = [("home", 0, -14), ("boat", boat["x"], boat["z"]), ("person", -16.3, -2.7), ("person", -6.1, -4.2)]
    home = Scene(Image.open(os.path.join(TERR, "home-map.png")).convert("RGB"), (hm["x0"], hm["z0"], hm["w"], hm["h"]),
                 t["start"]["pos"], t["start"]["hero_yaw"], t["start"]["cam_yaw"], 48.0, marks)
    c, bk = sea["chart"], sea["banks"]
    head = math.radians(SEA[2])
    off = Scene(Image.open(os.path.join(TERR, "offshore-chart.png")).convert("RGB"), (c["x0"], c["z0"], c["w"], c["h"]),
                SEA[:2], head, head + math.pi, 520.0, [("flock", bk[0][0], bk[0][1])])
    shots = [Image.open(os.path.join(src, f)).convert("RGB") for f in ("play.png", "sea.png")]
    rows = [("가. 보는 쪽이 위로 도는 지도", "화면과 방향이 늘 같아요. 카메라를 돌리면 지도 전체가 함께 돌아요", lambda s: (disc(s, True), AT)),
            ("나. 북쪽이 위로 고정된 지도 (추천)", "지도는 가만히 있고 화살표와 부채꼴만 돌아요", lambda s: (disc(s, False), AT)),
            ("다. 방위 띠만", "풍경을 가장 적게 가려요. 거리와 땅의 모양은 알 수 없어요", lambda s: (band(s), (585, 128)))]
    W, H, G, T = 1600, 720, 16, 84
    sheet = Image.new("RGB", (W * 2 + G, (H + T) * 3), (244, 241, 234))
    d = ImageDraw.Draw(sheet)
    for j, (a, b, f) in enumerate(rows):
        y = j * (H + T)
        d.text((16, y + T / 2), a, fill=INK, font=font(44), anchor="lm")
        d.text((40 + d.textlength(a, font=font(44)), y + T / 2 + 4), b, fill=(96, 88, 78), font=font(32), anchor="lm")
        for i, sc in enumerate((home, off)):
            im = shots[i].copy()
            m, at = f(sc)
            if i == 1 and j < 2:  # 원해에서는 미니맵이 "메뉴" 버튼을 대신한다. 버튼이 있던 자리는 옆의 하늘로 덮는다
                for y in range(68, 144):  # 줄마다 버튼 양옆의 하늘빛을 잇는다
                    a0, b0 = im.getpixel((10, y)), im.getpixel((156, y))
                    for x in range(11, 156):
                        k = (x - 10) / 146
                        im.putpixel((x, y), tuple(round(u * (1 - k) + v * k) for u, v in zip(a0, b0)))
            im.paste(m, at, m)
            sheet.paste(im, (i * (W + G), y + T))
            im.save(os.path.join(src, "opt-%d-%d.png" % (j, i)))
    # 폰에서 보기 쉽게 왼쪽 위만 크게 자른 그림
    near = Image.new("RGB", (1240, 1240), (244, 241, 234))
    d = ImageDraw.Draw(near)
    for j in range(2):
        d.text((14, j * 620 + 30), ("가. 도는 지도", "나. 북쪽 고정 (추천)")[j], fill=INK, font=font(38), anchor="lm")
        for i in range(2):
            near.paste(Image.open(os.path.join(src, "opt-%d-%d.png" % (j, i))).crop((0, 62, 280, 320)).resize((612, 564), Image.LANCZOS), (i * 628, j * 620 + 56))
    near.save(out.replace(".jpg", "-near.jpg"), quality=88)
    sheet.resize((sheet.width * 3 // 4, sheet.height * 3 // 4), Image.LANCZOS).save(out, quality=88)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "minimap-options.jpg"))
