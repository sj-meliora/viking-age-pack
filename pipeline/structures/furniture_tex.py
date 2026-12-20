"""집 안의 가구와 전리품에 쓰는 텍스처를 numpy로 그린다. textures.py의 노이즈와 색 함수를 다시 쓴다.

쓰는 법:
    python3 pipeline/structures/furniture_tex.py <out_dir> [크기 배율]

만드는 그림:
- oak-color.jpg, oak-normal.png (512 × 1024): 실내의 나무. 1 m × 2 m. 연기에 그을리고 손때가 묻어 바깥 판자보다
  어둡고 매끈하다. 결은 세로(v)로 난다.
- wool-color.jpg, wool-normal.jpg (1024 × 1024): 꼭두서니로 물들인 양모 담요. 1 m × 1 m. 능직(트윌)의 사선 결과
  v를 따라 되풀이하는 띠(짙은 갈색, 크림색)가 있다.
- wool-kids-color.jpg (1024 × 1024): 아이 침대의 담요. 결과 띠는 wool과 같고, 바탕을 대청으로 옅게 물들인 잿빛 파랑으로
  칠했다. 노멀 맵은 wool-normal.jpg를 함께 쓴다.
- linen-color.jpg, linen-normal.jpg (512 × 512): 물들이지 않은 거친 리넨. 0.5 m × 0.5 m. 매트리스와 베개의 자루.
- fleece-color.jpg, fleece-normal.jpg (512 × 512): 양털 가죽의 털. 0.5 m × 0.5 m.
- iron-color.jpg, iron-normal.jpg (512 × 512): 녹이 슨 쇠. 0.25 m × 0.25 m.
- leather-color.jpg, leather-normal.jpg (512 × 512): 짙은 갈색 가죽. 0.25 m × 0.25 m.
- blade-color.jpg, blade-normal.jpg (128 × 1024): 칼날. u는 날의 폭(0~1), v는 날의 길이(0~1). 가운데에 홈(fuller)이 있다.
- shield-color.jpg, shield-normal.jpg (2048 × 1024): 방패. 왼쪽 절반은 칠한 앞면, 오른쪽 절반은 칠하지 않은 뒷면이다.
  앞면은 붉은색과 크림색의 소용돌이 네 갈래이고(참고 그림 work-training.jpg), 칠이 벗겨진 곳에 판자가 보인다.

방법 (Claude가 정한 결정):
- textures.py와 같이, 주기 경계로 이은 노이즈를 옥타브마다 더해서 끝과 끝이 이어지게 그린다. 방패와 칼날은 물체에
  한 번만 입히므로 이어질 필요가 없다.
- 색의 기준은 DEFAULT에 sRGB로 둔다. 참고 그림의 옷과 방패에서 본 꼭두서니 빨강, 대청 파랑, 물들이지 않은 양모의
  색을 채도를 낮춰 썼다.
"""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from textures import tnoise, normal_from_height, srgb_to_lin, lin_to_srgb, mix, wood  # noqa: E402


DEFAULT = {
    "seed": 11,
    # 실내의 나무: 바깥 판자보다 어둡고 붉다 (연기와 손때). 이끼는 없다.
    "oak": [92, 72, 54],
    "oak_grey": [98, 86, 72],
    "oak_brown": [100, 72, 50],
    # 담요: 꼭두서니 빨강을 바탕으로 짙은 갈색과 크림색 띠
    "wool": [124, 58, 44],
    "wool_dark": [62, 46, 36],
    "wool_light": [178, 160, 128],
    # 아이 침대의 담요: 대청(woad)으로 옅게 물들인 잿빛 파랑. 부부 침대의 붉은 담요와 한눈에 구분된다.
    "wool_kids": [84, 98, 114],
    "wool_kids_dark": [46, 48, 54],
    "wool_kids_light": [176, 162, 132],
    "linen": [160, 146, 118],
    "fleece": [190, 178, 154],
    "fleece_dark": [112, 98, 80],
    "iron": [66, 64, 62],
    "rust": [112, 70, 44],
    "steel": [150, 150, 146],
    "leather": [82, 56, 38],
    # 방패의 칠 (참고 그림 work-training.jpg의 방패)
    "paint_red": [138, 50, 40],
    "paint_cream": [196, 176, 138],
}


def grid(H, W):
    y = np.arange(H)[:, None].astype(float)
    x = np.arange(W)[None, :].astype(float)
    return y, x


def oak(rng, C, H=1024, W=512):
    """실내의 나무. textures.wood를 어두운 색과 적은 이끼로 그린다."""
    C2 = dict(C, wood=C["oak"], wood_grey=C["oak_grey"], wood_brown=C["oak_brown"], lichen=C["oak_brown"],
              knots=4, wood_bump=1.4)
    return wood(rng, C2, H, W)


