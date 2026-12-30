"""glb.py: 게임에 넣을 파일(<이름>.glb, <이름>-limb.png)을 쓴다.

쓰는 법: python3 pipeline/body/glb.py pipeline/body/lady.json <작업 폴더> <내보낼 폴더>
읽는 것: <작업 폴더>/bones.npz(뼈대, 가중치), down.npz(팔을 내린 몸과 뼈의 자리: 이 자세로 묶는다), move.npz(idle, walk),
         limb.png(paint.py), 그리고 0.1.102의 게임 파일(머리, 머리카락, 속눈썹: head.py)

게임의 조건 (game/godot/scripts/people.gd, pipeline/body/README.md):
- 메시 "<이름>": 재질 skin(0.1.102의 머리, 정점 색은 눈과 입이 열리는 정도), limb(몸의 그림), hair, strand. 메시 "<이름>_lash": 재질 lash.
- 그림은 파일 안에 넣지 않는다(게임이 재질 이름으로 png를 붙인다). 동작은 idle, walk. 뼈 head, neck, lid.L, lid.R을 이름으로 찾는다.
- 좌표: glTF는 y가 위다. 뼈의 월드 행렬은 C·M (0.1.102와 같은 규칙: 머리, 목, 눈꺼풀, 머리카락 뼈의 묶는 행렬이 0.1.102와 같아진다).
"""
import json, os, shutil, struct, sys
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as R
sys.path.insert(0, os.path.dirname(__file__))
import common as C
import head as HD
from shape import Template
from paint import tri_uv, normals

CB = np.array([[1.0, 0, 0], [0, 0, 1.0], [0, -1.0, 0]])                    # 모형 (x, -y 앞, z 위) → glTF (x, y 위, z 앞)


