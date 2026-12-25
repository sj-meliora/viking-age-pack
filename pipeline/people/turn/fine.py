#!/usr/bin/env python3
"""입처럼 좁은 자리의 색을 정면 사진에 텍스처의 화소마다 맞춘다. ingame.py는 화소를 묶어 넓게 고쳐서, 두 입술이 맞닿는 가는 선이 남는다.

실행: python3 pipeline/people/turn/fine.py <설정.json> <머리 폴더> <glb 폴더> <게임 그림 폴더> <결과 fine.npz> [--measure]   (ingame.py와 같은 때)

게임이 그린 정면 그림에서 텍스처의 화소가 찍힌 자리를 찾고, 같은 화소가 사진에서 찍힌 자리의 색과 견준 배율을 쌓는다. export.py의 tone이 곱한다.
turn.fine: scene, shot(견줄 그림), box(텍스처의 자리 [왼, 위, 오른, 아래]의 목록), fade(가장자리를 잇는 폭. box와 같은 차례로 넷을 나눌 수 있다),
facing([볼의 살이 카메라를 향하는 정도의 처음과 끝, 가운데에서 이 거리(mm)까지는 늘 맞춘다]. 스치듯 보이는 볼의 가장자리는 사진의 그늘이 텍스처에 찍힌다), soft(번지는 폭), step, limit([어둡게, 밝게, 색조], 2의 거듭제곱), white(사진에서 눈이 열린 자리(turn.lids.open)를 이만큼(화소) 넓혀서 뺀다. 눈꺼풀이 조금 어긋난 자리에 흰자의 색이 묻지 않게),
side(비스듬한 장면에도 맞추는 자리의 목록: shot, frame(영상의 장), box, fade, facing(그 카메라를 향하는 정도), front(정면을 이만큼 향하면 뺀다), wide(이 폭보다 넓은 밝기의 차이는 두고 가는 결만 맞춘다), limit. 인물의 왼쪽만 재고, 오른쪽은 좌우로 짝이 되는 자리에 flip만큼 옮긴다)
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [os.path.dirname(HERE), HERE]
import common
import conf
import ingame
import preview
from paint import texels

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
lin = lambda a: np.where(a <= 0.04045, a / 12.92, ((np.maximum(a, 0) + 0.055) / 1.055) ** 2.4)


def front(o, P, T, s, a, w, X):
    """텍스처의 화소마다 정면 사진을 믿는 몫. 얼굴의 가운데는 1, 볼의 가장자리는 카메라를 향한 만큼."""
    if "facing" not in o: return 1.0
    f = np.cross(P[T[s][:, 1]] - P[T[s][:, 0]], P[T[s][:, 2]] - P[T[s][:, 0]]); N = np.zeros(P.shape)
    for k in range(3): np.add.at(N, T[s][:, k], f)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9); y = np.abs((N[T[s][np.maximum(a, 0)]] * w[..., None]).sum(2)[..., 1]); lo, hi, r = o["facing"]
    g = np.clip((y - lo) / (hi - lo), 0, 1); c = np.clip((r + 8 - np.abs(X[..., 0] - o.get("middle", 4.4))) / 8, 0, 1); return nd.gaussian_filter(np.maximum(g * g * (3 - 2 * g), c) * (a >= 0), 3)


def normals(P, F):
    f = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]); N = np.zeros(P.shape)
    for k in range(3): np.add.at(N, F[:, k], f)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)


def side(o, j, P, F, tid, w, glb, z, W, cams, out):
    """비스듬한 장면에서 가는 결의 배율: 네모 안의 텍셀마다 (배율, 믿는 몫)."""
    x0, y0, x1, y1 = o["box"]; b = np.s_[y0:y1, x0:x1]; a, wA, g, wG = tid[b], w[b], glb[0][b], glb[1][b]; q = glb[2]; ok = (a >= 0) & (g >= 0); X = (P[F[np.maximum(a, 0)]] * wA[..., None]).sum(2); G = (W[q["t"][np.maximum(g, 0)]] * wG[..., None]).sum(2); N = (normals(P, F)[F[np.maximum(a, 0)]] * wA[..., None]).sum(2)
    turn = lambda i: np.abs((N @ common.rot(*cams[i][:3]).T)[..., 1]); st = lambda v, lo, hi: (lambda t: t * t * (3 - 2 * t))(np.clip((v - lo) / (hi - lo), 0, 1)); ok &= X[..., 0] > 0
    ph = common.frame(os.path.join(out, "f"), o["frame"]).astype("f4") / 255; V = common.proj(X.reshape(-1, 3), cams[o["frame"]])[:, :2].reshape(X.shape[:2] + (2,)); s = lambda im, p, d: np.stack([nd.map_coordinates(im[..., k], [p[..., 1] - d, p[..., 0] - d], order=1) for k in range(3)], -1); im = np.asarray(Image.open(z.png).convert("RGB")).astype("f4") / 255
    r = np.log2((lin(s(ph, V, .5)) + .004) / (lin(s(im, G, .5)) + .004)); m = ok.astype(float); blur = lambda v, k: np.stack([nd.gaussian_filter(v[..., c] * m, k) for c in range(3)], -1) / np.maximum(nd.gaussian_filter(m, k), 1e-3)[..., None]; r = (blur(r, o.get("soft", .9)) - blur(r, o["wide"])) * m[..., None]
    print("비스듬한 자리 %d: 화소 %d, 가는 결의 차이 %.2f (2의 거듭제곱)" % (j, ok.sum(), np.abs(r[ok]).mean())); return r, st(turn(o["frame"]), *o["facing"]) * (1 - st(turn(0), *o["front"])) * m


def main():
    cfg = conf.load(sys.argv[1]); head, gdir, shots, dst = sys.argv[2:6]; o = cfg["turn"]["fine"]; M = np.array(cfg["ribbon"]["head"]["photo2frame"], float); cam = np.load(os.environ["CAM"])["P"][0]; n = cfg["atlas"]["skin"]["size"]
    P, _, T, UV, K, _ = preview.load(cfg, head); P = P * 1e3; glb = [f for f in os.listdir(gdir) if f.endswith("-day.glb")][0]; pr, names, inv = ingame.read_glb(os.path.join(gdir, glb)); q = pr["skin"]; gl = common.GL(n, n, 1); s = np.nonzero(K == 0)[0]; ta, wa = texels(gl, UV[s], n); tg, wg = texels(gl, q["uv"][q["t"]], n)
    png = os.path.join(shots, "%s-%s.png" % (o["scene"], o["shot"])); z = ingame.Shot(png); W = z.project(z.pose(names, inv, q)); im = np.asarray(Image.open(png).convert("RGB")).astype("f4") / 255; ph = np.asarray(Image.open(os.path.join(ROOT, cfg["ribbon"]["photo"])).convert("RGB")).astype("f4") / 255; ph = np.stack([nd.gaussian_filter(ph[..., k], o.get("photo_soft", 1.2)) for k in range(3)], -1)
    old = np.load(dst) if os.path.exists(dst) else {}; res = {}
    for i, (x0, y0, x1, y1) in enumerate(o["box"]):
        b = np.s_[y0:y1, x0:x1]; a, wA, g, wG = ta[b], wa[b], tg[b], wg[b]; ok = (a >= 0) & (g >= 0); X = (P[T[s][np.maximum(a, 0)]] * wA[..., None]).sum(2); G = (W[q["t"][np.maximum(g, 0)]] * wG[..., None]).sum(2); V = (common.proj(X.reshape(-1, 3), cam)[:, :2] - M[:, 2]) @ np.linalg.inv(M[:, :2]).T; V = V.reshape(X.shape[:2] + (2,))
        A = np.stack([nd.map_coordinates(im[..., k], [G[..., 1] - .5, G[..., 0] - .5], order=1) for k in range(3)], -1); C = np.stack([nd.map_coordinates(ph[..., k], [V[..., 1], V[..., 0]], order=1) for k in range(3)], -1)
        la, lc = (ingame.lab(lin(np.clip(v, 0, 1))) for v in (A, C)); e = np.linalg.norm(la - lc, axis=-1)[ok]; print("자리 %d: 화소 %d, 색 차이(ΔE) 중앙 %.1f, 90%% %.1f, 가장 밝게 어긋난 1%% %.1f" % (i, ok.sum(), np.median(e), np.percentile(e, 90), np.percentile((la - lc)[..., 0][ok], 99)))
        if "white" in o:
            eyes = Image.new("L", ph.shape[1::-1]); [ImageDraw.Draw(eyes).polygon([tuple(v) for v in c], fill=255) for c in cfg["turn"]["lids"]["open"].values()]; eyes = nd.binary_dilation(np.asarray(eyes) > 0, iterations=o["white"]); ok = ok & (nd.map_coordinates(eyes.astype("f4"), [V[..., 1], V[..., 0]], order=1) < .1)
        r = np.log2((lin(C) + .004) / (lin(A) + .004)); m = r.mean(-1, keepdims=True); r = (m + (r - m)) * ok[..., None]; w = np.maximum(nd.gaussian_filter(ok.astype(float), o["soft"]), 1e-3)[..., None]; r = np.stack([nd.gaussian_filter(r[..., k], o["soft"]) for k in range(3)], -1) / w
        k0 = old["k%d" % i] if "k%d" % i in old else np.zeros(r.shape, "f4"); k = k0 + o["step"] * r; m = np.clip(k.mean(-1, keepdims=True), -o["limit"][0], o["limit"][1]); k = m + np.clip(k - k.mean(-1, keepdims=True), -o["limit"][2], o["limit"][2]); h, v = r.shape[:2]; yy, xx = np.mgrid[:h, :v]; fa = o["fade"] if isinstance(o["fade"], list) else [o["fade"]] * 4; f = np.clip(np.minimum(xx / fa[0], (v - 1 - xx) / fa[2]), 0, 1) * np.clip(np.minimum(yy / fa[1], (h - 1 - yy) / fa[3]), 0, 1); f = f * f * (3 - 2 * f) * front(o, P, T, s, a, wA, X); res["k%d" % i] = (k * (f * f * (3 - 2 * f))[..., None] * nd.gaussian_filter(ok.astype(float), 1)[..., None]).astype("f4")
    cams = np.load(os.environ["CAM"])["P"]
    for j, v in enumerate(o.get("side", [])):
        if not os.path.exists(os.path.join(shots, "%s-%s.png" % (o["scene"], v["shot"]))): continue
        png = os.path.join(shots, "%s-%s.png" % (o["scene"], v["shot"])); z = ingame.Shot(png); z.png = png; r, w = side(v, j, P, T[s], ta, wa, (tg, wg, q), z, z.project(z.pose(names, inv, q)), cams, os.environ["BENCH"]); h_, w_ = r.shape[:2]; yy, xx = np.mgrid[:h_, :w_]; f = np.clip(np.minimum(np.minimum(xx, w_ - 1 - xx), np.minimum(yy, h_ - 1 - yy)) / v["fade"], 0, 1)
        k = (old["s%d" % j] if "s%d" % j in old else np.zeros(r.shape, "f4")) + o["step"] * r * (w * f)[..., None]; m = np.clip(k.mean(-1, keepdims=True), -v["limit"][0], v["limit"][1]); res["s%d" % j] = (m + np.clip(k - k.mean(-1, keepdims=True), -v["limit"][2], v["limit"][2])).astype("f4")
    if "--measure" not in sys.argv: np.savez_compressed(dst, **res)


if __name__ == "__main__":
    main()
