"""see.py: 세 장의 그림(앞, 왼쪽 옆, 뒤)을 재서 다시 쓰는 머리(0.1.102)의 좌표에 맞춘다.

쓰는 법: python3 pipeline/body/see.py pipeline/body/lady.json <작업 폴더> [--models=<폴더>]
결과: <작업 폴더>/see.npz (그림마다 윤곽, 축척과 자리, 관절), see.jpg (확인 그림)

1. 윤곽: 흰 배경과 다른 화소. 발밑의 그림자(채도가 낮은 회색)는 뺀다.
2. 옆 그림: 얼굴의 옆선(이마부터 턱까지)을 머리의 옆선에 겹쳐 축척과 자리를 구한다. 옆 그림의 얼굴은 머리를 만든 옆얼굴 사진을 붙인 것이다.
   설정의 see.picture_height가 있으면 축척은 그 키(정수리에서 발바닥까지, m)로 정하고, 옆선으로는 자리만 맞춘다.
   옆선만으로 정한 축척은 ±3% 안에서 옆선의 차이가 0.4 mm도 달라지지 않아서 그림마다 흔들렸다(12-27).
3. 앞과 뒤 그림: 머리 꼭대기부터 발바닥까지가 옆 그림과 같은 키가 되게 축척을 맞추고, 목의 가운데를 x = 0에 둔다.
4. 관절: MediaPipe의 자세 모델로 그림마다 어깨, 팔꿈치, 손목, 엉덩이, 무릎, 발목, 뒤꿈치, 발끝을 찾는다.
5. 머리카락: MediaPipe의 사람 부위 나누기 모델로 그림마다 머리카락의 자리를 찾는다. 앞 그림에서는 머리카락이 어깨 뒤에 있어서,
   살과 머리카락의 경계가 곧 목과 승모근의 윤곽이다.
"""
import os, sys, urllib.request
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd

sys.path.insert(0, os.path.dirname(__file__))
import common as C

POSE_URL = "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_heavy/float16/latest/pose_landmarker_heavy.task"
SEG_URL = "https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_multiclass_256x256/float32/latest/selfie_multiclass_256x256.tflite"
JOINTS = {11: "shoulder.L", 12: "shoulder.R", 13: "elbow.L", 14: "elbow.R", 15: "wrist.L", 16: "wrist.R", 23: "hip.L", 24: "hip.R",
          25: "knee.L", 26: "knee.R", 27: "ankle.L", 28: "ankle.R", 29: "heel.L", 30: "heel.R", 31: "toe.L", 32: "toe.R"}


def silhouette(img, shadow):
    """흰 배경에서 인물의 윤곽. shadow = [채도의 한계, 바닥에서 잴 높이의 몫]: 아래쪽의 채도가 낮은 회색은 그림자로 본다"""
    a = img.astype(int); d = 255 - a.min(-1); c = a.max(-1) - a.min(-1)
    fg = d > 28
    ys = np.nonzero(fg.any(1))[0]; low = int(ys.max() - (ys.max() - ys.min()) * shadow[1])
    fg[low:] &= c[low:] >= shadow[0]                          # 발밑의 회색 그림자를 뺀다. 발은 살빛이라 채도가 있다
    lab, n = nd.label(fg); fg = lab == (np.argmax(np.bincount(lab.ravel())[1:]) + 1)
    return nd.binary_fill_holes(nd.binary_closing(fg, iterations=2))


def pose(img, model):
    import mediapipe as mp
    from mediapipe.tasks.python import vision, BaseOptions
    pl = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(base_options=BaseOptions(model_asset_path=model)))
    r = pl.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(img)))
    H, W = img.shape[:2]; P = r.pose_landmarks[0]
    return {nm: (P[i].x * W, P[i].y * H, P[i].visibility) for i, nm in JOINTS.items()}


def model_file(models, name, url):
    p = os.path.join(models, name)
    if not os.path.exists(p): os.makedirs(models, exist_ok=True); urllib.request.urlretrieve(url, p)
    return p