class Writer:
    """glTF 2.0 바이너리를 쓴다: 버퍼 하나에 모든 자료를 4바이트 경계로 붙인다"""
    def __init__(self):
        self.g = {"asset": {"version": "2.0", "generator": "viking-age-pack pipeline/body/glb.py"}, "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [],
                  "materials": [], "accessors": [], "bufferViews": [], "buffers": [], "skins": [], "animations": []}
        self.bin = bytearray()

    def view(self, data, target=None):
        while len(self.bin) % 4: self.bin += b"\0"
        v = {"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data)}
        if target: v["target"] = target
        self.bin += data; self.g["bufferViews"].append(v); return len(self.g["bufferViews"]) - 1

    def acc(self, arr, kind, comp, target=None, minmax=False, normalized=False):
        arr = np.ascontiguousarray(arr); bv = self.view(arr.tobytes(), target)
        a = {"bufferView": bv, "componentType": comp, "count": int(arr.shape[0]), "type": kind}
        if normalized: a["normalized"] = True
        if minmax: a["min"] = arr.reshape(len(arr), -1).min(0).tolist(); a["max"] = arr.reshape(len(arr), -1).max(0).tolist()
        self.g["accessors"].append(a); return len(self.g["accessors"]) - 1

    def material(self, name):
        for i, m in enumerate(self.g["materials"]):
            if m["name"] == name: return i
        self.g["materials"].append({"name": name, "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "metallicFactor": 0.0, "roughnessFactor": 0.8}})
        return len(self.g["materials"]) - 1

    def primitive(self, p):
        a = {"POSITION": self.acc(p["pos"].astype(np.float32), "VEC3", 5126, 34962, minmax=True),
             "NORMAL": self.acc(p["nrm"].astype(np.float32), "VEC3", 5126, 34962),
             "TEXCOORD_0": self.acc(p["uv"].astype(np.float32), "VEC2", 5126, 34962),
             "JOINTS_0": self.acc(p["joints"].astype(np.uint16), "VEC4", 5123, 34962),
             "WEIGHTS_0": self.acc(p["weights"].astype(np.float32), "VEC4", 5126, 34962)}
        if "color" in p: a["COLOR_0"] = self.acc(p["color"].astype(np.float32), "VEC4" if p["color"].shape[1] == 4 else "VEC3", 5126, 34962)
        return {"attributes": a, "indices": self.acc(p["tri"].reshape(-1).astype(np.uint32), "SCALAR", 5125, 34963), "material": self.material(p["name"])}

    def save(self, path):
        while len(self.bin) % 4: self.bin += b"\0"
        self.g["buffers"] = [{"byteLength": len(self.bin)}]
        js = json.dumps(self.g, ensure_ascii=False, separators=(",", ":")).encode()
        while len(js) % 4: js += b" "
        out = struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(self.bin)) + struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(self.bin), 0x004E4942) + bytes(self.bin)
        open(path, "wb").write(out)


def norm_w(j, w):
    """가중치를 큰 것부터 4개만 남기고 합을 1로"""
    o = np.argsort(-w, axis=1)[:, :4]; j = np.take_along_axis(j, o, 1); w = np.take_along_axis(w, o, 1)
    w = w / np.maximum(w.sum(1, keepdims=True), 1e-9); w[w.sum(1) == 0, 0] = 1.0
    return j, w


def limb_mesh(cfg, tp, hp, dn, bn):
    """몸의 그림이 맡는 사각형: 점을 UV의 이음매에서 나누고, 살 밑에 깔리는 고리의 안쪽 점은 조금 안으로 넣는다"""
    z = np.load(C.at(cfg["shape"]["template"])); uv_all = z["uv"]
    allq = tp.f[tp.group == 0]; Tall = np.concatenate([allq[:, [0, 1, 2]], allq[:, [0, 2, 3]]]); Tall = Tall[Tall[:, 1] != Tall[:, 2]]
    V = dn["v"]; Nall = normals(V, Tall)                                           # 법선은 머리까지 이어진 몸 전체에서 셈해서, 경계에서 꺾이지 않게 한다
    V = V.copy(); V[hp["sink"]] -= Nall[hp["sink"]] * cfg["head_reuse"]["sink"]
    class Q: pass
    q = Q(); q.f, q.ft = tp.f[hp["limb_quads"]], z["ft"][hp["limb_quads"]]
    T, Tt = tri_uv(q)
    pairs = np.stack([T.reshape(-1), Tt.reshape(-1)], 1); uniq, inv = np.unique(pairs, axis=0, return_inverse=True)
    vi, ti = uniq[:, 0], uniq[:, 1]
    uv = uv_all[ti].copy(); uv[:, 1] = 1 - uv[:, 1]                               # glTF의 v는 위에서 아래로
    j, w = norm_w(bn["j"][vi].astype(np.int64), bn["w"][vi].astype(np.float64))
    return {"name": "limb", "pos": V[vi], "nrm": Nall[vi], "uv": uv, "joints": j, "weights": w, "tri": inv.reshape(-1, 3), "src": vi}


def head_mesh(hp, names, part, bn=None, dnv=None):
    """0.1.102의 부분을 꺼낸다. 뼈는 이름으로 새 뼈대에 잇는다. bn을 주면 몸의 점은 새 가중치를 쓰고, 잘게 나눈 점은 가까운 몸의 점에서 옮긴다"""
    p = hp["parts"][part]; tri = p["tri"]
    if part == "skin": tri = tri[hp["skin_keep"]]
    used = np.unique(tri); remap = -np.ones(len(p["pos"]), np.int64); remap[used] = np.arange(len(used))
    idx = {n: i for i, n in enumerate(names)}
    missing = sorted(set(p["joints"][used][p["weights"][used] > 0].tolist()) - set(idx))
    if missing: raise SystemExit("새 뼈대에 없는 뼈: %s" % missing)
    j = np.vectorize(lambda n: idx.get(n, 0))(p["joints"][used]).astype(np.int64); w = p["weights"][used].astype(np.float64)
    if bn is not None:
        bo = hp["skin_body"][used]; body = bo >= 0
        aid = np.zeros(len(used), bool)
        # 눈알, 이, 혀는 0.1.102의 가중치(머리)를 그대로 둔다. 살의 몸의 점은 새 가중치, 잘게 나눈 점은 가까운 몸의 점 셋에서 거리로 섞는다
        tp_body = hp["tp_body"]; aid[body] = ~tp_body[bo[body]]
        lidded = (np.isin(p["joints"][used], ("lid.L", "lid.R")) & (p["weights"][used] > 0)).any(1)      # 눈꺼풀은 0.1.102의 가중치를 지킨다. 새 가중치로 덮으면 살이 눈꺼풀의 뼈를 12%만 따라가서, 눈을 감아도 속눈썹만 내려오고 눈은 떠 있었다(0.1.147~0.1.172)
        sb = body & ~aid
        jj = np.zeros((len(used), 4), np.int64); ww = np.zeros((len(used), 4))
        jj[sb], ww[sb] = bn["j"][bo[sb]], bn["w"][bo[sb]]
        fine = ~body
        if fine.any():
            src = np.nonzero(tp_body)[0]; src = src[hp["same"][src]]
            d, k = cKDTree(dnv[src]).query(p["pos"][used][fine], k=3); k = src[k]; wk = 1 / np.maximum(d, 1e-5); wk /= wk.sum(1, keepdims=True)
            acc = np.zeros((fine.sum(), len(names)))
            for c in range(3):
                for s in range(4): np.add.at(acc, (np.arange(fine.sum()), bn["j"][k[:, c], s].astype(np.int64)), wk[:, c] * bn["w"][k[:, c], s])
            o = np.argsort(-acc, 1)[:, :4]; jj[fine] = o; ww[fine] = np.take_along_axis(acc, o, 1)
            helper = np.zeros(len(used), bool); helper[np.nonzero(fine)[0]] = hp["fine_helper"][used][fine]
            keep_old = helper | aid | lidded
            jj[keep_old], ww[keep_old] = j[keep_old], w[keep_old]
        else:
            keep_old = aid | lidded; jj[keep_old], ww[keep_old] = j[keep_old], w[keep_old]
        j, w = jj, ww
    j, w = norm_w(j, w)
    if part == "skin" and "lid.L" in idx:
        for nm in ("lid.L", "lid.R"):
            most = np.where(j == idx[nm], w, 0).sum(1).max()
            if most < .8: raise SystemExit("눈꺼풀의 살이 %s를 %.2f만 따라간다. 눈이 감기지 않는다" % (nm, most))
    out = {"name": part, "pos": p["pos"][used], "nrm": p["nrm"][used], "uv": p["uv"][used], "joints": j, "weights": w, "tri": remap[tri]}
    if "color" in p: out["color"] = p["color"][used]
    return out


def no_fins(p, thin):
    """등에서 뒤로 세워 둔 잔머리 판(좌우 폭이 thin m보다 얇은 조각)을 뺀다. 드레스를 입은 등의 옆 윤곽을 맡던 판인데, 게임은 옆에서 이 판을 감추고 뒤 45도에서만 옅게 그려서 맨살 위에 반투명한 띠로 보였다(12-29)"""
    if not thin: return p
    import scipy.sparse as sp
    from scipy.sparse.csgraph import connected_components
    key = np.unique(np.round(p["pos"] * 1e5).astype(int), axis=0, return_inverse=True)[1].ravel(); t = key[p["tri"]]; e = np.concatenate([t[:, :2], t[:, 1:]]); n, lab = connected_components(sp.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (key.max() + 1,) * 2)); lab = lab[key]
    wide = np.array([np.ptp(p["pos"][lab == i, 0]) for i in range(n)]); tri = p["tri"][wide[lab[p["tri"][:, 0]]] > thin]; used = np.unique(tri); new = np.zeros(len(p["pos"]), int); new[used] = np.arange(len(used)); print("뒤로 세워 둔 잔머리 판 %d개를 뺌 (모두 %d개)" % ((wide <= thin).sum(), n))
    return {**{k: (v[used] if isinstance(v, np.ndarray) and len(v) == len(p["pos"]) else v) for k, v in p.items()}, "tri": new[tri]}


