"""bvh.py: BVH(모션 캡처) 파일을 읽고, 프레임마다 관절의 세계 회전과 자리를 구한다.

좌표는 이 저장소의 모형 좌표(B)로 바꾼다: x는 인물의 왼쪽, -y는 앞, z는 위. CMU의 BVH는 y가 위, +z가 앞, +x가 인물의 왼쪽이다.
길이의 단위는 파일 그대로다(CMU는 1 = 약 5.6 cm). 옮길 때 다리의 길이의 비로 맞춘다.
"""
import numpy as np
from scipy.spatial.transform import Rotation

TO_B = np.array([[1.0, 0, 0], [0, 0, -1.0], [0, 1.0, 0]])                # BVH (x, y, z) → B (x, -z, y)


class BVH:
    def __init__(self, path):
        self.names, self.parent, self.offset, self.channels, self.end = [], [], [], [], {}
        lines = open(path).read().split("\n"); i = 0; stack = []
        while not lines[i].strip().startswith("MOTION"):
            t = lines[i].split()
            if t and t[0] in ("ROOT", "JOINT"):
                self.names.append(t[1]); self.parent.append(stack[-1] if stack else -1); self.offset.append(None); self.channels.append([])
                stack.append(len(self.names) - 1)
            elif t and t[0] == "End":
                stack.append(("end", stack[-1]))
            elif t and t[0] == "OFFSET" and isinstance(stack[-1], tuple):
                self.end[stack[-1][1]] = np.array(list(map(float, t[1:4])))     # 끝 관절(End Site): 부모 관절 기준의 자리
            elif t and t[0] == "OFFSET":
                self.offset[stack[-1]] = np.array(list(map(float, t[1:4])))
            elif t and t[0] == "CHANNELS":
                self.channels[stack[-1]] = t[2:]
            elif t and t[0] == "}":
                stack.pop()
            i += 1
        self.n_frames = int(lines[i + 1].split()[1]); self.dt = float(lines[i + 2].split()[2])
        self.data = np.array([list(map(float, l.split())) for l in lines[i + 3:i + 3 + self.n_frames]])
        self.parent = np.array(self.parent); self.offset = np.array(self.offset); self.idx = {n: k for k, n in enumerate(self.names)}

    def world(self, frames=None):
        """프레임마다 관절의 세계 회전(F, J, 3, 3)과 자리(F, J, 3). 모두 B 좌표"""
        D = self.data if frames is None else self.data[frames]; F, J = len(D), len(self.names)
        R = np.zeros((F, J, 3, 3)); P = np.zeros((F, J, 3)); col = 0
        loc = []
        for j in range(J):
            ch = self.channels[j]; pos = np.zeros((F, 3)); rot_axes, rot_cols = "", []
            for c in ch:
                if c.endswith("position"): pos[:, "XYZ".index(c[0])] = D[:, col]
                else: rot_axes += c[0]; rot_cols.append(col)
                col += 1
            Rl = Rotation.from_euler(rot_axes, D[:, rot_cols], degrees=True).as_matrix() if rot_axes else np.repeat(np.eye(3)[None], F, 0)
            loc.append((Rl, pos if any(c.endswith("position") for c in ch) else None))
        for j in range(J):
            Rl, pos = loc[j]; p = self.parent[j]
            if p < 0:
                R[:, j] = Rl; P[:, j] = (pos if pos is not None else 0) + self.offset[j]
            else:
                R[:, j] = R[:, p] @ Rl; P[:, j] = P[:, p] + np.einsum("fij,j->fi", R[:, p], self.offset[j])
        return np.einsum("ij,fkjl,ml->fkim", TO_B, R, TO_B), P @ TO_B.T

    def end_dir(self, R, j):
        """끝 관절이 있는 관절 j의 방향(B 좌표, 프레임마다): 부모 관절의 회전으로 끝 관절의 자리를 돌린 것"""
        return np.einsum("fij,j->fi", R[:, j], TO_B @ self.end[j])