def hair(img, model):
    """그림에서 머리카락의 자리. 모델의 부류: 0 배경, 1 머리카락, 2 몸의 살, 3 얼굴의 살, 4 옷, 5 그 밖"""
    import mediapipe as mp
    from mediapipe.tasks.python import vision, BaseOptions
    sg = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(base_options=BaseOptions(model_asset_path=model), output_category_mask=True))
    cm = sg.segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(img))).category_mask.numpy_view()
    return (cm[..., 0] if cm.ndim == 3 else cm) == 1


def profile_mesh(head):
    """머리를 옆에서 본 앞쪽 윤곽: z의 칸마다 가장 앞(가장 작은 y)의 살"""
    v = head.v[head.idx]; nose = v[np.argmin(np.where(v[:, 2] > 1.45, v[:, 1], 9))]
    zs = np.arange(nose[2] - 0.075, nose[2] + 0.07, 0.002); y = []
    for z in zs:
        m = np.abs(v[:, 2] - z) < 0.0015; y.append(v[m, 1].min() if m.any() else np.nan)
    return nose, zs, np.array(y)


def fit_side(mask, top, head, s_fixed=None):
    """옆 그림의 얼굴 옆선을 머리의 옆선에 겹친다. 축척(m/px)마다 코끝을 맞추고, 옆선의 차이가 가장 작은 축척을 고른다.
    s_fixed를 주면 축척은 그 값으로 두고 위아래 자리만 고른다"""
    nose, zs, ym = profile_mesh(head); htop = head.top()
    rows = np.nonzero(mask.any(1))[0]; sole = rows.max()
    left = np.array([np.nonzero(r)[0].min() if r.any() else 99999 for r in mask])
    s0 = htop / (sole - top)                                   # 발바닥이 z = 0이라고 본 첫 축척
    band = np.arange(int(top + (htop - nose[2] - 0.03) / s0), int(top + (htop - nose[2] + 0.03) / s0))
    vn = band[np.argmin(left[band])]; un = left[vn]              # 그림의 코끝: 얼굴 높이에서 가장 앞(왼쪽)의 화소
    best = None
    for s in ([s_fixed] if s_fixed else np.linspace(s0 * 0.9, s0 * 1.1, 401)):
        for dv in np.arange(-3, 3.5, 0.5):
            v0 = vn + dv + nose[2] / s; u0 = un - nose[1] / s
            r = np.round(v0 - zs / s).astype(int); ok = ~np.isnan(ym)
            e = np.abs(left[r[ok]] - (u0 + ym[ok] / s)) * s
            e = float(np.median(e)); best = min(best or (9, 0, 0, 0), (e, s, u0, v0))
    return best, nose


def neck_center(mask, cal, z0, z1):
    """목의 높이(z0~z1)에서 가장 좁은 줄의 가운데"""
    s, _, v0 = cal; best = None
    for v in range(int(v0 - z1 / s), int(v0 - z0 / s)):
        c = np.nonzero(mask[v])[0]
        if len(c) and (best is None or c.max() - c.min() < best[0]): best = (c.max() - c.min(), (c.max() + c.min()) / 2, v)
    return best


