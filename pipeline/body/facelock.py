"""facelock.py: 승인된 얼굴을 잠근다. 허락한 자리 밖에서 얼굴이 바뀐 판이면 멈춘다

    python3 pipeline/body/facelock.py <설정.json> <승인된 폴더> <새 폴더> [나갈 그림.png]
    python3 pipeline/body/facelock.py --mend <설정.json> <승인된 폴더> <새 폴더>
    python3 pipeline/body/facelock.py --shots <설정.json> <새 glb> <승인된 판을 찍은 폴더> <새 판을 찍은 폴더> <나갈 그림.png> <보기> ...

한 곳을 고치는 스크립트가 다른 곳까지 건드려서, 맞춰 놓은 얼굴이 여러 번 뭉개졌다(사용자, 12-31: "왜 기껏 잡아놓은 얼굴이 뭉개지는거냐 또"). 그래서 얼굴에 관한 것을 모두 견준다.
  - 얼굴의 메시(재질 skin과 lash의 점, 법선, 텍스처의 자리, 가중치): 하나라도 다르면 멈춘다.
  - 살 텍스처(윤기의 칸까지)와 살의 각도별 빛 지도: 얼굴의 메시가 쓰는 화소 가운데 허락한 자리 밖이 바뀌었으면 멈춘다.
--mend: 새 폴더의 텍스처와 빛 지도에서, 허락한 자리 밖의 얼굴을 승인된 화소로 되돌려 저장한다. 여러 번 고치는 동안 가장자리로 조금씩 번진 것을 없앤다. 메시가 바뀌었으면 되돌리지 않고 멈춘다.
--shots: 눈높이에서 찍은 두 그림(cams/lady.json이나 lady-under.json의 s90 등)의 얼굴을 화소마다 견준다. 파일에서는 허락한 자리만 바뀌었어도 눈높이의 화면이 달라질 수 있기 때문이다(턱 밑을 고르다가 턱선이 밝아졌다). 얼굴에서 pixel(255단계)보다 다른 화소의 비율이 share를 넘으면 멈춘다. 허락한 귀의 자리는 뺀다.
설정 face_lock.allow: {"under_chin": true} 턱의 밑면(under_chin.roof와 flat), {"ear_right": true} 오른쪽 귀(ear_copy의 자리). edge는 허락한 자리의 가장자리로 보는 폭(m). 값은 Claude가 정했다(12-31)
"""
import os, sys
import cv2, numpy as np
from PIL import Image
from scipy import ndimage as nd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, bodypaint as BP, bodyscore as B, underchin as U


def parts(folder):
    gl = J.Glb(folder + "/lady-swim.glb"); o = {}
    for m in gl.g["meshes"]:
        for q in m["primitives"]:
            n = gl.g["materials"][q["material"]]["name"]
            if n in ("skin", "lash"): o[n] = dict({k: J.HD.accessor(gl.g, gl.b, i) for k, i in q["attributes"].items()}, tri=J.HD.accessor(gl.g, gl.b, q["indices"]).reshape(-1, 3).astype(int))
    return o


