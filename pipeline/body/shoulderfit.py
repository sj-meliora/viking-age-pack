"""shoulderfit.py: 다 만든 GLB에서 어깨를 원본의 옆모습에 맞춘다. 두 가지를 따로 한다.

    python3 pipeline/body/shoulderfit.py <설정.json> <glb> <나갈 glb> [--slim] [--forward]        (아무것도 적지 않으면 둘 다)

--slim     어깨와 위팔을 앞뒤로만 얇게 한다. 뒤 끝에서 keep만큼 들어온 자리를 그대로 두고 앞을 깎으며, 어깨 끝으로 갈수록 tip만큼 더 좁힌다.
           사용자(12-29): "어깨 삼각근 자체가 원본보다 엄청 큰거 같아", "어깨 끄트머리는 폭이 더 좁은데, 우리 모델은 끄트머리꺼지 거의 폭이 동일하잖어"
--forward  모든 동작에서 어깨관절을 앞(forward), 아래(down), 안(inward)으로 옮긴다(cm, 게임 축척). 팔의 방향은 그대로다.
           사용자(12-29): "어깨 관절 위치를 살짝만 앞으로 옮겨서 약간의 라운드숄더를 만드는건 어때?"
           안으로 옮긴 만큼 팔이 몸통과 넓적다리에 파고들므로 open으로 팔을 조금 벌리고, 손이 어깨를 따라 앞으로 나가지 않게 back으로 팔을 조금 뒤로 내린다.
           앞으로만 옮기면 뒤로 젖혀 있던 빗장뼈가 옆으로 펴져서 정면의 어깨가 1 cm에 3%씩 넓어진다. 그래서 안쪽과 아래로도 조금 옮긴다.

glb.py가 GLB를 쓴 다음에 설정의 on에 적은 것을 차례로 한다.
설정(shoulder_fit): on [할 것], slim {front 남길 두께의 몫, tip 끝에서 더 줄이는 몫, tip_from [시작 높이, 폭](m), keep}, forward {forward, down, inward}(cm), open(팔을 옆으로 벌리는 각, 도), back(팔을 뒤로 내리는 각, 도). 높이는 GLB의 자리(m)다.
메시와 관절만 고친다. 빛 지도와 채점용 plain.npz는 옛 모양에 맞춰져 있으므로, 정식으로 넣기 전에 그 단계들을 다시 돌린다.
"""
import json, os, struct, sys
import numpy as np
from scipy.spatial.transform import Rotation as R, Slerp
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judge as J

CM = 172 / 168 * 100                                                              # GLB의 m → 게임의 cm


def step(x): x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def view(gl, b, i, base=0):
    a = gl.g["accessors"][i]; v = gl.g["bufferViews"][a["bufferView"]]; n = {"VEC4": 4, "VEC3": 3, "SCALAR": 1}[a["type"]]
    assert a["componentType"] == 5126 and v.get("byteStride", 4 * n) == 4 * n
    return np.frombuffer(b, np.float32, a["count"] * n, v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, n)


def slim(gl, b, D):
    p = {x["name"]: x for x in gl.prims}["limb"]; P = p["pos"].astype(float); arm = [n for n, m in enumerate(gl.jname) if m.startswith(("upper_arm", "shoulder", "forearm")) and m[-2:] in (".L", ".R")]
    w = sum(p["w"][:, i] * np.isin(p["j"][:, i], arm) for i in range(4)); ax, y = np.abs(P[:, 0]), P[:, 1]
    f = step((ax - .125) / .035) * step((y - 1.02) / .14) * step((1.405 - y) / .05) * step((w - .05) / .5)
    hs = np.arange(1.0, 1.42, .01); mid = np.full(len(hs), np.nan)
    for i, h in enumerate(hs):
        z = P[(abs(y - h) < .008) & (w > .6) & (ax > .14)][:, 2]
        if len(z) > 4: mid[i] = z.min() * (1 - D["keep"]) + z.max() * D["keep"]
    ok = np.isfinite(mid); c = np.interp(y, hs[ok], mid[ok]); k = D["front"] - D["tip"] * step((y - D["tip_from"][0]) / D["tip_from"][1]); z = c + (P[:, 2] - c) * (1 - (1 - k) * f); done = 0
    for m in gl.g["meshes"]:
        for q in m["primitives"]:
            V = view(gl, b, q["attributes"]["POSITION"])
            if len(V) == len(P) and np.allclose(V, P, atol=1e-5): V[:, 2] = z; done += 1
    assert done == 1; d = np.abs(z - P[:, 2]) * 1000; print("어깨를 앞뒤로 얇게 함: 점 %d개, 옮긴 거리 최대 %.1f mm" % ((d > 1).sum(), d.max()))


