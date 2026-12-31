#!/usr/bin/env python3
"""로고(logo/logo.png)에서 떼어 앱 아이콘을 만든다. 사용자가 "beast-n1"(용머리와 오로라, 오른쪽 아래에 N)을 골랐다 (2026-12-31).

    python3 game/design/icon.py <나갈 폴더>          # 후보를 모두 만든다
    python3 game/design/icon.py --app               # 고른 것을 game/godot/assets/icon에 넣는다

안드로이드의 적응형 아이콘은 앞 그림과 뒤 그림을 따로 받고, 폰이 모양(동그라미, 둥근 네모)대로 오려 낸다. 108칸 가운데 가운데의 72칸이
보이고, 어떤 모양에서도 남는 곳은 지름 66칸의 동그라미다. 여기서는 1024 x 1024(108칸)로 만든다.
"""
import math, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1]
N = 1024
SHOW = N * 72 // 108
logo = Image.open(os.path.join(HERE, "logo", "logo.png")).convert("RGBA")


def keep(im, poly, soft=1.2):
    """poly 안만 남긴다. 가장자리는 조금 부드럽게"""
    m = Image.new("L", (im.width * 2, im.height * 2), 0)
    ImageDraw.Draw(m).polygon([(x * 2, y * 2) for x, y in poly], fill=255)
    m = m.resize(im.size, Image.LANCZOS).filter(ImageFilter.GaussianBlur(soft))
    a = np.asarray(im).copy()
    a[..., 3] = (a[..., 3] * (np.asarray(m) / 255.0)).astype(np.uint8)
    return Image.fromarray(a)


def beast():
    im = logo.crop((1960, 250, 2278, 900))
    return keep(im, [(55, 15), (300, 15), (317, 300), (317, 649), (118, 649), (112, 600), (62, 480), (92, 400), (100, 340), (55, 200)])


def letter():
    im = logo.crop((200, 515, 520, 910))
    return keep(im, [(14, 18), (114, 18), (204, 198), (205, 46), (190, 34), (190, 20), (303, 20), (303, 36), (288, 60), (285, 80), (285, 335), (289, 350), (290, 374), (210, 375),
                     (110, 190), (110, 338), (135, 360), (135, 375), (17, 375), (17, 360), (38, 338), (38, 52), (17, 36)], .8)


def axe():
    r = logo.rotate(50.3185 - 90, expand=True, resample=Image.BICUBIC)
    k = r.width / 1500.0
    P = lambda l: [(x * k, y * k) for x, y in l]
    top = keep(r, P([(505, 240), (815, 270), (815, 400), (781, 400), (779, 499), (712, 499), (706, 400), (650, 372), (612, 402), (594, 432), (596, 462), (553, 500), (505, 460)]), .8)
    end = keep(r, P([(737, 1017), (794, 1017), (795, 1062), (797.5, 1100), (797, 1128), (770, 1135), (735, 1130), (734, 1062)]), .8)
    box = tuple(int(v * k) for v in (500, 235, 820, 640))
    o = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]))
    low = end.crop(tuple(int(v * k) for v in (725, 1016, 810, 1137)))
    # 자루의 폭과 가운데를 위쪽에 맞춘다
    o.alpha_composite(low, (int((725 - 766 + 743.5) * k) - box[0], int(496 * k) - box[1]))
    o.alpha_composite(top.crop(box))
    return o


def back(mid, edge, at=(.5, .42), size=.62, glow=None):
    y, x = np.mgrid[0:N, 0:N] / N
    d = np.clip(np.hypot(x - at[0], y - at[1]) / size, 0, 1)[..., None]
    d = d * d * (3 - 2 * d)
    c = np.array(mid) * (1 - d) + np.array(edge) * d
    if glow:
        for (cx, w, tilt, col, k) in glow:  # 오로라의 장막
            u = x - cx - tilt * (y - .5) - .035 * np.sin(y * 9 + cx * 20)
            v = np.exp(-(u / w) ** 2) * np.clip(1.05 - y * 1.1, 0, 1) ** .8 * np.clip(y * 6, 0, 1)
            c = c + np.array(col) * (v * k)[..., None]
    n = np.random.default_rng(3).normal(0, 1.1, (N, N, 1))
    return Image.fromarray(np.clip(c + n, 0, 255).astype(np.uint8))


