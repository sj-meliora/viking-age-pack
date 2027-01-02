"""게임이 그린 얼굴이 원본(도는 영상)과 얼마나 같은지 100점으로 채점한다
(사용자, 12-28: "일치율을 평가할 수 있는 채점 기준을 만들고 재귀하면서 점수가 올라갈 때마다 스크린샷으로 나에게 보고해")

    python3 pipeline/body/facescore.py cams  <설정.json> <모델.glb> <cams.json>             # 영상을 찍은 카메라의 자리를 그 모델의 머리뼈에서 본 자리로 적는다
    python3 pipeline/body/facescore.py score <설정.json> <결과 폴더> 이름=<찍은 폴더>[,<낮에 찍은 폴더>] [...]   # 채점하고 비교 그림(board.jpg)과 점수(score.json)를 남긴다
    python3 pipeline/body/facescore.py scale <설정.json> <결과 폴더> <다른 사람을 찍은 폴더>   # 점수의 두 끝을 다시 정한다 (설정의 face_score.scale)

찍은 폴더: 게임의 얼굴 시험(testrun.gd의 --test=face --headcams=<cams.json>)이 1600x900으로 찍은 그림과 cams.json. 모양은 회색 배경의 고른 빛(--studio)에서 재고, 색과 명암(COLOR)은
게임의 낮에 찍은 그림에서 잰다. 살빛은 낮의 햇빛에서 맞춘 것이라, 흰 빛에서 재면 게임에서 보이는 색과 다르게 나온다.
재는 순서
  1. 영상의 장마다 카메라의 자리를 이미 풀어 두었다(pipeline/people/turn). 게임의 카메라를 머리에서 본 같은 자리에 놓고 찍는다. 그래서 그림을 옮기거나 늘이지 않아도 영상의 장과 화소끼리 겹친다.
  2. 그림과 영상을 같은 도구로 재서 항목마다 차이(mm, 색 차이)를 낸다. 두 쪽을 같은 도구로 재므로 도구의 버릇은 서로 지워진다.
  3. 차이를 점수로 바꾼다. 100점은 영상의 바로 이웃한 장끼리의 차이(재는 도구의 한계), 0점은 다른 사람(농부 아내)과의 차이다.
항목과 몫은 WEIGHT에 있다(Claude가 정했다).
필요한 파일(저장소에 넣지 않는다): MODELS 환경 변수의 폴더에 face.task와 selfie_multiclass_256x256.tflite(MediaPipe, Apache 2.0), dlib_face_recognition_resnet_model_v1.dat(dlib-models, CC0)
"""
import json, os, subprocess, sys
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as nd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
MODELS = os.environ.get("MODELS", os.path.join(ROOT, "models"))
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
WEIGHT = {"이목구비": 20, "얼굴 윤곽": 15, "귀": 10, "머리 윤곽": 10, "머리선과 띠": 10, "살의 색": 10, "목의 색": 5, "머리카락의 색": 5, "명암의 결": 5, "같은 사람": 10}
R = {"눈": [33, 133, 159, 145, 160, 144, 158, 153], "눈썹": [70, 63, 105, 66, 107], "콧방울": [98, 64, 48], "입": [61, 37, 84, 39, 181]}
L = {"눈": [263, 362, 386, 374, 385, 380, 387, 373], "눈썹": [300, 293, 334, 296, 336], "콧방울": [327, 294, 278], "입": [291, 267, 314, 269, 405]}
SIZE = {"눈": 13, "눈썹": 13, "콧방울": 12, "입": 13, "콧대": 14, "입 가운데": 14}                                  # 견주는 조각의 반지름(mm)
M = {"콧대": [6, 168, 197, 195, 5, 4, 1, 2], "입 가운데": [0, 17, 13, 14]}
UP = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])                                               # 머리의 좌표(z가 위, mm) → glb의 좌표(y가 위)


