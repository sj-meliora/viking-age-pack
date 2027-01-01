"""fallmeld.py: 옆으로 도는 동안 얼굴과 목의 밝기가 따로 바뀌어서 턱선이 보이는 것을 없앤다 (사용자, 01-01: "귀밑에서 턱으로 이어지는 라인 확인해줘")

    python3 pipeline/body/fallmeld.py <설정.json> <모델 폴더> <나갈 폴더> <look이 든 json>

셰이더는 화면의 왼쪽을 향한 살을 어둡게 하는데(look.fall), 목은 그 정도를 거꾸로(look.fall_neck의 -0.5배) 쓴다. 그래서 오른쪽에서 볼 때 카메라가 75도에서 90도로 가면 얼굴은 0.43단, 목은 0.12단 밝아져서, 한 각도에서 맞춘 선이 다른 각도에서는 어긋난다.
선의 둘레에서만 목이 얼굴과 같은 규칙을 따르게 하고(정점의 두 번째 UV의 x가 그 몫이다. skin.gdshader가 읽는다), 그만큼 바뀐 밝기는 각도별 명암 지도에서 되돌린다. 그래서 지도를 잰 각도(정면, 42도, 90도)에서는 전과 같고, 그 사이에서는 목이 얼굴을 따라간다.
설정 fall_meld: reach [다 따르는 거리, 그만두는 거리](mm, 선에서), share 선에서 얼굴의 규칙을 따르는 몫(1이면 75도에서 목이 조금 어두워진다). 값은 Claude가 정했다
"""
import json, os, shutil, struct, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "people")]
import common as C, judge as J, bodypaint as BP
from chinseam import part, st
from jawlines import seam
from lashes import read


def main(cfg, src, dst, day):
    o = C.config(cfg)["fall_meld"]; K = json.load(open(day))["look"]; gl = J.Glb(src + "/lady-swim.glb"); os.makedirs(dst, exist_ok=True)
    for f in os.listdir(src): os.path.abspath(src) != os.path.abspath(dst) and shutil.copy(os.path.join(src, f), os.path.join(dst, f))
    _, l, T = part(gl, "limb"); P, N, U = (l[k].astype(float) for k in ("POSITION", "NORMAL", "TEXCOORD_0")); a, b = o["reach"]; d = cKDTree(seam(gl)).query(P, distance_upper_bound=.2)[0]; w = st((b - np.minimum(d, 1) * 1000) / (b - a)) * o["share"]
    f = dst + "/lady-swim-turn-neck.png"; M = np.asarray(Image.open(f)).copy(); n = M.shape[1]; L = M.reshape(-1, n, n, M.shape[2]); k_ = w[T].max(1) > 0; (r, c), t, e = BP.texels(U, T[k_], n); q = T[k_][t]; W = (w[q] * e).sum(1); G = (N[q] * e[..., None]).sum(1); G /= np.linalg.norm(G, axis=1, keepdims=True) + 1e-9; most = 0; cut = 0
    for i, yaw in enumerate((-90, -K["turn_at"][0], 0, K["turn_at"][0], 90)):
        y = np.radians(yaw); x = G @ np.array([np.cos(y), 0, -np.sin(y)]); up = K["fall"][0] * np.maximum(K["fall"][1] - x, 0) * (1 - K["fall_neck"][1]) * W; v = L[i][r, c, :3] + up[:, None] * np.array(K["fall_tint"]) * 127 / K.get("neck_turn", 1.); cut = max(cut, (v > 255).any(1).mean()); L[i][r, c, :3] = np.clip(np.round(v), 0, 255); most = max(most, up.max())
    on = np.zeros((n, n), bool); on[r, c] = True; every = np.zeros((n, n), bool); (r0, c0) = BP.texels(U, T, n)[0]; every[r0, c0] = True; g, at = nd.distance_transform_edt(~every, return_indices=True); pad = ~every & (g < 4) & on[tuple(at)]
    for i in range(5): L[i][pad] = L[i][at[0][pad], at[1][pad]]
    Image.fromarray(L.reshape(M.shape)).save(f); j, b_ = read(src + "/lady-swim.glb"); b_ = bytearray(b_); m = [m["name"] for m in j["materials"]]; p = next(p for s in j["meshes"] for p in s["primitives"] if m[p["material"]] == "limb")
    b_ += b"\0" * (-len(b_) % 4); v = np.stack([w, np.zeros(len(w))], 1).astype(np.float32).tobytes(); j["bufferViews"].append(dict(buffer=0, byteOffset=len(b_), byteLength=len(v), target=34962)); j["accessors"].append(dict(bufferView=len(j["bufferViews"]) - 1, componentType=5126, count=len(w), type="VEC2")); p["attributes"]["TEXCOORD_1"] = len(j["accessors"]) - 1; b_ += v
    j["buffers"][0]["byteLength"] = len(b_); h = json.dumps(j, separators=(",", ":"), ensure_ascii=False).encode(); h += b" " * (-len(h) % 4); body = struct.pack("<II", len(h), 0x4E4F534A) + h + struct.pack("<II", len(b_), 0x004E4942) + bytes(b_); open(dst + "/lady-swim.glb", "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body)
    print("얼굴의 규칙을 따르는 목의 점 %d개, 지도에서 되돌린 밝기 가장 크게 %.2f단, 한도에 걸린 칸 %.1f%%" % ((w > 0).sum(), most, cut * 100))


if __name__ == "__main__": main(*sys.argv[1:5])
