"""jawlines.py: 턱에 생긴 줄만 채점한다. 기준점(0점)은 0.1.242, 100점은 원본 영상의 턱이다. 줄이 아닌 것이 바뀌면 점수와 상관없이 불합격이다

    python3 pipeline/body/jawlines.py <설정.json> <모델 폴더(기준)> <저장 폴더> <이름=모델 폴더=찍은 폴더,찍은 폴더,...> ...

첫 번째 이름이 기준점이다. 사용자가 01-01에 만들라고 했다("다른건 건드리지 말고 저 얼굴 턱 줄만 없애는 채점 만들어서 정기 점검까지 최대한 올려. 기준점은 242야").
줄의 세기: 그림을 1 mm에 2화소로 맞추고, 넓은 명암(broad mm)을 뺀 뒤에, 한 방향으로 이어지는 명암의 변화(구조 텐서의 두 고유값의 차이)를 잰다. 방향이 없는 고운 살결은 세지 않고, 가는 줄과 각진 경계는 센다. 맞닿은 선에서 band mm 안(목 쪽은 neck mm 안)을 잰다.
원본: 얼굴 채점(facescore.py)과 같은 카메라로 찍은 그림(fd)에서, 같은 자리의 영상을 같은 방법으로 잰다. 원본의 살에도 고운 주름과 솜털이 있으므로, 원본의 세기의 80%째 값까지는 줄로 치지 않는다.
줄의 양: 그 값을 넘는 세기를 띠의 넓이로 평균한 것. 점수 = 100 x (1 - 이 판의 줄의 양 / 기준의 줄의 양). 그래서 0.1.242가 0점이고, 줄이 원본의 살결만큼만 남으면 100점이다. 새 줄이 생기면 0점 아래로도 내려간다.
합격의 조건: 턱의 띠에서 넓은 명암의 차이(ΔE, broad mm로 편 것)의 평균이 shade 이하, 띠 밖의 얼굴과 목의 차이의 평균이 rest 이하, 턱의 띠 밖에서 바뀐 살 텍스처의 화소가 0개, 기준에 없던 줄의 세기(귀 둘레와 목까지 맞닿은 선에서 45 mm 안의 살 전체)의 최댓값이 born 이하.
설정 jaw_lines: band, neck, broad, sharp 줄을 재는 가장 고운 폭(mm), inset 머리카락과 귀와 윤곽에서 떨어질 거리(mm), graze 카메라를 보는 정도의 아래 끝(비스듬히 돌아간 턱선의 가는 줄도 잰다), step 앞뒤로 겹친 윤곽으로 볼 깊이의 차이(m. 귀 밑의 턱선은 목과 8~12 mm 떨어져 있고, 거기에 생긴 가는 줄도 잰다), run 줄로 볼 길이(mm), shade, rest. 값은 Claude가 정했다
"""
import hashlib, json, os, sys
import multiprocessing as mp
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C, judge as J, bodyscore as B, bodypaint as BP
from chinseam import part

PX = 2.                                                                                           # 1 mm의 화소


def seam(gl):
    """묶은 자세에서 얼굴의 살이 목과 맞닿은 점들(m)"""
    (_, s, T), (_, l, U) = part(gl, "skin"), part(gl, "limb"); f = lambda P, T, n: (lambda t: np.einsum("wk,tkc->twc", np.array([(i, j, n - i - j) for i in range(n + 1) for j in range(n + 1 - i)]) / n, P[t]).reshape(-1, 3))(T[(P[T][:, :, 1].min(1) < 1.56) & (P[T][:, :, 1].max(1) > 1.36) & (np.abs(P[T][:, :, 0]).max(1) < .13)])
    X, Y = f(s["POSITION"].astype(float), T, 6), f(l["POSITION"].astype(float), U, 10); e = cKDTree(Y).query(X)[0]; return X[(e < .0015) & (X[:, 1] < 1.515) & (X[:, 2] > -.01)]


