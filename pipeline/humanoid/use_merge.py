"""가구를 쓰는 동작(허리띠의 늘어진 끝까지 구운 것)을 옷 입은 blend에 넣는다. (#47)

실행: python3 pipeline/humanoid/use_merge.py <옷 입은.blend> <동작이 든.blend> <출력.blend>

belt_strap.py가 남긴 파일에는 허리띠까지만 있고 바지와 신발이 없다. use_export.py와 lap.py는 옷을 모두 입은 파일을 읽는다.
"""
import sys

import bpy

src, use, out = sys.argv[1:4]
NAMES = ["sit_down", "sit", "sit_up", "bed_down", "lie", "bed_up"]
bpy.ops.wm.open_mainfile(filepath=src)
rig = bpy.data.objects["rig"]; ad = rig.animation_data
with bpy.data.libraries.load(use) as (h, t):
    t.actions = list(NAMES)
for tr in list(ad.nla_tracks):
    ad.nla_tracks.remove(tr)
for n in NAMES:
    tr = ad.nla_tracks.new(); tr.name = n; tr.strips.new(n, 1, bpy.data.actions[n]); tr.mute = True
for pb in rig.pose.bones:
    pb.rotation_mode = "QUATERNION"
bpy.ops.wm.save_as_mainfile(filepath=out)
print(out, [a.name for a in bpy.data.actions if a.name in NAMES])
