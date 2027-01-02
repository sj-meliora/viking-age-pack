"""neckslim.py: 턱 밑에서 목 가운데까지의 폭을 원본만큼 좁힌다 (glb.py가 메시를 다 모은 뒤, 내보내기 직전에 부른다).

앞에서 본 목의 폭이 원본에서는 턱 밑이 91 mm이고 아래로 갈수록 넓어지는데, 게임에서는 100 mm로 위아래가 같은 기둥이었다(12-29에 잼). 눈동자 사이에 견준 목의 폭은 얼굴 원본, 도는 영상, 몸 원본이 모두 1.49배였고 게임은 1.69배였다.
목이 두꺼우면 가까이서 상체가 우람해 보인다(사용자: "가까이서 보면 뭔가 상체가 우람해보인단 말이지").

방법: 자리(x, y, z)만으로 정한 매끄러운 움직임을 살, 몸, 머리카락에 똑같이 준다. 맞붙은 점은 같은 거리를 움직이므로 틈이 생기지 않고, 목에 붙은 머리카락도 함께 따라온다. 텍스처의 자리는 바뀌지 않는다. 법선은 움직임의 기울기로 함께 돌린다.
설정(neck_slim, m, 묶은 자세): take [[높이 z, 한쪽에서 들이는 거리], ...], x [이만큼까지는 가운데에서의 거리에 비례, 여기까지 그대로, 여기에서 0], y [여기부터(앞) 0, 여기에서 다](턱과 볼은 건드리지 않는다)
"""
import numpy as np

ease = lambda t: (lambda c: c * c * (3 - 2 * c))(np.clip(t, 0, 1))


def field(P, o):
    a = np.abs(P[:, 0]); T = np.array(o["take"], float); x0, x1, x2 = o["x"]; d = np.interp(P[:, 2], T[:, 0], T[:, 1])
    out = np.zeros_like(P); out[:, 0] = -np.sign(P[:, 0]) * d * np.minimum(a / x0, 1) * ease((x2 - a) / (x2 - x1)) * ease((P[:, 1] - o["y"][0]) / (o["y"][1] - o["y"][0])); return out


def slim(p, o):
    P = p["pos"]; p = dict(p); D = field(P, o); h = 5e-4; J = np.stack([(field(P + e, o) - field(P - e, o)) / (2 * h) for e in np.eye(3) * h], -1) + np.eye(3)      # 움직임의 기울기
    n = np.einsum("nji,nj->ni", np.linalg.inv(J), p["nrm"]); p["nrm"] = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9); p["pos"] = P + D; return p, np.abs(D[:, 0])