def wool(rng, C, N=1024, keys=("wool",)):
    """능직 양모 담요. 1 m × 1 m. 사선의 결은 6 px(6 mm) 간격이다. v를 따라 띠가 되풀이한다.
    keys마다 같은 결과 띠에 다른 색을 칠한 그림을 하나씩 돌려준다. 노멀 맵은 하나다."""
    y, x = grid(N, N)
    twill = 0.5 + 0.5 * np.sin(2 * np.pi * (x + y) / 6.0)  # 사선 결
    weft = 0.5 + 0.5 * np.sin(2 * np.pi * y / 3.0)  # 가로 실
    fuzz = tnoise(rng, N, N, (128, 128), 2, 0.5)
    slub = tnoise(rng, N, N, (6, 200), 2, 0.5)  # 굵기가 고르지 않은 실 (가로로 길다)
    fade = tnoise(rng, N, N, (3, 3), 4, 0.55)  # 바랜 얼룩
    v = y / N
    # 띠: 바탕 0~0.62, 짙은 0.62~0.68, 크림 0.71~0.76, 짙은 0.79~0.83, 크림 0.86~0.88
    rgbs = []
    for k in keys:
        base = srgb_to_lin(C[k])
        dark = srgb_to_lin(C[k + "_dark"])
        light = srgb_to_lin(C[k + "_light"])
        col = np.broadcast_to(base, (N, N, 3)).copy()
        for a, b, c in ((0.62, 0.68, dark), (0.71, 0.76, light), (0.79, 0.83, dark), (0.86, 0.88, light)):
            m = ((v >= a) & (v < b)).astype(float)
            m = np.broadcast_to(m, (N, N))
            col = mix(col, np.broadcast_to(c, (N, N, 3)), m)
        col = col * (1 + 0.10 * fade + 0.05 * slub + 0.06 * fuzz - 0.12 * (1 - twill))[..., None]
        rgbs.append(lin_to_srgb(col).round().clip(0, 255).astype(np.uint8))
    h = 0.6 * twill + 0.25 * weft + 0.3 * fuzz + 0.2 * slub
    nrm = normal_from_height(gaussian_filter(h, 0.6, mode="wrap"), 1.2)
    return (rgbs[0] if len(keys) == 1 else rgbs), nrm


def linen(rng, C, N=512):
    """거친 리넨. 0.5 m × 0.5 m. 평직(가로세로 3 px)과 굵은 실, 옅은 얼룩."""
    y, x = grid(N, N)
    warp = 0.5 + 0.5 * np.sin(2 * np.pi * x / 3.0)
    weft = 0.5 + 0.5 * np.sin(2 * np.pi * y / 3.0)
    slub_x = tnoise(rng, N, N, (2, 160), 2, 0.5)
    slub_y = tnoise(rng, N, N, (160, 2), 2, 0.5)
    stain = np.clip((tnoise(rng, N, N, (3, 3), 4, 0.6) - 0.7) / 1.2, 0, 1)
    fine = tnoise(rng, N, N, (64, 64), 2)
    col = np.broadcast_to(srgb_to_lin(C["linen"]), (N, N, 3)) * \
        (1 + 0.06 * (warp * weft - 0.25) + 0.05 * slub_x + 0.05 * slub_y + 0.04 * fine - 0.22 * stain)[..., None]
    rgb = lin_to_srgb(col).round().clip(0, 255).astype(np.uint8)
    h = 0.5 * warp * weft + 0.3 * (slub_x + slub_y) + 0.2 * fine
    nrm = normal_from_height(gaussian_filter(h, 0.5, mode="wrap"), 1.0)
    return rgb, nrm


def fleece(rng, C, N=512):
    """양털 가죽의 털. 0.5 m × 0.5 m. 꼬불꼬불한 털 뭉치가 덩이를 이루고, 덩이 사이는 어둡다."""
    lock = tnoise(rng, N, N, (70, 70), 2, 0.5)  # 털 뭉치 (약 7 mm)
    curl = tnoise(rng, N, N, (160, 160), 2, 0.5)  # 꼬불거림
    big = tnoise(rng, N, N, (4, 4), 4)
    h = np.tanh(1.2 * lock) + 0.4 * curl
    t_dark = np.clip(-h * 0.32, 0, 0.55)  # 뭉치 사이의 골만 어둡다
    col = mix(np.broadcast_to(srgb_to_lin(C["fleece"]), (N, N, 3)),
              np.broadcast_to(srgb_to_lin(C["fleece_dark"]), (N, N, 3)), t_dark)
    col = col * (1 + 0.07 * big + 0.05 * np.clip(h, 0, 1))[..., None]
    rgb = lin_to_srgb(col).round().clip(0, 255).astype(np.uint8)
    nrm = normal_from_height(gaussian_filter(h, 0.8, mode="wrap"), 3.0)
    return rgb, nrm


