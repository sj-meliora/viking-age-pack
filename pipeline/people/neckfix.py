"""neckfix.py: 머리를 붙인 그림의 목과 승모근을, 같은 자리에서 다시 그려진 그림(참고)의 것으로 바꿔 끼운다.

쓰는 법: python3 pipeline/people/neckfix.py <고칠 그림> <참고 그림> <결과> --task=<face_landmarker.task> [--steps=<폴더>]

두 그림은 화소 단위로 겹쳐야 한다(참고 그림은 고칠 그림을 생성 도구에 넣어 다시 그린 것). 참고 그림의 얼굴은 생김새가 조금 다르고
주근깨가 있어서 쓰지 않는다. 턱선 아래에서 빗장뼈까지, 양옆으로는 승모근이 어깨에 닿는 곳까지만 참고 그림의 화소를 쓴다.

- 위의 경계는 얼굴 점(MediaPipe)으로 찾은 턱선이다. 턱선의 양 끝(귀 아래)에서는 가로로 곧게 뻗는다. 그래서 귀 아래의 머리카락도 참고 그림의 것이다.
- 턱선에서는 몇 화소 안에서 바뀌고(얼굴은 고칠 그림 그대로), 양옆과 아래의 경계는 넓게 흐려서 어깨와 가슴에서 섞는다.
- 처음에 시도한 방법(참고 그림의 명암만 옮기고 잔결은 남기기)은 사용자가 "전혀 안고쳐졌어"라고 판정했다.
  목에서 승모근으로 이어지는 곳이 끊어져 보이는 것은 명암이 아니라 그려진 모양의 문제였다.
"""
import argparse, os
import numpy as np, cv2, mediapipe as mp
from PIL import Image
from mediapipe.tasks.python import vision, BaseOptions

JAW = [234, 93, 132, 58, 172, 136, 150, 149, 176, 148, 152, 377, 400, 378, 379, 365, 397, 288, 361, 323, 454]   # 얼굴 윤곽의 아래쪽, 왼쪽 귀에서 오른쪽 귀까지


def landmarks(img, task, box):
    x0, y0, w = box
    det = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=task)))
    c = Image.fromarray(img).crop((x0, y0, x0 + w, y0 + w)).resize((w * 3, w * 3), Image.LANCZOS)
    P = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.asarray(c))).face_landmarks[0]
    return np.array([[x0 + p.x * w, y0 + p.y * w] for p in P])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target"); ap.add_argument("ref"); ap.add_argument("out"); ap.add_argument("--task", required=True)
    ap.add_argument("--side", type=float, default=1.45, help="양옆의 경계: 턱 폭의 몇 배까지 (가운데에서 한쪽)")
    ap.add_argument("--bottom", type=float, default=0.62, help="아래의 경계: 턱 끝에서 머리 높이의 몇 배 아래까지")
    ap.add_argument("--jaw_gap", type=float, default=2, help="턱선에서 몇 화소 아래부터 바꾸기 시작하는가")
    ap.add_argument("--jaw_ramp", type=float, default=6, help="턱선에서 다 바뀔 때까지의 화소")
    ap.add_argument("--soft", type=float, default=14, help="양옆과 아래 경계의 흐림(화소)")
    ap.add_argument("--steps", default="")
    a = ap.parse_args()
    T = np.asarray(Image.open(a.target).convert("RGB")); R = np.asarray(Image.open(a.ref).convert("RGB"))
    h = min(len(T), len(R)); W = T.shape[1]
    m = (255 - T[:h].astype(float)).max(2) > 28; top = np.nonzero(m.any(1))[0][0]; cx = int(np.nonzero(m[top:top + 40].any(0))[0].mean())
    P = landmarks(T[:h], a.task, (cx - 210, max(top - 40, 0), 420))
    chin = P[152]; head = chin[1] - top; jaw_w = P[454, 0] - P[234, 0]
    J = P[JAW]; xs = np.arange(W, dtype=np.float32)
    jaw_y = np.interp(xs, J[:, 0], J[:, 1])                      # 턱선의 높이. 귀 아래 바깥으로는 끝의 높이 그대로
    yy, xx = np.mgrid[:h, :W].astype(np.float32)
    a_jaw = np.clip((yy - jaw_y[None, :] - a.jaw_gap) / a.jaw_ramp, 0, 1)
    box = ((np.abs(xx - chin[0]) < a.side * jaw_w) & (yy < chin[1] + a.bottom * head)).astype(np.float32)
    a_box = cv2.GaussianBlur(box, (0, 0), a.soft)
    alpha = np.minimum(a_jaw, a_box)[..., None]
    out = T.copy(); out[:h] = (T[:h] * (1 - alpha) + R[:h] * alpha + 0.5).astype(np.uint8)
    Image.fromarray(out).save(a.out)
    ys, xs_ = np.nonzero(alpha[..., 0] > 0.01)
    print("턱 끝 (%.1f, %.1f), 머리 높이 %.0f화소, 턱 폭 %.0f화소. 바꾼 곳: 행 %d~%d, 열 %d~%d"
          % (chin[0], chin[1], head, jaw_w, ys.min(), ys.max(), xs_.min(), xs_.max()))
    if a.steps:
        os.makedirs(a.steps, exist_ok=True)
        ov = (T[:h] * 0.6 + np.array([255, 40, 40]) * 0.4 * alpha + T[:h] * 0.4 * (1 - alpha)).astype(np.uint8)
        Image.fromarray(ov).save(os.path.join(a.steps, "alpha.png"))


if __name__ == "__main__":
    main()
