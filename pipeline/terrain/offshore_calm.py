"""섬에서 떨어진 거리에 따라 파도를 낮추는 표를 굽는다 (#78, Claude가 정한 결정).

섬과 뭍의 메시는 물 밑 5 m에서 끝난다. 겨울의 큰 파도는 골이 5 m 넘게 꺼져서, 그대로 두면 메시의 잘린 밑동이 검은 조각으로 드러난다.
실제 바다에서도 물이 얕아지면 파도가 바닥에 걸려 부서지고 낮아진다. 메시가 있는 자리에서 0, 180 m 밖에서 1인 매끈한 표를 만들고,
게임(sea.gd, sea.gdshader)은 큰 파도에서만 이 표로 물결의 높이를 줄인다.

쓰는 법: python3 pipeline/terrain/offshore_calm.py <offshore.bin과 offshore.json이 있는 폴더>
"""
import json, pathlib, sys
import numpy as np
from scipy import ndimage as nd

STEP, REACH, MARGIN = 20.0, 180.0, 700.0


def bake(folder):
    folder = pathlib.Path(folder)
    info = json.load(open(folder / "offshore.json"))
    raw = (folder / "offshore.bin").read_bytes()
    r = info["range"]
    x0, z0 = r[0] - r[2] - MARGIN, r[1] - r[3] - MARGIN
    nx, nz = int(2 * (r[2] + MARGIN) / STEP) + 1, int(2 * (r[3] + MARGIN) / STEP) + 1
    land = np.zeros((nz, nx), bool)
    k = 24  # 세모 하나를 채우는 점. 먼 뭍의 세모는 칸보다 커서 꼭짓점만으로는 빈칸이 남는다
    u, v = np.meshgrid(np.linspace(0, 1, k), np.linspace(0, 1, k))
    keep = u + v <= 1.0 + 1e-6
    u, v = u[keep], v[keep]
    for p in info["parts"]:
        at, nv = int(p["off"]), int(p["verts"])
        pos = np.frombuffer(raw, np.float32, nv * 5, at).reshape(-1, 5)[:, [0, 2]]
        tri = np.frombuffer(raw, np.int32, int(p["tris"]) * 3, at + nv * 20).reshape(-1, 3)
        a, b, c = (pos[tri[:, i]] for i in range(3))
        lo, hi = np.minimum(np.minimum(a, b), c), np.maximum(np.maximum(a, b), c)
        near = (hi[:, 0] > x0) & (lo[:, 0] < x0 + nx * STEP) & (hi[:, 1] > z0) & (lo[:, 1] < z0 + nz * STEP)
        a, b, c = a[near], b[near], c[near]
        for i in range(0, len(a), 4000):
            q = a[i:i + 4000, None] + (b - a)[i:i + 4000, None] * u[None, :, None] + (c - a)[i:i + 4000, None] * v[None, :, None]
            ix = np.rint((q[..., 0] - x0) / STEP).astype(int).ravel()
            iz = np.rint((q[..., 1] - z0) / STEP).astype(int).ravel()
            ok = (ix >= 0) & (ix < nx) & (iz >= 0) & (iz < nz)
            land[iz[ok], ix[ok]] = True
    far = np.clip(nd.distance_transform_edt(~land) * STEP / REACH, 0.0, 1.0)
    calm = nd.gaussian_filter(far * far * (3.0 - 2.0 * far), 1.0) * (1.0 - land)
    (folder / "offshore-calm.bin").write_bytes(np.rint(calm * 255).astype(np.uint8).tobytes())
    info["calm"] = dict(x0=x0, z0=z0, step=STEP, nx=nx, nz=nz)
    json.dump(info, open(folder / "offshore.json", "w"), ensure_ascii=False, indent=1)
    print("뭍이 있는 칸 %.1f%%, 파도가 온전한 칸 %.1f%%, %d x %d" % (100 * land.mean(), 100 * (calm > 0.98).mean(), nx, nz))
    return calm


if __name__ == "__main__":
    bake(sys.argv[1])
