"""gowntile.py: 드레스의 원본 그림에서 되풀이되는 무늬를 한 조각씩 떼어, 그늘을 걷고 크게 키운 무늬 조각(타일)을 만든다 (Claude가 정한 방법)

    python3 pipeline/body/gowntile.py <설정.json> <나갈 npz> [확인 그림.png]

원본 그림에서 둥근 새 무늬는 지름이 90화소뿐이다. 그대로 옷에 비추면 흐리고, 여러 개를 겹쳐 평균을 내도 저마다 조금씩 달라서 더 흐려졌다(01-02). 그래서 가장 또렷한 하나를 골라
여덟 배로 키우고, 둘레의 밝기로 나눠 그늘을 걷은 뒤, 선인지 바탕인지의 몫(0~1)만 남긴다. 색은 칠할 때 정하므로 몇 배로 키워도 가장자리가 또렷하다.
설정 gown.tiles: 이름마다 at [가운데 x, y](그림의 화소), half [반폭, 반높이](화소), size [폭, 높이](m, 옷에서의 크기), flat 그늘을 재는 폭(화소), cut [선이 아닌 밝기, 선인 밝기](둘레에 견준 몫), fold 좌우를 겹쳐 대칭으로 만들기, keep 색을 그대로 둘 조각(쇠붙이)
"""
import json, os, sys
import cv2
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); ZOOM = 8


def grab(im, at, half, turn=0.0, lean=0.0, z=ZOOM):
    """그림의 한 조각을 z배로 키운다. turn은 돌리는 각(도), lean은 옆으로 기운 정도"""
    c, s = np.cos(np.radians(turn)), np.sin(np.radians(turn)); M = np.array([[c, -s + lean], [s, c]]) / z; w, h = int(2 * half[0] * z), int(2 * half[1] * z); o = np.array(at, float) - M @ [w / 2, h / 2]
    return cv2.warpAffine(im, np.c_[M, o].astype(np.float32), (w, h), flags=cv2.INTER_LANCZOS4 | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REFLECT)


def lines(c, o):
    """조각에서 선의 몫만 뽑는다"""
    g = c.mean(2) if o.get("by") is None else c @ np.array(o["by"], float); g = cv2.GaussianBlur(g, (0, 0), .35 * ZOOM); low = cv2.GaussianBlur(g, (0, 0), o["flat"] * ZOOM); r = g / np.maximum(low, 1e-3); a, b = o["cut"]; m = np.clip((r - a) / (b - a), 0, 1)
    if o.get("fold"): m = np.maximum(m, m[:, ::-1]) if o["fold"] == "max" else (m + m[:, ::-1]) / 2
    return (m * m * (3 - 2 * m)).astype(np.float32)


def main(cfg, out, view=""):
    D = json.load(open(cfg))["gown"]["tiles"]; im = np.asarray(Image.open(ROOT + "/" + D["picture"]).convert("RGB")).astype(np.float32); r = {}; show = []
    for name, o in D["parts"].items():
        c = grab(im, o["at"], o["half"], o.get("turn", 0), o.get("lean", 0)); m = lines(c, o); r[name] = m; r[name + ".size"] = np.array(o["size"], float); r[name + ".color"] = c.clip(0, 255).astype(np.uint8); show.append((name, c, m))
    np.savez_compressed(out, **r); print("무늬 조각", {n: m.shape for n, _, m in show})
    if view:
        H = 420; row = []
        for n, c, m in show:
            k = H / c.shape[0]; z = (max(1, int(c.shape[1] * k)), H); row.append(np.vstack([cv2.resize(c, z, interpolation=cv2.INTER_AREA).clip(0, 255), cv2.resize(np.repeat(m[..., None] * 255, 3, 2), z, interpolation=cv2.INTER_AREA)])); row.append(np.zeros((2 * H, 6, 3)))
        Image.fromarray(np.hstack(row).astype(np.uint8)).save(view)


if __name__ == "__main__": main(*sys.argv[1:4])
