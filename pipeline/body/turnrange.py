"""turnrange.py: 각도별 빛 지도가 담는 한도를 바꿔 다시 적는다. 보이는 것은 그대로이고, 더 어둡거나 더 밝게 맞출 여유가 생긴다.

    python3 pipeline/body/turnrange.py <지도.png> <나갈 png> <지금 한도> <새 한도>

한도는 2의 거듭제곱이다(1이면 절반에서 두 배까지, 2면 4분의 1에서 네 배까지). 새 한도는 게임 설정의 look.turn_at의 셋째 값(얼굴과 머리카락의 지도가 함께 쓴다)과 몸 설정의 face_turn.range에 같은 값으로 적어야 한다.
"""
import sys
import numpy as np
from PIL import Image

src, dest, a, b = sys.argv[1], sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
m = np.asarray(Image.open(src).convert("RGB"), float); v = (m - 128) / 127 * a; full = ((m <= 2) | (m >= 253)).any(-1)
Image.fromarray((128 + 127 * np.clip(v / b, -1, 1)).round().astype(np.uint8)).save(dest)
print("%s: 한도에 닿아 있던 칸 %.1f%%" % (dest, 100 * full.mean()))