def iron(rng, C, N=512):
    """녹이 슨 쇠. 0.25 m × 0.25 m. 망치 자국의 얕은 오목함과 녹 얼룩."""
    ham = tnoise(rng, N, N, (24, 24), 2, 0.5)
    pit = tnoise(rng, N, N, (128, 128), 2, 0.5)
    rust = np.clip((tnoise(rng, N, N, (4, 4), 4, 0.6) - 0.6) / 1.0, 0, 1)
    col = np.broadcast_to(srgb_to_lin(C["iron"]), (N, N, 3)) * (1 + 0.10 * ham + 0.06 * pit)[..., None]
    col = mix(col, np.broadcast_to(srgb_to_lin(C["rust"]), (N, N, 3)), rust * 0.7)
    rgb = lin_to_srgb(col).round().clip(0, 255).astype(np.uint8)
    nrm = normal_from_height(gaussian_filter(0.6 * ham + 0.3 * pit + 0.5 * rust, 1.0, mode="wrap"), 1.5)
    return rgb, nrm


def leather(rng, C, N=512):
    """짙은 갈색 가죽. 0.25 m × 0.25 m. 잔 주름의 결과 닳아서 밝은 곳."""
    grain = np.abs(tnoise(rng, N, N, (48, 48), 3, 0.5))
    big = tnoise(rng, N, N, (3, 3), 4)
    wear = np.clip((tnoise(rng, N, N, (5, 5), 3) - 0.6) / 1.2, 0, 1)
    col = np.broadcast_to(srgb_to_lin(C["leather"]), (N, N, 3)) * (1 + 0.12 * big - 0.18 * (grain < 0.12) + 0.3 * wear)[..., None]
    rgb = lin_to_srgb(col).round().clip(0, 255).astype(np.uint8)
    nrm = normal_from_height(gaussian_filter(-np.clip(0.2 - grain, 0, 1), 0.6, mode="wrap"), 6.0)
    return rgb, nrm


def blade(rng, C, H=1024, W=128):
    """칼날. u(가로)는 날의 폭, v(세로)는 날의 길이다. 가운데 홈은 날의 폭의 30%이고 끝 15%에서 사라진다."""
    y, x = grid(H, W)
    u, v = x / (W - 1), y / (H - 1)
    streak = tnoise(rng, H, W, (2, 64), 3, 0.5)  # 숫돌에 간 자국 (날을 가로지른다)
    spot = np.clip((tnoise(rng, H, W, (12, 3), 3, 0.5) - 1.0) / 0.8, 0, 1)
    fade = np.clip((0.85 - v) / 0.1, 0, 1)  # v=1이 날끝이다
    groove = np.clip(1 - np.abs(u - 0.5) / 0.15, 0, 1) ** 0.6 * fade
    edge = np.clip((np.abs(u - 0.5) - 0.40) / 0.1, 0, 1)  # 날의 가장자리는 밝게 간다
    col = np.broadcast_to(srgb_to_lin(C["steel"]), (H, W, 3)) * (1 + 0.06 * streak - 0.35 * groove + 0.25 * edge)[..., None]
    col = mix(col, np.broadcast_to(srgb_to_lin(C["rust"]), (H, W, 3)), spot * 0.5)
    rgb = lin_to_srgb(col).round().clip(0, 255).astype(np.uint8)
    nrm = normal_from_height(gaussian_filter(-groove * 6.0 + 0.1 * streak, 1.0), 2.0, wrap=False)
    return rgb, nrm


