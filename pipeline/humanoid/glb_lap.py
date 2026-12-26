"""앉은 튜닉의 모양(lap.py가 만든 lap.L, lap.R)을 게임용 GLB의 튜닉에 모양 키로 넣는다. (#47)

실행: python3 pipeline/humanoid/glb_lap.py <lap.npz> <게임용.glb> [...]

GLB를 다시 만들지 않고 튜닉에만 모양 키 두 개를 더한다. 그래서 판정을 받은 형태, 텍스처, 걷기와 뛰기는 그대로다.
줄인 튜닉의 꼭짓점마다 원본 튜닉에서 가까운 점 넷을 찾아 어긋남을 거리로 섞는다. 이미 들어 있으면 멈춘다.
"""
import json
import struct
import sys

import numpy as np
from scipy.spatial import cKDTree

L = np.load(sys.argv[1]); yup = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1)
rest = yup(L["rest"]); tree = cKDTree(rest); KEYS = ("lap.L", "lap.R")
for path in sys.argv[2:]:
    b = open(path, "rb").read(); n = struct.unpack("<I", b[12:16])[0]; j = json.loads(b[20:20 + n]); raw = b[28 + n:28 + n + struct.unpack("<I", b[20 + n:24 + n])[0]]; bn = bytearray(raw)
    mesh = next(m for m in j["meshes"] if m["name"].startswith("tunic"))
    if "targets" in mesh["primitives"][0]: sys.exit(f"{path}: 튜닉에 모양 키가 이미 있다. outfit_export.py가 만든 GLB에서 다시 시작한다")
    worst = 0.0
    for pr in mesh["primitives"]:
        a = j["accessors"][pr["attributes"]["POSITION"]]; v = j["bufferViews"][a["bufferView"]]
        o = v.get("byteOffset", 0) + a.get("byteOffset", 0); st = v.get("byteStride", 12)
        p = np.stack([np.frombuffer(raw, np.float32, 3, o + st * i) for i in range(a["count"])]) if st != 12 else np.frombuffer(raw, np.float32, 3 * a["count"], o).reshape(-1, 3)
        d, i = tree.query(p, 4); w = 1 / (d + 1e-4) ** 2; w /= w.sum(1, keepdims=True); worst = max(worst, float(d[:, 0].max()))
        pr["targets"] = []
        for s in "LR":
            t = {}
            for key, arr in (("POSITION", L["d" + s]), ("NORMAL", L["n" + s])):
                x = (yup(arr)[i] * w[..., None]).sum(1).astype(np.float32); x[np.abs(x) < 1e-6] = 0
                while len(bn) % 4: bn.append(0)
                j["bufferViews"].append({"buffer": 0, "byteOffset": len(bn), "byteLength": x.nbytes}); bn += x.tobytes()
                j["accessors"].append({"bufferView": len(j["bufferViews"]) - 1, "componentType": 5126, "count": len(x), "type": "VEC3", "min": x.min(0).tolist(), "max": x.max(0).tolist()})
                t[key] = len(j["accessors"]) - 1
            pr["targets"].append(t)
    mesh["weights"] = [0.0, 0.0]; mesh.setdefault("extras", {})["targetNames"] = list(KEYS)
    while len(bn) % 4: bn.append(0)
    j["buffers"][0]["byteLength"] = len(bn); js = json.dumps(j, separators=(",", ":"), ensure_ascii=False).encode(); js += b" " * (-len(js) % 4)
    open(path, "wb").write(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(bn)) + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(bn), 0x004E4942) + bytes(bn))
    print(f"{path}: 튜닉에 모양 키 {KEYS} (가장 먼 짝 {1000 * worst:.1f} mm), {len(b) / 1e6:.2f} → {(28 + len(js) + len(bn)) / 1e6:.2f} MB")