def shoulder_line(P, x, neck):
    """몸을 앞에서 볼 때 어깨선의 높이(m)를 옆 자리 x마다 읽는다. 목에 가까운 곳(neck 안쪽)은 목이 아니라 어깨가 시작하는 높이로 둔다. 좌우의 평균을 써서 양쪽을 같게 자른다"""
    at = np.arange(neck, .2, .01); top = [np.mean([P[(np.abs(P[:, 0] * s - a) < .008) & (P[:, 2] > np.median(P[:, 2])), 2].max() for s in (1, -1)]) for a in at]; top = np.convolve(np.pad(top, 1, "edge"), (.25, .5, .25), "valid")
    return np.interp(np.abs(x), at, top)


def cut_off(p, own, f):
    """own인 삼각형에서 f가 0보다 작은 쪽을 잘라 낸다. 걸친 삼각형은 f = 0인 선에서 나누므로 자른 자리가 톱니가 되지 않는다"""
    keep = p["tri"][~own | (f[p["tri"]] >= 0).all(1)].tolist(); cut = p["tri"][own & (f[p["tri"]] < 0).any(1) & (f[p["tri"]] >= 0).any(1)]; n = len(p["pos"]); made, ends = {}, []
    def on(a, b):
        k = (min(a, b), max(a, b))
        if k not in made: made[k] = n + len(ends); ends.append((k[0], k[1], f[k[0]] / (f[k[0]] - f[k[1]])))
        return made[k]
    for t in cut:
        while not (f[t[0]] >= 0 and f[t[2]] < 0): t = np.roll(t, 1)                             # 남는 점이 맨 앞에, 잘리는 점이 맨 뒤에 오게 돌린다
        a, b, c = map(int, t)
        if f[b] >= 0: m, o = on(b, c), on(a, c); keep += [[a, b, m], [a, m, o]]
        else: keep.append([a, on(a, b), on(a, c)])
    out = {k: v for k, v in p.items()}
    if ends:
        a, b, r = np.array([e[0] for e in ends]), np.array([e[1] for e in ends]), np.array([e[2] for e in ends])[:, None]; mix = lambda v: np.concatenate([v, (v[a] * (1 - r) + v[b] * r).astype(v.dtype)])
        for k in ("pos", "nrm", "uv", "color"):
            if k in p: out[k] = mix(p[k])
        out["nrm"][n:] /= np.linalg.norm(out["nrm"][n:], axis=1, keepdims=True); B = p["joints"].max() + 1; W = np.zeros((n, B)); np.add.at(W, (np.arange(n)[:, None], p["joints"]), p["weights"]); W = W[a] * (1 - r) + W[b] * r; o = np.argsort(-W, 1)[:, :4]; j, w = norm_w(o, np.take_along_axis(W, o, 1))
        out["joints"] = np.concatenate([p["joints"], j]); out["weights"] = np.concatenate([p["weights"], w])
    tri = np.array(keep); used = np.unique(tri); new = np.zeros(len(out["pos"]), int); new[used] = np.arange(len(used))
    return {**{k: (v[used] if isinstance(v, np.ndarray) and len(v) == len(out["pos"]) else v) for k, v in out.items()}, "tri": new[tri]}


