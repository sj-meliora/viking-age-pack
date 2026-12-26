#!/usr/bin/env python3
"""motion.py가 .blend에 넣은 동작을 뼈마다의 행렬로 구워서 bones.npz로 적는다.

실행: python3 pipeline/people/bake.py <설정.json> <출력 폴더>
"""
import os
import sys

import bpy
import numpy as np

import conf  # 이 폴더의 conf.py


def main():
    cfg = conf.load(sys.argv[1]); out = sys.argv[2]
    bpy.ops.wm.open_mainfile(filepath=os.path.join(out, cfg["name"] + ".blend"))
    rig = bpy.data.objects["rig"]
    names = [str(n) for n in np.load(os.path.join(out, "rig.npz"))["names"]]
    ob = {o for o in bpy.data.objects if o.type == "MESH"}
    for o in ob:
        bpy.data.objects.remove(o)
    res = {}
    for t in list(rig.animation_data.nla_tracks):
        t.mute = True
    for act in bpy.data.actions:
        rig.animation_data.action = act
        if hasattr(act, "slots") and len(act.slots):
            rig.animation_data.action_slot = act.slots[0]
        a, b = (int(round(q)) for q in act.frame_range)
        M = np.zeros((b - a + 1, len(names), 4, 4))
        for f in range(a, b + 1):
            bpy.context.scene.frame_set(f)
            for i, n in enumerate(names):
                if n in rig.pose.bones:
                    M[f - a, i] = np.array(rig.pose.bones[n].matrix)
        res[act.name] = M
        print("%s: %d프레임, 처음과 끝의 차이 %.1f mm" % (act.name, len(M), 1000 * np.abs(M[0, :, :3, 3] - M[-1, :, :3, 3]).max()))
    np.savez_compressed(os.path.join(out, "bones.npz"), **res)


if __name__ == "__main__":
    main()
