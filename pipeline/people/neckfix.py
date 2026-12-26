"""neckfix.py: 머리를 붙인 그림의 목을, 같은 자리에서 다시 그려진 그림(참고)의 명암으로 자연스럽게 잇는다.

쓰는 법: python3 pipeline/people/neckfix.py <고칠 그림> <참고 그림> <결과> --task=<face_landmarker.task> [--steps=<폴더>]

두 그림은 화소 단위로 겹쳐야 한다(참고 그림은 고칠 그림을 생성 도구에 넣어 다시 그린 것). 참고 그림의 얼굴은 생김새가 조금 다르고
주근깨가 있어서 그대로 옮기지 않는다. 옮기는 것은 명암뿐이다.

1. 살의 가리개: 두 그림 모두에서 살인 곳(머리카락, 수영복, 배경이 아닌 곳). 흐릴 때 이 가리개 안에서만 평균을 낸다.
2. 넓은 명암(흐림 반지름 lo): 얼굴, 목, 가슴 위의 살 전체에 참고 그림과의 차이를 더한다. 얼굴의 전체 살빛이 몸과 같아진다.
3. 중간 명암(흐림 반지름 mid에서 lo 사이): 입 아래에서 빗장뼈까지의 띠에만 참고 그림의 것으로 바꾼다. 턱 밑의 그늘과 목의 근육이
   생겨서 머리가 목에 붙는다. 얼굴의 안쪽은 바꾸지 않아서 생김새는 그대로다.
4. 잔결(흐림 반지름 mid보다 작은 것)은 고칠 그림의 것을 그대로 둔다. 그래서 주근깨는 옮겨 오지 않는다.
"""
import argparse, os
import numpy as np, cv2, mediapipe as mp
from PIL import Image
from scipy import ndimage as nd
from mediapipe.tasks.python import vision, BaseOptions


def lab(img): return cv2.cvtColor(img.astype(np.float32) / 255, cv2.COLOR_RGB2Lab)


def rgb(L): return (np.clip(cv2.cvtColor(L, cv2.COLOR_Lab2RGB), 0, 1) * 255 + 0.5).astype(np.uint8)


def landmarks(img, task, box):
    x0, y0, w = box
    det = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=task)))
    c = Image.fromarray(img).crop((x0, y0, x0 + w, y0 + w)).resize((w * 3, w * 3), Image.LANCZOS)
    P = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.asarray(c))).face_landmarks[0]
    return np.array([[x0 + p.x * w, y0 + p.y * w] for p in P])


def skin(L, a_min, l_min):
    """살: 붉은 기(a)가 머리카락보다 크고, 수영복보다 밝고, 배경이 아닌 곳"""
    bg = (L[..., 0] > 97) & (np.abs(L[..., 1]) < 2) & (np.abs(L[..., 2]) < 3)
    return (L[..., 1] > a_min) & (L[..., 0] > l_min) & ~bg


def blur(X, M, s):
    """가리개 M 안에서만 평균을 내는 흐림"""
    w = cv2.GaussianBlur(M.astype(np.float32), (0, 0), s)
    return cv2.GaussianBlur(X * M[..., None], (0, 0), s) / np.maximum(w, 1e-4)[..., None], w


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target"); ap.add_argument("ref"); ap.add_argument("out"); ap.add_argument("--task", required=True)
    ap.add_argument("--lo", type=float, default=24); ap.add_argument("--mid", type=float, default=3)
    ap.add_argument("--a_min", type=float, default=7.5); ap.add_argument("--l_min", type=float, default=40)
    ap.add_argument("--steps", default="")
    a = ap.parse_args()
    T = np.asarray(Image.open(a.target).convert("RGB")); R = np.asarray(Image.open(a.ref).convert("RGB"))
    h = min(len(T), len(R)); Tc, Rc = T[:h], R[:h]
    Lt, Lr = lab(Tc), lab(Rc)
    # 머리의 자리: 몸의 가장 위 줄에서 찾는다
    m = (255 - Tc.astype(float)).max(2) > 28; top = np.nonzero(m.any(1))[0][0]; cx = int(np.nonzero(m[top:top + 40].any(0))[0].mean())
    P = landmarks(Tc, a.task, (cx - 210, max(top - 40, 0), 420))
    chin, mouth = P[152], P[14]; head = chin[1] - top; jaw_w = P[454, 0] - P[234, 0]
    M = skin(Lt, a.a_min, a.l_min) & skin(Lr, a.a_min, a.l_min)
    M = nd.binary_opening(M, iterations=1)                                   # 평균을 낼 살 (엄격하게)
    A = nd.binary_fill_holes(nd.binary_closing(M, iterations=4))              # 고칠 살: 그늘과 빛나는 곳, 눈과 입술의 구멍을 메운다
    A = cv2.GaussianBlur(A.astype(np.float32), (0, 0), 2)
    yy, xx = np.mgrid[:h, :Tc.shape[1]].astype(np.float32)
    # 넓은 명암을 고치는 곳: 머리 꼭대기에서 빗장뼈 아래까지, 아래로 갈수록 줄인다
    clav = chin[1] + 0.45 * head
    w_lo = np.clip((clav + 0.25 * head - yy) / (0.25 * head), 0, 1) * (np.abs(xx - chin[0]) < 1.6 * jaw_w)
    # 중간 명암을 바꾸는 띠: 입 아래에서 빗장뼈까지, 가로는 턱 폭의 1.3배 안
    band = np.clip((yy - mouth[1]) / (chin[1] - mouth[1]), 0, 1) * np.clip((clav + 0.15 * head - yy) / (0.15 * head), 0, 1)
    band *= np.clip((1.3 * jaw_w / 2 - np.abs(xx - chin[0])) / (0.25 * jaw_w), 0, 1)
    w_lo = cv2.GaussianBlur(w_lo.astype(np.float32), (0, 0), 6) * A; band = cv2.GaussianBlur(band.astype(np.float32), (0, 0), 6) * A
    lo_t, _ = blur(Lt, M, a.lo); lo_r, _ = blur(Lr, M, a.lo)
    mid_t, _ = blur(Lt, M, a.mid); mid_r, _ = blur(Lr, M, a.mid)
    d_lo = lo_r - lo_t; d_mid = (mid_r - lo_r) - (mid_t - lo_t)
    Lo = Lt + w_lo[..., None] * d_lo + band[..., None] * d_mid
    out = T.copy(); out[:h] = rgb(Lo)
    Image.fromarray(out).save(a.out)
    print("턱 끝 (%.1f, %.1f), 머리 높이 %.0f화소, 턱 폭 %.0f화소. 넓은 명암의 차이(살, 중앙 L a b): %s, 바꾼 띠의 화소 %d"
          % (chin[0], chin[1], head, jaw_w, np.round(np.median(d_lo[w_lo > 0.5], 0), 2), int((band > 0.5).sum())))
    if a.steps:
        os.makedirs(a.steps, exist_ok=True)
        Image.fromarray(np.stack([M * 255, A * 255, A * 255], -1).astype(np.uint8)).save(os.path.join(a.steps, "skin.png"))
        Image.fromarray(np.stack([w_lo * 255, band * 255, np.zeros_like(band)], -1).astype(np.uint8)).save(os.path.join(a.steps, "weights.png"))


if __name__ == "__main__":
    main()
