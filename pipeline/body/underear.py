"""underear.py: 귓불 밑에서 얼굴 메시, 귀 뒤의 살, 목 메시가 만나는 계단 같은 경계를 원본의 부드러운 그늘로 잇는다. 두 메시의 각도별 빛의 지도를 함께 고친다.

    MODELS=<폴더> python3 pipeline/body/underear.py <설정.json> <모델.glb> <낮에 찍은 폴더> <지금 지도 폴더> <나갈 폴더>

neckedge.py는 턱선에서 얼굴과 목을 따로 맞춘다. 귓불 밑은 귀와 머리카락에 가려 원본을 거의 읽지 못한 자리라, 얼굴 메시의 끝이 목보다 두 배쯤 밝게 남았다.
여기서는 귀를 손으로 정한 다각형으로 빼고(원본은 가장 가까운 살로 메운다), 귓불 밑을 가운데로 한 둥근 자리에서 두 메시가 같은 그림을 따르게 한다. 두 메시가 같은 값을 읽으므로 경계가 이어진다. 원본의 작은 점은 가운데값으로 지우고 읽는다.
설정: under_ear = {at 귓불 밑의 자리(m, 묶인 자세) 둘, near [다 고치는 거리, 옅어지는 거리](mm), soft 번지는 폭(mm), tint 색조를 바꾸는 한도(2의 거듭제곱), step, limit, front {그림 이름: 1이면 왼쪽 귀, -1이면 오른쪽 귀} 정면의 층을 맞출 비스듬한 그림, front_step 그때 고치는 몫(층의 절반쯤만 보이므로 크게 둔다), ear {그림 이름: [원본에서 뺄 귀의 다각형, 게임 그림에서 뺄 다각형]의 목록(얼굴의 가운데에서 잰 mm)}}. 값은 Claude가 정했다
"""
import json, multiprocessing, os, sys, tempfile
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facescore as F  # noqa: E402
from neckedge import look  # noqa: E402


def read(cfg, shots, video, tmp):
    """그림마다 원본에서 읽을 살의 색(귀와 머리카락을 메운 것)과 게임의 색을 같은 화소에 맞춰 적어 둔다. 얼굴을 찾는 도구가 기억 장치를 많이 써서 따로 돌리고 끝낸다"""
    E = cfg["under_ear"]; T = F.Tools(); V = F.Video(cfg, video); cam = json.load(open(os.path.join(shots, "cams.json")))
    for k in cfg["face_turn"]["shots"] + list(E.get("front", {})):
        c = cam[k]; p = V.P[c["video"]][c["frame"]]; a = V.image(c["video"], c["frame"]); png = os.path.join(shots, "noon-%s.png" % k); g = np.asarray(Image.open(png).convert("RGB")); H, W = g.shape[:2]; mm = p[3]; pa = T.points(a); HA, HB = F.head(T, a, pa), F.head(T, g, T.points(g, pa + (W / 2 - p[4], H / 2 - p[5]))); la, lb = F.lin(a), F.lin(g); K = np.median(la[HA["face"]], 0) / np.median(lb[HB["face"]], 0)
        ea = Image.new("L", (a.shape[1], a.shape[0])); eb = Image.new("L", (W, H)); m0 = 2.06
        for A_, B_ in E["ear"].get(k, []): ImageDraw.Draw(ea).polygon([(p[4] + x * mm, p[5] + y * mm) for x, y in A_], fill=1); ImageDraw.Draw(eb).polygon([(W / 2 + x * m0, H / 2 + y * m0) for x, y in B_], fill=1)
        ok = nd.binary_erosion((HA["skin"] | HA["face"]) & ~HA["hair"], iterations=2) & ~nd.binary_dilation(np.asarray(ea) > 0, iterations=2); d = nd.distance_transform_edt(~ok, return_indices=True)[1]; fill = la[d[0], d[1]]; z = int(2.5 * mm) | 1; fill = np.stack([nd.gaussian_filter(nd.median_filter(fill[..., j], z), .5 * mm) for j in range(3)], -1)
        yy, xx = np.mgrid[:H, :W]; u = [(yy - H / 2) / m0 * mm + p[5], (xx - W / 2) / m0 * mm + p[4]]; A = np.stack([nd.map_coordinates(fill[..., j], u, order=1, mode="nearest") for j in range(3)], -1); free = ~nd.binary_dilation(np.asarray(eb) > 0, iterations=1)
        np.savez(os.path.join(tmp, k + ".npz"), A=A.astype("f4"), B=(lb * K).astype("f4"), free=free)