def place(im, height, cx, cy, light=1.0, turn=0.0):
    """그림을 height(보이는 72칸에 대한 몫)로 키워 놓고 그림자를 깐다"""
    if turn: im = im.rotate(turn, expand=True, resample=Image.BICUBIC)
    im = im.crop(im.getbbox())
    h = int(SHOW * height)
    im = im.resize((int(im.width * h / im.height), h), Image.LANCZOS).filter(ImageFilter.UnsharpMask(2.2, 60, 2))
    a = np.asarray(im).astype(float)
    a[..., :3] = np.clip(255 * (a[..., :3] / 255) ** (1 / light), 0, 255)
    im = Image.fromarray(a.astype(np.uint8))
    o = Image.new("RGBA", (N, N))
    p = (int(N * .5 + SHOW * cx - im.width / 2), int(N * .5 + SHOW * cy - im.height / 2))
    s = Image.new("RGBA", (N, N))
    dark = Image.new("RGBA", im.size, (4, 7, 11, 0))
    dark.putalpha(im.getchannel("A").point(lambda v: int(v * .75)))
    s.paste(dark, (p[0], p[1] + 10))
    o.alpha_composite(s.filter(ImageFilter.GaussianBlur(13)))
    q = Image.new("RGBA", (N, N))
    q.paste(im, p)
    o.alpha_composite(q)
    return o


def over(*l):
    o = l[0].copy()
    for q in l[1:]: o.alpha_composite(q)
    return o


SLATE = back((92, 112, 130), (17, 23, 31))
NIGHT = back((30, 48, 66), (8, 13, 22), at=(.45, .7), size=.75, glow=[(.34, .085, -.18, (60, 190, 120), .80), (.56, .06, -.10, (70, 200, 140), .55), (.74, .07, .05, (120, 90, 170), .38)])
RED = back((134, 52, 38), (34, 13, 13))
ICONS = {
    "beast": (NIGHT, place(beast(), 1.62, .015, .40, 1.45)),
    "axe": (SLATE, place(axe(), .86, .01, .0, 1.3, -18)),
    "letter": (SLATE, place(letter(), .66, 0, 0, 1.12)),
    "letter-axe": (RED, over(place(axe(), .98, .02, .0, 1.2, -38), place(letter(), .50, .0, .06, 1.12))),
    # 사용자가 "가에다 N 을 좀 끼워넣으면 어때"라고 했다
    "beast-n1": (NIGHT, over(place(beast(), 1.62, -.055, .385, 1.45), place(letter(), .335, .205, .235, 1.25))),
    "beast-n2": (NIGHT, over(place(letter(), .80, .06, .02, .80), place(beast(), 1.50, -.03, .42, 1.5))),
    "beast-n3": (NIGHT, over(place(beast(), 1.50, .06, .33, 1.45), place(letter(), .37, -.185, .215, 1.2))),
}

PICK = "beast-n1"


def app():
    d = os.path.join(HERE, "..", "godot", "assets", "icon")
    os.makedirs(d, exist_ok=True)
    b, f = ICONS[PICK]
    q = b.convert("RGBA")
    q.alpha_composite(f)
    c = (N - SHOW) // 2
    seen = q.convert("RGB").crop((c, c, c + SHOW, c + SHOW))
    b.resize((432, 432), Image.LANCZOS).save(os.path.join(d, "back.png"))
    f.resize((432, 432), Image.LANCZOS).save(os.path.join(d, "front.png"))
    seen.resize((192, 192), Image.LANCZOS).save(os.path.join(d, "main.png"))
    seen.resize((512, 512), Image.LANCZOS).save(os.path.join(d, "..", "..", "icon.png"))
    # 폰의 테마 색으로 칠하는 아이콘(안드로이드 13): 모양만 쓰므로, 밝은 곳은 짙게 어두운 선은 옅게 해서 무늬를 남긴다
    a = np.asarray(f).astype(float)
    lum = a[..., :3].mean(2) / 255
    solid = np.where(a[..., 3] > 200, np.clip((lum - .12) / .33, 0, 1), 0)
    o = np.full((N, N, 4), 255, np.uint8)
    o[..., 3] = (solid * 255).astype(np.uint8)
    Image.fromarray(o).resize((432, 432), Image.LANCZOS).save(os.path.join(d, "mono.png"))


if __name__ == "__main__" and OUT == "--app":
    app()
elif __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for n, (b, f) in ICONS.items():
        b.save(os.path.join(OUT, n + "-back.png"))
        f.save(os.path.join(OUT, n + "-front.png"))
        q = b.convert("RGBA")
        q.alpha_composite(f)
        q.convert("RGB").save(os.path.join(OUT, n + ".png"))
