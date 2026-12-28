"""lobepaint.py: 귓불 밑에 구워진 머리카락의 그늘을 살 텍스처에서 지우고, 턱과 목 사이의 색으로 고르게 잇는다.

    python3 pipeline/body/lobepaint.py <설정.json> <모델.glb> <지금 살 텍스처.png> <나갈 png> [<살의 명암 지도.png> <목의 명암 지도.png> <나갈 지도.png>]

살 아틀라스에는 머리카락이 드리운 짙은 그늘까지 구워져 있다. 두개골을 손본 뒤 머리카락의 자리가 바뀌자, 그 그늘이 귓불 밑에 구멍과 얼룩으로 남았다.
head.py의 lobe_shade는 아틀라스를 그대로 두고 삼각형이 다른 화소를 가리키게 해서, 바뀐 곳의 끝이 톱니 모양으로 끊겼다. 여기서는 텍스처를 직접 칠한다(이 모델만 쓰는 텍스처가 있을 때 쓴다).
- 모델은 lobe_shade를 끄고(head_reuse.lobe.on = false) 만든 것이어야 한다. 몸의 텍스처(<이름>-limb.png)는 모델과 같은 폴더에서 읽는다.
- 짙은 점을 둘레의 깨끗한 살과 목의 색 사이에서 몸의 겉을 따라 고르게 잇는다(조화 보간). 목과 만나는 끝은 목의 텍스처 색을 그대로 쓴다.
- 귓불에 가까운 곳은 shade만큼 부드럽게 어둡게 한다: 원본에도 귓불 바로 밑에 옅은 그늘이 있다.
- 명암 지도를 주면 같은 자리의 각도별 빛도 같은 방법으로 잇는다: 옛 구멍을 밝히려던 배율이 남으면 다시 칠한 살이 노랗게 뜬다.
설정: lobe_paint = {box: 아틀라스에서 볼 곳(화소, 오른쪽 귀. 왼쪽은 위아래를 뒤집어 본다), dark: 이보다 어두운 점을 다시 칠한다, grow: 둘레로 넓히는 고리 수, front: 이보다(m) 앞의 점만,
z: 이보다(m) 아래만, feather: 끝을 푸는 화소, shade: [어둡게 하는 몫, 폭(m)], grain: 옛 그림의 잔결을 남기는 폭(짙은 그늘의 결이 나이테처럼 남아서 0이 기본)}
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.sparse import csr_matrix, diags
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import head as HD
from paint import raster


def sample(im, uv, sigma=1.0):
    H, W = im.shape[:2]; return np.stack([nd.map_coordinates(nd.gaussian_filter(im[..., c], sigma), [uv[:, 1] * H - 0.5, uv[:, 0] * W - 0.5], order=1, mode="nearest") for c in range(3)], 1)


def main(cfg, glb, atlas, dest, turn=None, neck=None, turn_out=None):
    S = json.load(open(cfg))["lobe_paint"]; g = HD.primitives(glb); sk, lb = g["skin"], g["limb"]; src = Image.open(atlas); im = np.asarray(src.convert("RGB"), np.float32).copy(); H, W = im.shape[:2]
    limb = np.asarray(Image.open(glb[:-4] + "-limb.png").convert("RGB"), np.float32); T, uv, P = sk["tri"], sk["uv"].astype(float), sk["pos"].astype(float); col = sample(im, uv, 1.5); lum = col.mean(1)
    _, w = np.unique(np.round(P, 5), axis=0, return_inverse=True); w = w.ravel(); m = w.max() + 1; t = w[T]; t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
    pos = np.zeros((m, 3)); pos[w] = P; e = np.sort(np.r_[t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]], 1); ue, cnt = np.unique(e, axis=0, return_counts=True); rim = np.zeros(m, bool); rim[ue[cnt == 1].ravel()] = True
    A = csr_matrix((np.ones(2 * len(ue)), (np.r_[ue[:, 0], ue[:, 1]], np.r_[ue[:, 1], ue[:, 0]])), (m, m)); A.data[:] = 1; n = np.maximum(np.bincount(w, minlength=m), 1); c = np.stack([np.bincount(w, col[:, k], m) / n for k in range(3)], 1)
    x, y = uv[:, 0] * W, uv[:, 1] * H; front = -pos[:, 1] > S["front"]; low = pos[:, 2] < S["z"]; todo = np.zeros(m, bool)
    for side in (0, 1):
        yy = y if side == 0 else H - y; b = S["box"]; i = (x > b[0]) & (x < b[1]) & (yy > b[2]) & (yy < b[3]) & (lum < S["dark"]); todo[w[i]] = True
    todo &= front & low
    for _ in range(S["grow"]): todo |= (A @ todo.astype(float) > 0) & front & low
    d, k_ = cKDTree(lb["pos"]).query(pos); lc = sample(limb, lb["uv"].astype(float), 2.0); edge = todo & rim & (d < 0.008); fixed = ~todo | edge; c0 = c.copy(); c[edge] = lc[k_[edge]]      # 목과 만나는 끝은 목의 색
    free = np.nonzero(~fixed)[0]; L = (diags(np.asarray(A.sum(1)).ravel()) - A).tocsr(); lu, Lf = splu(L[free][:, free].tocsc()), L[free][:, np.nonzero(fixed)[0]]; c[free] = lu.solve(-Lf @ c[fixed])
    ear = np.zeros(m, bool); ear[w[(np.abs(uv[:, 0] * W - 660) < 80) & (np.minimum(np.abs(y - 1455), np.abs(H - y - 1455)) < 80)]] = True; ear &= ~todo & (np.abs(pos[:, 0]) > S.get("ear_x", 0.062))
    if S.get("shade") and ear.any():                                              # 끝에서는 0에서 시작해 안으로 세 고리에 걸쳐 짙어진다: 다시 칠하지 않은 살과의 사이에 단차가 생기지 않게
        dep = np.zeros(m); q = todo.copy()
        for _ in range(3): q = q & ((A @ (~q & ~edge).astype(float)) == 0); dep += q
        de = cKDTree(pos[ear]).query(pos)[0]; c[todo] *= (1 - S["shade"][0] * (dep / 3)[todo] * np.exp(-(de[todo] / S["shade"][1]) ** 2))[:, None]
    hot = todo[w[T]].any(1); tid, bary, _ = raster(uv * [W, H], T[hot], W, H); has = tid >= 0; tv = T[hot][np.maximum(tid, 0)]; new = (bary[..., None] * c[w[tv]]).sum(2); tw = (bary * todo[w[tv]]).sum(2) * has
    near = nd.distance_transform_edt(~has, return_distances=False, return_indices=True); new, tw = new[near[0], near[1]], tw[near[0], near[1]]; reachpx = nd.distance_transform_edt(~has) < 6
    a = np.clip(tw * 1.5, 0, 1) * reachpx; a = a * a * (3 - 2 * a); grain = np.clip(im / np.maximum(np.stack([nd.gaussian_filter(im[..., q], 3) for q in range(3)], -1), 1), 1 - S.get("grain", 0), 1 + S.get("grain", 0))
    other = raster(uv * [W, H], T[~hot], W, H)[0] >= 0; a = np.where(other & ~has, 0, a)[..., None]; out = im * (1 - a) + new * grain * a
    done = Image.fromarray(np.clip(out, 0, 255).round().astype(np.uint8))
    if src.mode == "RGBA": done.putalpha(src.getchannel("A"))                     # 네 번째 채널에는 셰이더가 읽는 값이 들어 있다. 버리면 얼굴 전체의 그늘이 짙어진다
    done.save(dest); print("귓불 밑을 다시 칠함: 점 %d개(목과 만나는 끝 %d개), 화소 %d, 가장 어두운 밝기 %.0f → %.0f" % (todo.sum(), edge.sum(), (a > 0.5).sum(), c0[todo].mean(1).min(), c[todo].mean(1).min()))

    if turn:                                                                      # 각도별 빛(turn.gdshaderinc): 층마다 (값 - 128) / 127이 2의 지수다. 목의 지도는 neck_turn배, 얼굴의 지도는 face_range배로 쓴다
        kn = S.get("neck_turn", 2.0); M = np.asarray(Image.open(turn).convert("RGB"), np.float32).copy(); N = np.asarray(Image.open(neck).convert("RGB"), np.float32); s = M.shape[1]; q = N.shape[1]
        tid, bary, _ = raster(uv * s, T[hot], s, s); has = tid >= 0; tv = T[hot][np.maximum(tid, 0)]; tw = (bary * todo[w[tv]]).sum(2) * has; near = nd.distance_transform_edt(~has, return_distances=False, return_indices=True); far = nd.distance_transform_edt(~has) < 2; other = raster(uv * s, T[~hot], s, s)[0] >= 0
        for i in range(M.shape[0] // s):
            v = sample(M[i * s:(i + 1) * s], uv, 0.0); v = np.stack([np.bincount(w, v[:, k], m) / n for k in range(3)], 1); nv = sample(N[i * q:(i + 1) * q], lb["uv"].astype(float), 0.0); v[edge] = 128 + (nv[k_[edge]] - 128) * kn / S.get("face_range", 1.0)
            v[free] = lu.solve(-Lf @ v[fixed]); new = (bary[..., None] * v[w[tv]]).sum(2)[near[0], near[1]]; a = np.clip(tw[near[0], near[1]] * 1.5, 0, 1) * far; a = np.where(other & ~has, 0, a)[..., None]; M[i * s:(i + 1) * s] = M[i * s:(i + 1) * s] * (1 - a) + new * a
        Image.fromarray(np.clip(M, 0, 255).round().astype(np.uint8)).save(turn_out); print("각도별 명암 지도의 같은 자리도 이음: %d층" % (M.shape[0] // s))


if __name__ == "__main__":
    main(*sys.argv[1:8])
