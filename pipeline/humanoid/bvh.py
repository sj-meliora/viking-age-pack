"""BVH(모션 캡처)를 읽고 관절마다 세계의 회전과 자리를 구한다. motion.py와 motion_eval.py가 함께 쓴다."""
import numpy as np


def parse_bvh(path):
    tok = open(path).read().split()
    names, parent, offset, chans, end = [], [], [], [], {}
    stack, cur, p = [], -1, 0
    while tok[p] != "MOTION":
        t = tok[p]
        if t in ("ROOT", "JOINT"):
            names.append(tok[p + 1])
            parent.append(stack[-1] if stack else -1)
            offset.append(None)
            chans.append([])
            cur = len(names) - 1
            p += 2
        elif t == "End":
            # End Site { OFFSET x y z }
            end[stack[-1]] = [float(x) for x in tok[p + 4:p + 7]]
            p += 8
        elif t == "{":
            stack.append(cur)
            p += 1
        elif t == "}":
            stack.pop()
            p += 1
        elif t == "OFFSET":
            offset[cur] = [float(x) for x in tok[p + 1:p + 4]]
            p += 4
        elif t == "CHANNELS":
            n = int(tok[p + 1])
            chans[cur] = tok[p + 2:p + 2 + n]
            p += 2 + n
        else:
            p += 1
    nf = int(tok[p + 2])
    dt = float(tok[p + 5])
    data = np.array(tok[p + 6:], float).reshape(nf, -1)
    return dict(names=names, parent=parent, offset=np.array(offset), chans=chans, end=end, dt=dt, data=data)


def axis_rot(axis, ang):
    """여러 프레임의 한 축의 회전 행렬 (n, 3, 3). ang: 라디안."""
    c, s = np.cos(ang), np.sin(ang)
    n = len(ang)
    R = np.zeros((n, 3, 3))
    i = "XYZ".index(axis)
    j, k = (i + 1) % 3, (i + 2) % 3
    R[:, i, i] = 1
    R[:, j, j] = c
    R[:, k, k] = c
    R[:, j, k] = -s
    R[:, k, j] = s
    return R


# BVH의 좌표(Y가 위, 인물이 +Z를 본다)를 Blender의 좌표(Z가 위, 인물이 -Y를 본다)로 바꾼다.
CM = np.array([[1.0, 0, 0], [0, 0, -1], [0, 1, 0]])


def forward(b):
    """모든 프레임의 관절마다 세계의 회전(n, J, 3, 3)과 자리(n, J, 3). Blender의 좌표로 돌려준다."""
    nf, nj = len(b["data"]), len(b["names"])
    G = np.zeros((nf, nj, 3, 3))
    P = np.zeros((nf, nj, 3))
    col = 0
    for j in range(nj):
        L = np.broadcast_to(np.eye(3), (nf, 3, 3)).copy()
        tr = np.zeros((nf, 3))
        for ch in b["chans"][j]:
            v = b["data"][:, col]
            col += 1
            if ch.endswith("position"):
                tr[:, "XYZ".index(ch[0])] = v
            else:
                L = L @ axis_rot(ch[0], np.radians(v))
        pj = b["parent"][j]
        if pj < 0:
            G[:, j] = L
            P[:, j] = tr + b["offset"][j]
        else:
            G[:, j] = G[:, pj] @ L
            P[:, j] = P[:, pj] + np.einsum("nab,b->na", G[:, pj], b["offset"][j])
    G = CM @ G @ CM.T
    P = P @ CM.T
    return G, P
