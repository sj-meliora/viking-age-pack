#!/usr/bin/env python3
"""이 환경의 시험이 폰과 같은 텍스처를 보게 한다 (#26).

Godot은 그림을 컴퓨터의 형식(BC7)과 폰의 형식(ASTC)으로 함께 불러들이고, 이 환경에서는 BC7을 읽는다. CPU로 그리는
렌더러는 BC7을 화소마다 소프트웨어로 풀어서 한 장을 그리는 데 두 배 가까이 걸린다. ASTC는 이 렌더러가 읽지 못해서, 엔진이
게임을 켤 때 한 번만 풀어 둔다. 그래서 ASTC의 결과를 BC7의 자리에 넣으면 폰과 같은 그림을 빠르게 그린다.
불러들이기(--import)를 한 뒤에 돌린다. 이미 바꾼 것은 건너뛴다. 게임의 파일(assets)은 건드리지 않고, .godot의 캐시만 바꾼다.

쓰는 법: python3 tools/phone_textures.py
"""
import glob, hashlib, os, re, shutil
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
n = 0
for imp in glob.glob(here + "/assets/**/*.import", recursive=True):
    s = open(imp).read()
    m = re.search(r"^dest_files=\[(.*)\]", s, re.M)
    if not m: continue
    dest = [here + "/" + p.replace("res://", "") for p in re.findall(r'"([^"]+)"', m.group(1))]
    pairs = [(a, a.replace(".astc.ctex", ".bptc.ctex")) for a in dest if a.endswith(".astc.ctex")]
    pairs = [(a, b) for a, b in pairs if b in dest and os.path.exists(a) and os.path.exists(b)]
    todo = [(a, b) for a, b in pairs if open(a, "rb").read(4096) != open(b, "rb").read(4096)]
    if not todo: continue
    for a, b in todo: shutil.copyfile(a, b)
    n += len(todo)
    # 결과가 바뀌었다고 여겨 다음 불러들이기에서 되돌리지 않도록, 결과의 지문도 고친다
    h = hashlib.md5()
    for d in dest: h.update(open(d, "rb").read())
    md5 = re.sub(r"-([0-9a-f]{32})\..*$", r"-\1.md5", dest[0])
    if os.path.exists(md5):
        t = open(md5).read()
        open(md5, "w").write(re.sub(r'dest_md5="[0-9a-f]*"', 'dest_md5="%s"' % h.hexdigest(), t))
print("폰의 형식으로 바꾼 텍스처 %d장" % n)