def lay(gl, S, png, cache):
    """찍은 그림 한 장의 지도: 부위(1 얼굴, 2 목과 몸), 맞닿은 선에서의 거리(mm), 화면의 배율(화소/mm), 겉면이 카메라를 보는 정도, 깊이, 묶은 자세의 자리"""
    d = json.load(open(png[:-4] + ".json")); key = os.path.join(cache, hashlib.md5((json.dumps(d["camera"]) + str(d["fov"]) + json.dumps(d["bones"], sort_keys=True)[:4000] + str(len(gl.prims[0]["pos"]))).encode()).hexdigest() + ".npz")
    if os.path.exists(key): z = np.load(key); return {k: z[k] for k in z.files}
    h, w = np.asarray(Image.open(png)).shape[:2]; full = lambda r: np.vstack([np.array(r).reshape(3, 4), [0, 0, 0, 1]]); nm = lambda n: n.replace(".", "_") if n.replace(".", "_") in d["bones"] else n; c = np.array(d["camera"]).reshape(3, 4); f = h / 2 / np.tan(np.radians(d["fov"]) / 2); W = np.stack([full(d["bones"][nm(n)]) if nm(n) in d["bones"] else np.eye(4) for n in gl.jname]) @ gl.ibm
    A = []
    for p in gl.prims:
        k = {"skin": 1, "limb": 2, "hair": 3, "strand": 3}.get(p["name"], 4); X = np.einsum("nk,nkij,nj->ni", p["w"] / p["w"].sum(1, keepdims=True), W[p["j"]], np.c_[p["pos"], np.ones(len(p["pos"]))])[:, :3]; q = (X - c[:, 3]) @ c[:, :3]; z = -q[:, 2]; uv = np.stack([w / 2 + f * q[:, 0] / z, h / 2 - f * q[:, 1] / z], 1); t = p["tri"]; fn = np.cross(q[t[:, 1]] - q[t[:, 0]], q[t[:, 2]] - q[t[:, 0]]); vk = np.unique(np.round(p["pos"] * 1e4).astype(int), axis=0, return_inverse=True)[1].ravel(); vn = np.zeros((vk.max() + 1, 3)); [np.add.at(vn, vk[t[:, i]], fn) for i in range(3)]; vn /= np.linalg.norm(vn, axis=1, keepdims=True) + 1e-12
        A.append((uv[t], z[t], p["pos"].astype(float)[t], vn[vk[t]], np.full(len(t), k)))
    uv, z, P, N, k = [np.concatenate([a[i] for a in A]) for i in range(5)]; ok = (uv[..., 0].max(1) > 0) & (uv[..., 0].min(1) < w) & (uv[..., 1].max(1) > 0) & (uv[..., 1].min(1) < h) & (z.min(1) > .05); o = np.argsort(-z.mean(1)); o = o[ok[o]]; top = np.full((h, w), -1, np.int32); fx = np.round(uv * 16).astype(np.int32)
    for i in o: cv2.fillConvexPoly(top, fx[i], int(i), cv2.LINE_8, 4)
    r, q = np.nonzero(top >= 0); i = top[r, q]; a, b, e = uv[i, 0], uv[i, 1], uv[i, 2]; x = lambda u, v: u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]; s = np.stack([q, r], 1).astype(float); D = x(b - a, e - a); D = np.where(np.abs(D) < 1e-6, 1e-6, D); w1, w2 = x(s - a, e - a) / D, x(b - a, s - a) / D; bc = np.clip(np.stack([1 - w1 - w2, w1, w2], 1), 0, 1); bc /= bc.sum(1, keepdims=True)
    who = np.zeros((h, w), np.uint8); who[r, q] = k[i]; Z = np.full((h, w), 1e3, np.float32); Z[r, q] = (z[i] * bc).sum(1); face = np.zeros((h, w), np.float32); n = (N[i] * bc[..., None]).sum(1); v = np.stack([(q - w / 2) / f, -(r - h / 2) / f, -np.ones(len(r))], 1); face[r, q] = -(n * v).sum(1) / (np.linalg.norm(n, axis=1) * np.linalg.norm(v, axis=1) + 1e-9)
    at = np.zeros((h, w, 3), np.float32); at[r, q] = (P[i] * bc[..., None]).sum(1); far = np.full((h, w), 99., np.float32); m = (who == 1) | (who == 2); m &= (at[..., 1] > 1.36) & (at[..., 1] < 1.6); far[m] = cKDTree(S).query(at[m], distance_upper_bound=.06, workers=-1)[0] * 1000; far = np.minimum(far, 99); mm = f / np.where(who == 1, Z, 1e3).min() / 1000 if (who == 1).any() else f / 1000
    out = dict(who=who, far=far, mm=np.float32(mm), face=face, z=Z, at=at); np.savez_compressed(key, **out); return out