def shield(rng, C, N=1024):
    """방패. 왼쪽 N×N은 칠한 앞면, 오른쪽 N×N은 뒷면이다. 지름 1 m를 그림 하나에 담고, 물체는 그 가운데를 쓴다.
    판자는 세로로 일곱 장이다."""
    y, x = grid(N, N)
    # 판자: 일곱 장, 이음매는 어둡고 조금 패였다
    pw = N / 7.0
    k = np.floor(x / pw)
    seam_d = np.minimum(x - k * pw, (k + 1) * pw - x)
    seam = np.clip(1 - seam_d / 2.5, 0, 1)
    grain_rgb, grain_n = oak(rng, C, N, N)
    wood_lin = srgb_to_lin(grain_rgb.astype(float))
    # 판자마다 밝기를 조금 바꾼다
    plank_k = np.take(rng.uniform(0.85, 1.12, 8), k.astype(int).clip(0, 7))
    wood_lin = wood_lin * (plank_k * (1 - 0.5 * seam))[..., None]
    # 앞면의 칠: 네 갈래 소용돌이. 반지름이 커질수록 갈래가 돌아간다
    cx = cy = N / 2
    r = np.hypot(x - cx, y - cy) / (N / 2)
    th = np.arctan2(y - cy, x - cx)
    swirl = (th + 1.9 * r) % (np.pi / 2)
    arm = (swirl < (np.pi / 4) * (0.55 + 0.45 * np.clip(r, 0, 1))).astype(float)
    arm = gaussian_filter(arm, 1.2)
    paint = mix(np.broadcast_to(srgb_to_lin(C["paint_cream"]), (N, N, 3)),
                np.broadcast_to(srgb_to_lin(C["paint_red"]), (N, N, 3)), arm)
    paint = paint * (1 + 0.06 * tnoise(rng, N, N, (6, 6), 3))[..., None]
    # 칠이 벗겨진 곳: 가장자리, 이음매, 꼭지 둘레에 많다
    wearn = tnoise(rng, N, N, (16, 16), 4, 0.6)
    edge_w = np.clip((r - 0.70) / 0.14, 0, 1)  # 테두리 가까이 (방패의 끝은 r = 0.84)
    boss_w = np.clip((0.24 - r) / 0.06, 0, 1)  # 꼭지 둘레
    wear = np.clip((wearn + 1.3 * edge_w + 0.8 * seam + 0.9 * boss_w - 2.2) / 0.35, 0, 1)
    front = mix(paint * (1 - 0.25 * seam)[..., None], wood_lin, wear)
    # 바깥으로 갈수록 그을리고 때가 묻는다
    front = front * (1 - 0.15 * np.clip(r - 0.6, 0, 1) / 0.2)[..., None]
    back = wood_lin * 0.92
    rgb = np.concatenate([lin_to_srgb(front), lin_to_srgb(back)], 1).round().clip(0, 255).astype(np.uint8)
    hf = -1.5 * seam + 0.4 * (1 - wear)
    nf = normal_from_height(gaussian_filter(hf, 0.8), 1.5, wrap=False)
    # 판자의 결은 oak의 노멀을 쓰고, 칠한 곳은 결을 덮어 판판하게 한다
    gn = grain_n.astype(float) / 255.0 * 2 - 1
    ff = nf.astype(float) / 255.0 * 2 - 1
    t = wear[..., None]
    fn = ff + gn * np.array([1, 1, 0]) * (0.25 + 0.75 * t)
    fn /= np.linalg.norm(fn, axis=-1, keepdims=True)
    sn = normal_from_height(gaussian_filter(-1.5 * seam, 0.8), 1.5, wrap=False).astype(float) / 255.0 * 2 - 1
    bn = sn + gn * np.array([1, 1, 0])
    bn /= np.linalg.norm(bn, axis=-1, keepdims=True)
    nrm = np.concatenate([fn, bn], 1)
    nrm = ((nrm * 0.5 + 0.5) * 255).round().clip(0, 255).astype(np.uint8)
    return rgb, nrm


def make_all(out, C=None, scale=1.0):
    C = dict(DEFAULT, **(C or {}))
    os.makedirs(out, exist_ok=True)
    rng = np.random.default_rng(C["seed"])
    s = scale

    def save(name, rgb, nrm, njpg=True):
        Image.fromarray(rgb).save(f"{out}/{name}-color.jpg", quality=90)
        if nrm is not None:
            if njpg:
                Image.fromarray(nrm).save(f"{out}/{name}-normal.jpg", quality=92)
            else:
                Image.fromarray(nrm).save(f"{out}/{name}-normal.png")

    save("oak", *oak(rng, C, int(1024 * s), int(512 * s)), njpg=False)
    (w_red, w_kids), w_nrm = wool(rng, C, int(1024 * s), keys=("wool", "wool_kids"))
    save("wool", w_red, w_nrm)
    save("wool-kids", w_kids, None)
    save("linen", *linen(rng, C, int(512 * s)))
    save("fleece", *fleece(rng, C, int(512 * s)))
    save("iron", *iron(rng, C, int(512 * s)))
    save("leather", *leather(rng, C, int(512 * s)))
    save("blade", *blade(rng, C, int(1024 * s), int(128 * s)))
    save("shield", *shield(rng, C, int(1024 * s)))
    return C


if __name__ == "__main__":
    out = sys.argv[1]
    sc = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
    make_all(out, None, sc)
    print("done", out)
