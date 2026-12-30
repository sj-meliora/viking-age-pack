#!/usr/bin/env python3
"""로딩 고리가 도는지 화면의 사진에서 본다 (tools/device_test.sh가 부른다, #100).

    python3 tools/check_ring.py ring1.png ring2.png ...

화면의 오른쪽 아래에서 고리의 자리를 잘라, 가장 밝은 쪽의 각도를 잰다. 사진마다 각도가 다르면 "로딩 고리: 통과"를 적는다.
마지막에 사진 하나를 작게 잘라 base64로도 적는다. 결과물을 내려받지 못하는 곳에서 눈으로 보려는 것이다.
"""
import base64, io, math, sys
from PIL import Image

SIZE, EDGE = 78.0, (46.0, 40.0)  # scripts/spinner.gd의 값
angles, crop = [], None
for f in sys.argv[1:]:
    im = Image.open(f).convert("L")
    k = min(im.size) / 720.0
    x1, y1, s = im.width - EDGE[0] * k, im.height - EDGE[1] * k, SIZE * k
    c = im.crop((int(x1 - s), int(y1 - s), int(x1), int(y1)))
    crop = crop or Image.open(f).convert("RGB").crop((int(x1 - 2 * s), int(y1 - 1.5 * s), im.width, im.height))
    px, n = c.load(), c.width
    vx = vy = 0.0
    for y in range(c.height):
        for x in range(n):
            dx, dy = x - n / 2, y - n / 2
            r = math.hypot(dx, dy) / n
            if 0.33 < r < 0.43 and px[x, y] > 170:
                vx += dx; vy += dy
    angles.append(round(math.degrees(math.atan2(vy, vx))) if vx or vy else None)
print("고리의 각도:", angles)
seen = [a for a in angles if a is not None]
ok = len(seen) >= 4 and len(set(a // 10 for a in seen)) >= 3
print("로딩 고리:", "통과" if ok else "돌지 않거나 보이지 않음")
b = io.BytesIO(); crop.thumbnail((240, 240)); crop.save(b, "PNG")
print("RING_PNG", base64.b64encode(b.getvalue()).decode())