def mask(m, o, ear):
    """줄을 잴 자리: 맞닿은 선의 둘레에서, 카메라를 보고 있고, 앞뒤로 겹친 윤곽(턱이 목을 가리는 선)과 머리카락, 귀, 어깨끈에서 떨어진 살"""
    s = PX / float(m["mm"]); g = lambda a, i=cv2.INTER_NEAREST: cv2.resize(a, None, fx=s, fy=s, interpolation=i); who, far, face, z, at = g(m["who"]), g(m["far"]), g(m["face"]), g(m["z"]), g(m["at"]); flesh = (who == 1) | (who == 2); step = np.abs(nd.maximum_filter(z, 3) - nd.minimum_filter(z, 3)) > o["step"]; ok = flesh & ~step & (at[..., 1] < 1.535) & (at[..., 2] > np.where(who == 1, 0, .012)) & (face > o["graze"])
    e = np.min([np.linalg.norm(at - np.array(a) / 1000, axis=-1) for a in ear], 0) < .034; ok &= ~e; inside = nd.distance_transform_edt(np.pad(ok, 1))[1:-1, 1:-1] > o["inset"] * PX; return inside & (far < np.where(who == 1, o["band"], o["neck"])), ok & (far < o["band"] + 3 * o["broad"]), flesh & ~step & ~(far < o["band"] + 4) & (face > .2) & (who == 1), s


def around(m, o, s):
    """새로 생긴 줄을 찾을 자리: 귀 둘레와 목까지, 맞닿은 선에서 45 mm 안의 살 전체. 윤곽의 0.5 mm 안은 배경이 섞여서 읽지 않고, 1.5 mm 안은 세지 않는다"""
    g = lambda a: cv2.resize(a, None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST); who, z = g(m["who"]), g(m["z"]); f = ((who == 1) | (who == 2)) & ~(nd.maximum_filter(z, 3) - nd.minimum_filter(z, 3) > o["step"]); d = nd.distance_transform_edt(f) / PX; near = (g(m["far"]) < 45) & (g(m["face"]) > o["graze"]); return near & (d > .5), near & (d > 1.5)


def lines(im, use, o):
    """줄의 세기의 지도와 넓은 명암. 살이 아닌 화소(머리카락, 귀, 배경, 어깨끈)는 셈에서 빼서, 그 경계가 줄로 보이지 않게 한다"""
    L = B.lab(B.lin(im / 255.)); u = use.astype(np.float64); f = lambda a, mm: cv2.GaussianBlur(a, (0, 0), mm * PX); g = lambda a, mm: f(a * u[..., None], mm) / np.maximum(f(u, mm), 1e-3)[..., None]; wide = g(L, o["broad"]); D = np.where(use[..., None], L, wide); D = f(D, o["sharp"]) - wide; ok = use; e = np.zeros(ok.shape)
    for i, w in enumerate((1, .7, .7)):
        gy, gx = np.gradient(D[..., i]); a, b, c = (f(v, o["run"] / 2) for v in (gx * gx, gy * gy, gx * gy)); e += w * w * np.sqrt((a - b) ** 2 + 4 * c * c)
    return np.sqrt(e) * PX, wide                                                                   # 1 mm에 바뀌는 밝기(L*)


def level(v): return float(np.percentile(v, 80))


KEEP = {}


def ready(base, o, ear, maps): cv2.setNumThreads(1); gl = J.Glb(os.path.join(base, "lady-swim.glb")); KEEP.update(gl=gl, S=seam(gl), o=o, ear=ear, maps=maps)


def one(a):
    """그림 한 장: 그림, 줄의 지도, 잰 자리, 넓은 명암, 턱 밖의 얼굴"""
    n, k, f, base = a; o = KEEP["o"]; m = lay(KEEP["gl"], KEEP["S"], base, KEEP["maps"]); ok, use, rest, s = mask(m, o, KEEP["ear"])
    if ok.sum() < 1500: return n, k, None
    im = cv2.resize(np.asarray(Image.open(f).convert("RGB")), None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR); e, wide = lines(im, use, o); take, all_ = around(m, o, s); a_ = lines(im, take, o)[0]; return n, k, (im, e.astype(np.float32), ok, wide.astype(np.float32), rest, a_.astype(np.float32), all_)


