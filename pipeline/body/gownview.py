"""gownview.py: 무늬를 입힌 드레스를 원본 그림 세 장과 같은 T 자세, 같은 방향에서 그려 나란히 놓는다(게임에 넣기 전의 빠른 확인)

    python3 pipeline/body/gownview.py <설정.json> <드레스 npz> <gowntex 폴더> <몸 glb> <나갈 그림.jpg> [down: 팔 내린 자세를 네 방향에서]
"""
import json, os, sys
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import judge as J
from gown import normals
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); lin = lambda c: np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4); srgb = lambda c: np.where(c <= .0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - .055)


def draw(parts, yaw, size, mm, mid, light=(-.35, .55, .75)):
    """parts [(V, T, N, UV, 그림(선형) 또는 색, 올록볼록 그림)]. 평행으로 본다. size 화소, mm 화소의 크기, mid 그림의 가운데(x, y)"""
    a = np.radians(yaw); R = np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]]); w, h = size; ids = np.full((h, w), -1, np.int32); S, Z, K, base = [], [], [], 0; A = []
    for k, (V, T, N, UV, img, nm) in enumerate(parts): q = V @ R.T; p = np.stack([(q[:, 0] - mid[0]) * 1000 / mm + w / 2, h / 2 - (q[:, 1] - mid[1]) * 1000 / mm], 1); S.append(p[T]); Z.append(q[T][:, :, 2].mean(1)); K += [(k, i) for i in range(len(T))]; A.append((q, N @ R.T))
    S, Z, K = np.concatenate(S), np.concatenate(Z), np.array(K)
    for i in Z.argsort(): cv2.fillConvexPoly(ids, np.round(S[i] * 16).astype(np.int32), int(i), cv2.LINE_8, 4)
    out = np.ones((h, w, 3)); r, c = np.nonzero(ids >= 0); i = ids[r, c]; P = S[i]; q = np.stack([c, r], 1).astype(float); x = lambda u, v: u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]; ar = x(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]); ar = np.where(np.abs(ar) < 1e-9, 1e-9, ar); w1, w2 = x(q - P[:, 0], P[:, 2] - P[:, 0]) / ar, x(P[:, 1] - P[:, 0], q - P[:, 0]) / ar; W = np.clip(np.stack([1 - w1 - w2, w1, w2], 1), 0, 1); W /= W.sum(1, keepdims=True); L = np.array(light) / np.linalg.norm(light)
    for k, (V, T, N, UV, img, nm) in enumerate(parts):
        g = K[i, 0] == k; t = T[K[i[g], 1]]; n = np.einsum("nk,nkc->nc", W[g], A[k][1][t]); n *= np.where(n[:, 2:] < 0, -1, 1)
        if img.ndim == 1: col = np.tile(img, (len(t), 1))
        else:
            uv = np.einsum("nk,nkc->nc", W[g], UV[t]); s = img.shape[0]; e_ = -len(uv) % 1024; X_ = np.pad(uv * s - .5, ((0, e_), (0, 0))).astype(np.float32).reshape(-1, 1024, 2); f = lambda I: cv2.remap(I.astype(np.float32), X_[..., 0], X_[..., 1], cv2.INTER_LINEAR).reshape(-1, I.shape[2])[:len(uv)]; col = f(img); b = f(nm) * 2 - 1; q3, u3 = A[k][0][t], UV[t]; e1, e2, d1, d2 = q3[:, 1] - q3[:, 0], q3[:, 2] - q3[:, 0], u3[:, 1] - u3[:, 0], u3[:, 2] - u3[:, 0]; det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]; det = np.where(np.abs(det) < 1e-12, 1e-12, det); tan = (e1 * d2[:, 1:] - e2 * d1[:, 1:]) / det[:, None]; up = -(e2 * d1[:, :1] - e1 * d2[:, :1]) / det[:, None]; no = lambda v: v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9); n = no(no(tan) * b[:, :1] + no(up) * b[:, 1:2] + no(n) * b[:, 2:])
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9); out[r[g], c[g]] = np.clip(col * (.55 + .75 * np.clip(n @ L, 0, 1))[:, None] * 1.25, 0, 1)
    return Image.fromarray((srgb(out) * 255).astype(np.uint8))


def main(cfg, gown, folder, glb, out, mode="t"):
    z = np.load(gown); M = np.load(folder + "/mesh.npz"); g = J.Glb(glb); q = next(p for p in g.prims if p["name"] == "limb"); im = lin(np.asarray(Image.open(folder + "/lady-cloth.png").convert("RGB")) / 255.); nm = np.asarray(Image.open(folder + "/lady-cloth-n.png").convert("RGB")) / 255.; t = mode == "t"; B = z["body_t"] if t else q["pos"].astype(float); V = M["P"] if t else M["V"]; skin = lin(np.array([214, 170, 146]) / 255.); parts = [(B, q["tri"], normals(B, q["tri"]), None, skin, None), (V, M["T"], M["N"] if not t else normals(V, M["T"]), M["UV"], im, nm)]
    if not t: parts += [(p["pos"].astype(float), p["tri"], normals(p["pos"].astype(float), p["tri"]), None, skin if p["name"] == "skin" else lin(np.array([150, 112, 70]) / 255.), None) for p in g.prims if p["name"] in ("skin", "hair")]
    row = []
    if t:
        for f, yaw in (("lady-gown-t", 0), ("lady-gown-t-left", 90), ("lady-gown-t-back", 180)):
            p = ROOT + "/inputs/people/%s.png" % f; h = 1100; a = draw(parts, yaw, (int(h * 1.02) if yaw != 90 else 560, h), 1.42, (0, .73))
            if os.path.exists(p): b = Image.open(p).convert("RGB"); s = h * 1.42 / 1.0205 / b.height; b = b.resize((int(b.width * h / b.height), h), Image.LANCZOS); x = b.width // 2; b = b.crop((x - a.width // 2, 0, x - a.width // 2 + a.width, h)); row += [b]
            row += [a]
    else: row = [draw(parts, y, (760, 1240), 1.42, (0, .86)) for y in (0, 40, 90, 180)]
    o = Image.new("RGB", (sum(r.width + 8 for r in row), row[0].height), "white"); x = 0
    for r in row: o.paste(r, (x, 0)); x += r.width + 8
    o.save(out, quality=92); print(o.size)


if __name__ == "__main__": main(*sys.argv[1:7])
