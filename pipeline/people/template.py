#!/usr/bin/env python3
"""MakeHuman의 기본 사람(CC0)에서 인물의 바탕 메시를 만든다.

실행: python3 pipeline/people/template.py <설정.json> <MakeHuman의 makehuman/data 폴더>

기본 메시(base.obj)에 설정의 template.targets를 비율대로 더하고(나이, 성별, 체형), 바닥에서 정수리까지를 설정의
height에 맞춘다. 몸(body)과 눈알, 속눈썹만 남기고, 관절의 자리와 뼈마다의 가중치도 함께 적는다.
결과는 pipeline/templates/makehuman/body-<이름>.npz 한 파일이라서, 다음 단계부터는 MakeHuman의 저장소가 없어도 된다.

좌표: x는 인물의 왼쪽, y는 뒤(얼굴은 -y), z는 위. 단위는 m.
"""
import json
import os
import sys

import numpy as np

import conf  # 이 폴더의 conf.py

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
KEEP = ["body", "helper-l-eye", "helper-r-eye", "helper-l-eyelashes-1", "helper-l-eyelashes-2",
        "helper-r-eyelashes-1", "helper-r-eyelashes-2"]


def load_obj(path):
    v, vt, f, ft, g, cur = [], [], [], [], [], None
    for line in open(path):
        t = line.split()
        if not t:
            continue
        if t[0] == "v":
            v.append([float(x) for x in t[1:4]])
        elif t[0] == "vt":
            vt.append([float(x) for x in t[1:3]])
        elif t[0] == "g":
            cur = t[1]
        elif t[0] == "f":
            q = [a.split("/") for a in t[1:]]
            f.append([int(a[0]) - 1 for a in q])
            ft.append([int(a[1]) - 1 for a in q])
            g.append(cur)
    return np.array(v), np.array(vt), np.array(f), np.array(ft), np.array(g)


def main():
    cfg = conf.load(sys.argv[1])
    data = sys.argv[2]
    tc = cfg["template"]
    v, vt, f, ft, g = load_obj(os.path.join(data, "3dobjs", "base.obj"))
    for name, k in tc["targets"].items():
        n = 0
        for line in open(os.path.join(data, "targets", name)):
            if line.startswith("#") or not line.strip():
                continue
            t = line.split()
            v[int(t[0])] += k * np.array([float(x) for x in t[1:4]])
            n += 1
        print(name, k, n)
    p = np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1) * 0.1
    body = np.unique(f[g == "body"])
    lo, hi = p[body, 2].min(), p[body, 2].max()
    p = (p - [0, 0, lo]) * cfg["height"] / (hi - lo)
    sk = json.load(open(os.path.join(data, "rigs", "default.mhskel")))
    we = json.load(open(os.path.join(data, "rigs", "default_weights.mhw")))["weights"]
    joints = {k: p[i].mean(0) for k, i in sk["joints"].items()}
    bones = list(sk["bones"])
    heads = np.array([joints[sk["bones"][b]["head"]] for b in bones])
    tails = np.array([joints[sk["bones"][b]["tail"]] for b in bones])
    keep = np.isin(g, KEEP)
    keep[json.load(open(os.path.join(ROOT, "pipeline", "templates", "makehuman", "hidden_faces.json")))["faces"]] = False
    used = np.unique(f[keep])
    new = np.full(len(p), -1)
    new[used] = np.arange(len(used))
    ut = np.unique(ft[keep])
    nt = np.full(len(vt), -1)
    nt[ut] = np.arange(len(ut))
    wi, wb, wv = [], [], []
    for b, name in enumerate(bones):
        for i, w in we.get(name, []):
            if new[i] >= 0:
                wi.append(new[i]); wb.append(b); wv.append(w)
    groups = [KEEP.index(x) for x in g[keep]]
    out = os.path.join(ROOT, "pipeline", "templates", "makehuman", "body-%s.npz" % cfg["name"])
    np.savez_compressed(out, v=p[used].astype("f4"), base=used.astype("i4"), uv=vt[ut].astype("f4"), f=new[f[keep]].astype("i4"),
                        ft=nt[ft[keep]].astype("i4"), group=np.array(groups, "i1"), groups=np.array(KEEP),
                        bones=np.array(bones), heads=heads.astype("f4"), tails=tails.astype("f4"),
                        wi=np.array(wi, "i4"), wb=np.array(wb, "i2"), wv=np.array(wv, "f4"))
    print(out, os.path.getsize(out), "정점", len(used), "면", keep.sum())


if __name__ == "__main__":
    main()