def main(cfg_path, base, dest, specs):
    cfg = C.config(cfg_path); o = cfg["jaw_lines"]; os.makedirs(os.path.join(dest, "map"), exist_ok=True); gl = J.Glb(os.path.join(base, "lady-swim.glb")); S = seam(gl); ear = [a for a in cfg["ear_rim"]["at"]]; sets = [(n, d, s.split(",")) for n, d, s in (x.split("=") for x in specs)]; rows, pics, made = {}, {}, {}
    shots = [(os.path.basename(a), f) for a in sets[0][2] for f in sorted(os.listdir(a)) if f.endswith(".png") and "warm" not in f and any(k in f for k in o["shots"])]; suffix = lambda a: a[a.rindex("-") + 1:]
    ref = json.load(open(os.path.join(dest, "original.json"))) if os.path.exists(os.path.join(dest, "original.json")) else original(cfg, o, gl, S, ear, sets[0], dest)
    jobs = [(n, suffix(a) + "/" + f[:-4], os.path.join(a, f), os.path.join(sets[0][2][[suffix(x) for x in sets[0][2]].index(suffix(a))], f)) for n, d, folders in sets for a in folders for f in sorted(os.listdir(a)) if any(suffix(b) == suffix(a) and f == g for b, g in shots)]
    with mp.get_context("spawn").Pool(3, ready, (base, o, ear, os.path.join(dest, "map"))) as pool:
        for n, k, x in pool.imap_unordered(one, jobs):
            if x: rows.setdefault(k, {})[n] = dict(line=float(np.maximum(x[1][x[2]] - ref["mean"], 0).mean()), area=int(x[2].sum())); pics[k, n] = x
    head = sets[0][0]; out = {}
    for n, d, _ in sets:
        a = np.asarray(Image.open(os.path.join(sets[0][1], "lady-skin.png"))).astype(int); b = np.asarray(Image.open(os.path.join(d, "lady-skin.png"))).astype(int); bad = 0; e = np.abs(a - b).max(-1) > 1
        if e.any(): q, s, T = part(gl, "skin"); (r, c), t, w = BP.texels(s["TEXCOORD_0"].astype(float), T, len(a)); X = (s["POSITION"].astype(float)[T[t]] * w[..., None]).sum(1); h = e[r, c]; bad = int((cKDTree(S).query(X[h])[0] * 1000 > o["band"]).sum())
        pts, sh, rs, lst, fresh = [], [], [], {}, []
        for k, v in rows.items():
            if n not in v or head not in v: continue
            l0, l1 = v[head]["line"], v[n]["line"]; (i0, _, ok, w0, rest, a0, al), (i1, _, _, w1, _, a1, _) = pics[k, head], pics[k, n]; born = nd.gaussian_filter(np.where(al, a1 - a0, 0).astype(float), PX * .75); fresh.append((float(born.max()), k)); made[k, n] = born; sh.append(np.linalg.norm(w1 - w0, axis=-1)[ok].mean()); f = lambda x: B.lab(B.lin(cv2.GaussianBlur(x, (0, 0), PX) / 255.)); rs.append(np.linalg.norm(f(i1) - f(i0), axis=-1)[rest].mean() if rest.sum() > 100 else 0); pts.append((l0, l1)); lst[k] = [round(float(x), 3) for x in (l0, l1, 100 * (1 - l1 / max(l0, 1e-6)), sh[-1], rs[-1])]
        good = np.mean(sh) <= o["shade"] and np.mean(rs) <= o["rest"] and bad == 0 and max(fresh)[0] <= o["born"]; out[n] = dict(born=round(max(fresh)[0], 2), born_at=max(fresh)[1], score=round(100 * (1 - sum(p[1] for p in pts) / sum(p[0] for p in pts)), 1), shade=round(float(np.mean(sh)), 2), shade_max=round(float(np.max(sh)), 2), rest=round(float(np.mean(rs)), 3), texels_outside=bad, ok=bool(good), shots=lst); print("%-14s 턱의 줄 %5.1f점 | 넓은 명암의 차이 평균 %.2f(가장 큰 그림 %.2f) | 턱 밖의 얼굴 %.3f | 턱 밖에서 바뀐 칸 %d | 새로 생긴 줄 %.2f(%s) | %s" % (n, out[n]["score"], out[n]["shade"], out[n]["shade_max"], out[n]["rest"], bad, out[n]["born"], out[n]["born_at"], "합격" if good else "불합격"))
    json.dump(out, open(os.path.join(dest, "score.json"), "w"), ensure_ascii=False, indent=1); board(pics, rows, [s[0] for s in sets], dest); fresh_board(pics, made, [s[0] for s in sets], head, out, dest)


