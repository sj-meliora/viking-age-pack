"""relight.py: 셰이더의 값(look)을 바꿔도 한낮의 모습이 그대로 남게 각도별 빛의 지도를 고친다.

    python3 pipeline/body/relight.py <설정.json> <모델.glb> <바꾸기 전의 낮 폴더> <바꾼 뒤의 낮 폴더> <지금 지도 폴더> <나갈 폴더> [--neck|--hair]

빛의 지도는 한낮의 원본에 맞춘 값이라, 살의 윤기 같은 값을 바꾸면 한낮의 색이 틀어진다. 바꾸기 전과 뒤를 같은 자리에서 찍은 두 그림의 비를 텍스처의 자리마다 읽어서 지도에 곱한다. 원본을 다시 읽지 않으므로 이미 맞춘 모습이 흔들리지 않는다.
한 번으로는 조금 모자라서(윤기는 지도에 곱해지지 않는다) 고친 지도로 다시 찍어 한두 번 되풀이한다. --neck은 목의 지도(lady-swim-turn-neck.png)를, --hair는 머리카락 메시의 지도(lady-turn-hair.png)를 고친다. 바꾸기 전의 그림 대신 hairlight.py가 만든 목표 그림을 넣으면 머리카락의 명암을 원본에 맞춘다.
설정: face_turn과 neck_turn의 shots, size, range를 그대로 쓴다. relight = {step 한 번에 고치는 몫, limit 한 번에 고치는 한도(2의 거듭제곱), out 보이지 않는 자리로 이어서 옅어지는 거리(mm), rim 윤곽에서 읽지 않는 폭(화소), keep 고치지 않을 자리(눈알)}. 값은 Claude가 정했다
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.join(HERE, "..", "people", "turn"), os.path.join(HERE, "..", "people"), HERE]
from neckedge import look  # noqa: E402
sys.path[:0] = [os.path.join(HERE, "..", "people", "turn"), os.path.join(HERE, "..", "people")]  # common과 paint는 도는 영상 쪽의 것을 쓴다
import common, ingame  # noqa: E402
from paint import texels  # noqa: E402

lin = lambda p: (lambda a: np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4))(np.asarray(Image.open(p).convert("RGB"), "f4") / 255)


def main(cfg, glb, before, after, old, dest, neck=False, hair=False):
    cfg = json.load(open(cfg)); Q = cfg["neck_turn"] if neck else {"range": 1.0, **cfg["face_turn"]}; E = {"step": 1.0, "limit": 1.2, "out": 5, "rim": 4, "keep": cfg["face_edge"].get("keep", []), **cfg.get("relight", {})}; mine, name = ("limb", "lady-swim-turn-neck.png") if neck else ("hair", "lady-turn-hair.png") if hair else ("skin", "lady-turn-skin.png")
    if hair: Q["size"] = Image.open(os.path.join(old, name)).width
    pr, names, inv = ingame.read_glb(glb); order = [k for k in pr if pr[k]["v"] is not None]; off = np.cumsum([0] + [len(pr[k]["v"]) for k in order]); tri = np.concatenate([pr[k]["t"] + o for k, o in zip(order, off)]); part = np.concatenate([np.full(len(pr[k]["t"]), i) for i, k in enumerate(order)])
    uv = np.concatenate([pr[k]["uv"][pr[k]["t"]] if pr[k]["uv"] is not None else np.zeros((len(pr[k]["t"]), 3, 2)) for k in order]); X = np.concatenate([pr[k]["v"] for k in order]) * 1000; s = Q["size"]; kind = np.zeros(len(tri), int)
    low = Q["z"][0] if neck else 0; sel = np.nonzero((part == order.index(mine)) & (X[tri][..., 1].max(1) / 1000 > low))[0]; t, w = texels(common.GL(s, s, 1), uv[sel], s); at = t >= 0; P = (X[tri[sel][t[at]]] * w[at][..., None]).sum(1); fade = np.clip((P[:, 1] / 1000 - Q["z"][0]) / (Q["z"][1] - Q["z"][0]), 0, 1) if neck else 1.0
    was = (np.asarray(Image.open(os.path.join(old, name)).convert("RGB"), "f4").reshape(5, s, s, 3) - 128) / 127 * Q["range"]; out = was.copy(); cams = json.load(open(os.path.join(after, "cams.json")))
    for i, k in enumerate(Q["shots"]):
        png = os.path.join(after, "noon-%s.png" % k); A, B = lin(os.path.join(before, "noon-%s.png" % k)), lin(png); H, W = A.shape[:2]; r = np.log2((nd.gaussian_filter(A, (1, 1, 0)) + 4e-3) / (nd.gaussian_filter(B, (1, 1, 0)) + 4e-3))
        sh = ingame.Shot(png); q = np.concatenate([sh.project(sh.pose(names, inv, pr[o])) for o in order]); px, We = look(common.GL(W, H), q, tri, uv, kind, sel, (t, w), 1 / 2.06); see = We[at] > .1; z = np.round(px[at]).astype(int); m = np.zeros((H, W), bool); m[z[see][:, 1].clip(0, H - 1), z[see][:, 0].clip(0, W - 1)] = True
        m = (lambda g: nd.distance_transform_edt(nd.distance_transform_edt(~m) <= g) > g + (2 if hair else E["rim"]))(7 if neck else 16 if hair else 4); see &= m[z[:, 1].clip(0, H - 1), z[:, 0].clip(0, W - 1)]        # 윤곽의 가장자리는 바람에 움직이는 머리카락과 배경이 섞여서 읽지 않는다. 흘러내린 머리카락의 앞면은 지도의 칸이 드물어서(칸 사이가 10화소를 넘는다) 틈을 넓게 메운다
        v = np.stack([nd.map_coordinates(r[..., j], px[at][see].T[::-1], order=1) for j in range(3)], -1)
        d, j = cKDTree(P[see]).query(P); val = np.clip(v[j], -E["limit"], E["limit"]) * np.exp(-(d / E["out"]) ** 2 / 2)[:, None] * E["step"] * (np.asarray(fade)[..., None] if neck else 1.0); g = np.zeros((s, s, 3), "f4"); g[at] = val; m = nd.gaussian_filter(at.astype("f4"), .7); g = np.stack([nd.gaussian_filter(g[..., c], .7) for c in range(3)], -1) / np.maximum(m, .05)[..., None]; out[i][at] = was[i][at] + g[at]
        print("%s: 보인 자리 %d개, 남은 차이(2의 거듭제곱) 가운데 %.3f, 5~95%% %.2f~%.2f" % (k, see.sum(), np.median(v), *np.percentile(v, [5, 95])))
    if not neck and not hair:
        for x0, y0, x1, y1 in E["keep"]: b = np.s_[:, round(y0 * s):round(y1 * s), round(x0 * s):round(x1 * s)]; out[b] = was[b]
    e = nd.distance_transform_edt(~at, return_indices=True); ring = (e[0] > 0) & (e[0] < 4); out[:, ring] = out[:, e[1][0][ring], e[1][1][ring]]; over = (np.abs(out) > Q["range"]).any(-1)[:, at].mean()
    Image.fromarray((128 + 127 * np.clip(out / Q["range"], -1, 1)).round().astype(np.uint8).reshape(5 * s, s, 3)).save(os.path.join(dest, name)); print("저장", os.path.join(dest, name), "한도를 넘은 자리 %.2f%%" % (over * 100))


if __name__ == "__main__": main(*sys.argv[1:7], neck="--neck" in sys.argv, hair="--hair" in sys.argv)
