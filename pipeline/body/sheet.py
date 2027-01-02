"""sheet.py: 원본(도는 영상)과 게임에서 찍은 판들을 같은 자리, 같은 크기로 잘라 나란히 놓는다.

    python3 pipeline/body/sheet.py <설정.json> <나갈 그림> [--width=2000] <각도>:<왼쪽,위,오른쪽,아래 mm> ... <라벨>=<찍은 폴더> ...

자리는 얼굴의 가운데에서 잰 mm다. 얼굴 전체는 y0:-105,-140,105,100, 왼쪽 눈(화면)은 y0:-52,-50,-8,-22처럼 적는다. 찍은 폴더는 shoot.py가 만든 것이다. 첫 칸은 늘 원본이다.
영상의 장은 임시 폴더(FRAMES 환경 변수, 기본은 나갈 그림 옆의 video)에 한 번만 푼다.
"""
import json, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facescore as F

SCALE = 2.06                                                                 # 게임의 그림에서 얼굴의 1 mm가 차지하는 화소(1600x900, face_score의 카메라)


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]; o = dict(x[2:].split("=", 1) for x in sys.argv[1:] if x.startswith("--")); cfg = json.load(open(a[0])); out = a[1]
    spots = [x for x in a[2:] if ":" in x and "=" not in x]; sets = [x.split("=", 1) for x in a[2:] if "=" in x]
    V = F.Video(cfg, os.environ.get("FRAMES", os.path.join(os.path.dirname(os.path.abspath(out)), "video"))); cams = json.load(open(sets[0][1] + "/cams.json")); W = int(o.get("width", 2000)); w = W // (len(sets) + 1); rows = []
    for s in spots:
        k, b = s.split(":"); b = [float(v) for v in b.split(",")]; c = cams[k]; p = V.P[c["video"]][c["frame"]]; h = int((w - 4) * (b[3] - b[1]) / (b[2] - b[0])); row = []
        for im, cx, cy, q in [(Image.fromarray(V.image(c["video"], c["frame"])), p[4], p[5], p[3])] + [(Image.open("%s/noon-%s.png" % (d, k)).convert("RGB"), 800, 450, SCALE) for _, d in sets]:
            row.append(im.crop([int(round(v)) for v in (cx + b[0] * q, cy + b[1] * q, cx + b[2] * q, cy + b[3] * q)]).resize((w - 4, h), Image.LANCZOS))
        rows.append(row)
    H = [r[0].height + 4 for r in rows]; sheet = Image.new("RGB", (W, sum(H) + 60), "white"); d = ImageDraw.Draw(sheet); f = ImageFont.truetype(F.FONT, 30); y = 60
    for i, t in enumerate(["원본"] + [n for n, _ in sets]): d.text((i * w + 12, 12), t, fill=(0, 0, 0), font=f)
    for r, h in zip(rows, H):
        for i, im in enumerate(r): sheet.paste(im, (i * w, y))
        y += h
    sheet.save(out, quality=91); print("저장", out, sheet.size)


if __name__ == "__main__": main()
