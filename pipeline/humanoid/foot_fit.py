"""발(또는 신발)을 사진의 카메라로 비춰서 사진과 견준다 (Claude가 정한 평가 방법).

실행: python3 pipeline/humanoid/foot_fit.py <설정.json> <모델.blend> <결과 이름> [bare|clothed]
- bare: 맨몸(hero-body)을 inputs/people/hero-body-a.png(앞), -a-left.png(왼쪽 옆), -a-back.png(뒤)와 견준다.
- clothed: 보이는 메시 모두(신발, 각반)를 hero-clothed-a.png(앞), -a-left.png(왼쪽 옆)와 견준다.
- 결과: <결과 이름>.json(수치)와 <결과 이름>.png(빨강: 모델의 윤곽, 주황: 옆모습의 건너편 다리, 초록 점: 사진에서 찾은
  가까운 발의 위 윤곽)

사진의 카메라 (원근)
- 사진은 원근으로 찍혀서, 옆모습에서 건너편 발의 바닥이 가까운 발보다 11 cm쯤 높이 비친다. 정사영으로 견주면 발등이
  4 cm 낮아 보였다. 수평인 카메라가 몸의 가운데에서 2.95 m 떨어져 0.948 m 높이에 있고 초점 거리가 3125 픽셀이라고
  두면, 이 높이 차이와 머리 꼭대기, 발바닥의 자리가 함께 맞는다. 네 사진은 같은 틀(1752×2336, 가운데 876열)이다.
- 세로는 모델의 가장 낮은 발바닥이 사진의 바닥에 오게 맞춘다(카메라의 높이와 거리는 어림한 값이다).
- 옆모습의 가로는 0.30 m 높이에서 왼다리의 뒤 끝이 사진과 같게 맞춘다.

사진의 발은 설정의 body.foot_fit.photo_toe_out(도)만큼 벌어져 있다. 모델의 발이 덜 벌어져 있으면, 견줄 때만 발뼈를
발목을 중심으로 수직축으로 돌려서 사진의 각도에 맞춘다.

재는 것
- 앞모습: 바닥에서 0.16 m 아래 두 발의 IoU, 높이마다 각 발의 안쪽과 바깥쪽 끝의 차이(모델 - 사진, cm).
- 옆모습: 가까운 왼발의 발꿈치와 발끝의 자리(+는 모델이 더 뒤), 발등의 위 윤곽의 차이(열마다, 평균).
  가까운 발의 위 윤곽은 열마다 바닥에서 위로 올라가며 사진의 윤곽이 끊기는 자리다(건너편 발과 사이가 뜬 곳만 쓴다).
- 뒷모습: 높이마다 발꿈치(와 그 너머로 보이는 발)의 폭.
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze import View  # noqa: E402

D, HC, F = 2.95, 0.948, 3125.0
CX, CY = 876.0, 1168.0
ZMAX = 0.45
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"


def near_foot_top(v, zmax=0.16):
    """옆모습에서 카메라에 가까운 발의 위 윤곽: [(열, 바닥의 z, 위 윤곽의 z)]. 바닥에 닿은 열에서 위로 올라가며 윤곽이
    끊기는 자리를 찾는다. 끊기지 않고 zmax까지 이어지는 열(건너편 발이나 다리와 붙은 곳)은 뺀다."""
    m = v.mask
    rtop = int(v.row(zmax))
    cols = np.where(m[rtop:int(v.bot) + 3].any(0))[0]
    out = []
    for c in range(cols.min(), cols.max() + 1):
        col = m[:, c]
        rows = np.where(col[rtop:int(v.bot) + 3])[0]
        if not len(rows):
            continue
        b = rtop + rows.max()
        if v.z(b) > 0.02:  # 바닥에 닿지 않은 열(건너편 발)
            continue
        r = b
        while r > rtop and col[r - 1]:
            r -= 1
        if r > rtop:
            out.append((int(c), float(v.z(b)), float(v.z(r))))
    return out


def edge(m):
    im = Image.fromarray(m.astype(np.uint8) * 255).filter(ImageFilter.FIND_EDGES).filter(ImageFilter.MaxFilter(3))
    return np.asarray(im) > 0


def raster(P, faces, Q, shape):
    im = Image.new("L", (shape[1], shape[0]), 0)
    d = ImageDraw.Draw(im)
    for fc in faces:
        d.polygon([tuple(Q[i]) for i in fc], fill=255)
    return np.asarray(im) > 0


def main():
    cfg_path, blend, outp = sys.argv[1:4]
    mode = sys.argv[4] if len(sys.argv) > 4 else "bare"
    cfg = json.load(open(cfg_path))
    body = cfg["body"]
    photo_out = body.get("foot_fit", {}).get("photo_toe_out", body.get("foot_toe_out", 0))
    turn = photo_out - body.get("foot_toe_out", 0)
    pre = "inputs/people/hero-body-a" if mode == "bare" else "inputs/people/hero-clothed-a"
    photos = {"앞": pre + ".png", "왼쪽 옆": pre + "-left.png"}
    if mode == "bare":
        photos["뒤"] = pre + "-back.png"

    bpy.ops.wm.open_mainfile(filepath=blend)
    rig = bpy.data.objects.get("rig")
    if rig:
        if rig.animation_data:
            rig.animation_data.action = None
            for t in rig.animation_data.nla_tracks:
                t.mute = True
        rig.data.pose_position = "POSE"
        for pb in rig.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        bpy.context.view_layer.update()
        if abs(turn) > 1e-6:
            # 발뼈를 발목(뼈의 머리)을 중심으로 수직축으로 돌린다. 왼발(+X)은 +, 오른발은 -가 바깥이다.
            for sd, sg in (("L", 1), ("R", -1)):
                pb = rig.pose.bones["foot." + sd]
                Mw = rig.matrix_world @ pb.matrix
                h = Mw.translation.copy()
                R = Matrix.Translation(h) @ Matrix.Rotation(math.radians(sg * turn), 4, "Z") @ Matrix.Translation(-h)
                pb.matrix = rig.matrix_world.inverted() @ R @ Mw
                bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    if mode == "bare":
        objs = [bpy.data.objects["hero-body"]]
    else:
        objs = [o for o in bpy.data.objects if o.type == "MESH" and not o.hide_render and not o.hide_get()]
    Ps, Fs, off = [], [], 0
    for o in objs:
        e = o.evaluated_get(dg)
        me = e.to_mesh()
        P = np.array([o.matrix_world @ v.co for v in me.vertices])
        Fc = np.array([list(p.vertices)[:4] + [list(p.vertices)[0]] * (4 - len(p.vertices)) for p in me.polygons])
        Ps.append(P)
        Fs.append(Fc + off)
        off += len(P)
        e.to_mesh_clear()
    P = np.concatenate(Ps)
    Fc = np.concatenate(Fs)
    low = (P[Fc][:, :, 2] < ZMAX).all(1)
    legs = {sd: Fc[low & (P[Fc][:, :, 0] * sg > 0).all(1)] for sd, sg in (("L", 1), ("R", -1))}
    allf = Fc[low]
    LOW = P[:, 2] < 0.05
    res = {"mode": mode, "photo_toe_out": photo_out, "turned_deg": turn}
    tiles = []

    # ---------- 앞모습
    v = View(photos["앞"], 1.90)
    dep = P[:, 1] + D
    Q = np.c_[CX + F * P[:, 0] / dep, CY - F * (P[:, 2] - HC) / dep]
    Q[:, 1] += v.bot - Q[LOW, 1].max()
    mf = {sd: raster(P, legs[sd], Q, v.mask.shape) for sd in "LR"}
    mm = mf["L"] | mf["R"]
    r_lo = int(v.row(0.16))
    pm = v.mask.copy()
    pm[:r_lo] = False
    m2 = mm.copy()
    m2[:r_lo] = False
    res["front_iou_feet"] = round(float((pm & m2).sum() / (pm | m2).sum()), 4)
    rows = []
    for z in (0.01, 0.02, 0.04, 0.06, 0.08, 0.10, 0.12, 0.14):
        r = min(int(v.row(z)), v.mask.shape[0] - 1)
        line = {}
        # 화면의 왼쪽이 오른발이다. 오른발은 왼쪽 끝이 바깥, 왼발은 오른쪽 끝이 바깥이다.
        for sd, half in (("R", slice(0, int(CX))), ("L", slice(int(CX), v.mask.shape[1]))):
            cp = np.where(v.mask[r, half])[0] + half.start
            cm = np.where(mf[sd][r])[0]
            if len(cp) and len(cm):
                lo, hi = (cm.min() - cp.min()) / v.S * 100, (cm.max() - cp.max()) / v.S * 100
                line[sd] = {"outer": round(float(-lo if sd == "R" else hi), 2),
                            "inner": round(float(hi if sd == "R" else -lo), 2)}
        rows.append({"z": z, **line})
    res["front_rows_cm"] = rows
    ov = np.asarray(Image.open(photos["앞"]).convert("RGB")).copy()
    ov[edge(mm)] = (235, 20, 20)
    tiles.append(("앞", Image.fromarray(ov).crop((int(CX - 0.45 * v.S), int(v.row(0.24)), int(CX + 0.45 * v.S),
                                                v.mask.shape[0]))))

    # ---------- 옆모습 (카메라는 +X, 가까운 발은 왼발)
    v = View(photos["왼쪽 옆"], 1.90)
    sel = P[(P[:, 0] > 0) & (np.abs(P[:, 2] - 0.30) < 0.004)]
    yb = sel[np.argmax(sel[:, 1])]
    cb = np.where(v.mask[int(v.row(0.30))])[0].max()
    yc = yb[1] - (cb - CX) * (D - yb[0]) / F
    dep = D - P[:, 0]
    Q = np.c_[CX + F * (P[:, 1] - yc) / dep, CY - F * (P[:, 2] - HC) / dep]
    Q[:, 1] += v.bot - Q[LOW & (P[:, 0] > 0), 1].max()
    mL = raster(P, legs["L"], Q, v.mask.shape)
    mR = raster(P, legs["R"], Q, v.mask.shape)
    tops = []
    nt = near_foot_top(v)
    for c, zb, zt in nt:
        rws = np.where(mL[:, c])[0]
        if not len(rws):
            continue
        rr = rws.max()
        while rr > 0 and mL[rr - 1, c]:
            rr -= 1
        tops.append((c, zt, float(v.z(rr))))

    def ext(m, z0, z1, side):
        a, b = int(v.row(z1)), int(v.row(z0)) + 1
        cs = np.where(m[a:b].any(0))[0]
        return cs.min() if side == "min" else cs.max()

    heel_m, heel_p = ext(mL, 0.015, 0.05, "max"), ext(v.mask, 0.015, 0.05, "max")
    toe_m = ext(mL, -0.01, 0.03, "min")
    toe_p = min(c for c, zb, zt in nt if zb < 0.01)
    t = np.array([(a, b) for c, a, b in tops])
    res.update(side_heel_cm=round(float((heel_m - heel_p) / v.S * 100), 2),
               side_toe_cm=round(float((toe_m - toe_p) / v.S * 100), 2),
               side_top_mean_abs_cm=round(float(np.mean(np.abs(t[:, 1] - t[:, 0])) * 100), 2) if len(t) else None,
               side_top_mean_cm=round(float(np.mean(t[:, 1] - t[:, 0]) * 100), 2) if len(t) else None,
               side_top_cols=len(t),
               side_tops=[[c, round(a * 100, 2), round(b * 100, 2)] for c, a, b in tops])  # 열, 사진, 모델 (cm)
    ov = np.asarray(Image.open(photos["왼쪽 옆"]).convert("RGB")).copy()
    ov[edge(mL)] = (235, 20, 20)
    ov[edge(mR) & ~mL] = (240, 150, 0)
    oi = Image.fromarray(ov)
    dd = ImageDraw.Draw(oi)
    for c, zb, zt in nt:
        r = v.row(zt)
        dd.ellipse((c - 2, r - 2, c + 2, r + 2), fill=(0, 200, 0))
    cs = np.where(mL[int(v.row(0.22)):].any(0))[0]
    tiles.append(("왼쪽 옆", oi.crop((int(cs.min()) - 80, int(v.row(0.24)), int(cs.max()) + 60, v.mask.shape[0]))))

    # ---------- 뒷모습
    if "뒤" in photos:
        v = View(photos["뒤"], 1.90)
        dep = D - P[:, 1]
        Q = np.c_[CX - F * P[:, 0] / dep, CY - F * (P[:, 2] - HC) / dep]
        Q[:, 1] += v.bot - Q[LOW, 1].max()
        m = raster(P, allf, Q, v.mask.shape)
        widths = []
        for z in (0.01, 0.02, 0.04, 0.06, 0.08, 0.10):
            r = int(v.row(z))
            row = {"z": z}
            for nm, half in (("R", slice(int(CX), v.mask.shape[1])), ("L", slice(0, int(CX)))):
                cp = np.where(v.mask[r, half])[0]
                cm = np.where(m[r, half])[0]
                if len(cp) and len(cm):
                    row[nm] = {"photo": round(float((cp.max() - cp.min()) / v.S * 100), 2),
                               "model": round(float((cm.max() - cm.min()) / v.S * 100), 2)}
            widths.append(row)
        res["back_widths_cm"] = widths
        ov = np.asarray(Image.open(photos["뒤"]).convert("RGB")).copy()
        ov[edge(m)] = (235, 20, 20)
        tiles.append(("뒤", Image.fromarray(ov).crop((int(CX - 0.45 * v.S), int(v.row(0.24)), int(CX + 0.45 * v.S),
                                                    v.mask.shape[0]))))

    json.dump(res, open(outp + ".json", "w"), ensure_ascii=False, indent=1)
    font = ImageFont.truetype(FONT, 22)
    hh = max(im.height for _, im in tiles)
    W = sum(im.width for _, im in tiles) + 10 * (len(tiles) - 1)
    out = Image.new("RGB", (W, hh + 34), "white")
    d = ImageDraw.Draw(out)
    x = 0
    for nm, im in tiles:
        out.paste(im, (x, 34))
        d.text((x + 6, 4), nm, fill="black", font=font)
        x += im.width + 10
    out.save(outp + ".png")
    print(f"앞모습 발 IoU {res['front_iou_feet']}")
    for r in rows:
        print("  z %.2f  " % r["z"] + "  ".join(f"{sd} 바깥 {r[sd]['outer']:+.1f} 안 {r[sd]['inner']:+.1f}" for sd in "RL"
                                              if sd in r))
    print(f"옆모습 발꿈치 {res['side_heel_cm']:+.1f} cm, 발끝 {res['side_toe_cm']:+.1f} cm (+는 모델이 더 뒤), "
          f"발등 위 윤곽의 차이 평균 {res['side_top_mean_cm']:+.1f} cm (절대값 {res['side_top_mean_abs_cm']:.1f}, "
          f"{res['side_top_cols']}열)")
    for r in res.get("back_widths_cm", []):
        print("  뒤 z %.2f  " % r["z"] + "  ".join(f"{nm}발 사진 {r[nm]['photo']:.1f} 모델 {r[nm]['model']:.1f}" for nm in "LR"
                                                if nm in r))


main()