class Tools:
    """MediaPipe와 dlib. 한 번만 연다"""

    def __init__(self):
        import dlib, mediapipe as mp
        from mediapipe.tasks import python as P
        from mediapipe.tasks.python import vision as V
        self.mp = mp; self.dlib = dlib; at = lambda f: P.BaseOptions(model_asset_path=os.path.join(MODELS, f))
        self.lm = V.FaceLandmarker.create_from_options(V.FaceLandmarkerOptions(base_options=at("face.task"), num_faces=1, min_face_detection_confidence=0.2, min_face_presence_confidence=0.2))
        self.sg = V.ImageSegmenter.create_from_options(V.ImageSegmenterOptions(base_options=at("selfie_multiclass_256x256.tflite"), output_confidence_masks=True, output_category_mask=False))
        self.id = dlib.face_recognition_model_v1(os.path.join(MODELS, "dlib_face_recognition_resnet_model_v1.dat"))

    def wrap(self, a): return self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=np.ascontiguousarray(a))

    def points(self, a, near=None):
        """특징점 478개의 화소 자리. 옆얼굴처럼 전체 그림에서 못 찾으면 머리 둘레만 잘라 다시 찾는다. 못 찾으면 None.
        near는 특징점이 있을 자리(같은 카메라로 찍은 영상의 특징점)다. 주면 거기서 먼 얼굴(머리카락이나 배경)은 버리고 그 둘레를 더 찾으며, 그래도 없으면 near를 그대로 쓴다. 79도의 게임 그림에서 얼굴 다시 만들기가 두 번 멈춰서 넣었다(12-31)"""
        h, w = a.shape[:2]; boxes = [(0, 0, w, h), (w // 2 - h // 2, 0, w // 2 + h // 2, h), (w // 2 - h // 3, h // 8, w // 2 + h // 3, h * 19 // 24), (w // 2 - h * 9 // 20, h // 10, w // 2 + h * 4 // 20, h * 3 // 4), (w // 2 - h * 4 // 20, h // 10, w // 2 + h * 9 // 20, h * 3 // 4)]
        if near is not None:
            c, r = (near.min(0) + near.max(0)) / 2, np.ptp(near, 0).max()
            boxes += [tuple(int(v) for v in (c[0] - r * k + r * x, c[1] - r * k + r * y, c[0] + r * k + r * x, c[1] + r * k + r * y)) for k in (1.2, .9, 1.5) for x in (0, .15, -.15, .3, -.3) for y in (0, -.15, .15)]
        for x0, y0, x1, y1 in boxes:
            x0, y0 = max(x0, 0), max(y0, 0); c = a[y0:y1, x0:x1]; r = self.lm.detect(self.wrap(c)).face_landmarks
            if not r: continue
            p = np.array([(q.x * c.shape[1] + x0, q.y * c.shape[0] + y0) for q in r[0]])
            if near is None or np.median(np.linalg.norm(p - near, axis=1)) < .06 * np.ptp(near, 0).max(): return p
        return near

    def parts(self, a):
        """0 배경, 1 머리카락, 2 몸의 살, 3 얼굴의 살, 4 옷, 5 다른 것"""
        return np.stack([x.numpy_view().squeeze() for x in self.sg.segment(self.wrap(a)).confidence_masks]).argmax(0)

    def face(self, a, p):
        """얼굴의 임베딩. 자르는 자리를 특징점에서 정해서 옆얼굴에서도 잰다"""
        q = lambda i: self.dlib.point(int(round(p[i][0])), int(round(p[i][1])))                    # dlib의 다섯 점: 왼눈의 바깥, 안, 오른눈의 바깥, 안, 코 밑
        s = self.dlib.full_object_detection(self.dlib.rectangle(int(p[:, 0].min()), int(p[:, 1].min()), int(p[:, 0].max()), int(p[:, 1].max())), self.dlib.points([q(263), q(362), q(33), q(133), q(2)]))
        return np.array(self.id.compute_face_descriptor(self.dlib.get_face_chip(a, s, 150)))


def fit(a, b):
    """a를 b에 겹치는 크기, 회전, 자리(2x3). 반사는 없다"""
    ma, mb = a.mean(0), b.mean(0); x, y = a - ma, b - mb; c = (x * y).sum() / (x ** 2).sum(); s = (x[:, 0] * y[:, 1] - x[:, 1] * y[:, 0]).sum() / (x ** 2).sum()
    A = np.array([[c, -s], [s, c]]); return np.c_[A, mb - A @ ma]


def move(A, p): return p @ A[:, :2].T + A[:, 2]


def seen(yaw):
    """그 각도에서 믿을 수 있는 특징점: 많이 돌아가면 가까운 쪽과 가운데만 쓴다"""
    out = {k: list(v) for k, v in M.items()}
    for side, near in ((R, yaw < 38), (L, yaw > -38)):
        if near:
            for k, v in side.items(): out.setdefault(k, []).extend(v)
    return out


def seen2(yaw):
    """seen과 같은 것을 좌우를 나누어 돌려준다"""
    out = {k: list(v) for k, v in M.items()}
    for nm, side, near in (("오른쪽", R, yaw < 38), ("왼쪽", L, yaw > -38)):
        if near: out.update({"%s %s" % (k, nm): list(v) for k, v in side.items()})
    return out


def lab(a):
    c = np.asarray(a, np.float64); c = np.where(c > .04045, ((c + .055) / 1.055) ** 2.4, c / 12.92); return lin_lab(c)


def lin_lab(c):
    x = c @ np.array([[.4124, .2126, .0193], [.3576, .7152, .1192], [.1805, .0722, .9505]]) / [.9505, 1, 1.089]
    f = np.where(x > .008856, np.cbrt(np.maximum(x, 1e-9)), 7.787 * x + 16 / 116); return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lin(a): c = np.asarray(a, np.float64) / 255; return np.where(c > .04045, ((c + .055) / 1.055) ** 2.4, c / 12.92)


def edge(m): return m & ~nd.binary_erosion(m, border_value=1)


def gap(a, b, sel):
    """두 마스크의 경계 사이의 거리(화소). 양쪽에서 재서 평균한다. 큰 쪽 5%는 잘못 나뉜 화소로 보고 뺀다. sel: 재는 곳"""
    ea, eb = edge(a) & sel, edge(b) & sel
    if ea.sum() < 20 or eb.sum() < 20: return np.nan
    da, db = nd.distance_transform_edt(~edge(b))[ea], nd.distance_transform_edt(~edge(a))[eb]; t = lambda d: np.sort(d)[:max(1, int(len(d) * .95))].mean(); return (t(da) + t(db)) / 2


def main_part(m, at=None):
    """이어진 덩어리 하나만 남긴다: at(화소)에서 가장 가까운 것, 없으면 가장 큰 것"""
    n, k = nd.label(m)
    if not k: return m
    if at is None: return n == (1 + np.argmax(nd.sum(m, n, range(1, k + 1))))
    y, x = nd.distance_transform_edt(~m, return_distances=False, return_indices=True)[:, int(np.clip(at[1], 0, m.shape[0] - 1)), int(np.clip(at[0], 0, m.shape[1] - 1))]; return n == n[y, x]


def head(T, a, p):
    """얼굴, 머리카락, 머리띠, 머리 전체의 마스크. 배경의 헛것을 빼려고 얼굴과 이어진 것만 남긴다"""
    at = p[[50, 280, 4]].mean(0); g = T.parts(a); f = main_part(g == 3, at); c = a.astype(int); w = p[:, 0].max() - p[:, 0].min(); y = np.arange(a.shape[0])[:, None]
    navy = (c[..., 2] > c[..., 0] + 6) & (c.max(-1) < 190) & (y < p[33][1] + 10); color = nd.gaussian_filter(((c.max(-1) - c.min(-1)) / np.maximum(c.max(-1), 1)).astype(float), 2) > .15
    # 배경은 늘 회색이다. 밝은 목을 배경으로 잘못 읽는 일이 있어서, 색이 있는 화소는 배경으로 치지 않는다. 띠의 흰 무늬는 회색이라, 남색으로 둘러싸인 곳은 띠로 친다
    n = max(int(round(w / 22)), 4); q = nd.binary_closing(np.pad(navy, n), iterations=n)[n:-n, n:-n]; allm = main_part(nd.binary_closing((g == 1) | (g == 3) | (g == 5) | (g == 2) | (g == 4) | color | (q & (y < p[33][1])), iterations=2), at)
    band = main_part(nd.binary_opening(q & nd.binary_erosion(allm, iterations=3), iterations=3)); return {"face": f, "skin": (g == 2) | (g == 3), "hair": (g == 1) & allm & ~band, "band": band, "all": nd.binary_fill_holes(allm), "w": w}


def patch(la, lb, at, r, reach):
    """la의 한 곳(at 둘레 r 화소)이 lb에서 어디에 있는가. 반환: 옮긴 화소, 닮은 정도(0~1)"""
    x, y = int(round(at[0])), int(round(at[1])); t = la[max(y - r, 0):y + r, max(x - r, 0):x + r].astype(np.float32); y0, x0 = max(y - r - reach, 0), max(x - r - reach, 0)
    c = cv2.matchTemplate(lb[y0:y + r + reach, x0:x + r + reach].astype(np.float32), t, cv2.TM_CCOEFF_NORMED); _, best, _, (u, v) = cv2.minMaxLoc(c); return np.array([x0 + u - max(x - r, 0), y0 + v - max(y - r, 0)], float), float(best)


def compare(T, A, pa, HA, B, pb, HB, yaw, mm, ears, day=None):
    """영상의 장 A와 게임의 그림 B의 차이. mm: 1 mm의 화소, ears: 보이는 쪽 귀의 가운데(화소), day: 색을 잴 낮의 그림(없으면 B). 반환: 항목마다의 차이"""
    out = {}; part = {}
    yy, xx = np.mgrid[:A.shape[0], :A.shape[1]]; eye = (pa[133][1] + pa[362][1]) / 2; brow = min(pa[105][1], pa[334][1]); chin = pa[152][1]
    fa, fb = HA["face"], HB["face"]
    out["얼굴 윤곽"] = gap(fa, fb, (yy > eye) & (yy < chin + 25 * mm)) / mm
    out["머리 윤곽"] = gap(HA["all"], HB["all"], (yy < chin - 10 * mm) & (yy > 4)) / mm
    hl = gap(fa, fb, yy < brow - 8 * mm) / mm; bd = gap(HA["band"], HB["band"], yy < eye) / mm; out["머리선과 띠"] = float(np.nanmean([hl, bd])); out["_머리선"] = hl; out["_띠"] = bd
    s = nd.binary_erosion(fa & fb, iterations=4) & (yy > brow - 25 * mm); la, lb = lin(A), lin(B if day is None else day); bl = lambda c, k: np.stack([nd.gaussian_filter(c[..., i], k) for i in range(3)], -1)
    ba, bb = bl(la, 1.2 * mm), bl(lb, 1.2 * mm); ga, gb = np.median(la[s], 0), np.median(lb[s], 0); e = ga.mean() / gb.mean()                       # 노출만 맞춘다. 색조의 차이는 남긴다
    tint = np.linalg.norm(lin_lab(ga) - lin_lab(gb * e)); k = ga / gb; dE = np.linalg.norm(lin_lab(ba) - lin_lab(np.clip(bb * k, 0, 1.2)), axis=-1)
    out["살의 색"] = float((tint + 2 * np.sort(dE[s])[:int(s.sum() * .95)].mean()) / 3); out["_색조"] = float(tint)
    h = nd.binary_erosion(HA["hair"] & HB["hair"], iterations=3) & (yy < chin); out["머리카락의 색"] = float(dE[h].mean()) if h.sum() > 200 else np.nan
    q = [lin_lab(c)[..., 0] for c in (la, lb * k)]; f = [nd.gaussian_filter(c, .5 * mm) - nd.gaussian_filter(c, 5 * mm) for c in q]; out["명암의 결"] = float(1 - np.corrcoef(f[0][s], f[1][s])[0, 1])
    if day is not None: lb = lin(B); f[1] = (lambda c: nd.gaussian_filter(c, .5 * mm) - nd.gaussian_filter(c, 5 * mm))(lin_lab(lb * (ga / np.median(lb[s], 0)))[..., 0])
    for k, side in seen2(yaw).items():                                                                                                      # 특징점 도구는 옆얼굴에서 흔들려서, 원본의 조각이 게임의 그림에서 어디에 있는지를 찾는다
        t, like = patch(f[0], f[1], pa[side].mean(0), int(SIZE.get(k, SIZE.get(k.split()[0])) * mm), int(7 * mm)); part[k] = [round(float(np.linalg.norm(t) / mm), 1), round(like, 2)]
    out["이목구비"] = float(np.mean([a + 3 * (1 - b) for a, b in part.values()])); out["_part"] = part                                        # 자리의 차이(mm) + 모양의 차이(다 다르면 3 mm로 친다. Claude가 정한 몫)
    nk = nd.binary_erosion(HA["skin"] & HB["skin"], iterations=4) & (yy > chin + 12 * mm) & (yy < chin + 55 * mm) & (abs(xx - pa[152][0]) < 45 * mm)
    out["목의 색"] = float(np.sort(dE[nk])[:int(nk.sum() * .95)].mean()) if nk.sum() > 400 else np.nan                                             # 얼굴에서 맞춘 노출과 색조를 그대로 쓴다. 얼굴과 목이 원본처럼 이어지는지를 본다
    ear = [];
    for at in ears:
        d, like = patch(f[0], f[1], at, int(28 * mm), int(14 * mm)); ear.append((np.linalg.norm(d) / mm, like, (d / mm).round(1).tolist()))
    out["귀"] = float(np.mean([e[0] + 6 * (1 - e[1]) for e in ear])) if ear else np.nan; out["_귀"] = ear            # 자리의 차이(mm) + 모양의 차이(안 닮은 만큼, 다 다르면 6 mm로 친다. Claude가 정한 몫)
    out["같은 사람"] = float(np.linalg.norm(T.face(A, pa) - T.face(B, pb))); return out


def cover(T, im, mm, yaw):
    """동공의 가운데에서 위와 아래 눈꺼풀까지의 높이(mm, 화면의 왼눈과 오른눈). 눈꺼풀이 눈동자의 위를 덮지 않으면 놀란 눈으로 보인다(사용자, 12-28: "사백안에 가깝게 보이는게 인상 차이를 유발하는 것 같아").
    점수에는 넣지 않고 함께 적기만 한다(Claude가 정했다). 넣으면 전의 점수와 견줄 수 없게 된다"""
    P = T.points(im); out = []
    if P is None: return out
    L = nd.gaussian_filter(lin(im).mean(-1), .3 * mm); yy, xx = np.mgrid[:L.shape[0], :L.shape[1]]
    for i, up, low in ((468, 159, 145), (473, 386, 374)):
        if (i == 473 and yaw < -30) or (i == 468 and yaw > 30): continue                       # 코 너머의 눈은 동공이 잘려서 재지 않는다
        w = np.hypot(xx - P[i][0], yy - P[i][1]) < 3.2 * mm
        if w.sum() < 20: continue
        y = yy[w & (L <= np.percentile(L[w], 12))].mean(); out.append([round(float((y - P[up][1]) / mm), 1), round(float((P[low][1] - y) / mm), 1)])
    return out


class Video:
    """원본: 왼쪽으로 도는 영상과 오른쪽으로 도는 영상의 장과 카메라"""

    def __init__(self, cfg, tmp):
        sys.path[:0] = [os.path.join(ROOT, "pipeline/people/turn"), os.path.join(ROOT, "pipeline/people")]
        import conf
        conf.load(os.path.join(ROOT, cfg["face_score"]["character"]))
        import common
        self.C, self.lens = common, conf.LENS; self.src = {k: os.path.join(ROOT, v["file"]) for k, v in cfg["face_score"]["videos"].items()}; self.P = {k: np.load(os.path.join(ROOT, v["cams"]))["P"] for k, v in cfg["face_score"]["videos"].items()}
        self.tmp = tmp; self.ear = {k: np.array(v, float) for k, v in cfg["face_score"]["ear"].items()}; os.makedirs(tmp, exist_ok=True)
        for k, v in self.src.items():
            if not os.path.exists(os.path.join(tmp, k + "-000.png")): subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", v, "-start_number", "0", os.path.join(tmp, k + "-%03d.png")], check=True)

    def image(self, k, i): return np.asarray(Image.open(os.path.join(self.tmp, "%s-%03d.png" % (k, i))).convert("RGB"))

    def ears(self, p, yaw):
        """보이는 귀의 가운데(화소). 정면에서는 두 귀가 얇게 보여서 재지 않는다"""
        return [self.C.proj(self.ear["left" if yaw > 0 else "right"][None], p)[0][:2]] if abs(yaw) > 15 else []

    def cams(self, cfg, glb):
        """영상의 장마다의 카메라를 glb의 머리뼈에서 본 자리로"""
        from ingame import read_glb
        _, names, inv = read_glb(glb); B = inv[names.index("head")]; out = {}; J = json.load(open(os.path.join(ROOT, cfg["face_score"]["character"])))["join"]
        put = lambda q: (q / 1000 - np.r_[0, J["from"]]) * J["scale"] + np.r_[0, J["to"]]                          # 영상을 푼 머리는 몸에 얹을 때 크기를 줄이고 옮겼다. 카메라도 같이 옮긴다
        for yaw in cfg["face_score"]["yaws"]:
            k = "left" if yaw >= 0 else "right"; i = int(np.argmin(abs(np.degrees(self.P[k][:, 0]) - yaw))); p = self.P[k][i]; Q = self.C.rot(*p[:3]); X = np.eye(4)
            X[:3, 0], X[:3, 1], X[:3, 2], X[:3, 3] = UP @ Q[0], UP @ Q[2], -UP @ Q[1], UP @ put(self.C.C0 + Q.T @ np.array([0, -self.lens, 0]))
            out["y%d" % yaw] = dict(m=(B @ X)[:3].ravel().round(7).tolist(), fov=float(np.degrees(2 * np.arctan(450 / (p[3] * self.lens)))), gaze=cfg["face_score"].get("gaze", {}).get("y%d" % yaw, 0.0), video=k, frame=i, yaw=float(np.degrees(p[0])))
        return out


def score(d, scale):
    """차이 → 점수. scale: 항목 → [100점의 차이, 0점의 차이]"""
    s = {k: float(np.clip(100 * (1 - (d[k] - scale[k][0]) / (scale[k][1] - scale[k][0])), 0, 100)) if np.isfinite(d.get(k, np.nan)) else np.nan for k in WEIGHT}
    ok = [k for k in WEIGHT if np.isfinite(s[k])]; s["합"] = sum(WEIGHT[k] * s[k] for k in ok) / sum(WEIGHT[k] for k in ok); return s


def measure(T, V, folder, scene="noon", refit=False):
    """찍은 폴더 하나(또는 "고른 빛의 폴더,낮의 폴더"). refit: 다른 사람을 견줄 때에만 크기와 자리를 특징점으로 맞춘다"""
    out = {}; folder, _, sun = folder.partition(",")
    for shot, c in json.load(open(os.path.join(folder, "cams.json"))).items():
        f = os.path.join(folder, "%s-%s.png" % (scene, shot))
        if not os.path.exists(f) or shot == "warm": continue                                    # warm: 빛이나 모델을 바꾼 바로 뒤의 장. 카메라가 자리를 잡기 전이라 버린다
        p = V.P[c["video"]][c["frame"]]; a = V.image(c["video"], c["frame"]); g = np.asarray(Image.open(f).convert("RGB")); A = np.array([[1, 0, p[4] - g.shape[1] / 2], [0, 1, p[5] - g.shape[0] / 2]], float); pa = T.points(a)
        if refit: pg = T.points(g); v = sum(seen(c["yaw"]).values(), []); A = fit(pg[v], pa[v]) if pg is not None else A
        b = cv2.warpAffine(g, A, (a.shape[1], a.shape[0]), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE); day = None; pb = pa                    # 카메라가 같으므로 얼굴의 자리는 원본의 특징점을 함께 쓴다
        if sun:
            day = np.asarray(Image.open(os.path.join(sun, "%s-%s.png" % (scene, shot))).convert("RGB")); day = cv2.warpAffine(day, A, (a.shape[1], a.shape[0]), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        out[shot] = dict(d=compare(T, a, pa, head(T, a, pa), b, pb, head(T, b, pb), c["yaw"], p[3], V.ears(p, c["yaw"]), day), yaw=c["yaw"], mm=p[3], a=a, b=b if day is None else day, pa=pa, pb=pb, cam=p)
        if abs(c["yaw"]) < 45: out[shot]["cover"] = (cover(T, a, p[3], c["yaw"]), cover(T, out[shot]["b"], p[3], c["yaw"]))
    return out


def floor_of(T, V, cfg):
    """100점의 차이: 영상의 장을 바로 이웃한 장(약 0.4도)과 견준다. 두 장 사이에 돈 만큼은 자리만 옮겨 맞춘다"""
    rows = []
    for yaw in cfg["face_score"]["yaws"]:
        k = "left" if yaw >= 0 else "right"; P = V.P[k]; i = int(np.clip(np.argmin(abs(np.degrees(P[:, 0]) - yaw)), 1, len(P) - 2)); a, b = V.image(k, i), V.image(k, i + 1); A = np.array([[1, 0, P[i][4] - P[i + 1][4]], [0, 1, P[i][5] - P[i + 1][5]]]); b = cv2.warpAffine(b, A, (a.shape[1], a.shape[0]), borderMode=cv2.BORDER_REPLICATE)
        pa = pb = T.points(a); rows.append(compare(T, a, pa, head(T, a, pa), b, pb, head(T, b, pb), np.degrees(P[i][0]), P[i][3], V.ears(P[i], np.degrees(P[i][0]))))
    return {k: float(np.nanmedian([r[k] for r in rows])) for k in WEIGHT}


def board(sets, scores, dest, width=300):
    """원본과 판을 각도마다 나란히. 판마다 점수를 적는다"""
    font = ImageFont.truetype(FONT, 20); shots = sorted((s for s in sets[0][1] if all(s in m for _, m in sets)), key=lambda s: sets[0][1][s]["yaw"]); W, H = width, int(width * 1.2); o = Image.new("RGB", (len(shots) * (W + 6), (len(sets) + 1) * (H + 34)), "white"); d = ImageDraw.Draw(o)
    def cut(im, q):
        w = 132 * q["mm"]; h = w * H / W; x, y = q["cam"][4] - w * (1 - .12 * np.sin(np.radians(q["yaw"]))), q["cam"][5] - h * 1.2; return Image.fromarray(im).transform((W, H), Image.AFFINE, (2 * w / W, 0, x, 0, 2 * h / H, y), Image.BICUBIC, fillcolor=(235, 235, 235))
    for j, s in enumerate(shots):
        q = sets[0][1][s]; o.paste(cut(q["a"], q), (j * (W + 6), 30)); d.text((j * (W + 6) + 4, 4), "원본 %.0f도" % q["yaw"], fill=(0, 0, 0), font=font)
        for i, (nm, m) in enumerate(sets): y = (i + 1) * (H + 34); o.paste(cut(m[s]["b"], m[s]), (j * (W + 6), y + 30)); d.text((j * (W + 6) + 4, y + 4), "%s %.0f점" % (nm, scores[i][s]["합"]), fill=(0, 0, 0), font=font)
    o.save(dest, quality=92)


def light(n0, a, n1, b):
    """두 판을 같은 빛에서 찍었는지 본다: 얼굴과 머리카락이 오지 않는 위쪽 구석(배경)의 색이 얼마나 다른가(ΔE). 1이 넘으면 살의 색과 명암의 점수를 견줄 수 없다"""
    f = lambda im: cv2.cvtColor((cv2.GaussianBlur(im, (0, 0), 6) / 255.).astype(np.float32), cv2.COLOR_RGB2LAB); d = {}
    for s in a:
        if s in b: e = np.linalg.norm(f(a[s]["b"]) - f(b[s]["b"]), axis=-1); h, w = e.shape; d[s] = round(float(np.median(np.concatenate([e[:h // 5, :w // 7].ravel(), e[:h // 5, -w // 7:].ravel()]))), 2)
    k = max(d, key=d.get); print("빛의 차이(%s, %s의 배경, ΔE): 가장 큰 곳 %s %.2f%s" % (n0, n1, k, d[k], "  ** 빛이 달라서 점수를 견줄 수 없다. 두 판을 같은 순서로 다시 찍는다 **" if d[k] > 1 else ""), d)


def main():
    mode, cfg = sys.argv[1], json.load(open(sys.argv[2])); F = cfg["face_score"]
    if mode == "cams": json.dump(Video(cfg, os.path.join(os.path.dirname(os.path.abspath(sys.argv[4])), "video")).cams(cfg, sys.argv[3]), open(sys.argv[4], "w"), indent=0); return
    dest = sys.argv[3]; os.makedirs(dest, exist_ok=True); T = Tools(); V = Video(cfg, os.path.join(dest, "video")); scale = F.get("scale")
    if mode == "scale":
        lo = floor_of(T, V, cfg); z = measure(T, V, sys.argv[4], refit=True); print(json.dumps({k: [round(lo[k], 3), round(float(np.nanmedian([r["d"][k] for r in z.values()])), 3)] for k in WEIGHT}, ensure_ascii=False)); return
    sets = [(a.split("=", 1)[0], measure(T, V, a.split("=", 1)[1])) for a in sys.argv[4:]]; scores = [{s: score(q["d"], scale) for s, q in m.items()} for _, m in sets]; rep = {}
    for nm, m in sets[1:]: light(sets[0][0], sets[0][1], nm, m)
    for (nm, m), sc in zip(sets, scores):
        mean = {k: float(np.nanmean([sc[s][k] for s in sc])) for k in list(WEIGHT)}; mean["합"] = sum(WEIGHT[k] * mean[k] for k in WEIGHT) / sum(WEIGHT.values()); raw = {k: float(np.nanmean([m[s]["d"][k] for s in m])) for k in list(WEIGHT) + ["_머리선", "_띠", "_색조"]}
        rep[nm] = dict(mean=mean, raw=raw, shots={s: dict(score=sc[s], diff=m[s]["d"], yaw=m[s]["yaw"]) for s in sc})
        print("%s: %.1f점" % (nm, mean["합"])); print("   ", ", ".join("%s %.0f(%.2f)" % (k, mean[k], raw[k]) for k in WEIGHT)); print("    각도마다", {s: round(sc[s]["합"]) for s in sc})
        print("    귀가 원본에서 벗어난 양(mm, 화면의 오른쪽과 아래가 +): ", {s: m[s]["d"]["_귀"][0][2] for s in m if m[s]["d"]["_귀"]})
        print("    동공에서 위, 아래 눈꺼풀까지(mm, 원본과 모델): ", {s: m[s]["cover"] for s in m if m[s].get("cover")})
    json.dump(rep, open(os.path.join(dest, "score.json"), "w"), ensure_ascii=False, indent=1); board(sets, scores, os.path.join(dest, "board.jpg"))


if __name__ == "__main__": main()
