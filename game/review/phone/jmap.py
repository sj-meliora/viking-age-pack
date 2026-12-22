# 위치 떨림 지도 (#27 셋째 판): 시간의 고역(5프레임 평균을 뺀 밝기)을 공간 기울기로 나눠 "몇 화소쯤 흔들리나"로 바꾼다. tools/review.py의 water_wobble과 같은 셈이고, 물 위에 떨리는 자리를 빨갛게 그린다.
# 쓰는 법: jmap.py <구간 폴더> <출력 그림> [프레임 수]
import sys, numpy as np
from PIL import Image
from scipy.ndimage import uniform_filter1d, gaussian_filter, sobel
d, out = sys.argv[1], sys.argv[2]
N = int(sys.argv[3]) if len(sys.argv) > 3 else 30
fr = np.stack([np.asarray(Image.open(f"{d}/{i:03d}.png").convert("L"), dtype=np.float32)[::2, ::2] for i in range(N)])
fr = gaussian_filter(fr, (0, 0.8, 0.8))
hp = fr - uniform_filter1d(fr, 5, axis=0)
rt = np.sqrt((hp[3:-3] ** 2).mean(axis=0))
mean = fr.mean(axis=0)
g = np.hypot(sobel(mean, 1), sobel(mean, 0)) / 8.0
j = rt / np.maximum(g, 2.0)
mk = np.asarray(Image.open(f"{d}/m000.png").convert("RGB"))[::2, ::2]
wat = (mk[..., 0] < 40) & (mk[..., 1] > 215) & (mk[..., 2] > 215)
v = j[wat & (g > 2.0)]
print({"water_px": int(wat.sum()), "jit_mean": round(float(v.mean()), 3), "jit_p90": round(float(np.percentile(v, 90)), 3),
       "jit_over_0.5": round(float((v > 0.5).mean() * 100), 2)})
im = np.clip(j / 1.0, 0, 1)
rgb = np.stack([mean / 255 * 0.5 + im * 0.5, mean / 255 * 0.5, mean / 255 * 0.5 + (1 - im) * 0.0], -1)
rgb[..., 0] = np.where(wat, rgb[..., 0], mean / 255 * 0.5)
Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8)).save(out)