def main(cfg_path, old, new, out=None, mend=False):
    c = C.config(cfg_path); L = c["face_lock"]; A, E = parts(old), parts(new); bad = []
    for n in A:
        for k in A[n]:
            if A[n][k].shape != E[n][k].shape or np.abs(A[n][k].astype(float) - E[n][k].astype(float)).max() > 1e-5: bad.append("메시 %s의 %s" % (n, k))
    s = A["skin"]; uv = s["TEXCOORD_0"].astype(float); P0, N0 = s["POSITION"].astype(float), s["NORMAL"].astype(float); show = None
    for f, layers in (("lady-skin.png", 1), ("lady-turn-skin.png", 0)):
        a, b = [np.asarray(Image.open(d + "/" + f)).astype(int) for d in (old, new)]
        if a.shape != b.shape: bad.append("%s의 칸 %s → %s" % (f, a.shape, b.shape)); continue
        n = a.shape[1]; k = len(a) // n; d = np.abs(a - b).reshape(k, n, n, -1).max(3); (r, q), t, w = BP.texels(uv, s["tri"], n); t = s["tri"][t]; P = (P0[t] * w[..., None]).sum(1); nn = (N0[t] * w[..., None]).sum(1); nn /= np.linalg.norm(nn, axis=1, keepdims=True); ok = np.zeros(len(P), bool)
        if L["allow"].get("under_chin"): o = c["under_chin"]; ok |= (U.below(P, o, L["edge"]) > 0) & (U.facing(P, nn, o) > L["down"])
        if L["allow"].get("ear_right"): (cx, cy), rr = c["ear_copy"]["uv"], c["ear_copy"]["r"][1] + 8; ok |= np.hypot(q - cx * n / 2048, r - cy * n / 2048) < rr * n / 2048 + 1
        hit = d[:, r, q] > L["least"]; wrong = hit & ~ok; print("%s: 바뀐 화소 %d개, 그 가운데 허락한 자리 밖 %d개(가장 크게 %d/255)" % (f, hit.any(0).sum(), wrong.any(0).sum(), d[:, r, q][wrong].max(initial=0)))
        if mend and wrong.any():
            raw = np.asarray(Image.open(new + "/" + f)).copy(); was = np.asarray(Image.open(old + "/" + f)); w = wrong.any(0)
            for i in range(k): raw[i * n + r[w], q[w]] = was[i * n + r[w], q[w]]
            Image.fromarray(raw).save(new + "/" + f); print("%s: 허락한 자리 밖 %d화소를 승인된 값으로 되돌림" % (f, w.sum()))
        elif wrong.any(0).sum() > L.get("few", 0): bad.append("%s의 허락하지 않은 화소 %d개" % (f, wrong.any(0).sum()))
        if out and layers: show = b[..., :3].astype(np.uint8).copy(); show[r[hit.any(0)], q[hit.any(0)]] = (60, 200, 90); show[r[wrong.any(0)], q[wrong.any(0)]] = (230, 40, 40)
    if out and show is not None: Image.fromarray(show).resize((1024, 1024)).save(out)
    if bad: sys.exit("얼굴이 바뀌었다. 이 판은 쓰지 않는다: " + ", ".join(bad))
    print("얼굴은 허락한 자리(%s) 밖에서 바뀌지 않았다" % ", ".join(k for k, v in L["allow"].items() if v))


def shots(cfg_path, glb, old, new, out, *views):
    c = C.config(cfg_path); L = c["face_lock"]; gl = J.Glb(glb); q = next(q for m in gl.g["meshes"] for q in m["primitives"] if gl.g["materials"][q["material"]]["name"] == "skin"); uv = J.HD.accessor(gl.g, gl.b, q["attributes"]["TEXCOORD_0"]).astype(float) * 2048; skin = next(p for p in gl.prims if p["name"] == "skin"); t = skin["tri"]; bad, tiles = [], []
    (cx, cy), rr = c["ear_copy"]["uv"], c["ear_copy"]["r"][1] + 8; ear = t[(np.hypot(uv[t, 0] - cx, uv[t, 1] - cy) < rr).any(1)]
    for v in views:
        G = B.Game(gl, "%s/noon-%s.png" % (new, v)); a = np.asarray(Image.open("%s/noon-%s.png" % (old, v)).convert("RGB")).astype(float); m = np.zeros(G.real.shape, np.uint8); p = G.project(G.X["skin"])[0]
        if L["allow"].get("ear_right"): cv2.fillPoly(m, [np.round(x).astype(np.int32) for x in p[ear]], 1)
        face = nd.binary_erosion(np.isin(G.real, (99, 101)), iterations=3) & ~nd.binary_dilation(m > 0, iterations=4); d = np.abs(np.stack([nd.gaussian_filter(G.im[..., k].astype(float) - a[..., k], 1.5) for k in range(3)], -1)).max(-1); share = (d[face] > L["pixel"]).mean(); n = "%s: 얼굴의 화소 %d개, 평균 차이 %.2f, %d보다 다른 화소 %.2f%%, 가장 크게 %.0f" % (v, face.sum(), d[face].mean(), L["pixel"], share * 100, d[face].max()); print(n)
        if share > L["share"]: bad.append(v)
        y, x = np.nonzero(face); b = (max(0, x.min() - 20), max(0, y.min() - 20), min(G.w, x.max() + 20), min(G.h, y.max() + 20)); g = G.im.copy(); w = face & (d > L["pixel"]); g[w] = (230, 40, 40); tiles.append(np.hstack([np.asarray(Image.fromarray(i).crop(b).resize((420, 420), Image.LANCZOS)) for i in (a.astype(np.uint8), G.im, g)]))
    Image.fromarray(np.vstack(tiles)).save(out)
    if bad: sys.exit("눈높이에서 본 얼굴이 바뀌었다. 이 판은 쓰지 않는다: " + ", ".join(bad))
    print("눈높이에서 본 얼굴은 바뀌지 않았다")


if __name__ == "__main__": shots(*sys.argv[2:]) if sys.argv[1] == "--shots" else main(*sys.argv[2:5], mend=True) if sys.argv[1] == "--mend" else main(*sys.argv[1:5])
