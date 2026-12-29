"""armround.py: 팔의 단면을 높이마다 둥근 타원으로 돌려놓고 좌우를 같게 한다 (glb.py가 fine.refine 앞에서 부른다).

사용자(12-29): "저 오른팔이 특히 이상하더라. 어깨에 비해서 상완이 가늘어서 무슨 닭다리같아보여. 위만 두꺼운."
그림은 앞, 옆, 뒤만 있어서 앞의 폭과 옆의 폭만 맞췄고, 그 사이의 방향은 맞추지 않았다. 그래서 단면이 비스듬히 눌린 타원이 되어, 오른쪽 앞 45도에서 보이는 폭이
어깨 밑 9.9 cm에서 팔꿈치 위 5.6 cm까지 줄었다가 7.2 cm로 다시 넓어졌다. 앞에서 본 폭도 오른팔이 0.7 cm 두꺼웠다.

방법: 팔의 축에 수직인 단면에서 방향마다 폭을 재어 타원으로 나타내고(w(d)^2 = 4 d'Md), 앞의 폭(side)과 옆의 폭(depth)만 가진 타원으로 바꾸는 선형 변환을 그 높이의 점에 준다.
변환은 높이를 따라 고르게 변하므로 살의 결과 텍스처의 자리는 그대로다.

아래팔은 arm_round.fore에 같은 모양의 설정을 joints ["forearm", "hand"]와 함께 적으면 glb.py가 한 번 더 부른다. 앞에서 본 팔목이 원본보다 6~9 mm 두껍고, 옆에서는 3~5 mm 가늘고, 좌우가 6 mm까지 달랐다(12-29).

설정(arm_round): widths [[어깨 관절에서의 거리, 앞에서 본 폭, 옆에서 본 폭], ...](m, 묶은 자세), shift [[거리, 단면의 가운데를 바깥으로 옮기는 거리], ...](m), fade [위에서 시작, 위에서 다, 아래에서 다, 아래에서 끝](m), joints [축의 두 관절](없으면 위팔)
"""
import numpy as np

DIRS = np.radians(np.arange(0, 180, 15))


def frame(a, b, sg):
    """팔의 축, 몸의 바깥, 앞 방향. 몸의 앞은 -y다"""
    ax = (b - a) / np.linalg.norm(b - a); fw = np.array([0, -1.0, 0]) + ax * ax[1]; fw /= np.linalg.norm(fw); sd = np.array([sg, 0, 0.0]) - ax * ax[0] * sg; sd -= fw * (sd @ fw); return ax, sd / np.linalg.norm(sd), fw


def section(P, T, a, F, u):
    h = (P - a) @ F[0] - u; out = []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        A, B = T[:, i], T[:, j]; k = h[A] * h[B] < 0; q = (h[A][k] / (h[A][k] - h[B][k]))[:, None]; out.append(P[A][k] * (1 - q) + P[B][k] * q)
    q = np.concatenate(out) - a; return np.c_[q @ F[1], q @ F[2]]


def ellipse(q):
    """단면의 점들 → (타원의 행렬 M 2x2, 가운데)"""
    D = np.c_[np.cos(DIRS), np.sin(DIRS)]; w = np.ptp(q @ D.T, axis=0); m = np.linalg.lstsq(np.c_[D[:, 0] ** 2, 2 * D[:, 0] * D[:, 1], D[:, 1] ** 2], w ** 2 / 4, rcond=None)[0]
    return np.array([[m[0], m[1]], [m[1], m[2]]]), (q.max(0) + q.min(0)) / 2


def root(M): w, v = np.linalg.eigh(M); return (v * np.sqrt(w)) @ v.T


def turn(p, R, joints, arm, log=print):
    """p: limb 메시, joints: {"upper_arm.L": 자리, ...}, arm: 점마다 {"L": 팔의 가중치, "R": ...}"""
    step = np.array([0, 1, 1, 0.0]); W = np.array(R["widths"]); P = p["pos"].astype(float); out = P.copy(); U = np.arange(W[0, 0], W[-1, 0] + 1e-6, 0.01); S = {}
    for s, sg in (("L", 1), ("R", -1)):
        a, b = [joints[k + "." + s] for k in R.get("joints", ("upper_arm", "forearm"))]; F = frame(a, b, sg); T = p["tri"][(arm[s][p["tri"]] > 0.5).all(1)]; S[s] = (a, F, [ellipse(section(P, T, a, F, u)) for u in U])
    mid = np.array([(S["L"][2][i][1] + S["R"][2][i][1]) / 2 for i in range(len(U))])               # 좌우가 함께 쓰는 단면의 가운데
    K = np.exp(-0.5 * ((U[:, None] - U[None]) / 0.012) ** 2); K /= K.sum(1, keepdims=True); mid = K @ mid
    if "shift" in R: g = np.array(R["shift"]); mid[:, 0] += np.interp(U, g[:, 0], g[:, 1])                                                         # 팔을 안쪽으로 내린 만큼(move.arm_in) 단면의 가운데를 되돌린다
    for s in "LR":
        a, F, E = S[s]; A = []
        for i, u in enumerate(U):
            M, c = E[i]; w = np.array([np.interp(u, W[:, 0], W[:, 1]), np.interp(u, W[:, 0], W[:, 2])]); G = np.diag((w / 2) ** 2); h = root(M); hi = np.linalg.inv(h); A.append(hi @ root(h @ G @ h) @ hi)        # 단면을 가장 적게 옮기며 목표의 타원으로 바꾸는 변환
        A = np.einsum("ij,jkl->ikl", K, np.array(A)); c0 = K @ np.array([e[1] for e in E]); u = (P - a) @ F[0]; q = np.c_[(P - a) @ F[1], (P - a) @ F[2]]
        ip = lambda X: np.stack([np.interp(u, U, X.reshape(len(U), -1)[:, k]) for k in range(X[0].size)], 1).reshape((len(u),) + X.shape[1:])
        n = np.einsum("nij,nj->ni", ip(A), q - ip(c0)) + ip(mid); f = np.interp(u, R["fade"], step); f = f * f * (3 - 2 * f) * arm[s]; d = (n - q) * f[:, None]; out += d[:, :1] * F[1] + d[:, 1:] * F[2]
        log("%s의 단면을 둥글게 함(%s): 옮긴 거리 최대 %.1f mm" % ("아래팔" if "joints" in R else "위팔", s, np.linalg.norm(d, axis=1).max() * 1000))
    p = dict(p); p["pos"] = out.astype(p["pos"].dtype); return p