def forward(gl, b, D):
    idx = {n: gl.joints[gl.jname.index(n)] for n in gl.jname}; rot = lambda M: M / np.cbrt(np.linalg.det(M))[..., None, None]; first = next(iter(gl.anims)); scale = {}
    for name, an in gl.anims.items():
        ch = {(c["target"]["node"], c["target"]["path"]): an["samplers"][c["sampler"]] for c in an["channels"]}; t, W = gl.sample(name, fps=30)
        for s in "LR":
            c, u = idx["shoulder." + s], idx["upper_arm." + s]; A, B = W[:, c, :3, 3], W[:, u, :3, 3]; v = B - A; L = np.linalg.norm(v, axis=1)
            w = v + np.array([-np.sign(v[:, 0].mean()) * D["inward"], -D["down"], D["forward"]]) / CM; k = np.linalg.norm(w, axis=1)
            m = np.cross(v / L[:, None], w / k[:, None]); a = np.arccos(np.clip((v * w).sum(1) / L / k, -1, 1)); Q = R.from_rotvec(m / np.maximum(np.linalg.norm(m, axis=1), 1e-9)[:, None] * a[:, None]).as_matrix()
            S0, U0, P0 = (rot(W[:, i, :3, :3]) for i in (c, u, gl.parent[c])); S1 = Q @ S0; out = R.from_euler("xz", [D.get("back", 0), np.sign(v[:, 0].mean()) * D.get("open", 0)], degrees=True).as_matrix()                # 빗장뼈만 돌리고 팔의 세계 방향은 지킨다(벌리고 뒤로 내리는 몫만 더한다)
            for node, M in ((c, P0.transpose(0, 2, 1) @ S1), (u, S1.transpose(0, 2, 1) @ (out @ U0))):
                sm = ch[(node, "rotation")]; key = view(gl, b, sm["input"])[:, 0]; o = view(gl, b, sm["output"]); new = Slerp(t, R.from_matrix(M))(np.clip(key, t[0], t[-1])).as_quat(); o[:] = new * np.sign((new * o).sum(1))[:, None]
            r = float((k / L).mean())
            if name == first: scale[u] = r; print(s, "빗장뼈 길이의 비 %.3f" % r)
            if (u, "translation") in ch: view(gl, b, ch[(u, "translation")]["output"])[:] *= r
    for u, r in scale.items(): gl.g["nodes"][u]["translation"] = [x * r for x in gl.g["nodes"][u].get("translation", [0, 0, 0])]
    print("어깨관절을 앞으로 %.1f, 아래로 %.1f, 안으로 %.1f cm 옮김" % (D["forward"], D["down"], D["inward"]))


def fit(src, dst, D, todo):
    gl = J.Glb(src); b = bytearray(gl.b)
    for n in ("slim", "forward"):
        if n in todo: {"slim": slim, "forward": forward}[n](gl, b, D[n])
    j = json.dumps(gl.g, ensure_ascii=False, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4); b += b"\0" * (-len(b) % 4)
    open(dst, "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(j) + 8 + len(b)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(b), 0x004E4942) + bytes(b)); print("나간 파일", dst)


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]; todo = [x[2:] for x in sys.argv[1:] if x.startswith("--")] or ["slim", "forward"]
    fit(a[1], a[2], json.load(open(a[0]))["shoulder_fit"], todo)


if __name__ == "__main__": main()
