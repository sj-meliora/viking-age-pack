"""neckskin.py: 원본의 도는 영상에서 목의 살결(고운 결, 잔주름, 힘줄의 음영)을 옮겨서, 얼굴만 또렷하고 목은 매끈한 가면 같은 느낌을 없앤다

    MODELS=<폴더> FRAMES=<영상의 장> python3 pipeline/body/neckskin.py <설정.json> <모델 폴더> <나갈 폴더> <영상과 같은 카메라로 찍은 그림(-fd/noon-y0.png)>
    MODELS=<폴더> FRAMES=<영상의 장> python3 pipeline/body/neckskin.py --shade <설정.json> <모델 폴더> <나갈 폴더> <영상과 같은 카메라로 찍은 폴더(-fd)>
    python3 pipeline/body/neckskin.py --mend <설정.json> <자락을 들이기 전의 모델 폴더> <고칠 폴더> <들이기 전의 모델을 찍은 폴더,...>
    MODELS=<폴더> FRAMES=<영상의 장> python3 pipeline/body/neckskin.py --join <설정.json> <모델 폴더> <나갈 폴더> <영상과 같은 카메라로 찍은 폴더(-fd)>          # 찍고 고치기를 두 번
    python3 pipeline/body/neckskin.py --hem <설정.json> <자락을 들이기 전의 모델 폴더> <모델 폴더> <나갈 폴더> <찍은 폴더,...>
    python3 pipeline/body/neckskin.py --sliver <설정.json> <모델 폴더> <나갈 폴더> <찍은 폴더,...>

순서: 살결 → --shade → lobetuck.py → --mend → jawsmooth.py(두 번) → facelock.py --mend → --join(두 번) → --hem(두 번, 완전한 옆모습까지 찍어서) → jawsmooth.py와 facelock.py --mend를 한 번 더 → --sliver. 단계마다 게임에서 다시 찍은 그림을 쓴다.
neckgrain.py는 정면 사진 한 조각의 결을 난수로 입혔는데 그 뒤의 단계(얼룩 펴기, 목의 명암 맞추기)가 지웠다. 게임에서 재면 목의 결이 원본의 3분의 1이었다(사용자, 01-01: "저 목과 얼굴의 경계가 티나는건 해결이 안되나? 지금 무슨 느낌이냐면 인면피 뒤집어 쓴거 같아").
- 영상의 장마다 카메라를 알고 있으므로, 목의 텍스처의 칸을 그 장에 비춰서 색을 읽는다. 넓은 명암(broad mm)을 뺀 나머지만 옮긴다. 칸마다 가장 똑바로 본 장을 쓰고 이웃한 장과 좁게 섞는다. 여러 장을 고르게 섞으면 결이 뭉개진다.
- 점은 옮기지 않는다: 둘레보다 짙고 작은 동그란 자리는 지운다.
- 영상에서 머리카락이나 옷에 가린 자리와 빗장뼈 밑은, 보이는 목의 결에서 굵기와 방향의 분포만 재서 만든 결로 잇고, fade의 높이에서 사라지게 한다.
- 이미 있는 결(넓은 명암을 뺀 것)은 옮긴 만큼 걷어 내고 바꾼다. 색과 넓은 명암, 어깨끈은 그대로 둔다.
설정 neck_skin: yaws [처음, 끝, 간격](도), broad 빼는 명암의 폭(mm), sharp 게임에서 흐려지는 만큼 미리 세우는 정도, limit [밝게, 어둡게] 튀는 값을 누르는 크기(2의 거듭제곱), gain, top 이 높이(mm, 묶은 자세)까지의 목, fade [옅어지기 시작, 사라짐](mm), seam 맞닿은 선에서 [영상의 결을 쓰지 않는, 다 쓰는] 거리(mm. 이 안에서는 지금 그림의 잔결도 걷어 내지 않는다. 화면의 줄을 지우려고 그려 둔 값이 들어 있어서, 걷으면 턱의 줄이 다시 나타난다), face 얼굴의 메시에서 맞닿은 선부터 고치는 거리 [다, 없음](mm), spot 점으로 볼 크기(mm)와 짙기
shade (--shade가 쓴다): broad 차이를 펴는 폭(mm), most 고치는 양의 한도(2의 거듭제곱), light와 hue 밝기와 색의 차이 가운데 고칠 몫, face 얼굴에서 [다 고치는, 그대로 두는] 맞닿은 선에서의 거리(mm), fade 목에서 [다 고치는, 그대로 두는] 높이(mm), least 그림에서 이만큼은 보인 칸만 쓰는 정도, red 붉어지는 쪽으로 고치는 양의 한도(영상의 붉은 옷이 목에 번져 있다). 지도의 한계(0~255)에 걸리면 세 색을 함께 옮긴다. 한 색만 잘리면 붉은 얼룩이 생긴다
side 목의 옆에서 [다 고치는, 그대로 두는] 가운데에서의 거리(mm). 어깨는 텍스처가 늘어나 있어서 결을 넣으면 줄무늬가 된다
join (--join이 쓴다): 맞닿은 선에서 얼굴과 목의 밝기와 색이 갑자기 달라지는 만큼(영상에 있는 차이는 뺀다)을 각도별 빛 지도에서 양쪽에 share로 나누어 없앤다. wide 선의 양쪽을 재는 폭(mm), along 선을 따라 펴는 폭(mm), face와 neck 고친 양이 0이 되는 거리(mm), most 한도(2의 거듭제곱), enough 이만큼은 보인 자리만 쓰는 정도, rear 귓불 밑에서 [다 고치는, 그대로 두는] 거리(mm). 턱 끝 쪽까지 고치면 턱이 목을 가리는 선을 단차로 잘못 재서 밝은 줄이 생긴다
rear 목의 뒤쪽에서는 영상의 결을 쓰지 않는다: 앞뒤 자리(mm)가 [이보다 앞이면 다 쓰고, 이보다 뒤면 안 쓴다]. 뒤쪽의 영상에는 머리카락의 자국이 섞여 있어서 세로줄로 보인다. 그 자리는 만든 결로 채운다
hem (--hem이 쓴다): 안으로 들인 자락의 가장자리가 화면에 가는 조각으로 남는 것을, 바로 옆의 살빛에 맞춘다. moved 이만큼(mm) 넘게 옮긴 자락만, lift 목에서 이 높이(mm)보다 떨어진 살(귓불)은 둘레로 치지 않는다, beside 둘레를 재는 폭(mm), most 한도(2의 거듭제곱)
sliver (--sliver가 쓴다): 귓불 바로 밑에 낀 가늘고 밝은 조각을 둘레의 그늘에 맞춘다. thin 이 폭(mm)보다 가는 조각만, least 이만큼(2의 거듭제곱) 넘게 밝은 것만, most 한도, share 고칠 몫, side 왼쪽 귀는 1, 오른쪽 귀는 -1, reach 귓불 밑에서 [다 고치는, 그대로 두는] 거리(mm)
settle (--settle <설정> <들이기 전 폴더> <이 판> <나갈 폴더> <들이기 전의 사진> <이 판의 사진>이 쓴다): 자락을 들인 자리의 둘레만, 들이기 전의 화면에서 보이던 명암으로 되돌린다. moved 이만큼(mm) 넘게 달라진 자리, reach 그 둘레(mm), smooth 앞 그림을 펴는 폭(mm), fine 이 판의 그림을 펴는 폭(mm), rear 귓불 뒤의 찢긴 조각은 따라 하지 않도록 앞뒤 자리(mm)로 [다 고치는, 그대로 두는] 한계, most 한도(2의 거듭제곱)
--mend는 새로 드러난 목의 칸과, 안으로 들인 자락의 가장자리(fold)를 둘레의 살빛으로 채운다
"""
import hashlib, json, os, sys
import multiprocessing as mp
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as nd
from scipy.spatial import cKDTree
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "people")]
import common as C, judge as J, bodyscore as S, bodypaint as BP, jawlines as JL
from chinseam import part, st

H, W_ = 900, 1600
FILES = (("limb", "lady-swim-limb.png"), ("skin", "lady-skin.png"))