def main(cfg, glb, shots, old, dest):
    cfg = json.load(open(cfg)); E = cfg["under_ear"]; tmp = tempfile.TemporaryDirectory(); job = multiprocessing.Process(target=read, args=(cfg, shots, os.path.join(os.path.dirname(os.path.abspath(dest)), "video"), tmp.name)); job.start(); job.join()
    sys.path[:0] = [os.path.join(F.ROOT, "pipeline/people/turn"), os.path.join(F.ROOT, "pipeline/people")]; import common, ingame; from paint import texels
    pr, names, inv = ingame.read_glb(glb); order = [k for k in pr if pr[k]["v"] is not None]; off = np.cumsum([0] + [len(pr[k]["v"]) for k in order]); tri = np.concatenate([pr[k]["t"] + o for k, o in zip(order, off)]); kind = np.zeros(len(tri), int)
    uv = np.concatenate([pr[k]["uv"][pr[k]["t"]] if pr[k]["uv"] is not None else np.zeros((len(pr[k]["t"]), 3, 2)) for k in order]); part = np.concatenate([np.full(len(pr[k]["t"]), i) for i, k in enumerate(order)]); X = np.concatenate([pr[k]["v"] for k in order]) * 1000; C0 = np.array(E["at"]) * 1000
    near = lambda Y: np.clip((E["near"][1] - np.linalg.norm(Y[:, None] - C0[None], axis=-1).min(1)) / (E["near"][1] - E["near"][0]), 0, 1); J = {}
    for mine, name, Q in (("skin", "lady-turn-skin.png", {"range": 1.0, **cfg["face_turn"]}), ("limb", "lady-swim-turn-neck.png", cfg["neck_turn"])):
        s = Q["size"]; sel = np.nonzero((part == order.index(mine)) & (near(X[tri].reshape(-1, 3)).reshape(-1, 3).max(1) > 0))[0]; n = 1024; t, w = texels(common.GL(n, n, 1), uv[sel], n); at = t >= 0; P = np.zeros(t.shape + (3,), "f4"); P[at] = (X[tri[sel][t[at]]] * w[at][..., None]).sum(1)
        t0, w0 = texels(common.GL(s, s, 1), uv[sel], s); a0 = t0 >= 0; P0 = (X[tri[sel][t0[a0]]] * w0[a0][..., None]).sum(1); was = (np.asarray(Image.open(os.path.join(old, name)).convert("RGB"), "f4").reshape(5, s, s, 3) - 128) / 127 * Q["range"]
        J[mine] = dict(name=name, Q=Q, s=s, sel=sel, tx=(t, w), at=at, P=P, a0=a0, P0=P0, fade=near(P0), was=was, out=was.copy(), add=np.zeros_like(was), ear=np.zeros(t.shape, bool))
    order_ = cfg["face_turn"]["shots"]; jobs = [(i, k, None) for i, k in enumerate(order_) if not (E.get("front") and i == 2)] + [(2, k, v) for k, v in E.get("front", {}).items()]
    for i, k, side in jobs:                                                                  # 정면의 층은 정면 그림 대신 20도의 그림으로 맞춘다. 정면에서는 이 자리가 윤곽에 걸려 거의 보이지 않는다
        o_ = np.load(os.path.join(tmp.name, k + ".npz")); A, B, free = o_["A"], o_["B"], o_["free"]; H, W = free.shape; m0 = 2.06; png = os.path.join(shots, "noon-%s.png" % k)
        sh = ingame.Shot(png); q = np.concatenate([sh.project(sh.pose(names, inv, pr[o])) for o in order]); G = common.GL(W, H); pts, val, wt = [], [], []
        for mine, o in J.items():
            px, We = look(G, q, tri, uv, kind, o["sel"], o["tx"], 1 / m0); see = lambda x: np.stack([nd.map_coordinates(x[..., j], [px[..., 1], px[..., 0]], order=1, mode="nearest") for j in range(x.shape[-1])], -1); good = o["at"] & (We > (.02 if side is None else .4)); o["ear"][good] |= (see(~free[..., None] * 1.0)[good][:, 0] > .5) & (side is None); good[good] = see(free[..., None].astype("f4"))[good][:, 0] > .9
            r = np.clip(np.log2((see(A)[good] + 2e-3) / (see(B)[good] + 2e-3)), -2, 2); cell, j = np.unique(np.round(o["P"][good] / .5).astype(int), axis=0, return_inverse=True); j = j.ravel(); n = np.bincount(j); at3 = np.stack([np.bincount(j, o["P"][good][:, v]) for v in range(3)], -1) / n[:, None]; R = np.stack([np.bincount(j, r[:, v]) for v in range(3)], -1) / n[:, None]
            if len(at3) < 30: continue
            d, j = cKDTree(at3).query(o["P0"], k=min(60, len(at3))); h = np.exp(-(d / E["soft"]) ** 2 / 2) + 1e-6 * np.exp(-d / 2); v = (R[j] * h[..., None]).sum(1) / h.sum(1)[:, None] * np.exp(-(np.maximum(d[:, 0] - 1, 0) / 4) ** 2 / 2)[:, None]; v = v.mean(1, keepdims=True) + np.clip(v - v.mean(1, keepdims=True), -E["tint"], E["tint"]); o["add"][i][o["a0"]] += (E["step"] * v * o["fade"][:, None]) if side is None else E["front_step"] * v * np.where(o["P0"][:, 0] * side > 0, o["fade"], 0)[:, None]
            near_ = near(at3) > .5; print("%s %s: 자리 %d개, 남은 차이(2의 거듭제곱) 가운데 %.2f, 5~95%% %.2f~%.2f" % (k, mine, len(at3), *(np.percentile(R[near_].mean(1), [50, 5, 95]) if near_.any() else (0, 0, 0))))
    ears = [o["P"][o["ear"]] for o in J.values()]; body = [o["P"][o["at"] & ~o["ear"]] for o in J.values()]
    for o, on, off_ in zip(J.values(), ears, body):                                            # 귓불 자체는 고치지 않는다. 어느 그림에서든 귀의 다각형 안에 보인 자리를 귀로 친다
        s, a0, out = o["s"], o["a0"], o["out"]; L = min(E["limit"], o["Q"]["range"]); keep = np.ones(len(o["P0"])) if len(on) < 30 else np.clip((cKDTree(on).query(o["P0"])[0] - cKDTree(off_).query(o["P0"])[0]) / 1.0 + .5, 0, 1)
        out[:, a0] = np.clip(o["was"][:, a0] + o["add"][:, a0] * keep[None, :, None], -L, L); e = nd.distance_transform_edt(~a0, return_indices=True); full = texels(common.GL(s, s, 1), uv[part == order.index("skin" if o is J["skin"] else "limb")], s)[0] >= 0; ring = (e[0] > 0) & (e[0] < 4) & ~full; out[:, ring] = out[:, e[1][0][ring], e[1][1][ring]]
        Image.fromarray((128 + 127 * np.clip(out / o["Q"]["range"], -1, 1)).round().astype(np.uint8).reshape(5 * s, s, 3)).save(os.path.join(dest, o["name"])); print("저장", os.path.join(dest, o["name"]))


if __name__ == "__main__": main(*sys.argv[1:6])
