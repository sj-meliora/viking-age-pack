"""chinseam.py: 턱 밑에서 얼굴 메시와 목(몸 메시)이 맞닿는 자리의 빛을 같게 한다. 점의 자리는 그대로 두고 법선과 가림의 값만 고친다

    python3 pipeline/body/chinseam.py <설정.json> <glb> <나갈 glb>

얼굴 메시의 아래 끝은 목의 표면과 거의 같은 자리에 겹쳐 있어서, 두 메시가 삼각형마다 번갈아 앞으로 나온다. 두 메시의 법선과 가림이 다르면 그 경계가 톱니 모양으로 보인다(사용자, 12-31: "턱은 아레에서 찍어봐". 눈높이보다 35° 아래에서 찍은 그림에서 드러났다). 색을 맞추는 것(underchin.py)은 찍은 빛에서만 맞으므로, 어떤 빛에서도 이어지도록 법선부터 목의 것으로 바꾼다.
설정 chin_seam: touch 목의 표면과 맞닿았다고 보는 거리(mm), hold 다 바꾸는 폭(mm), reach 원래 값으로 돌아가는 거리(mm), down [바꾸기 시작하는, 다 바꾸는] 기울기(법선의 -y. 옆을 보는 턱선은 고치지 않는다), even 목의 법선을 고르게 하는 폭(mm), area [가장 높은 자리, 가장 뒤의 자리](m, 묶인 자세)
"""
import copy, os, sys
import numpy as np
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J
from haircurtain import write
from underchin import below, under

st = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))


def part(gl, name):
    q = next(q for m in gl.g["meshes"] for q in m["primitives"] if gl.g["materials"][q["material"]]["name"] == name); return q, {k: J.HD.accessor(gl.g, gl.b, v) for k, v in q["attributes"].items()}, J.HD.accessor(gl.g, gl.b, q["indices"]).reshape(-1, 3).astype(int)


def main(cfg, src, dst):
    o = C.config(cfg)["chin_seam"]; gl = J.Glb(src); q, s, _ = part(gl, "skin"); _, l, T = part(gl, "limb"); P, N = s["POSITION"].astype(float), s["NORMAL"].astype(float); top, rear = o["area"]
    # 목의 표면을 촘촘히 찍는다
    L, M = l["POSITION"].astype(float), l["NORMAL"].astype(float); T = T[(L[T][:, :, 1].max(1) > 1.40) & (L[T][:, :, 1].min(1) < top + .02) & (L[T][:, :, 2].max(1) > rear - .02)]; n = 7; a, b = np.meshgrid(np.arange(n + 1), np.arange(n + 1)); m = a + b <= n; w = np.stack([a[m], b[m], n - a[m] - b[m]], 1) / n; X = np.einsum("wk,tkc->twc", w, L[T]).reshape(-1, 3); G = np.einsum("wk,tkc->twc", w, M[T]).reshape(-1, 3)
    use = np.flatnonzero((P[:, 1] < top) & (P[:, 2] > rear)); tree = cKDTree(X); d = tree.query(P[use])[0] * 1000; touch = P[use][d < o["touch"]]; D = cKDTree(touch).query(P[use])[0] * 1000
    e, i = tree.query(P[use], k=64); g = np.exp(-((e - e[:, :1]) * 1000 / o["even"]) ** 2 / 2); t = (G[i] * g[..., None]).sum(1); t /= np.linalg.norm(t, axis=1, keepdims=True)
    e, i = cKDTree(P[use]).query(P[use], k=24); g = np.exp(-(e * 1000 / 6) ** 2 / 2); f = (N[use][i] * g[..., None]).sum(1); f /= np.linalg.norm(f, axis=1, keepdims=True)                     # 넓게 본 얼굴의 법선
    k = st((o["reach"] - D) / (o["reach"] - o["hold"])) * st((-f[:, 1] - o["down"][0]) / (o["down"][1] - o["down"][0])); k *= (t * f).sum(1) > .2; k = (k * below(P[use], C.config(cfg)["under_chin"], .012) * under(P[use], -f[:, 1], C.config(cfg)["under_chin"]["keep"]))[:, None]          # 승인된 얼굴로 넘어가지 않게 턱의 밑면(under_chin.roof의 아래)에서, 그림과 같은 범위(under_chin.keep)로만 고친다
    new = N.copy(); v = N[use] * (1 - k) + t * k; new[use] = v / np.linalg.norm(v, axis=1, keepdims=True); c = s["COLOR_0"].astype(float).copy(); full = np.iinfo(s["COLOR_0"].dtype).max if s["COLOR_0"].dtype.kind == "u" else 1.; c[use] = c[use] * (1 - k) + 128 / 255 * full * k
    write(copy.deepcopy(gl.g), gl.b, {q["attributes"]["NORMAL"]: new.astype(s["NORMAL"].dtype), q["attributes"]["COLOR_0"]: c.astype(s["COLOR_0"].dtype)}, dst); a = np.degrees(np.arccos(np.clip((new[use] * N[use]).sum(1), -1, 1))); print("맞닿은 점 %d개, 고친 점 %d개, 법선을 돌린 각 가운데값 %.0f°, 가장 크게 %.0f°, 저장 %s" % (len(touch), (k > .02).sum(), np.median(a[k[:, 0] > .5]), a.max(), dst))


if __name__ == "__main__": main(*sys.argv[1:4])