def texels(gl, name, size, top, low):
    """고칠 수 있는 칸: 줄, 칸, 삼각형, 무게, 묶은 자세의 자리와 법선"""
    q, s, T = part(gl, name); P, N, U = (s[a].astype(float) for a in ("POSITION", "NORMAL", "TEXCOORD_0")); h = P[T][:, :, 1] * 1000; T = T[(h.max(1) > low) & (h.min(1) < top) & (np.abs(P[T][:, :, 0]).max(1) < .17)]
    (r, c), t, w = BP.texels(U, T, size); g = lambda A: (A[T[t]] * w[..., None]).sum(1); K = T[(np.abs(P[T][:, :, 0]).max(1) < .085) & (P[T][:, :, 1].min(1) > 1.39)]; a = np.linalg.norm(np.cross(P[K][:, 1] - P[K][:, 0], P[K][:, 2] - P[K][:, 0]), axis=1); e = (U[K][:, 1:] - U[K][:, :1]) * size; den = np.sqrt(np.median(np.abs(e[:, 0, 0] * e[:, 1, 1] - e[:, 0, 1] * e[:, 1, 0]) / np.maximum(a, 1e-12))) / 1000
    return dict(r=r, c=c, T=T[t], w=w, X=g(P), N=g(N), den=den, size=size)


BOX = {}


def beside(X, o):
    """목에서 어깨로 넘어가는 자리에서 서서히 0이 된다. 어깨의 텍스처는 늘어나 있어서 결을 얹으면 줄무늬가 된다"""
    return st((o["side"][1] - np.abs(X[:, 0])) / (o["side"][1] - o["side"][0]))


def ready(cfg, src, shot):
    cv2.setNumThreads(1); import facescore as F; sys.modules.pop("common", None)                       # 영상의 카메라는 people/turn의 common을 쓴다. 이름이 같은 이 폴더의 common이 먼저 잡혀 있으면 잘못 읽는다
    o = cfg["neck_skin"]; gl = J.Glb(src + "/lady-swim.glb"); V = F.Video(cfg, os.environ["FRAMES"]); BOX.update(F=F, T=F.Tools(), V=V, gl=gl, o=o, cfg=cfg, d=json.load(open(shot[:-4] + ".json")), S=JL.seam(gl), M=[texels(gl, n, Image.open(src + "/" + f).size[0], 1540 if n == "skin" else o["top"], o["fade"][1]) for n, f in FILES], src=src)