def to_g(p):
    q = dict(p); q["pos"] = p["pos"] @ CB.T; q["nrm"] = p["nrm"] @ CB.T; return q


def main(cfg_path, out, dest):
    cfg = C.config(cfg_path); E = cfg["export"]; who = E["name"]
    tp = Template.of(cfg); dn = np.load(os.path.join(out, "down.npz")); bn = np.load(os.path.join(out, "bones.npz")); mv = np.load(os.path.join(out, "move.npz"))
    names = [str(x) for x in bn["names"]]; parent = bn["parent"]; rest = dn["rest"]; assert names == [str(x) for x in mv["names"]]
    hp = HD.band_rim(cfg, HD.lobe_shade(cfg, HD.uv_patch(cfg, HD.hair_warp(cfg, HD.ear_set(cfg, HD.smooth_spots(cfg, HD.lid_down(cfg, HD.lash_curl(cfg, HD.ear_twin(cfg, HD.head_parts(cfg, out)))))))))); hp["tp_body"] = tp.body
    # 잘게 나눈 점 가운데 눈과 입속(도우미)인 것: 그 점을 쓰는 남긴 삼각형이 모두 몸의 면에서 멀다
    sk = hp["parts"]["skin"]; hp["fine_helper"] = np.zeros(len(sk["pos"]), bool)
    d, _ = cKDTree(dn["v"][tp.body]).query(sk["pos"]); hp["fine_helper"] = (hp["skin_body"] < 0) & (d > cfg["head_reuse"]["helper_gap"] * 2)
    limb = limb_mesh(cfg, tp, hp, dn, bn)
    before = limb["pos"].copy()
    if "arm_round" in cfg:
        import armround
        at = {n: rest[i][:3, 3] for i, n in enumerate(names)}; arm = {s: np.isin(limb["joints"], [i for i, n in enumerate(names) if n.endswith("." + s) and n.startswith(("upper_arm", "forearm", "hand", "thumb", "finger", "f_"))]) for s in "LR"}
        for r in [cfg["arm_round"]] + [cfg["arm_round"][k] for k in ("fore",) if k in cfg["arm_round"]]: limb = armround.turn(limb, r, at, {s: (limb["weights"] * arm[s]).sum(1) for s in "LR"})
    if "deltoid" in cfg:
        import deltoid; limb = deltoid.sculpt(limb, cfg["deltoid"])
    if "toes" in cfg:                                                             # 바탕의 길고 벌어진 발가락을 원본처럼 짧고 가지런하게 모은다(12-30)
        import toes; q = toes.shape(dn["v"], toes.template_weight(tp), tp.tris if hasattr(tp, "tris") else np.load(os.path.join(out, "shape.npz"))["tris"], cfg["toes"]); limb["pos"] = limb["pos"] + (q - dn["v"])[limb["src"]].astype(limb["pos"].dtype)
    if any(k in cfg for k in ("arm_round", "deltoid", "toes")):                                     # 옮긴 점의 법선만 다시 잰다
        one, back = np.unique(limb["src"], return_index=True)[1], np.unique(limb["src"], return_inverse=True)[1]; Nr = normals(limb["pos"][one], back[limb["tri"]]); moved = np.linalg.norm(limb["pos"] - before, axis=1) > 1e-5; limb["nrm"] = np.where(moved[:, None], Nr[back], limb["nrm"])
    if "fine" in cfg:
        import fine; limb = fine.refine(limb, cfg["fine"])
    if "upper_back" in cfg:                                                        # 어깨뼈 높이의 윗등이 모나게 튀어나온 것을 들인다(12-30)
        import upperback; limb = upperback.soften(limb, cfg["upper_back"])
    HD.temple(cfg, hp); skin = head_mesh(hp, names, "skin", bn, dn["v"])
    hair, strand, lash = (head_mesh(hp, names, k) for k in ("hair", "strand", "lash")); strand = no_fins(strand, cfg.get("hair", {}).get("fins"))
    hair = HD.band_tuck(cfg, skin, hair)                                          # 머리띠의 끝이 귀를 덮지 않고 귀 뒤로 들어간다
    if cfg.get("hair", {}).get("back"):                                                     # 어깨 아래의 머리: 옆에서 보면 원본보다 12~20 mm 얇고, 뒤에서 보면 아래로 갈수록 좁아지지 않았다(12-29). 높이마다 뒤로 밀고 가운데로 모은다
        HB = cfg["hair"]["back"]; q = hair["pos"]; z = q[:, 2].copy(); at = lambda k: np.interp(z, *np.array(sorted(HB[k]), float).T); back = q[:, 1] > HB["behind"]; q[:, 1] += at("push") * back; q[:, 0] *= np.where(back, at("narrow"), 1)
        print("흘러내린 머리의 아래: 뒤로 가장 많이 %.0f mm 밀고, 폭을 가장 많이 %.0f%%로 좁힘" % (at("push").max() * 1000, at("narrow").min() * 100))
    LC = cfg.get("hair", {}).get("lining_cut")
    if LC:
        # 흘러내린 머리의 안쪽 면(그림의 오른쪽 위 칸, 짙은 갈색)과 바로 옆 칸(목 옆에서 앞을 보는 면): 어깨 뒤로 숨는 아래쪽이, 등이 드러난 몸에서는 성긴 옆 가닥 사이로
        # 어두운 네모 조각으로 보였다(12-28). 삼각형을 통째로 뺐더니 앞에서 어깨선 위로 톱니가 드러났다(사용자가 12-29에 짚음). 어깨선 바로 아래의 선에서 삼각형을 나눠 자른다
        c = hair["uv"][hair["tri"]].mean(1); own = (c[:, 0] > 0.754) & (c[:, 1] < 0.17); before = len(hair["tri"]); q = hair["pos"]
        hair = cut_off(hair, own, q[:, 2] - shoulder_line(limb["pos"], q[:, 0], LC["neck"]) + LC["under"]); print("흘러내린 머리의 안쪽 면: 어깨선의 %.0f mm 아래에서 자름 (삼각형 %d → %d개)" % (LC["under"] * 1000, before, len(hair["tri"])))
    if cfg.get("hair", {}).get("hug"):
        import hairhug; hair = hairhug.hug(hair, cfg["hair"]["hug"])
    if "neck_slim" in cfg:
        import neckslim; far = []
        for nm in ("skin", "limb", "hair", "strand"): q, d = neckslim.slim(locals()[nm], cfg["neck_slim"]); far.append("%s %.1f" % (nm, d.max() * 1000)); skin, limb, hair, strand = (q if nm == k else v for k, v in (("skin", skin), ("limb", limb), ("hair", hair), ("strand", strand)))
        print("목을 좁힘: 가장 많이 들인 거리(mm) " + ", ".join(far))
    HR = cfg.get("hair", {})                                                                # 옆머리를 손본다(hairopen.py, 12-30): 좁은 쪽을 넓히고, 앞끝을 승모의 등성이 뒤로 물리고, 잔머리 띠를 붙인다
    if any(k in HR for k in ("even", "open", "tuck")): import hairopen
    if "even" in HR: hair["pos"] = hairopen.even(hair["pos"], HR["even"])
    if "open" in HR:
        HO = HR["open"]; body = np.r_[limb["pos"], skin["pos"]]; bn = np.r_[limb["nrm"], skin["nrm"]]; line = hairopen.edges(hair["pos"], HO)
        for nm, q in (("머리카락", hair), ("잔머리", strand)): d = hairopen.pull(q["pos"], line, HO, body, bn); d = np.where(HD.on_band(cfg, q["uv"])[:, None], q["pos"], d); far = np.linalg.norm(d - q["pos"], axis=1); print("%s의 앞끝을 뒤로 물림: 가장 많이 %.0f mm, 1 cm 넘게 옮긴 점 %d개" % (nm, far.max() * 1000, (far > .01).sum())); q["pos"] = d
    if "tuck" in HR:
        from PIL import Image; strand["pos"] = hairopen.tuck(strand, hair["pos"], np.asarray(Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", HR["tuck"]["texture"])).convert("RGBA"))[..., 3] / 255., HR["tuck"])
    w = Writer()
    # 뼈: 노드의 자리는 부모에 대한 상대값 (뿌리만 C를 곱한다)
    Wg = np.einsum("ij,njk->nik", np.block([[CB, np.zeros((3, 1))], [np.zeros((1, 3)), np.ones((1, 1))]]), rest)
    base = len(w.g["nodes"])
    for i, n in enumerate(names):
        L = Wg[i] if parent[i] < 0 else np.linalg.inv(rest[parent[i]]) @ rest[i]
        node = {"name": n, "translation": L[:3, 3].tolist(), "rotation": R.from_matrix(L[:3, :3]).as_quat().tolist()}
        kids = [base + c for c in range(len(names)) if parent[c] == i]
        if kids: node["children"] = kids
        w.g["nodes"].append(node)
    ibm = np.linalg.inv(Wg).transpose(0, 2, 1).astype(np.float32)                 # glTF는 열 우선
    w.g["skins"].append({"joints": list(range(base, base + len(names))), "inverseBindMatrices": w.acc(ibm.reshape(len(names), 16), "MAT4", 5126), "skeleton": base})
    w.g["meshes"].append({"name": who, "primitives": [w.primitive(to_g(p)) for p in (skin, limb, hair, strand)]})
    w.g["meshes"].append({"name": who + "_lash", "primitives": [w.primitive(to_g(lash))]})
    m0 = len(w.g["nodes"]); w.g["nodes"] += [{"name": who, "mesh": 0, "skin": 0}, {"name": who + "_lash", "mesh": 1, "skin": 0}]
    w.g["nodes"].append({"name": who + "_rig", "children": [base, m0, m0 + 1]}); w.g["scenes"][0]["nodes"] = [len(w.g["nodes"]) - 1]
    # 동작: 뼈마다 회전과 자리. 뿌리는 C를 곱한다
    qC = R.from_matrix(CB)
    for clip in E["clips"]:
        Q, P, fps = mv[clip + ".Q"], mv[clip + ".P"], float(mv["fps"]); F = len(Q)
        t = (np.arange(F + 1) / fps).astype(np.float32)                           # 끝에 첫 장면을 한 번 더 붙여서 이음매 없이 돈다
        Qc = np.concatenate([Q, Q[:1]]); Pc = np.concatenate([P, P[:1]])
        tin = w.acc(t, "SCALAR", 5126, minmax=True); samplers, channels = [], []
        for i in range(len(names)):
            q, p = Qc[:, i], Pc[:, i]
            if parent[i] < 0: q = (qC * R.from_quat(q)).as_quat(); p = p @ CB.T
            q = fix_sign(q)
            for path, val, kind in (("rotation", q, "VEC4"), ("translation", p, "VEC3")):
                if path == "translation" and parent[i] >= 0 and np.abs(val - val[0]).max() < 1e-6 and np.abs(val[0] - (np.linalg.inv(rest[parent[i]]) @ rest[i])[:3, 3]).max() < 1e-6: continue
                samplers.append({"input": tin, "output": w.acc(val.astype(np.float32), kind, 5126), "interpolation": "LINEAR"})
                channels.append({"sampler": len(samplers) - 1, "target": {"node": base + i, "path": path}})
        w.g["animations"].append({"name": clip, "samplers": samplers, "channels": channels})
    os.makedirs(dest, exist_ok=True); path = os.path.join(dest, who + ".glb"); w.save(path)
    shutil.copy(os.path.join(out, "limb.png"), os.path.join(dest, who + "-limb.png"))
    if (cfg.get("neck_turn") or {}).get("on"): shutil.copy(C.at(cfg["neck_turn"]["map"]), os.path.join(dest, who + "-turn-neck.png"))      # 목의 각도별 빛의 지도(neckturn.py)
    # 확인: 쓴 파일을 다시 읽어 동작을 풀고, 뼈의 자리가 move.npz와 같은지 본다 (예전의 move.npz로 쓴 파일을 내지 않게)
    import judge
    gl = judge.Glb(path)
    for clip in E["clips"]:
        _, Wf = gl.sample(clip); Wm = mv[clip + ".W"]; n = min(len(Wf), len(Wm))
        err = max(np.abs(gl.joint(Wf, b)[:n] - Wm[:n, i, :3, 3] @ CB.T).max() for i, b in enumerate(names))
        print("  다시 읽은 %s: 뼈의 자리가 move.npz와 가장 크게 다른 곳 %.3f mm" % (clip, err * 1000))
        if err > 1e-3: raise SystemExit("내보낸 동작이 move.npz와 다르다")
    fit = (cfg.get("shoulder_fit") or {}).get("on") or []
    if fit: import shoulderfit; shoulderfit.fit(path, path, cfg["shoulder_fit"], [x for x in fit if x != "line"])      # 어깨를 원본의 옆모습에 맞춰 깎고 관절을 옮긴다. 확인을 마친 뒤에 한다
    if (cfg.get("upper_back") or {}).get("fair"): import upperback; upperback.fair(path, path, cfg["upper_back"]["fair"])      # 목덜미부터 어깨뼈 밑까지를 한 곡선으로 잇는다. 서 있는 자세에서 재므로 GLB를 쓴 다음에 한다
    if "shoulder_round" in cfg: import roundness; roundness.fair(path, path, cfg["shoulder_round"])      # 어깨와 윗등의 잔굴곡을 없애 둥글게 한다(사용자, 12-30)
    if "line" in fit: shoulderfit.fit(path, path, cfg["shoulder_fit"], ["line"])           # 둥글게 펴는 단계가 어깨의 바깥선을 다시 정하므로 그다음에 원본의 선에 맞춘다
    if "lay" in HR: import hairlay; hairlay.lay(path, path, HR["lay"])                      # 어깨 아래의 머리카락을 등에 얹고 옆에서 본 두께를 맞춘다
    if "lens" in HR: import hairlens; hairlens.lens(path, path, HR["lens"])                  # 흘러내린 머리카락의 단면을 빈 상자에서 가운데가 도톰한 모양으로 바꾼다
    if "curtain" in HR: import haircurtain; haircurtain.curtain(path, path, HR["curtain"], HR["locks"])      # 흘러내린 머리카락의 아래쪽을 고른 새 메시로 바꾼다. 텍스처는 이다음에 hairback.py가 칠한다
    tri = sum(len(p["tri"]) for p in (skin, limb, hair, strand, lash)); vert = sum(len(p["pos"]) for p in (skin, limb, hair, strand, lash))
    print("%s: %.1f MB, 점 %d, 삼각형 %d (살 %d, 몸 %d, 머리카락 %d, 가닥 %d, 속눈썹 %d), 뼈 %d, 동작 %s"
          % (path, os.path.getsize(path) / 1e6, vert, tri, len(skin["tri"]), len(limb["tri"]), len(hair["tri"]), len(strand["tri"]), len(lash["tri"]), len(names), E["clips"]))


def fix_sign(q):
    """이웃한 장면의 사원수가 반대쪽을 가리키지 않게(보간이 먼 길로 돌지 않게) 부호를 맞춘다"""
    q = q.copy()
    for i in range(1, len(q)):
        if np.dot(q[i], q[i - 1]) < 0: q[i] = -q[i]
    return q


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