def original(cfg, o, gl, S, ear, base, dest):
    """원본 영상의 같은 자리에서 줄의 세기를 잰다"""
    import facescore as F
    T, V = F.Tools(), F.Video(cfg, os.environ["FRAMES"]); a = next(x for x in base[2] if x.endswith("-fd")); each = {}; show = []
    for shot, c in json.load(open(os.path.join(a, "cams.json"))).items():
        f = os.path.join(a, "noon-%s.png" % shot)
        if shot == "warm" or not os.path.exists(f): continue
        p = V.P[c["video"]][c["frame"]]; A = V.image(c["video"], c["frame"]); h, w = np.asarray(Image.open(f)).shape[:2]; M = np.array([[1, 0, w / 2 - p[4]], [0, 1, h / 2 - p[5]]], float); im = cv2.warpAffine(A, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE); hair = cv2.warpAffine((T.parts(A) == 1).astype(np.uint8), M, (w, h), flags=cv2.INTER_NEAREST); m = lay(gl, S, f, os.path.join(dest, "map")); ok, use, _, s = mask(m, o, ear); im = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR); hair = cv2.resize(nd.binary_dilation(hair, iterations=6).astype(np.uint8), None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST) > 0; use &= ~hair; ok &= nd.distance_transform_edt(np.pad(use, 1))[1:-1, 1:-1] > o["inset"] * PX
        if ok.sum() < 1200: continue
        e, _ = lines(im, use, o); each["fd/noon-" + shot] = level(e[ok]); show.append((shot, im, e, ok))
    out = dict(each=each, mean=float(np.mean(list(each.values())))); json.dump(out, open(os.path.join(dest, "original.json"), "w"), indent=1); print("원본의 줄의 세기", {k: round(v, 2) for k, v in each.items()}, "평균 %.2f" % out["mean"]); strip([[("원본 " + n, i, e, ok)] for n, i, e, ok in show], os.path.join(dest, "original.png")); return out


def strip(rows, out, size=300):
    """그림과 줄의 지도를 나란히 놓는다"""
    f = ImageFont.truetype("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 15); n = max(len(r) for r in rows); o = Image.new("RGB", (n * (2 * size + 12), len(rows) * (size + 24)), "white"); d = ImageDraw.Draw(o)
    for j, r in enumerate(rows):
        for i, (t, im, e, ok) in enumerate(r):
            y, x = np.nonzero(ok); cy, cx = int(y.mean()), int(x.mean()); q = max(int(max(np.ptp(y), np.ptp(x)) / 2 + 12), 40); P = lambda a: Image.fromarray(np.pad(a, ((q, q), (q, q), (0, 0)))[cy:cy + 2 * q, cx:cx + 2 * q]).resize((size, size), Image.LANCZOS); g = np.clip(e / 3 * 255, 0, 255).astype(np.uint8); heat = np.where(ok[..., None], cv2.applyColorMap(g, cv2.COLORMAP_INFERNO)[..., ::-1], (im * .35).astype(np.uint8)).astype(np.uint8); X = i * (2 * size + 12); o.paste(P(im), (X, j * (size + 24) + 22)); o.paste(P(heat), (X + size + 2, j * (size + 24) + 22)); d.text((X + 4, j * (size + 24) + 2), t, fill=(0, 0, 0), font=f)
    o.save(out)


def fresh_board(pics, made, names, head, out, dest, size=380):
    """판마다 줄이 가장 많이 새로 생긴 자리: 기준 | 그 판 | 새로 생긴 세기"""
    r = [n for n in names if n != head]; o = Image.new("RGB", (3 * size + 8, len(r) * (size + 4)), "white")
    for j, n in enumerate(r):
        k = out[n]["born_at"]; b = made[k, n]; y, x = np.unravel_index(b.argmax(), b.shape); q = 30; P = lambda a: Image.fromarray(np.ascontiguousarray(np.pad(a, ((q, q), (q, q), (0, 0)))[y:y + 2 * q, x:x + 2 * q])).resize((size, size), Image.LANCZOS); h = cv2.applyColorMap(np.clip(b * 170, 0, 255).astype(np.uint8), cv2.COLORMAP_INFERNO)[..., ::-1]
        for i, a in enumerate((pics[k, head][0], pics[k, n][0], h)): o.paste(P(a), (i * (size + 4), j * (size + 4)))
    o.save(os.path.join(dest, "fresh.png"))


def board(pics, rows, names, dest):
    keys = sorted(rows, key=lambda k: -rows[k].get(names[0], {}).get("line", 0))[:6]; strip([[("%s %s  %.2f" % (n, k, rows[k][n]["line"]), *pics[k, n][:3]) for n in names if (k, n) in pics] for k in keys], os.path.join(dest, "board.png"))


if __name__ == "__main__": main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:])