def view(yaw):
    """영상의 한 장에서 읽은 결: 칸마다 값과 믿음"""
    B = BOX; gl, o, d, V = B["gl"], B["o"], dict(B["d"]), B["V"]; c = json.loads(json.dumps({"face_score": B["cfg"]["face_score"]})); c["face_score"]["yaws"] = [yaw]; cam = next(iter(V.cams(c, B["src"] + "/lady-swim.glb").values())); full = lambda r: np.vstack([np.array(r).reshape(3, 4), [0, 0, 0, 1]])
    d["camera"] = (full(d["bones"]["head"]) @ full(cam["m"]))[:3].ravel().tolist(); d["fov"] = cam["fov"]; tmp = store(B["gl"], B["src"]); os.makedirs(tmp, exist_ok=True); png = "%s/y%d.png" % (tmp, yaw)
    if not os.path.exists(png): Image.new("RGB", (W_, H)).save(png)
    json.dump(d, open(png[:-4] + ".json", "w")); m = JL.lay(gl, B["S"], png, tmp); p = V.P[cam["video"]][cam["frame"]]; A = V.image(cam["video"], cam["frame"]); M = np.array([[1, 0, W_ / 2 - p[4]], [0, 1, H / 2 - p[5]]], float); im = cv2.warpAffine(A, M, (W_, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    hair = cv2.warpAffine((B["T"].parts(A) == 1).astype(np.uint8), M, (W_, H), flags=cv2.INTER_NEAREST) > 0; mm = float(m["mm"]); who, z = m["who"], m["z"]; flesh = (who == 1) | (who == 2); step = nd.maximum_filter(z, 3) - nd.minimum_filter(z, 3) > .006; L = S.lab(S.lin(im / 255.))
    skin = flesh & ~step & ~hair & (L[..., 1] > 5.5) & (L[..., 1] < 21) & (L[..., 2] > 10) & (L[..., 2] < 30) & (L[..., 0] > 22); skin = nd.binary_opening(skin, iterations=3); inside = nd.distance_transform_edt(skin) / mm; v = np.log2(np.maximum(S.lin(im / 255.), 1e-4)); u = skin.astype(float); g = lambda a, s: cv2.GaussianBlur(a * u[..., None], (0, 0), s * mm) / np.maximum(cv2.GaussianBlur(u, (0, 0), s * mm), 1e-3)[..., None]
    D = np.where(skin[..., None], v - g(v, o["broad"]), 0); out = []; f = H / 2 / np.tan(np.radians(d["fov"]) / 2); cw = np.array(d["camera"]).reshape(3, 4); nm = lambda n: n.replace(".", "_") if n.replace(".", "_") in d["bones"] else n
    WB = np.stack([full(d["bones"][nm(n)]) if nm(n) in d["bones"] else np.eye(4) for n in gl.jname]) @ gl.ibm
    for q, (name, _) in zip(B["M"], FILES):
        pr = next(a for a in gl.prims if a["name"] == name); w = pr["w"] / pr["w"].sum(1, keepdims=True); X = np.einsum("nk,nkij,nj->ni", w, WB[pr["j"]], np.c_[pr["pos"], np.ones(len(pr["pos"]))])[:, :3]; e = (X - cw[:, 3]) @ cw[:, :3]; e = (e[q["T"]] * q["w"][..., None]).sum(1); dz = -e[:, 2]; uv = np.stack([W_ / 2 + f * e[:, 0] / dz, H / 2 - f * e[:, 1] / dz], 1); i = np.round(uv).astype(int); ok = (i >= 1).all(1) & (i[:, 0] < W_ - 1) & (i[:, 1] < H - 1); j = np.flatnonzero(ok); y, x = i[j, 1], i[j, 0]
        good = (np.abs(z[y, x] - dz[j]) < .002) & (who[y, x] == (2 if name == "limb" else 1)) & skin[y, x]; j, y, x = j[good], y[good], x[good]; val = np.stack([nd.map_coordinates(D[..., k], [uv[j, 1], uv[j, 0]], order=1) for k in range(3)], 1); out.append((j, val.astype(np.float32), (np.clip(m["face"][y, x], 0, 1) * st((inside[y, x] - .8) / 2.5)).astype(np.float32)))
    return yaw, out, mm


def main(cfg, src, dst, shot):
    c = C.config(cfg); o = c["neck_skin"]; ready(c, src, shot); M = BOX["M"]; a, b, e = o["yaws"]; yaws = list(range(a, b + 1, e)); acc = [dict(v=np.zeros((len(q["r"]), 3)), w=np.zeros(len(q["r"])), best=np.zeros(len(q["r"]))) for q in M]
    with mp.get_context("spawn").Pool(3, ready, (c, src, shot)) as pool:
        for yaw, out, mm in pool.imap_unordered(view, yaws):
            for s, (j, v, w) in zip(acc, out): k = w.astype(float) ** o["pick"]; s["v"][j] += v * k[:, None]; s["w"][j] += k; s["best"][j] = np.maximum(s["best"][j], w)
    print("장 %d, 1 mm는 영상의 화소로 %.1f" % (len(yaws), mm)); os.makedirs(dst, exist_ok=True); near = cKDTree(BOX["S"]); rng = np.random.default_rng(7); spec = None
    for q, s, (name, f) in zip(M, acc, FILES):
        n, r, k_, X, den = q["size"], q["r"], q["c"], q["X"] * 1000, q["den"]; v = s["v"] / np.maximum(s["w"], 1e-12)[:, None]; sure = st((s["best"] - .25) / .25); print(f, "칸 %d, 1 mm에 %.2f칸, 영상에서 본 칸 %.0f%%" % (len(r), den, 100 * (sure > .5).mean()))
        grid = lambda a, z=0.: (lambda G: (G.__setitem__((r, k_), a), G)[1])(np.full((n, n) + np.shape(a)[1:], z)); on = grid(np.ones(len(r))); G = grid(v * sure[:, None]); have = grid(sure); bl = lambda A, s_: nd.gaussian_filter(A, [s_ * den, s_ * den] + [0] * (A.ndim - 2)); y = G @ np.array([.2126, .7152, .0722])
        dark = -(bl(y, o["spot"][0] * .6) - bl(y, o["spot"][0] * 1.8)); lab, cnt = nd.label(dark > o["spot"][1]); size = np.bincount(lab.ravel()); box = nd.find_objects(lab); bad = np.zeros((n, n), bool)
        for i, bx in enumerate(box, 1):
            h, w = bx[0].stop - bx[0].start, bx[1].stop - bx[1].start
            if max(h, w) < 2.6 * min(h, w) and max(h, w) < 5 * den and size[i] > .45 * h * w: bad |= lab == i                       # 동그란 것만 점이다. 가늘고 긴 주름은 남긴다
        soft = bl(nd.binary_dilation(bad, iterations=max(1, int(den * .8))).astype(float), .5); have = have * (1 - np.clip(soft * 2, 0, 1)); print("  지운 점 %d개" % len(np.unique(lab[bad])))
        y0 = G - bl(G * have[..., None], .9) / np.maximum(bl(have, .9), 1e-3)[..., None] * 0; lo, hi = o["limit"]; y0 = np.where(y0 > 0, lo * np.tanh(y0 / lo), hi * np.tanh(y0 / hi)); y0 += o["sharp"] * (y0 - bl(y0, .45))
        if spec is None:                                                                                 # 보이는 목의 결의 굵기와 방향: 옆 목의 네모 조각들의 주파수의 크기
            t = 64; P2 = np.zeros((t, t)); cn = 0; lum = y0 @ np.array([.2126, .7152, .0722]); w2 = np.outer(np.hanning(t), np.hanning(t))
            for i in range(0, n - t, t // 2):
                for j in range(0, n - t, t // 2):
                    if have[i:i + t, j:j + t].min() > .6: a_ = lum[i:i + t, j:j + t]; P2 += np.abs(np.fft.fft2((a_ - a_.mean()) * w2)) ** 2; cn += 1
            z = rng.standard_normal((n, n)); fy, fx = np.fft.fftfreq(n), np.fft.fftfreq(n); amp = nd.map_coordinates(np.fft.fftshift(np.sqrt(P2 / max(cn, 1))), np.meshgrid(fy * t + t / 2, fx * t + t / 2, indexing="ij"), order=1, mode="nearest"); spec = np.fft.ifft2(np.fft.fft2(z) * amp).real; spec /= spec.std(); level = np.median([lum[i:i + t, j:j + t].std() for i in range(0, n - t, t // 2) for j in range(0, n - t, t // 2) if have[i:i + t, j:j + t].min() > .6]); den0 = den; print("  결을 잰 조각 %d, 결의 세기 %.3f" % (cn, level))
        made = spec if den == den0 else nd.zoom(spec, den / den0, order=1)[:n, :n] if den > den0 else spec; made = np.pad(made, ((0, n - made.shape[0]), (0, n - made.shape[1])), mode="wrap") if made.shape[0] < n else made
        d = near.query(q["X"])[0] * 1000; off = grid(st((d - o["seam"][0]) / (o["seam"][1] - o["seam"][0]))); have = have * off * (grid(st((X[:, 2] - o["rear"][1]) / (o["rear"][0] - o["rear"][1]))) if "rear" in o else 1)                                    # 턱선 가까이의 영상에는 턱이 드리운 그늘의 가장자리가 들어 있다. 거기서는 만든 결만 얹는다
        new = y0 * have[..., None] + (made * level * np.sqrt(np.clip(1 - have ** 2, 0, 1)) * o["fill"])[..., None]; im = np.asarray(Image.open(src + "/" + f)).copy(); I = np.log2(np.maximum(S.lin(im[..., :3] / 255.), 1e-4)); cur = S.lab(S.lin(im[..., :3] / 255.)); ok = on * (cur[..., 1] > 3) * (cur[..., 2] > 6); ok = nd.binary_opening(ok > 0, iterations=1).astype(float); wide = bl(I * ok[..., None], o["broad"]) / np.maximum(bl(ok, o["broad"]), 1e-3)[..., None]; old = I - wide
        h = st((X[:, 1] - o["fade"][1]) / (o["fade"][0] - o["fade"][1])) * beside(X, o) if name == "limb" else st((o["face"][1] - d) / (o["face"][1] - o["face"][0])) * st((q["N"][:, 1] - o["down"][1]) / (o["down"][0] - o["down"][1])); edge = nd.distance_transform_edt(ok > 0)[r, k_] / den; h = h * st((edge - .6) / 1.2) if name == "limb" else h; K = grid(h)
        I2 = I + K[..., None] * (new * o["gain"] - old * (off * o["swap"] if name == "limb" else 0 * off)[..., None]); far, at = nd.distance_transform_edt(on == 0, return_indices=True); pad = (on == 0) & (far < 6) & (K[tuple(at)] > 0); rgb = S.srgb(2. ** I2) if hasattr(S, "srgb") else (lambda L_: np.where(L_ > .0031308, 1.055 * np.maximum(L_, 1e-9) ** (1 / 2.4) - .055, 12.92 * L_))(2. ** I2); hit = K > 0; out = im.copy(); out[..., :3][hit] = np.clip(rgb[hit] * 255 + .5, 0, 255).astype(np.uint8); out[..., :3][pad] = out[..., :3][at[0][pad], at[1][pad]]; Image.fromarray(out).save(dst + "/" + f); print("  고친 칸 %d" % hit.sum())


def store(gl, src):
    """투영 지도를 모아 두는 폴더. 메시가 바뀌면 지도도 달라지므로 메시마다 따로 둔다"""
    return os.path.join(src, "..", "nsk-" + hashlib.md5(b"".join(np.asarray(p["pos"]).tobytes() for p in gl.prims)).hexdigest()[:8])


def cast(gl, q, name, d):
    """텍스처의 칸을 찍은 그림에 비춘다: 화소의 자리와 깊이"""
    full = lambda r: np.vstack([np.array(r).reshape(3, 4), [0, 0, 0, 1]]); cw = np.array(d["camera"]).reshape(3, 4); nm = lambda n: n.replace(".", "_") if n.replace(".", "_") in d["bones"] else n; f = H / 2 / np.tan(np.radians(d["fov"]) / 2)
    WB = np.stack([full(d["bones"][nm(n)]) if nm(n) in d["bones"] else np.eye(4) for n in gl.jname]) @ gl.ibm; pr = next(a for a in gl.prims if a["name"] == name); w = pr["w"] / pr["w"].sum(1, keepdims=True); X = np.einsum("nk,nkij,nj->ni", w, WB[pr["j"]], np.c_[pr["pos"], np.ones(len(pr["pos"]))])[:, :3]
    e = (X - cw[:, 3]) @ cw[:, :3]; e = (e[q["T"]] * q["w"][..., None]).sum(1); dz = -e[:, 2]; return np.stack([W_ / 2 + f * e[:, 0] / dz, H / 2 - f * e[:, 1] / dz], 1), dz


TURN = (("skin", "lady-turn-skin.png"), ("limb", "lady-swim-turn-neck.png"))


def differ(a):
    """찍은 그림 한 장과 같은 카메라의 영상에서, 칸마다 영상이 몇 배 밝은가(2의 거듭제곱, 색마다)"""
    png, c = a; B = BOX; gl, V = B["gl"], B["V"]; d = json.load(open(png[:-4] + ".json")); tmp = store(B["gl"], B["src"]); os.makedirs(tmp, exist_ok=True); m = JL.lay(gl, B["S"], png, tmp); p = V.P[c["video"]][c["frame"]]; A = V.image(c["video"], c["frame"]); M = np.array([[1, 0, W_ / 2 - p[4]], [0, 1, H / 2 - p[5]]], float)
    im = cv2.warpAffine(A, M, (W_, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE); g = np.asarray(Image.open(png).convert("RGB")); hair = cv2.warpAffine((B["T"].parts(A) == 1).astype(np.uint8), M, (W_, H), flags=cv2.INTER_NEAREST) > 0; mm = float(m["mm"]); who, z = m["who"], m["z"]; flesh = (who == 1) | (who == 2); ok = ~hair
    for x in (im, g): L = S.lab(S.lin(x / 255.)); ok = ok & (L[..., 1] > 5) & (L[..., 1] < 23) & (L[..., 2] > 9) & (L[..., 2] < 32) & (L[..., 0] > 18)
    L = S.lab(S.lin(im / 255.)); cloth = nd.binary_opening((L[..., 1] > 17) & (L[..., 0] < 32) & ~hair & (m["at"][..., 1] < 1.44), iterations=2); cloth = nd.distance_transform_edt(~cloth) / mm if cloth.any() else np.full(ok.shape, 99.)      # 영상의 붉은 옷. 둘레의 살에도 붉은빛이 번져 있어서 멀리까지 뺀다
    step = nd.maximum_filter(z, 3) - nd.minimum_filter(z, 3) > .006; ok = nd.binary_opening(flesh & ~step & ok, iterations=2); inside = nd.distance_transform_edt(ok) / mm; u = ok.astype(float); bl = lambda a_: cv2.GaussianBlur(a_ * u[..., None], (0, 0), 1.5 * mm) / np.maximum(cv2.GaussianBlur(u, (0, 0), 1.5 * mm), 1e-3)[..., None]; D = np.log2(np.maximum(bl(S.lin(im / 255.)), 1e-4) / np.maximum(bl(S.lin(g / 255.)), 1e-4)); out = []
    for q, (name, _) in zip(B["Q"], TURN):
        uv, dz = cast(gl, q, name, d); i = np.round(uv).astype(int); j = np.flatnonzero((i >= 1).all(1) & (i[:, 0] < W_ - 1) & (i[:, 1] < H - 1)); y, x = i[j, 1], i[j, 0]; good = (np.abs(z[y, x] - dz[j]) < .002) & (who[y, x] == (2 if name == "limb" else 1)) & ok[y, x]; j, y, x = j[good], y[good], x[good]
        out.append((j, D[y, x].astype(np.float32), (np.clip(m["face"][y, x], 0, 1) ** 2 * st((inside[y, x] - .5) / 3) * st((cloth[y, x] - 6) / 8)).astype(np.float32)))
    return c["yaw"], out


def set_shade(cfg, src, shot):
    ready(cfg, src, shot); BOX["Q"] = [texels(BOX["gl"], n, Image.open(src + "/" + f).size[0], 1540, 1335) for n, f in TURN]


def shade(cfg, src, dst, shots):
    """목의 넓은 명암과 색을 영상에 맞춘다(각도별 빛 지도). 턱선 바로 밑의 목이 원본보다 3~7단 어두워서 얼굴의 가장자리가 오려 낸 것처럼 보였다"""
    c = C.config(cfg); o = c["neck_skin"]["shade"]; K = json.load(open(src + "/lady-day.json"))["look"]; t1, t2 = K["turn_at"][:2]; yaws = np.array([-t2, -t1, 0, t1, t2]); scale = [K["turn_at"][2], K.get("neck_turn", 1.)]; cams = json.load(open(shots + "/cams.json")); jobs = [(shots + "/noon-%s.png" % k, v) for k, v in cams.items() if k != "warm" and os.path.exists(shots + "/noon-%s.png" % k)]; set_shade(c, src, jobs[0][0]); Q = BOX["Q"]
    acc = [(np.zeros((5, len(q["r"]), 3)), np.zeros((5, len(q["r"])))) for q in Q]
    with mp.get_context("spawn").Pool(3, set_shade, (c, src, jobs[0][0])) as pool:
        for yaw, out in pool.imap_unordered(differ, jobs):
            lam = np.array([np.interp(np.clip(yaw, -t2, t2), yaws, np.eye(5)[k]) for k in range(5)])
            for (v, w), (j, e, u) in zip(acc, out): v[:, j] += lam[:, None, None] * (e * u[:, None]); w[:, j] += lam[:, None] * u
    near = cKDTree(BOX["S"]); field = []; os.makedirs(dst, exist_ok=True)
    for k in range(5):                                                                                   # 두 메시의 점을 한데 모아 하나의 값으로 편다. 그래야 맞닿은 선에서 새 경계가 생기지 않는다
        X, N, v, w = [np.concatenate(a) for a in zip(*[(q["X"][a[1][k] > o["least"]] * 1000, q["N"][a[1][k] > o["least"]], (a[0][k] / np.maximum(a[1][k], 1e-9)[:, None])[a[1][k] > o["least"]], np.minimum(a[1][k][a[1][k] > o["least"]], 1)) for q, a in zip(Q, acc)])]
        key = np.unique(np.round(X / 2.5).astype(int), axis=0, return_inverse=True)[1].ravel(); n = np.bincount(key, w); mean = lambda A: np.stack([np.bincount(key, A[:, j] * w) / n for j in range(3)], 1); field.append((cKDTree(mean(X)), mean(np.clip(v, -o["most"], o["most"])), n))
    for i, (q, (name, f)) in enumerate(zip(Q, TURN)):
        X = q["X"] * 1000; d = near.query(q["X"])[0] * 1000; a, b = o["face"]; lo, hi = o["fade"]; h = st((b - d) / (b - a)) * (X[:, 1] < 1520) if name == "skin" else st((X[:, 1] - hi) / (lo - hi)) * beside(X, c["neck_skin"]); on = np.flatnonzero(h > 0); D = np.zeros((5, len(on), 3)); W = np.zeros((5, len(on)))
        for k, (tree, v, w) in enumerate(field): e, j = tree.query(X[on], k=48); u = np.exp(-(e / o["broad"]) ** 2 / 2) * w[j]; D[k] = (v[j] * u[..., None]).sum(1) / np.maximum(u.sum(1), 1e-9)[:, None]; W[k] = st((18 - e[:, 0]) / 14)
        mix = 1 / (1 + np.abs(yaws[:, None] - yaws[None]) / 10); E = np.einsum("kj,jn,jnc->knc", mix, W, D) / np.maximum(np.einsum("kj,jn->kn", mix, W), 1e-6)[..., None]; D = (D * W[..., None] + E * (1 - W[..., None])) * np.minimum(W.max(0), 1)[None, :, None]; y = (D @ np.array([.2126, .7152, .0722]))[..., None]; e = (D - y) * o["hue"]; red = np.maximum(e[..., 0] - e[..., 1], 1e-9); D = y * o["light"] + e * np.where(red > o["red"], o["red"] * (1 + np.tanh(red / o["red"] - 1)) / red, 1)[..., None]      # 원본의 목은 얼굴보다 덜 붉다. 그런데도 붉어지라는 값은 영상의 붉은 옷에서 번진 것이라 누른다
        im = np.asarray(Image.open(src + "/" + f)); n = q["size"]; L = im.reshape(-1, n, n, im.shape[2]).astype(float).copy(); all_ = np.zeros((n, n), bool); all_[q["r"], q["c"]] = True; put = np.zeros((n, n), bool); put[q["r"][on], q["c"][on]] = True; far, at = nd.distance_transform_edt(~all_, return_indices=True); pad = ~all_ & (far < 5) & put[tuple(at)]
        for k in range(5):                                                                               # 지도의 한계에 걸리면 세 색을 함께 옮긴다. 한 색만 잘리면 그늘이 붉어진다
            l = L[k]; v = l[q["r"][on], q["c"][on], :3] + D[k] * h[on][:, None] * 127 / scale[i]; l[q["r"][on], q["c"][on], :3] = v + np.maximum(-v.min(1), 0)[:, None] - np.maximum(v.max(1) - 255, 0)[:, None]; l[pad] = l[at[0][pad], at[1][pad]]
        Image.fromarray(np.clip(np.round(L), 0, 255).reshape(im.shape).astype(np.uint8)).save(dst + "/" + f); e = np.abs(D * h[on][None, :, None]); print(f, "고친 칸 %d, 바꾼 크기(2의 거듭제곱) 가운데값 %.2f, 90%% %.2f, 가장 크게 %.2f" % (len(on), np.median(e), np.percentile(e, 90), e.max()))


def gap(a):
    """맞닿은 선의 화소마다, 얼굴이 목보다 영상에서보다 몇 배 더 밝은가(2의 거듭제곱, 색마다). 선의 양쪽을 따로 편 값을 견준다"""
    png, c = a; B = BOX; gl, V = B["gl"], B["V"]; m = JL.lay(gl, B["S"], png, store(gl, B["src"])); p = V.P[c["video"]][c["frame"]]; A = V.image(c["video"], c["frame"]); M = np.array([[1, 0, W_ / 2 - p[4]], [0, 1, H / 2 - p[5]]], float); im = cv2.warpAffine(A, M, (W_, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE); g = np.asarray(Image.open(png).convert("RGB")); ok = cv2.warpAffine((B["T"].parts(A) == 1).astype(np.uint8), M, (W_, H), flags=cv2.INTER_NEAREST) < 1; mm, who, z = float(m["mm"]), m["who"], m["z"]
    for x in (im, g): L = S.lab(S.lin(x / 255.)); ok = ok & (L[..., 1] > 5) & (L[..., 1] < 25) & (L[..., 2] > 9) & (L[..., 2] < 34) & (L[..., 0] > 14)
    f, n = [(ok & (who == k)).astype(float) for k in (1, 2)]; w = B["wide"] * mm; bl = lambda x, u: cv2.GaussianBlur(x * u[..., None], (0, 0), w) / np.maximum(cv2.GaussianBlur(u, (0, 0), w), 1e-3)[..., None]; line = nd.binary_dilation(who == 1, iterations=1) & (who == 2) & (nd.maximum_filter(z, 3) - nd.minimum_filter(z, 3) < .004) & (m["at"][..., 1] < 1.53); y, x = np.nonzero(line); G = [np.log2(np.maximum(bl(S.lin(i / 255.), f)[y, x], 1e-4) / np.maximum(bl(S.lin(i / 255.), n)[y, x], 1e-4)) for i in (g, im)]; both = np.minimum(cv2.GaussianBlur(f, (0, 0), w)[y, x], cv2.GaussianBlur(n, (0, 0), w)[y, x]); return c["yaw"], m["at"][y, x] * 1000, G[0] - G[1], np.clip(m["face"][y, x], 0, 1) * st((both - .15) / .2) / mm


def set_gap(cfg, src, shot):
    ready(cfg, src, shot); BOX["wide"] = cfg["neck_skin"]["join"]["wide"]


def join(cfg, src, dst, shots):
    """맞닿은 선에서 얼굴과 목의 밝기가 갑자기 달라지는 것을 각도별로 잰 만큼 양쪽에 나누어 없앤다. 영상에 있는 차이는 남긴다"""
    c = C.config(cfg); o = c["neck_skin"]["join"]; K = json.load(open(src + "/lady-day.json"))["look"]; t1, t2 = K["turn_at"][:2]; yaws = np.array([-t2, -t1, 0, t1, t2]); scale = [K["turn_at"][2], K.get("neck_turn", 1.)]; cams = json.load(open(shots + "/cams.json")); jobs = [(shots + "/noon-%s.png" % k, v) for k, v in cams.items() if k != "warm" and os.path.exists(shots + "/noon-%s.png" % k)]; gl = J.Glb(src + "/lady-swim.glb"); os.makedirs(store(gl, src), exist_ok=True); R = []
    with mp.get_context("spawn").Pool(3, set_gap, (c, src, jobs[0][0])) as pool: R = pool.map(gap, jobs)
    X = np.concatenate([r[1] for r in R]); D = np.clip(np.concatenate([r[2] for r in R]), -o["most"], o["most"]); u = np.concatenate([r[3] for r in R]); lam = np.concatenate([np.repeat(np.array([[np.interp(np.clip(r[0], -t2, t2), yaws, np.eye(5)[k]) for k in range(5)]]), len(r[1]), 0) for r in R]); tree = cKDTree(X)
    for r in sorted(R, key=lambda r: r[0]): print("  %4d도: 단차 %.3f" % (r[0], (np.abs(r[2].mean(1)) * r[3]).sum() / max(r[3].sum(), 1e-9)))
    for i, (name, f) in enumerate(TURN):
        im = np.asarray(Image.open(src + "/" + f)); n = im.shape[1]; q = texels(gl, name, n, 1535, 1380); P = q["X"] * 1000; e, j = tree.query(P); reach = o["face"] if name == "skin" else o["neck"]; on = np.flatnonzero(e < reach); near = X[j[on]]; E = np.zeros((5, len(on), 3)); W = np.zeros((5, len(on)))
        for a in range(0, len(on), 400):                                                                # 가까운 선의 자리에서 along mm로 편 값
            for b, hit in zip(range(a, min(a + 400, len(on))), tree.query_ball_point(near[a:a + 400], o["along"] * 2)): hit = np.array(hit); k = np.exp(-((X[hit] - near[b]) ** 2).sum(1) / 2 / o["along"] ** 2) * u[hit]; w = lam[hit] * k[:, None]; W[:, b] = w.sum(0); E[:, b] = (w.T @ D[hit]) / np.maximum(w.sum(0), 1e-9)[:, None]
        got = st(W / o["enough"]); mix = 1 / (1 + np.abs(yaws[:, None] - yaws[None]) / 10); fill = np.einsum("kj,jn,jnc->knc", mix, got, E) / np.maximum(np.einsum("kj,jn->kn", mix, got), 1e-6)[..., None]; E = (E * got[..., None] + fill * (1 - got[..., None])) * got.max(0)[None, :, None]; h = (1 - st(e[on] / reach)) * (-o["share"][0] if name == "skin" else o["share"][1]) * st((o["rear"][1] - np.linalg.norm(np.abs(near) * [1, 1, 0] + near * [0, 0, 1] - np.array(c["lobe_tuck"]["at"]) * 1000, axis=1)) / (o["rear"][1] - o["rear"][0])); L = im.reshape(-1, n, n, im.shape[2]).astype(float).copy(); all_ = np.zeros((n, n), bool); all_[q["r"], q["c"]] = True; put = np.zeros((n, n), bool); put[q["r"][on], q["c"][on]] = True; far, at = nd.distance_transform_edt(~all_, return_indices=True); pad = ~all_ & (far < 5) & put[tuple(at)]
        for k in range(5): l = L[k]; v = l[q["r"][on], q["c"][on], :3] + E[k] * h[:, None] * 127 / scale[i]; l[q["r"][on], q["c"][on], :3] = v + np.maximum(-v.min(1), 0)[:, None] - np.maximum(v.max(1) - 255, 0)[:, None]; l[pad] = l[at[0][pad], at[1][pad]]
        Image.fromarray(np.clip(np.round(L), 0, 255).reshape(im.shape).astype(np.uint8)).save(dst + "/" + f); print(f, "고친 칸 %d, 바꾼 크기 90%% %.2f, 가장 크게 %.2f" % (len(on), np.percentile(np.abs(E * h[None, :, None]), 90), np.abs(E * h[None, :, None]).max()))


def shown(a):
    """찍은 그림에서 보인 목의 칸"""
    png = a; B = BOX; d = json.load(open(png[:-4] + ".json")); tmp = store(B["gl"], B["src"]); m = JL.lay(B["gl"], B["S"], png, tmp); out = []
    for q in B["R"]: uv, dz = cast(B["gl"], q, "limb", d); i = np.round(uv).astype(int); j = np.flatnonzero((i >= 1).all(1) & (i[:, 0] < W_ - 1) & (i[:, 1] < H - 1)); y, x = i[j, 1], i[j, 0]; out.append(j[(np.abs(m["z"][y, x] - dz[j]) < .0012) & (nd.minimum_filter((m["who"] == 2).astype(np.uint8), 3)[y, x] > 0)])
    return out


def set_mend(cfg, src, shot):
    ready(cfg, src, shot); BOX["R"] = [texels(BOX["gl"], "limb", Image.open(src + "/" + f).size[0], 1540, 1440) for f in ("lady-swim-limb.png", "lady-swim-turn-neck.png")]


def mend(cfg, src, dst, shots):
    """lobetuck.py가 얼굴의 자락을 들여서 새로 드러난 목의 칸을 메운다. 얼굴에 가려져 있어서 한 번도 맞춰진 적이 없는 칸이라 붉거나 밝은 자국으로 보인다. src와 shots는 들이기 전의 모델과 그 모델을 찍은 폴더다"""
    c = C.config(cfg); o = c["lobe_tuck"]; jobs = sorted(os.path.join(a, f) for a in shots.split(",") for f in os.listdir(a) if f.endswith(".png") and f.startswith("noon") and "warm" not in f); set_mend(c, src, jobs[0]); R = BOX["R"]; see = [np.zeros(len(q["r"]), int) for q in R]
    with mp.get_context("spawn").Pool(3, set_mend, (c, src, jobs[0])) as pool:
        for out in pool.imap_unordered(shown, jobs):
            for a, j in zip(see, out): a[j] += 1
    for q, k, f in zip(R, see, ("lady-swim-limb.png", "lady-swim-turn-neck.png")):
        X = q["X"] * 1000; n = q["size"]; at = np.array(o["at"]) * 1000; far = np.abs((np.abs(X) * [1, 0, 0] + X * [0, 1, 1] - at) / (np.array(o["size"]) * 1000)).max(1); box = st((1.5 - far) / .25); good = (k > 1) & (far < 2.2); hole = (k <= 1) & (box > 0); im = np.asarray(Image.open(dst + "/" + f)).copy(); L = im.reshape(-1, n, n, im.shape[2]); tree = cKDTree(X[good]); e, i = tree.query(X[hole], k=40); w = np.exp(-((e - e[:, :1]) / 2.2) ** 2 / 2) * np.exp(-(np.maximum(e[:, :1] - 9, 0) / 4) ** 2); near = np.exp(-(np.maximum(e[:, 0] - 9, 0) / 4) ** 2); G = np.flatnonzero(good)[i]; hr, hc = q["r"][hole], q["c"][hole]
        every = np.zeros((n, n), bool); every[q["r"], q["c"]] = True; put = np.zeros((n, n), bool); put[hr, hc] = True; fd, ft = nd.distance_transform_edt(~every, return_indices=True); pad = ~every & (fd < 5) & put[tuple(ft)]
        for l in L: v = l[..., :3].astype(float); new = (v[q["r"][G], q["c"][G]] * w[..., None]).sum(1) / np.maximum(w.sum(1), 1e-9)[:, None]; b = (box[hole] * near)[:, None]; v[hr, hc] = v[hr, hc] * (1 - b) + new * b; v[pad] = v[ft[0][pad], ft[1][pad]]; l[..., :3] = np.clip(np.round(v), 0, 255)
        Image.fromarray(L.reshape(im.shape)).save(dst + "/" + f); print(f, "메운 칸 %d" % hole.sum())

    fold(c, src, dst)


def fold(c, src, dst):
    """안으로 들인 얼굴의 자락을 앞쪽 턱의 살빛으로 채운다. 자락에는 귓불 밑의 그늘이 어둡게 칠해져 있어서, 접힌 자리에서 가는 금으로 보인다"""
    a, b = J.Glb(src + "/lady-swim.glb"), J.Glb(dst + "/lady-swim.glb"); gone = np.linalg.norm(part(a, "skin")[1]["POSITION"].astype(float) - part(b, "skin")[1]["POSITION"].astype(float), axis=1) * 1000; near = cKDTree(JL.seam(a))
    for _, f in TURN[:1] + (("skin", "lady-skin.png"),):
        im = np.asarray(Image.open(dst + "/" + f)).copy(); n = im.shape[1]; q = texels(a, "skin", n, 1540, 1440); g = (gone[q["T"]] * q["w"]).sum(1); X = q["X"] * 1000; hole = np.flatnonzero(g > .15); give = np.flatnonzero((g < .02) & (near.query(q["X"])[0] * 1000 < 16)); L = im.reshape(-1, n, n, im.shape[2])
        for sg in (1, -1):
            h, u = hole[X[hole, 0] * sg > 0], give[X[give, 0] * sg > 0]; u = u[(X[u, 2] > np.percentile(X[h, 2], 60)) & (X[u, 1] < X[h, 1].max())]; e, i = cKDTree(X[u]).query(X[h], k=160); G = u[i]; Y = L[..., :3].astype(float).mean((0, 3))[q["r"][G], q["c"][G]]; w = np.exp(-((e - e[:, :1]) / 4.) ** 2 / 2) * st((Y - np.percentile(Y, 55, axis=1)[:, None]) / 12 + .2);          # 귓불 밑의 그늘이 칠해진 어두운 칸은 빌리지 않는다
            t = (st((g[h] - .15) / .6) * st((11 - e[:, 0]) / 5))[:, None]; r, k = q["r"][h], q["c"][h]; every = np.zeros((n, n), bool); every[q["r"], q["c"]] = True; put = np.zeros((n, n), bool); put[r, k] = True; fd, ft = nd.distance_transform_edt(~every, return_indices=True); pad = ~every & (fd < 5) & put[tuple(ft)]
            for l in L: v = l[..., :3].astype(float); v[r, k] = v[r, k] * (1 - t) + (v[q["r"][G], q["c"][G]] * w[..., None]).sum(1) / np.maximum(w.sum(1), 1e-6)[:, None] * t; v[pad] = v[ft[0][pad], ft[1][pad]]; l[..., :3] = np.clip(np.round(v), 0, 255)
            print(f, "왼" if sg > 0 else "오른", "자락의 칸 %d, 빌려 온 자리 %d, 가장 먼 거리 %.1f mm" % (len(h), len(u), e[:, 0].max()))
        Image.fromarray(L.reshape(im.shape)).save(dst + "/" + f)


def hem(cfg, old, src, dst, shots):
    """안으로 들인 자락의 가장자리가 화면에 가는 조각으로 남는다. 찍은 그림에서 바로 옆의 살빛(귓불은 뺀다)과 견주어, 그 조각의 칸을 둘레에 맞춘다"""
    c = C.config(cfg); o = c["neck_skin"]["hem"]; a, gl = J.Glb(old + "/lady-swim.glb"), J.Glb(src + "/lady-swim.glb"); S_ = JL.seam(gl); raw = np.asarray(Image.open(src + "/lady-skin.png")); n = raw.shape[1]; q = texels(gl, "skin", n, 1535, 1440); gone = np.linalg.norm(part(a, "skin")[1]["POSITION"].astype(float) - part(gl, "skin")[1]["POSITION"].astype(float), axis=1) * 1000; g = (gone[q["T"]] * q["w"]).sum(1); X = q["X"]; flap = cKDTree(X[g > o["moved"]]); neck = cKDTree(texels(gl, "limb", 2048, 1540, 1440)["X"]); near = np.flatnonzero(flap.query(X)[0] < .0015); acc, use = np.zeros((len(X), 3)), np.zeros(len(X)); box = X[g > o["moved"]]; os.makedirs(store(gl, src), exist_ok=True)
    for png in [f + "/" + x for f in shots.split(",") for x in sorted(os.listdir(f)) if x.startswith("noon-") and x.endswith(".png") and "warm" not in x]:
        d = json.load(open(png[:-4] + ".json")); m = JL.lay(gl, S_, png, store(gl, src)); mm = float(m["mm"]); at, who = m["at"], m["who"]; lo, hi = box.min(0) - .012, box.max(0) + .012; r, k = np.nonzero(((who == 1) | (who == 2)) & ((at > lo) & (at < hi)).all(-1) & (np.abs(at[..., 0]) > .035))
        if len(r) < 200: continue
        P = at[r, k]; own = (who[r, k] == 1) & (flap.query(P)[0] < .0008); low = (who[r, k] == 2) | (neck.query(P)[0] < o["lift"] / 1000); on, by = np.zeros(who.shape), np.zeros(who.shape); on[r[own], k[own]] = 1; by[r[low & ~own], k[low & ~own]] = 1; by = nd.binary_erosion(by > 0, iterations=1).astype(float)
        if on.sum() < 6: continue
        I = S.lin(np.asarray(Image.open(png).convert("RGB")) / 255.); bl = lambda u, w: (cv2.GaussianBlur(I * u[..., None], (0, 0), w * mm) / np.maximum(cv2.GaussianBlur(u, (0, 0), w * mm), 1e-4)[..., None], cv2.GaussianBlur(u, (0, 0), w * mm)); T_, w_ = bl(by, o["beside"]); M_, _ = bl(on, .25); D = np.log2(np.maximum(T_, 1e-4) / np.maximum(M_, 1e-4)); uv, dz = cast(gl, {k_: q[k_][near] for k_ in ("X", "T", "w")}, "skin", d); i = np.round(uv).astype(int); j = np.flatnonzero((i >= 1).all(1) & (i[:, 0] < W_ - 1) & (i[:, 1] < H - 1)); y, x = i[j, 1], i[j, 0]; good = (np.abs(m["z"][y, x] - dz[j]) < .0012) & (on[y, x] > 0) & (w_[y, x] > .05); w = np.clip(m["face"][y[good], x[good]], .02, 1); acc[near[j[good]]] += D[y[good], x[good]] * w[:, None]; use[near[j[good]]] += w
    k = use > 0; t = cKDTree(X[k]); e, i = t.query(X[near], k=40); w = np.exp(-(e / .0012) ** 2 / 2) * np.minimum(use[k][i], 1); D = np.clip((acc[k][i] / use[k][i][..., None] * w[..., None]).sum(1) / np.maximum(w.sum(1), 1e-9)[:, None], -o["most"], o["most"]) * st((.005 - e[:, 0]) / .003)[:, None] * st((g[near] - o["moved"] * .3) / (o["moved"] * .7))[:, None]
    im = raw.copy(); r, x = q["r"][near], q["c"][near]; v = S.lin(im[r, x, :3] / 255.) * 2 ** D; v = np.where(v <= .0031308, v * 12.92, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - .055); im[r, x, :3] = np.clip(np.round(v * 255), 0, 255); every, put = np.zeros((2, n, n), bool); every[q["r"], q["c"]] = True; put[r, x] = True; fd, ft = nd.distance_transform_edt(~every, return_indices=True); pad = ~every & (fd < 5) & put[tuple(ft)]; im[pad] = im[ft[0][pad], ft[1][pad]]; Image.fromarray(im).save(dst + "/lady-skin.png"); print("화면에서 보인 자락의 칸 %d, 고친 칸 %d, 바꾼 크기 가운데값 %.2f, 가장 크게 %.2f" % (k.sum(), (np.abs(D).max(1) > .01).sum(), np.median(np.abs(D)), np.abs(D).max()))


def sliver(cfg, src, dst, shots):
    """귓불 바로 밑에서, 얼굴의 그늘과 목의 그늘 사이에 낀 가늘고 밝은 살 조각을 그 그늘의 밝기로 낮춘다. 조각이 남으면 귓불 앞의 그늘만 점처럼 떨어져 귀걸이로 보인다"""
    c = C.config(cfg); o = c["neck_skin"]["sliver"]; gl = J.Glb(src + "/lady-swim.glb"); S_ = JL.seam(gl); raw = np.asarray(Image.open(src + "/lady-skin.png")); n = raw.shape[1]; q = texels(gl, "skin", n, 1535, 1440); X = q["X"]; p0 = np.array(c["lobe_tuck"]["at"]) * [o["side"], 1, 1]; away = lambda P: np.linalg.norm(P - p0, axis=-1) * 1000; near = np.flatnonzero(away(X) < o["reach"][1]); acc, use = np.zeros(len(X)), np.zeros(len(X)); os.makedirs(store(gl, src), exist_ok=True)
    for png in [f + "/" + x for f in shots.split(",") for x in sorted(os.listdir(f)) if x.startswith("noon-") and x.endswith(".png") and "warm" not in x]:
        d = json.load(open(png[:-4] + ".json")); m = JL.lay(gl, S_, png, store(gl, src)); mm = float(m["mm"]); who = m["who"]; skin = (who == 1) | (who == 2); here = (who == 1) & (away(m["at"]) < o["reach"][1])
        if here.sum() < 40: continue
        L = np.log2(np.maximum(cv2.GaussianBlur((S.lin(np.asarray(Image.open(png).convert("RGB")) / 255.) @ [.2126, .7152, .0722]).astype(np.float32), (0, 0), .7), 1e-4)); R = max(int(round(o["thin"] * mm / 2)), 1); k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * R + 1, 2 * R + 1)); low = cv2.erode(np.where(skin, L, 9).astype(np.float32), k); low = cv2.dilate(np.where(low < 8, low, -99).astype(np.float32), k); D = np.minimum(low - L, 0); D = D * (D < -o["least"]) * here
        uv, dz = cast(gl, {k_: q[k_][near] for k_ in ("X", "T", "w")}, "skin", d); i = np.round(uv).astype(int); j = np.flatnonzero((i >= 1).all(1) & (i[:, 0] < W_ - 1) & (i[:, 1] < H - 1)); y, x = i[j, 1], i[j, 0]; good = (np.abs(m["z"][y, x] - dz[j]) < .0012) & here[y, x]; w = np.clip(m["face"][y[good], x[good]], .02, 1); acc[near[j[good]]] += D[y[good], x[good]] * w; use[near[j[good]]] += w
    k = use > 0; D = np.zeros(len(near)); t = cKDTree(X[k]); e, i = t.query(X[near], k=24); w = np.exp(-(e / .0004) ** 2 / 2) * np.minimum(use[k][i], 1); D = np.clip((acc[k][i] / use[k][i] * w).sum(1) / np.maximum(w.sum(1), 1e-9), -o["most"], 0) * o["share"] * st((o["reach"][1] - away(X[near])) / (o["reach"][1] - o["reach"][0])) * st((.002 - e[:, 0]) / .001)
    im = raw.copy(); r, x = q["r"][near], q["c"][near]; v = S.lin(im[r, x, :3] / 255.) * 2 ** D[:, None]; v = np.where(v <= .0031308, v * 12.92, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - .055); im[r, x, :3] = np.clip(np.round(v * 255), 0, 255); every, put = np.zeros((2, n, n), bool); every[q["r"], q["c"]] = True; put[r, x] = True; fd, ft = nd.distance_transform_edt(~every, return_indices=True); pad = ~every & (fd < 5) & put[tuple(ft)]; im[pad] = im[ft[0][pad], ft[1][pad]]; Image.fromarray(im).save(dst + "/lady-skin.png"); print("밝은 조각에서 고친 칸 %d, 가장 크게 %.2f" % ((D < -.02).sum(), D.min()))


def set_settle(cfg, old, src):
    cv2.setNumThreads(1); gl, was = J.Glb(src + "/lady-swim.glb"), J.Glb(old + "/lady-swim.glb"); BOX.update(c=cfg, gl=gl, was=was, S=JL.seam(gl), So=JL.seam(was), src=src, old=old, Q=[texels(gl, n, Image.open(src + "/" + f).size[0], 1535, 1420) for n, f in (("skin", "lady-skin.png"), ("limb", "lady-swim-limb.png")) + TURN])


def settled(a):
    """자락을 들이기 전과 뒤를 같은 카메라로 찍은 두 그림에서, 들인 자리의 둘레가 몇 배 달라졌나(2의 거듭제곱, 색마다)"""
    import facelock as FL
    png, yaw = a; B = BOX; o = B["c"]["neck_skin"]["settle"]; d = json.load(open(png[1][:-4] + ".json")); m, w = JL.lay(B["gl"], B["S"], png[1], store(B["gl"], B["src"])), JL.lay(B["was"], B["So"], png[0], store(B["was"], B["old"])); mm = float(m["mm"]); I, G = (S.lin(np.asarray(Image.open(p).convert("RGB")) / 255.) for p in png)
    flesh = lambda k: ((k["who"] == 1) | (k["who"] == 2)) & ~FL.ears(k["at"].reshape(-1, 3), B["c"]).reshape(k["who"].shape) & (k["at"][..., 2] * 1000 > o["rear"][1]); f0, f1 = flesh(w).astype(float), flesh(m).astype(float); moved = (f0 > 0) & (f1 > 0) & ((w["who"] != m["who"]) | (np.linalg.norm(w["at"] - m["at"], axis=-1) > o["moved"] / 1000)) & (np.abs(m["at"][..., 0]) > .035); moved = nd.binary_opening(moved, iterations=1)
    if moved.sum() < 30: return yaw, None
    bl = lambda X, u, k: cv2.GaussianBlur(X * u[..., None], (0, 0), k * mm) / np.maximum(cv2.GaussianBlur(u, (0, 0), k * mm), 1e-3)[..., None]; D = np.log2(np.maximum(bl(I, f0, o["smooth"]), 1e-4) / np.maximum(bl(G, f1, o["fine"]), 1e-4)); far = nd.distance_transform_edt(~moved) / mm; h = st((o["reach"] - far) / o["reach"]) * st((m["at"][..., 2] * 1000 - o["rear"][1]) / (o["rear"][0] - o["rear"][1])) * f1; out = []
    for q, name in zip(B["Q"], ("skin", "limb", "skin", "limb")):
        uv, dz = cast(B["gl"], q, name, d); i = np.round(uv).astype(int); j = np.flatnonzero((i >= 1).all(1) & (i[:, 0] < W_ - 1) & (i[:, 1] < H - 1)); y, x = i[j, 1], i[j, 0]; good = (np.abs(m["z"][y, x] - dz[j]) < .0015) & (m["who"][y, x] == (2 if name == "limb" else 1)) & (f1[y, x] > 0) & (h[y, x] > 0); j, y, x = j[good], y[good], x[good]; out.append((j, np.stack([nd.map_coordinates(D[..., k], [uv[j, 1], uv[j, 0]], order=1) for k in range(3)], 1), h[y, x], np.clip(m["face"][y, x], .02, 1)))
    return yaw, out


def settle(cfg, old, src, dst, was, now):
    """자락을 들인 자리는 밝은 턱이 어두운 목과 바로 맞닿아 선이 된다. 들이기 전의 화면에서 보이던 부드러운 명암으로 그 자리만 되돌린다. 각도에 상관없는 몫은 살의 그림에, 각도마다 다른 몫은 빛 지도에 넣는다"""
    c = C.config(cfg); o = c["neck_skin"]["settle"]; K = json.load(open(src + "/lady-day.json"))["look"]; t1, t2 = K["turn_at"][:2]; yaws = np.array([-t2, -t1, 0, t1, t2]); scale = [K["turn_at"][2], K.get("neck_turn", 1.)]; cams = json.load(open(now + "/cams.json")); jobs = [((was + "/noon-%s.png" % k, now + "/noon-%s.png" % k), v["yaw"]) for k, v in cams.items() if k != "warm" and os.path.exists(was + "/noon-%s.png" % k) and os.path.exists(now + "/noon-%s.png" % k)]; set_settle(c, old, src); [os.makedirs(store(g, f), exist_ok=True) for g, f in ((BOX["gl"], src), (BOX["was"], old))]; Q = BOX["Q"]
    with mp.get_context("spawn").Pool(3, set_settle, (c, old, src)) as pool: R = [r for r in pool.map(settled, jobs) if r[1]]
    os.makedirs(dst, exist_ok=True); N = [len(q["r"]) for q in Q]; base = []
    for s_ in (0, 1):                                                                                    # 각도에 상관없는 몫
        v, w, h = np.zeros((N[s_], 3)), np.zeros(N[s_]), np.zeros(N[s_])
        for _, out in R: j, D, u, face = out[s_]; k = face ** 2; v[j] += D * k[:, None]; w[j] += k; h[j] = np.maximum(h[j], u)
        X = Q[s_]["X"] * 1000; on = w > 0; t = cKDTree(X[on]); near = np.flatnonzero(t.query(X)[0] < 1.); e, i = t.query(X[near], k=12); g = np.exp(-(e / .35) ** 2 / 2) * np.minimum(w[on][i], 1); E = np.zeros((N[s_], 3)); E[near] = np.clip((v[on][i] / w[on][i][..., None] * g[..., None]).sum(1) / np.maximum(g.sum(1), 1e-9)[:, None], -o["most"], o["most"]) * ((h[on][i] * g).sum(1) / np.maximum(g.sum(1), 1e-9))[:, None]; base.append((X, E))
    for s_, f in enumerate(("lady-skin.png", "lady-swim-limb.png")):
        im = np.asarray(Image.open(src + "/" + f)).copy(); n = im.shape[1]; q = Q[s_]; E = base[s_][1]; on = np.flatnonzero(np.abs(E).max(1) > .004); r, x = q["r"][on], q["c"][on]; v = S.lin(im[r, x, :3] / 255.) * 2 ** E[on]; v = np.where(v <= .0031308, v * 12.92, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - .055); im[r, x, :3] = np.clip(np.round(v * 255), 0, 255); every, put = np.zeros((2, n, n), bool); every[q["r"], q["c"]] = True; put[r, x] = True; fd, ft = nd.distance_transform_edt(~every, return_indices=True); pad = ~every & (fd < 5) & put[tuple(ft)]; im[pad] = im[ft[0][pad], ft[1][pad]]; Image.fromarray(im).save(dst + "/" + f); print(f, "고친 칸 %d, 바꾼 크기 90%% %.2f, 가장 크게 %.2f" % (len(on), np.percentile(np.abs(E[on]), 90), np.abs(E[on]).max()))
    for s_, (name, f) in enumerate(TURN):                                                                # 각도마다 다른 몫. 빛 지도는 칸이 성겨서 넓은 것만 담는다
        q = Q[s_ + 2]; n = q["size"]; X = q["X"] * 1000; t = cKDTree(base[s_][0]); E = base[s_][1][t.query(X)[1]]; V, U = np.zeros((5, len(X), 3)), np.zeros((5, len(X)))
        for yaw, out in R: j, D, u, face = out[s_ + 2]; lam = np.array([np.interp(np.clip(yaw, -t2, t2), yaws, np.eye(5)[k]) for k in range(5)]); g = lam[:, None] * np.clip(face, 0, 1); V[:, j] += ((np.clip(D, -o["most"], o["most"]) * u[:, None] - E[j])[None] * g[..., None]); U[:, j] += g
        im = np.asarray(Image.open(src + "/" + f)); L = im.reshape(-1, n, n, im.shape[2]).astype(float).copy(); every = np.zeros((n, n), bool); every[q["r"], q["c"]] = True; fd, ft = nd.distance_transform_edt(~every, return_indices=True); pad = ~every & (fd < 4); big = 0
        for k in range(5):
            on = U[k] > .05
            if not on.any(): continue
            tr = cKDTree(X[on]); near = np.flatnonzero(tr.query(X)[0] < 2.5); e, i = tr.query(X[near], k=min(16, on.sum())); g = np.exp(-(e / 1.2) ** 2 / 2) * np.minimum(U[k][on][i], 1); D = (V[k][on][i] / U[k][on][i][..., None] * g[..., None]).sum(1) / np.maximum(g.sum(1), 1e-9)[:, None] * st((2.5 - e[:, 0]) / 2)[:, None]; big = max(big, np.abs(D).max()); l = L[k]; l[q["r"][near], q["c"][near], :3] = np.clip(l[q["r"][near], q["c"][near], :3] + D * 127 / scale[s_], 0, 255); l[pad] = l[ft[0][pad], ft[1][pad]]
        Image.fromarray(np.clip(np.round(L), 0, 255).reshape(im.shape).astype(np.uint8)).save(dst + "/" + f); print(f, "각도마다 다른 몫, 가장 크게 %.2f" % big)


if __name__ == "__main__": settle(*sys.argv[2:8]) if sys.argv[1] == "--settle" else sliver(*sys.argv[2:6]) if sys.argv[1] == "--sliver" else hem(*sys.argv[2:7]) if sys.argv[1] == "--hem" else mend(*sys.argv[2:6]) if sys.argv[1] == "--mend" else join(*sys.argv[2:6]) if sys.argv[1] == "--join" else shade(*sys.argv[2:6]) if sys.argv[1] == "--shade" else main(*sys.argv[1:5])
