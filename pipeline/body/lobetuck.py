"""lobetuck.py: 귓불 밑에서 목의 메시와 겹쳐 있는 얼굴 메시의 자락을 목 안쪽으로 밀어 넣는다

    python3 pipeline/body/lobetuck.py <설정.json> <모델.glb> <나갈 glb>

얼굴의 메시는 귓불 뒤에서 목으로 8 mm쯤 내려와 있고, 목의 메시도 귓불 밑까지 올라와 있다. 두 면이 1 mm 안에서 서로 파고들어서, 밝은 면과 짙은 면이 톱니로 갈린다. 가까이서 보면 찢어진 살 조각이나 가면의 가장자리처럼 보인다(사용자, 01-01: "인면피 뒤집어 쓴거 같아").
목의 메시가 이미 그 자리를 덮고 있으므로 얼굴의 자락만 목의 겉에서 depth만큼 안으로 옮긴다. 귓불과 턱은 움직이지 않는다.
설정 lobe_tuck: at 자리의 가운데(m, 왼쪽. 오른쪽은 거울), size 반지름 [옆, 위, 앞뒤](m), lift 목의 겉에서 이 높이(m)보다 떨어진 점은 귓불이나 턱이라 두고, soft 그 둘레에서 서서히 푸는 폭(m), depth 밀어 넣는 깊이(m), cover 목의 메시가 이 거리(m) 안에서 덮고 있는 점만 옮긴다
"""
import copy, json, os, sys
import numpy as np
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J
from chinseam import part, st, write


def main(cfg, src, dst):
    o = C.config(cfg)["lobe_tuck"]; gl = J.Glb(src); q, s, T = part(gl, "skin"); _, l, U = part(gl, "limb"); P = s["POSITION"].astype(float); L, M = l["POSITION"].astype(float), l["NORMAL"].astype(float)
    U = U[(L[U][:, :, 1].max(1) > 1.44) & (np.abs(L[U][:, :, 0]).max(1) < .11)]; n = 12; a, b = np.meshgrid(np.arange(n + 1), np.arange(n + 1)); m = a + b <= n; w = np.stack([a[m], b[m], n - a[m] - b[m]], 1) / n; X = np.einsum("wk,tkc->twc", w, L[U]).reshape(-1, 3); G = np.einsum("wk,tkc->twc", w, M[U]).reshape(-1, 3); G /= np.linalg.norm(G, axis=1, keepdims=True); tree = cKDTree(X); new = P.copy()
    for sg in (1, -1):
        at = np.array(o["at"]) * [sg, 1, 1]; k = np.flatnonzero((np.abs((P - at) / o["size"]) < 1).all(1)); d, i = tree.query(P[k]); h = ((P[k] - X[i]) * G[i]).sum(1); side = np.linalg.norm(P[k] - X[i] - h[:, None] * G[i], axis=1); r = np.abs((P[k] - at) / o["size"]).max(1)
        t = st((o["lift"] - h) / o["soft"]) * (side < o["cover"]) * st((1 - r) / .25) * (h > -o["depth"]); new[k] -= (G[i] * np.clip(h + o["depth"], 0, None)[:, None]) * t[:, None]; print("왼" if sg > 0 else "오른", "점 %d개 가운데 옮긴 점 %d개, 가장 크게 %.1f mm" % (len(k), (t > .05).sum(), np.linalg.norm(new[k] - P[k], axis=1).max() * 1000))
    write(copy.deepcopy(gl.g), gl.b, {q["attributes"]["POSITION"]: new.astype(s["POSITION"].dtype)}, dst)


if __name__ == "__main__": main(*sys.argv[1:4])