def main(cfg_path, out, models):
    cfg = C.config(cfg_path); os.makedirs(out, exist_ok=True); os.makedirs(models, exist_ok=True)
    pm = os.path.join(models, "pose_landmarker_heavy.task")
    if not os.path.exists(pm): urllib.request.urlretrieve(POSE_URL, pm)
    hm = model_file(models, "selfie_multiclass.tflite", SEG_URL)
    head = C.Head(C.at(cfg["head"]["from"])); htop = head.top(); P = cfg["pictures"]; sh = cfg["see"]["shadow"]
    img = {v: np.asarray(Image.open(C.at(P[v])).convert("RGB")) for v in ("front", "left", "back")}
    mask = {v: silhouette(img[v], sh) for v in img}
    top = {v: int(np.nonzero(mask[v].any(1))[0].min()) for v in img}; sole = {v: int(np.nonzero(mask[v].any(1))[0].max()) for v in img}
    ph = cfg["see"].get("picture_height")
    (err, s, u0, v0), nose = fit_side(mask["left"], top["left"], head, ph / (sole["left"] - top["left"]) if ph else None)
    floor = (v0 - sole["left"]) * s                            # 머리의 좌표에서 발바닥의 높이. 0이 아니면 몸 전체를 옮긴다
    height = htop - floor
    cal = {"left": (s, u0, v0)}
    print("옆 그림을 머리의 옆선에 맞췄다: 축척 %.3f mm/px, 옆선의 차이(중앙) %.2f mm, 그림의 꼭대기 %.4f m (머리 %.4f m), 발바닥 %.4f m, 키 %.4f m"
          % (s * 1000, err * 1000, (v0 - top["left"]) * s, htop, floor, height))
    for v in ("front", "back"):
        sv = height / (sole[v] - top[v]); v0v = sole[v] + floor / sv
        w, uc, vr = neck_center(mask[v], (sv, 0, v0v), nose[2] - 0.17, nose[2] - 0.06)
        cal[v] = (sv, uc, v0v)
        print("%s 그림: 축척 %.3f mm/px, 목의 가운데 u %.1f (z %.3f m, 폭 %.1f mm)" % (v, sv * 1000, uc, (v0v - vr) * sv, w * sv * 1000))
    joints = {}
    for v in img:
        J = pose(img[v], pm)
        for nm, (u, vv, vis) in J.items():
            a, z = C.to_model(v, u, vv, cal[v]); joints[v + ":" + nm] = (float(a), float(z), float(vis))
    hairm = {v: hair(img[v], hm) for v in img}
    np.savez_compressed(os.path.join(out, "see.npz"), **{"mask." + v: mask[v] for v in img}, **{"hair." + v: hairm[v] for v in img}, **{"cal." + v: np.array(cal[v]) for v in cal},
                        joints=np.array([[k] + list(map(str, x)) for k, x in joints.items()]), floor=floor, height=height, top=htop, nose=nose, side_err=err)
    check(out, img, mask, cal, head, joints)
    return cal, joints


def check(out, img, mask, cal, head, joints):
    """확인 그림: 윗줄은 그림마다 윤곽(초록)과 관절(빨강), 바닥(파랑). 아랫줄은 머리를 크게: 0.1.102 머리의 점(파랑)을 그림에 겹친다"""
    tiles, close = [], []
    hp = np.concatenate([head.v[head.idx], head.hair_points()])[::7]
    for v in ("front", "left", "back"):
        im = Image.fromarray(img[v]).convert("RGB"); d = ImageDraw.Draw(im)
        e = mask[v] ^ nd.binary_erosion(mask[v], iterations=2); im.paste((0, 200, 0), mask=Image.fromarray((e * 255).astype(np.uint8)))
        q = C.to_pixel(v, hp, cal[v])
        for x, y in q: d.point((x, y), fill=(40, 90, 255))
        s, u0, v0 = cal[v]; d.line([(0, v0), (im.width, v0)], fill=(40, 90, 255), width=2)
        for k, (a, z, vis) in joints.items():
            if k.startswith(v + ":") and vis > 0.5:
                P = np.zeros((1, 3)); ax, _ = C.view_axis(v); P[0, ax] = a; P[0, 2] = z; x, y = C.to_pixel(v, P, cal[v])[0]
                d.ellipse([x - 8, y - 8, x + 8, y + 8], outline=(230, 20, 20), width=3)
        hb = C.to_pixel(v, hp, cal[v]); x0, y0 = hb.min(0) - 60; x1, y1 = hb.max(0) + 60
        close.append(im.crop((int(x0), int(y0), int(x1), int(y1))).resize((520, int(520 * (y1 - y0) / (x1 - x0)))))
        tiles.append(im.resize((im.width // 3, im.height // 3)))
    W = sum(t.width for t in tiles); H = tiles[0].height + max(c.height for c in close) + 10
    o = Image.new("RGB", (max(W, 1560 + 20), H), "white"); x = 0
    for t in tiles: o.paste(t, (x, 0)); x += t.width
    x = 0
    for c in close: o.paste(c, (x, tiles[0].height + 10)); x += c.width + 10
    o.save(os.path.join(out, "see.jpg"), quality=88)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]; o = dict(x[2:].split("=", 1) for x in sys.argv[1:] if x.startswith("--"))
    main(a[0], a[1], o.get("models", os.path.join(a[1], "models")))
