#!/usr/bin/env python3
"""자가 점검 구조 (#25): 게임을 이 환경에서 돌려 풍경의 그림과 지표를 만들고, 기준선과 견준 보고를 쓴다.

쓰는 법 (game/godot에서):
  python3 tools/review.py run [--report 폴더]          지금의 작업 트리를 굽고 재서, 기준선(game/review/baseline.json)과 견준다
  python3 tools/review.py render --out 폴더 [--sha SHA] 그림, 가림 그림, 그리는 양, 동작 시험 (--sha: 그 커밋을 따로 꺼내 굽는다)
  python3 tools/review.py measure 폴더                  지표를 잰다 (폴더/metrics.json)
  python3 tools/review.py phone 폴더                    이미 구운 판의 폰 조건을 마저 굽고 잰다 (폴더/phone.json)
  python3 tools/review.py compare 기준 새판 --out 폴더   견준 보고 (report.md와 비교 그림)
  python3 tools/review.py blind 기준 새판 --out 폴더     독립 평가에 줄 A/B 그림과 답(key.json)
  python3 tools/review.py accept 폴더 [--note 글]       그 판을 기준선으로 삼는다

구운 그림은 REVIEW_CACHE(기본 ~/.cache/viking-review)에 커밋마다 남겨서, 같은 기준선을 다시 굽지 않는다.
방법과 지표의 뜻은 game/README.md의 "자가 점검 구조"에 있다. (Claude가 정한 결정)
"""
import argparse
import concurrent.futures
import datetime
import hashlib
import json
import os
import re
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

GODOT_DIR = Path(__file__).resolve().parents[1]
REPO = GODOT_DIR.parents[1]
REVIEW_DIR = REPO / "game" / "review"
GODOT = os.environ.get("GODOT", "/opt/godot-dl/Godot_v4.8-stable_linux.x86_64")
CACHE = Path(os.environ.get("REVIEW_CACHE", Path.home() / ".cache" / "viking-review"))
RES = (1280, 576)

# 가림 그림의 겉면: 이름과 sRGB 색. 차례는 shaders/review_mask.gdshaderinc의 RM_ 번호와 같다.
CLASSES = [
    ("other", (0, 0, 0)), ("sky", (0, 0, 255)), ("cloud", (128, 128, 255)), ("water", (0, 255, 255)),
    ("cliff", (128, 128, 128)), ("heath", (128, 128, 0)), ("far_forest", (0, 128, 0)), ("forest", (0, 255, 0)),
    ("snow", (255, 255, 255)), ("waterfall", (0, 128, 255)), ("shore", (128, 0, 128)), ("ground", (255, 255, 0)),
    ("near_rock", (255, 128, 0)), ("gravel", (128, 0, 0)), ("grass", (128, 255, 0)), ("rocks", (255, 128, 128)),
    ("structure", (255, 0, 255)), ("hero", (255, 0, 0)),
]
CI = {n: i for i, (n, _) in enumerate(CLASSES)}
UNKNOWN = 255
# 보고에서 묶어 보는 겉면
GROUPS = {
    "sky": ["sky", "cloud"],
    "water": ["water"],
    "forest": ["forest", "far_forest"],
    "far": ["cliff", "heath", "snow", "shore", "waterfall"],
    "cliff": ["cliff"],
    "grass": ["grass", "ground"],
    "near": ["grass", "ground", "near_rock", "gravel", "rocks"],
    "other": ["other", "structure"],
}
# 참고 그림의 상자(game/review/reference_regions.json)와 견주는 묶음: 게임의 묶음 → 참고 그림의 이름
REF_MAP = {"sky": "sky", "water": "water", "far": "far", "grass": "grass", "forest": "forest"}
HIGH = "high"


# ---------------------------------------------------------------- 그림을 굽는다

def sh(cmd, cwd=None, log=None, check=True, env=None, timeout=None):
    t = time.time()
    with open(log, "w") if log else open(os.devnull, "w") as f:
        try:
            rc = subprocess.run(cmd, cwd=cwd, stdout=f, stderr=subprocess.STDOUT, env=env, timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            rc = 124  # 시간 안에 끝나지 않았다 (오류를 되풀이하며 멈추지 않고 도는 경우)
    if check and rc != 0:
        raise SystemExit(f"실패 (rc {rc}): {' '.join(map(str, cmd))}" + (f"\n  로그: {log}" if log else ""))
    return rc, time.time() - t


def korean_font(size):
    """그림에 한국어 제목을 쓰는 글꼴 (Pillow의 기본 글꼴에는 한글이 없어서 네모로 깨진다)"""
    for f in ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
              "/usr/share/fonts/truetype/nanum/NanumGothic.ttf"):
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default(size=size)


def git(*a, cwd=REPO):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


# 밉맵이 없어도 되는 그림: 3D에 쓰지 않는 것, 셰이더가 texelFetch로 한 칸씩 읽는 별의 표, 게임이 화소를 읽어 층으로 쌓는 각도의 명암
NO_MIPMAP_OK = {"icon.svg", "stars.png", "lady-turn-skin.png", "lady-turn-hair.png"}


def check_mipmaps(root=None):
    """밉맵 없이 불러들인 그림을 찾는다. Godot은 새 그림을 밉맵 없이 불러들인다. 그대로 3D에 쓰면 셰이더의 밉맵 설정이
    아무 일도 하지 않고 멀리서 반짝인다. 숲과 벼랑에서 두 번 놓쳤다 (wiki/insights/settings-that-never-arrive.md)"""
    root = Path(root or GODOT_DIR)
    bad = []
    for f in sorted(root.rglob("*.import")):
        if ".godot" in f.parts or f.name[:-7] in NO_MIPMAP_OK:
            continue
        s = f.read_text()
        if 'importer="texture"' in s and "mipmaps/generate=false" in s:
            bad.append(str(f.relative_to(root))[:-7])
    return bad


def check_specular(root=None):
    """빛을 받는 셰이더에 SPECULAR를 적지 않은 것을 찾는다. 적지 않으면 0이 아니라 0.5라서, 비껴 본 풀밭과 어두운 나무가
    하늘빛을 얹고 허옇게 뜬다. 여섯 셰이더에서 빠져 있었다 (wiki/insights/settings-that-never-arrive.md)"""
    bad = []
    for f in sorted((Path(root or GODOT_DIR) / "shaders").glob("*.gdshader")):
        text = re.sub(r'#include "res://([^"]+)"', lambda m: (Path(root or GODOT_DIR) / m[1]).read_text(), f.read_text())  # 여러 셰이더가 함께 쓰는 파일에 적은 값도 본다
        s = "\n".join(l.split("//")[0] for l in text.splitlines()).rsplit("if (review_mask", 1)[0]  # 마지막은 이름표를 칠하는 곳
        if "shader_type spatial" in s and "unshaded" not in s and "SPECULAR =" not in s:
            bad.append(f.name)
    return bad


# 폰의 GPU가 압축된 채로 읽지 못해도 되는 그림: 게임이 화소를 읽는 것(farm_ground, farm_crops, 각도의 명암), 물결과 별처럼
# 값이 조금만 어긋나도 보이는 것, 작은 것
RAW_OK = NO_MIPMAP_OK | {"farm_ground.png", "farm_crops.png", "waves.png", "clouds.png", "moon.png",
                          "offshore-chart.png"}  # 원해의 작은 지도(480x460): 글자처럼 또렷해야 하고, 0.7 MB뿐이다


def check_raw_textures(root=None):
    """압축하지 않고 불러들인 그림을 찾는다. 게임의 텍스처 753 MB 가운데 691 MB가 압축되지 않은 채 폰으로 갔다 (#26)"""
    root = Path(root or GODOT_DIR)
    bad = []
    for f in sorted(root.rglob("*.import")):
        if ".godot" in f.parts or f.name[:-7] in RAW_OK:
            continue
        s = f.read_text()
        if 'importer="texture"' in s and "compress/mode=2" not in s:
            bad.append(str(f.relative_to(root))[:-7])
    return bad


def check_sky(root=None):
    """하늘의 셰이더가 TIME이나 POSITION을 읽는지 본다. 한 번이라도 읽으면 엔진이 땅을 비추는 큐브맵을 그림을 그릴 때마다
    다시 굽는다. 오로라와 구름, 빛줄기를 넣으면서 모르는 사이에 그렇게 되어 있었다 (#26)"""
    root = Path(root or GODOT_DIR)
    text = (root / "shaders" / "sky.gdshader").read_text()
    text = re.sub(r'#include "res://([^"]+)"', lambda m: (root / m[1]).read_text(), text)
    return [w for w in ("TIME", "POSITION") if any(re.search(rf"\b{w}\b", l.split("//")[0]) for l in text.splitlines())]


def work_id():
    """지금의 작업 트리의 이름: 커밋과, 커밋하지 않은 바뀐 내용의 해시"""
    sha = git("rev-parse", "HEAD")
    # 문서(.md)는 그림에 들지 않으므로 빼고 센다: 문서만 고쳐도 다시 굽지 않게. .uid는 불러들일 때 엔진이 만드는 이름표다
    diff = git("diff", "HEAD", "--", "game", "pipeline/results", ":(exclude)*.md", ":(exclude)*.uid")
    st = git("status", "--porcelain", "--", "game", "pipeline/results", ":(exclude)*.md", ":(exclude)*.uid")
    if not diff and not st:
        return sha, sha[:12]
    h = hashlib.sha1((diff + st).encode()).hexdigest()[:8]
    return sha, f"{sha[:12]}-dirty-{h}"


# 굽는 방법(testrun.gd의 점검 경로)을 바꾸면 올린다. 캐시의 기준 판이 다른 값이면 다시 굽는다.
# 2: 장면과 구간마다 주인공을 서 있는 처음 상태로 되돌린다 (#27, 앞 구간의 빠르기가 이어져 자리가 어긋났다)
RENDER_VERSION = 2


def checkout(sha):
    """그 커밋을 캐시의 worktree로 꺼내고, 지금의 시험 실행기(testrun.gd)를 덮어쓴다(새 장면과 구간을 옛 판에도 쓰려고)"""
    wt = CACHE / "wt" / sha[:12]
    if not wt.exists():
        wt.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "worktree", "add", "--detach", str(wt), sha], cwd=REPO, check=True,
                       capture_output=True)
        # 불러들인 파일(.godot)을 옮겨 와서 불러들이기를 줄인다
        src = GODOT_DIR / ".godot"
        if src.exists():
            shutil.copytree(src, wt / "game" / "godot" / ".godot", dirs_exist_ok=True)
    shutil.copy(GODOT_DIR / "scripts" / "testrun.gd", wt / "game" / "godot" / "scripts" / "testrun.gd")
    return wt / "game" / "godot"


def render(out, sha=None, quick=False):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    gdir = checkout(sha) if sha else GODOT_DIR
    times = {}
    _, times["sync"] = sh(["sh", "tools/sync_assets.sh"], cwd=gdir, log=out / "sync.log")
    _, times["import"] = sh([GODOT, "--headless", "--path", ".", "--import"], cwd=gdir, log=out / "import.log",
                            check=False)
    rv = ["sh", "tools/godot.sh", "--resolution", f"{RES[0]}x{RES[1]}", "--fixed-fps", "30", "--",
          "--test=review", f"--out={out / 'img'}"]
    if quick:
        rv += ["--qualities=high", "--moods=sun", "--views=play,wall,fjord,waterline,forest,in-hall",
               "--seqs=shore-run,pan-wall"]
    elif (gdir / "scripts" / "daylight.gd").exists():
        # 다른 시각 (#37): 장면은 아침, 밤, 저녁, 움직이는 구간은 저녁부터 시각이 흐르는 것까지. 기존 장면과 구간은 늦은 오후에 멈춰 둔다
        rv += ["--times=morning,night,evening,flow", "--time-views=play,along-west", "--time-seqs=still"]
    _, times["review"] = sh(rv, cwd=gdir, log=out / "review.log")
    _, times["perf"] = sh(["sh", "tools/godot.sh", "--resolution", f"{RES[0]}x{RES[1]}", "--",
                           "--test=perf", "--hides=all", f"--out={out / 'perf.json'}"], cwd=gdir, log=out / "perf.log")
    _, times["motion"] = sh([GODOT, "--headless", "--path", ".", "--", "--test=motion",
                             f"--out={out / 'motion.json'}"], cwd=gdir, log=out / "motion.log")
    rc, _ = sh([sys.executable, "tools/check_motion.py", str(out / "motion.json")], cwd=gdir,
               log=out / "motion-check.log", check=False)
    meta = {"sha": sha or git("rev-parse", "HEAD"), "work": None if sha else work_id()[1], "render_version": RENDER_VERSION,
            "date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "quick": quick, "motion_ok": rc == 0, "seconds": {k: round(v) for k, v in times.items()}}
    json.dump(meta, open(out / "meta.json", "w"), indent=2)
    print(f"구움: {out} ({sum(times.values()) / 60:.1f}분)")
    return out


# 폰 조건에서 굽는 구간: 발밑의 물을 서서 보기, 물가로 달리기, 마당을 걷기. 물가의 떨림과 풀의 깜박임은 이 조건에서만 나빠진 적이 있다
PHONE_SEQS = ["shore-still-down", "shore-run", "yard-walk"]


# 화면 없이 도는 놀이의 시험. 그림을 견주는 것만으로는 고장 난 조작과 바다의 배를 알 수 없다
PLAY_TESTS = {"interact": [], "row": ["--minutes=1"], "fish": ["--n=2"], "sail": [], "flock": [], "seatrip": [], "weather": [], "crew": [], "minimap": [], "mapui": [], "walkto": ["--trips=4"], "debugui": [], "ring": [], "pause": [], "calendar": [], "tips": [],
              "seaboat": ["--n=900", "--sail=1"], "seaboat+ship": ["--n=900", "--ship=1"], "ram": [], "ram+ship": ["--ship=1"],
              "auto": ["--trips=5"], "auto+ship": ["--trips=5", "--ship=1"]} # + 뒤는 이름만 가르는 말이다


def play(run, gdir=None):
    """놀이의 시험을 셋씩 나란히 돌려 tests.json에 적는다. 로그에 '시험: 통과'가 있어야 통과다(멈추거나 스크립트가 깨진 것도 잡는다)."""
    run, gdir = Path(run).resolve(), Path(gdir or GODOT_DIR)
    if (run / "tests.json").exists():
        return
    text = (gdir / "scripts" / "testrun.gd").read_text()
    names = [n for n in PLAY_TESTS if re.search(rf'"{n.split("+")[0]}": (await )?_', text)]  # 옛 커밋을 다시 구울 때에는 없는 시험이 있다

    def one(n):
        log = run / f"test-{n}.log"
        sh([GODOT, "--headless", "--path", ".", "--", f"--test={n.split('+')[0]}", *PLAY_TESTS[n]], cwd=gdir, log=log, check=False, timeout=420)
        text = log.read_text(errors="ignore")
        last = [l for l in text.splitlines() if "시험: " in l]
        if "SCRIPT ERROR" in text:  # 스크립트 하나가 읽히지 않아도, 그것을 쓰지 않는 시험은 끝까지 돌아 "통과"라고 적는다
            last = [next(l for l in text.splitlines() if "SCRIPT ERROR" in l)]
        return n, {"ok": bool(last) and "시험: 통과" in " ".join(last[-1].split()), "last": last[-1] if last else "끝까지 돌지 못함"}

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        res = dict(ex.map(one, names))
    json.dump(res, open(run / "tests.json", "w"), indent=1, ensure_ascii=False)
    print("놀이의 시험: " + ", ".join(f"{n} {'통과' if v['ok'] else '실패'}" for n, v in res.items()))


def phone(run, gdir=None):
    """폰 조건(2340x1080을 0.5배로 그려 FSR1로 키움, 안드로이드 설정)의 구간을 굽고 재서 phone.json에 적는다. 기본 굽기는
    1280x576의 1.0배뿐이라 폰에서만 나빠지는 변경을 놓쳤다 (#25, 위키의 개선 거리). 잰 뒤에는 그림을 지운다(한 판에 300 MB쯤)."""
    run = Path(run).resolve()
    if (run / "phone.json").exists() and json.load(open(run / "phone.json")).get("metric_version") == METRIC_VERSION:
        return
    out = run / "phone"
    env = dict(os.environ, SEQS=",".join(PHONE_SEQS), GAME=str(Path(gdir or GODOT_DIR).resolve()))
    _, dt = sh(["sh", str(REVIEW_DIR / "phone" / "run.sh"), str(out)], log=run / "phone.log", check=False, env=env, timeout=2400)
    res = {"metric_version": METRIC_VERSION, "seqs": {}}
    made = [n for n in PHONE_SEQS if (out / "seq" / "high-sun" / n / "cams.json").exists()]
    with concurrent.futures.ProcessPoolExecutor(max_workers=3) as ex:
        for name, m in zip(made, ex.map(measure_seq, [out / "seq" / "high-sun" / n for n in made])):
            res["seqs"][f"phone-sun/{name}"] = m
    if len(res["seqs"]) < len(PHONE_SEQS):
        print(f"폰 조건의 구간을 다 굽지 못함: {sorted(res['seqs'])} (로그: {out}.log)")
        return
    json.dump(res, open(run / "phone.json", "w"), indent=1)
    shutil.rmtree(out, ignore_errors=True)
    shutil.rmtree(str(out) + ".proj", ignore_errors=True)
    (run / "metrics.json").unlink(missing_ok=True)
    print(f"폰 조건: {run / 'phone.json'} ({dt / 60:.1f}분)")


def phone_base(base):
    """기준 판의 폰 조건. 커밋을 꺼내 에셋을 맞춘 뒤 굽는다. 커밋하지 않은 판은 다시 꺼낼 수 없어 건너뛴다"""
    base = Path(base)
    meta = json.load(open(base / "meta.json"))
    if (base / "phone.json").exists() or "dirty" in (meta.get("work") or ""):
        return
    gdir = checkout(meta["sha"])
    sh(["sh", "tools/sync_assets.sh"], cwd=gdir, log=base / "phone-sync.log")
    sh([GODOT, "--headless", "--path", ".", "--import"], cwd=gdir, log=base / "phone-import.log", check=False)
    phone(base, gdir)


def seq_keys(run):
    seq = Path(run) / "img" / "seq"
    return {f"{p.parent.name}/{p.name}" for p in seq.glob("*/*") if (p / "cams.json").exists()} if seq.exists() else set()


def fill_missing(base, new):
    """새 판에 있고 기준 판에 없는 움직이는 구간(새로 더한 구간)을 기준의 커밋에서 마저 굽는다"""
    base = Path(base)
    meta = json.load(open(base / "meta.json"))
    # 시각이 붙은 구간(high-sun-evening/still)은 시각이 없던 판에서 구울 수 없다
    missing = sorted(k for k in seq_keys(new) - seq_keys(base) if k.count("-", 0, k.index("/")) == 1)
    if not missing or "dirty" in (meta.get("work") or ""):
        return False
    gdir = checkout(meta["sha"])
    # 캐시의 worktree에는 가져온 자료(.gitignore)가 없을 수 있다: 없으면 땅을 읽지 못해 오류를 되풀이하며 멈춘다
    sh(["sh", "tools/sync_assets.sh"], cwd=gdir, log=base / "fill-sync.log")
    sh([GODOT, "--headless", "--path", ".", "--import"], cwd=gdir, log=base / "fill-import.log", check=False)
    groups = {}
    for k in missing:
        qm, name = k.split("/")
        groups.setdefault(qm, []).append(name)
    for qm, names in groups.items():
        q, m = qm.split("-")
        sh(["sh", "tools/godot.sh", "--resolution", f"{RES[0]}x{RES[1]}", "--fixed-fps", "30", "--",
            "--test=review", f"--qualities={q}", f"--moods={m}", f"--seq-mood={m}", "--views=none",
            f"--seqs={','.join(names)}", f"--out={base / 'img'}"], cwd=gdir, log=base / f"fill-{qm}.log",
           check=False, timeout=600 + 300 * len(names))
        print(f"기준 판에 없던 구간을 구움: {qm} {', '.join(names)}")
    (base / "metrics.json").unlink(missing_ok=True)
    return True


def cached_render(sha, quick=False):
    out = CACHE / "runs" / (sha[:12] + ("-quick" if quick else ""))
    meta = out / "meta.json"
    if meta.exists() and json.load(open(meta)).get("render_version", 1) != RENDER_VERSION:
        shutil.rmtree(out)
    if not (out / "meta.json").exists():
        render(out, sha=sha, quick=quick)
    return out


# ---------------------------------------------------------------- 지표

def load_rgb(p):
    return np.asarray(Image.open(p).convert("RGB"))


def classify(mask_rgb):
    """가림 그림의 색을 가장 가까운 겉면으로 읽는다. 어느 색과도 먼 화소(경계의 섞인 색)는 UNKNOWN이다."""
    pal = np.array([c for _, c in CLASSES], float)
    m = mask_rgb.reshape(-1, 3).astype(float)
    d = ((m[:, None, :] - pal[None, :, :]) ** 2).sum(-1)
    k = d.argmin(1)
    k[d.min(1) > 40 ** 2] = UNKNOWN
    return k.reshape(mask_rgb.shape[:2]).astype(np.uint8)


def srgb_to_lab(rgb):
    c = rgb.astype(float) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = lin @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    L = 116 * f[..., 1] - 16
    a = 500 * (f[..., 0] - f[..., 1])
    b = 200 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], -1)


def group_mask(cls, names, erode=0):
    m = np.isin(cls, [CI[n] for n in names])
    if erode:
        m = ndimage.binary_erosion(m, iterations=erode)
    return m


def color_stats(lab, m):
    if m.sum() < 200:
        return None
    L, a, b = lab[..., 0][m], lab[..., 1][m], lab[..., 2][m]
    C = np.hypot(a, b)
    hue = np.degrees(np.arctan2(np.median(b), np.median(a))) % 360
    return {"L": round(float(np.median(L)), 1), "L10": round(float(np.percentile(L, 10)), 1),
            "L90": round(float(np.percentile(L, 90)), 1), "C": round(float(np.median(C)), 1),
            "hue": round(float(hue), 0), "frac": round(float(m.mean()), 4)}


def reference_stats():
    R = json.load(open(REVIEW_DIR / "reference_regions.json"))
    out = {}
    for season, spec in R.items():
        if season.startswith("_"):
            continue
        im = load_rgb(REPO / spec["file"])
        H, W = im.shape[:2]
        lab = srgb_to_lab(im)
        out[season] = {}
        for g, boxes in spec.items():
            if g == "file":
                continue
            m = np.zeros((H, W), bool)
            for x0, y0, x1, y1 in boxes:
                m[int(y0 * H):int(y1 * H), int(x0 * W):int(x1 * W)] = True
            out[season][g] = color_stats(lab, m)
    return out


def sky_banding(gray, m):
    """하늘의 띠 무늬: 세로로 같은 밝기가 8화소 넘게 이어지다가 한 단계만 바뀌고 다시 8화소 넘게 이어지는 자리의 수
    (하늘의 화소 1000개당). 고르게 흩뿌린(debanding) 하늘은 이어지는 길이가 짧아 0에 가깝다."""
    g = gray.astype(int)
    cnt = 0
    for x in range(0, g.shape[1], 2):
        col = g[:, x][m[:, x]]
        if len(col) < 24:
            continue
        ch = np.flatnonzero(np.diff(col) != 0)
        if len(ch) < 2:
            continue
        runs = np.diff(np.r_[-1, ch, len(col) - 1])
        steps = np.abs(np.diff(col)[ch])
        for i in range(len(ch)):
            if steps[i] == 1 and runs[i] >= 8 and runs[i + 1] >= 8:
                cnt += 1
    n = m[:, ::2].sum()
    return round(cnt / max(n, 1) * 1000, 3)


def flat_tiles(lab, m, tile=16, thr=2.5):
    """밝기가 거의 고른 타일의 비율: 잿빛 덩어리처럼 결이 없는 넓이 (겉면이 타일의 80% 넘게 덮은 타일만 센다)"""
    H, W = m.shape
    tot = flat = 0
    for y in range(0, H - tile + 1, tile):
        for x in range(0, W - tile + 1, tile):
            mm = m[y:y + tile, x:x + tile]
            if mm.mean() < 0.8:
                continue
            tot += 1
            if lab[y:y + tile, x:x + tile, 0][mm].std() < thr:
                flat += 1
    return None if tot < 4 else round(flat / tot, 3)


def measure_still(img_p, mask_p):
    im = load_rgb(img_p)
    cls = classify(load_rgb(mask_p))
    lab = srgb_to_lab(im)
    gray = np.asarray(Image.open(img_p).convert("L"))
    r = {"classes": {}, "groups": {}}
    for i, (n, _) in enumerate(CLASSES):
        f = float((cls == i).mean())
        if f > 0:
            r["classes"][n] = round(f, 4)
    r["classes"]["unknown"] = round(float((cls == UNKNOWN).mean()), 4)
    lap = np.abs(ndimage.laplace(lab[..., 0]))
    for g, names in GROUPS.items():
        m = group_mask(cls, names, erode=2)
        st = color_stats(lab, m)
        if st:
            st["detail"] = round(float(lap[m].mean()), 2)
            r["groups"][g] = st
    not_hero = cls != CI["hero"]
    L = lab[..., 0][not_hero]
    r["blown"] = round(float((L > 97).mean()), 4)
    r["crushed"] = round(float((L < 4).mean()), 4)
    skym = group_mask(cls, ["sky"], erode=3)
    r["sky_banding"] = sky_banding(gray, skym) if skym.sum() > 2000 else None
    r["cliff_flat"] = flat_tiles(lab, group_mask(cls, ["cliff"]))
    return r


FOV_V = 48.0  # main.gd의 camera.fov (세로, 도)


def cam_basis(fwd):
    z = -np.asarray(fwd, float)
    z /= np.linalg.norm(z)
    x = np.cross([0.0, 1.0, 0.0], z)
    x /= np.linalg.norm(x)
    return np.stack([x, np.cross(z, x), z], 1)  # 열이 카메라의 x, y, z 축


def warp_to(img, fwd_src, fwd_dst):
    """카메라가 돈 만큼을 되돌려서, fwd_src의 그림을 fwd_dst의 카메라에서 본 그림으로 옮긴다.
    먼 곳(숲, 벼랑, 하늘)은 카메라가 돈 것만으로 움직이므로 이렇게 맞추면 남는 차이가 깜박임이다."""
    H, W = img.shape
    f = (H / 2) / np.tan(np.radians(FOV_V) / 2)
    Rd, Rs = cam_basis(fwd_dst), cam_basis(fwd_src)
    if np.allclose(Rd, Rs, atol=1e-7):
        return img
    v, u = np.mgrid[0:H, 0:W].astype(np.float64)
    c = np.stack([(u - W / 2 + 0.5) / f, -(v - H / 2 + 0.5) / f, -np.ones_like(u)], -1)
    cs = c @ (Rs.T @ Rd).T
    us = W / 2 - 0.5 + f * cs[..., 0] / -cs[..., 2]
    vs = H / 2 - 0.5 - f * cs[..., 1] / -cs[..., 2]
    return ndimage.map_coordinates(img, [vs, us], order=1, mode="nearest").astype(np.float32)


def warp_plane(img, cam_src, fwd_src, cam_dst, fwd_dst, level=0.0):
    """물의 면(y = level)에 붙은 무늬가 카메라의 움직임만으로 옮겨 간 자리에 맞춘다. 물의 면에 닿지 않는 화소(수평선 위)는 NaN."""
    H, W = img.shape
    f = (H / 2) / np.tan(np.radians(FOV_V) / 2)
    Rd, Rs = cam_basis(fwd_dst), cam_basis(fwd_src)
    v, u = np.mgrid[0:H, 0:W].astype(np.float64)
    c = np.stack([(u - W / 2 + 0.5) / f, -(v - H / 2 + 0.5) / f, -np.ones_like(u)], -1)
    d = c @ Rd.T
    cd, cs = np.asarray(cam_dst, float), np.asarray(cam_src, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (level - cd[1]) / d[..., 1]
    ok = (d[..., 1] < -1e-4) & (t > 0)
    P = cd + d * np.where(ok, t, 0)[..., None]
    q = (P - cs) @ Rs
    with np.errstate(divide="ignore", invalid="ignore"):
        us = W / 2 - 0.5 + f * q[..., 0] / -q[..., 2]
        vs = H / 2 - 0.5 - f * q[..., 1] / -q[..., 2]
    ok &= q[..., 2] < 0
    out = ndimage.map_coordinates(img, [np.where(ok, vs, 0), np.where(ok, us, 0)], order=1, mode="nearest").astype(np.float32)
    out[~ok] = np.nan
    return out


def measure_seq(d):
    """움직이는 구간의 깜박임. 앞뒤 프레임을 카메라가 돈 만큼 되돌려 가운데 프레임에 맞춘 뒤 시간의 2차 차분을 잰다.
    카메라가 돌지 않는 구간은 그대로 잰다(tools/flicker.py와 같은 셈)."""
    d = Path(d)
    meta = json.load(open(d / "cams.json"))
    n = len(meta["frames"])
    every = meta["every"]
    fwd = [f["fwd"] for f in meta["frames"]]
    cams = [f["cam"] for f in meta["frames"]]
    fr = np.stack([np.asarray(Image.open(d / ("%03d.png" % i)).convert("L")).astype(np.float32) / 255
                   for i in range(n)])
    masks = {i: classify(load_rgb(d / ("m%03d.png" % i))) for i in range(0, n, every) if (d / ("m%03d.png" % i)).exists()}
    keys = np.array(sorted(masks))
    d2 = np.stack([np.abs(warp_to(fr[j - 1], fwd[j - 1], fwd[j]) - 2 * fr[j] + warp_to(fr[j + 1], fwd[j + 1], fwd[j]))
                   for j in range(1, n - 1)])
    d1 = np.stack([np.abs(fr[j + 1] - warp_to(fr[j], fwd[j], fwd[j + 1])) for j in range(n - 1)])
    # 물: 잔물결과 거품, 얕은 바닥은 물의 면에 붙어 움직이고, 비친 먼 산은 카메라가 돈 만큼만 움직인다. 두 가지로 맞춰 보고
    # 둘 가운데 작은 차이를 남긴다: 어느 쪽으로도 설명되지 않는 변화만 깜박임으로 센다.
    d2p = np.stack([np.abs(warp_plane(fr[j - 1], cams[j - 1], fwd[j - 1], cams[j], fwd[j]) - 2 * fr[j]
                           + warp_plane(fr[j + 1], cams[j + 1], fwd[j + 1], cams[j], fwd[j])) for j in range(1, n - 1)])
    d2w = np.fmin(d2, d2p)
    edge = np.zeros(fr.shape[1:], bool)  # 되돌린 그림이 화면 밖을 읽은 가장자리는 뺀다
    edge[:, :8] = edge[:, -8:] = True
    acc = {g: [0, 0, 0.0] for g in GROUPS}
    heat = np.zeros(fr.shape[1:], np.float32)
    for j in range(d2.shape[0]):
        mid = j + 1
        k = keys[np.abs(keys - mid).argmin()]
        cls = masks[k]
        hero = ndimage.binary_dilation(cls == CI["hero"], iterations=18)
        valid = ~hero & (cls != UNKNOWN) & ~edge
        wat = cls == CI["water"]
        dj = np.where(wat, d2w[j], d2[j])
        fl = dj > 0.04
        heat += dj * valid
        # 울타리, 덕장, 선착장처럼 앞에 놓인 물건이 지나가면 그 뒤의 물과 산이 가려졌다 드러난다. 그것은 깜박임이 아니므로 물건의
        # 둘레를 뒤의 묶음에서 뺀다. 가림 그림은 every 프레임마다 있어서, 앞뒤의 가림 그림에 있는 물건도 함께 뺀다. (#21, Claude가 정한 결정)
        near = np.zeros(cls.shape, bool)
        for kk in keys[np.abs(keys - mid) <= every]:
            near |= masks[kk] == CI["other"]
        near = ndimage.binary_dilation(near, iterations=14)
        for g, names in GROUPS.items():
            m = np.isin(cls, [CI[x] for x in names]) & valid
            if g in ("water", "forest", "far", "sky"):
                m &= ~near
            acc[g][0] += int(m.sum())
            acc[g][1] += int((fl & m).sum())
            acc[g][2] += float(d1[min(j, d1.shape[0] - 1)][m].sum())
    out = {"frames": n, "groups": {}}
    for g, (tot, f, mv) in acc.items():
        if tot > 0.005 * d2.shape[0] * d2[0].size:
            out["groups"][g] = {"flicker": round(f / tot, 4), "motion": round(mv / tot, 5), "frac": round(tot / (d2.shape[0] * d2[0].size), 4)}
    vis = heat / max(d2.shape[0], 1)
    Image.fromarray(np.clip(vis * 1200, 0, 255).astype(np.uint8)).save(d / "heat.png")
    # 서서 보는 구간(카메라가 움직이지 않음)의 물: 비친 모양의 위치 떨림 (#27 셋째 판)
    # 서 있는 주인공의 숨 때문에 카메라가 1 mm쯤 움직인다: 1 cm, 방향 1e-4보다 작게 움직이면 서 있다고 본다
    still = float(np.abs(np.asarray(cams) - cams[0]).max()) < 0.01 and float(np.abs(np.asarray(fwd) - fwd[0]).max()) < 1e-4
    if still and n >= 12:
        out["water_wobble"] = water_wobble(fr, masks[keys[0]])
    # 여섯째 판(물)의 띠 지표: 물가로 달리기에서만 (tools/flicker.py와 같은 셈)
    if d.name == "shore-run" and fr.shape[1:] == (576, 1280):
        cols = np.r_[0:520, 760:1280]
        for name, rows in (("band_water", slice(202, 268)), ("band_mount", slice(130, 196))):
            a = fr[:, rows][:, :, cols]
            out[name] = round(float((np.abs(np.diff(a, 2, axis=0)) > 0.04).mean()), 4)
    return out


def water_wobble(fr, cls):
    """물에 비친 모양의 위치 떨림(화소). 사용자가 말한 것은 밝기가 켜졌다 꺼지는 깜박임이 아니라 "물에 비친 모양이 잘게
    떨리는 거야. 좌우로 떨리는 것으로 보이고"였다. 모양이 고르게 오가면 깜박임 지표(2차 차분)에는 거의 잡히지 않는다.
    그래서 화소마다 시간의 고역(5프레임 평균을 뺀 밝기)의 RMS를 그 자리의 공간 기울기로 나눠 "몇 화소쯤 오가나"로 바꾼다.
    물결을 멈춘 판의 값이 바닥이다(폰 조건의 발밑에서 0.031, 고치기 전 0.068). 카메라가 서 있는 구간에서만 잰다."""
    a = ndimage.gaussian_filter(fr * 255.0, (0, 1.2, 1.2))
    hp = a - ndimage.uniform_filter1d(a, 5, axis=0)
    rt = np.sqrt((hp[3:-3] ** 2).mean(axis=0))
    mean = a.mean(axis=0)
    g = np.hypot(ndimage.sobel(mean, 1), ndimage.sobel(mean, 0)) / 8.0
    j = rt / np.maximum(g, 2.0)
    wat = ndimage.binary_erosion(cls == CI["water"], iterations=3) & ~ndimage.binary_dilation(cls == CI["hero"], iterations=18)
    v = j[wat & (g > 2.0)]
    if v.size < 500:
        return None
    return {"mean": round(float(v.mean()), 4), "p90": round(float(np.percentile(v, 90)), 4)}


# 재는 방법을 바꾸면 올린다. 판이 같아도 이 값이 다르면 metrics.json을 다시 잰다.
# 2: 물의 화소는 물의 면을 따라서도 옮겨 견준다 (#27, 물가로 다가갈 때 물이 옮겨 가는 것을 깜박임으로 세지 않게)
# 3: 서서 보는 구간에서 물에 비친 모양의 위치 떨림을 잰다 (#27 셋째 판)
METRIC_VERSION = 3


def measure(run):
    run = Path(run)
    res = {"metric_version": METRIC_VERSION, "meta": json.load(open(run / "meta.json")), "stills": {}, "seqs": {}}
    img = run / "img"
    for qm in sorted(p for p in img.iterdir() if p.is_dir() and p.name != "seq"):
        for p in sorted(qm.glob("*.png")):
            if p.name.endswith("-mask.png"):
                continue
            res["stills"][f"{qm.name}/{p.stem}"] = measure_still(p, p.with_name(p.stem + "-mask.png"))
    seq = img / "seq"
    if seq.exists():
        for qm in sorted(seq.iterdir()):
            for s in sorted(qm.iterdir()):
                if (s / "cams.json").exists():
                    res["seqs"][f"{qm.name}/{s.name}"] = measure_seq(s)
    if (run / "phone.json").exists():
        res["seqs"].update(json.load(open(run / "phone.json"))["seqs"])
    perf = json.load(open(run / "perf.json")) if (run / "perf.json").exists() else {}
    res["perf"] = {k: perf[k] for k in perf if k.endswith("/all")}
    try:
        res["motion"] = {k: {kk: v[kk] for kk in ("travel_m_s", "slip_median") if kk in v}
                         for k, v in json.load(open(run / "motion.json")).items() if isinstance(v, dict)}
    except (FileNotFoundError, json.JSONDecodeError):
        res["motion"] = None
    res["reference"] = reference_stats()
    json.dump(res, open(run / "metrics.json", "w"), indent=1, ensure_ascii=False)
    print(f"지표: {run / 'metrics.json'}")
    return res


# ---------------------------------------------------------------- 견주기와 보고

def get_metrics(run):
    p = Path(run) / "metrics.json"
    if p.exists():
        m = json.load(open(p))
        if m.get("metric_version") == METRIC_VERSION:
            return m
    return measure(run)


def ref_range(ref, g, key):
    vals = [ref[s][REF_MAP[g]][key] for s in ref if ref[s].get(REF_MAP[g])]
    return (min(vals), max(vals)) if vals else None


def style_check(stills, ref):
    """해 날씨의 높은 화질 엽서 장면을 모아, 묶음마다 밝기(L)와 채도(C)의 중앙값이 참고 그림(봄, 여름)의 범위에서
    얼마나 벗어나는지 본다. 범위는 참고 그림 값의 ±25%로 넓혀 잡는다(그림과 게임은 빛과 구도가 다르다)."""
    out = {}
    for g in REF_MAP:
        Ls = [v["groups"][g]["L"] for k, v in stills.items() if k.startswith("high-sun/") and g in v["groups"]
              and v["groups"][g]["frac"] > 0.02]
        Cs = [v["groups"][g]["C"] for k, v in stills.items() if k.startswith("high-sun/") and g in v["groups"]
              and v["groups"][g]["frac"] > 0.02]
        if not Ls:
            continue
        rL, rC = ref_range(ref, g, "L"), ref_range(ref, g, "C")
        L, C = float(np.median(Ls)), float(np.median(Cs))

        def off(v, r):
            lo, hi = r[0] * 0.75, r[1] * 1.25
            return 0.0 if lo <= v <= hi else round((v - hi) if v > hi else (v - lo), 1)
        out[g] = {"L": round(L, 1), "C": round(C, 1), "ref_L": rL, "ref_C": rC, "off_L": off(L, rL), "off_C": off(C, rC)}
    return out


def fmt(v, pct=False):
    if v is None:
        return "-"
    return f"{v * 100:.2f}%" if pct else (f"{v:,}" if isinstance(v, int) else f"{v}")


def flag(base, new, lower_better=True, rel=0.10, abs_=0.003):
    if base is None or new is None:
        return ""
    d = new - base
    if abs(d) <= abs_ or (base and abs(d) / abs(base) <= rel):
        return ""
    worse = d > 0 if lower_better else d < 0
    return "나빠짐" if worse else "좋아짐"


def sheet(pairs, labels, out, width=1600, title=None):
    """(기준, 새판) 그림의 쌍을 한 줄에 둘씩 놓은 비교 그림"""
    font = korean_font(22)
    cw = width // 2
    rows = []
    for (a, b), lab in zip(pairs, labels):
        ib = Image.open(b).convert("RGB")
        ia = Image.open(a).convert("RGB") if Path(a).exists() else None
        h = int(ib.size[1] * cw / ib.size[0])
        row = Image.new("RGB", (width, h + 30), (20, 20, 20))
        if ia is not None:
            row.paste(ia.resize((cw - 2, h)), (0, 30))
        row.paste(ib.resize((cw - 2, h)), (cw + 2, 30))
        d = ImageDraw.Draw(row)
        d.text((8, 4), f"{lab}  기준" + ("" if ia is not None else " (기준선에 없는 장면)"), fill=(230, 230, 230), font=font)
        d.text((cw + 10, 4), f"{lab}  새 판", fill=(230, 230, 230), font=font)
        rows.append(row)
    H = sum(r.size[1] for r in rows) + (40 if title else 0)
    o = Image.new("RGB", (width, H), (20, 20, 20))
    y = 0
    if title:
        ImageDraw.Draw(o).text((8, 8), title, fill=(255, 255, 255), font=font)
        y = 40
    for r in rows:
        o.paste(r, (0, y))
        y += r.size[1]
    o.save(out, quality=88)
    return out


def engine_errors(run):
    """로그에 적힌 엔진과 스크립트의 오류를 종류마다 센다. 그림에 드러나지 않는 고장을 찾는다: 먼 밭의 이삭 띠가 여름에만 보이는 것의
    목록에 들어가지 못했는데, 그 오류는 로그에만 있었다 (#25)"""
    import re
    found = {}
    for n in ("review", "perf", "motion"):
        p = run / f"{n}.log"
        if not p.exists():
            continue
        for ln in p.read_text(errors="ignore").splitlines():
            t = ln.strip()
            if t.startswith(("ERROR:", "SCRIPT ERROR:", "SHADER ERROR:", "USER ERROR:")):
                k = re.sub(r"0x[0-9a-f]+|\d+", "#", t)[:200]
                found[k] = found.get(k, 0) + 1
    return found


def compare(base, new, out):
    base, new, out = Path(base), Path(new), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    B, N = get_metrics(base), get_metrics(new)
    lines = [f"# 점검 보고", "",
             f"- 기준: `{B['meta']['sha'][:12]}` ({B['meta']['date']})",
             f"- 새 판: `{N['meta'].get('work') or N['meta']['sha'][:12]}` ({N['meta']['date']})",
             f"- 동작 시험: 기준 {'통과' if B['meta']['motion_ok'] else '실패'}, 새 판 {'통과' if N['meta']['motion_ok'] else '실패'}",
             ""]
    flags = []
    if not N["meta"]["motion_ok"]:
        flags.append("동작 시험 실패")
    old = engine_errors(base)
    for k, v in engine_errors(new).items():
        if k not in old:
            flags.append(f"새 오류가 로그에 {v}번: `{k}`")
    # 움직이는 구간의 깜박임
    lines += ["## 움직이는 구간의 깜박임 (2차 차분 > 0.04인 화소의 비율)", "",
              "| 구간 | 묶음 | 기준 | 새 판 | 판정 |", "|---|---|---|---|---|"]
    for k in sorted(set(B["seqs"]) | set(N["seqs"])):
        gb, gn = B["seqs"].get(k, {}).get("groups", {}), N["seqs"].get(k, {}).get("groups", {})
        for g in ["water", "forest", "far", "grass", "sky", "other"]:
            vb, vn = gb.get(g, {}).get("flicker"), gn.get(g, {}).get("flicker")
            if vb is None and vn is None:
                continue
            f = flag(vb, vn)
            if f == "나빠짐":
                flags.append(f"{k} {g} 깜박임 {fmt(vb, True)} → {fmt(vn, True)}")
            lines.append(f"| {k} | {g} | {fmt(vb, True)} | {fmt(vn, True)} | {f} |")
        for bk in ("band_water", "band_mount"):
            vb, vn = B["seqs"].get(k, {}).get(bk), N["seqs"].get(k, {}).get(bk)
            if vb is not None or vn is not None:
                lines.append(f"| {k} | {bk} (여섯째 판의 띠) | {fmt(vb, True)} | {fmt(vn, True)} | {flag(vb, vn)} |")
    # 서서 보는 구간의 물: 비친 모양의 위치 떨림
    wk = sorted(k for k in set(B["seqs"]) | set(N["seqs"])
                if B["seqs"].get(k, {}).get("water_wobble") or N["seqs"].get(k, {}).get("water_wobble"))
    if wk:
        lines += ["", "## 서서 볼 때 물에 비친 모양의 위치 떨림 (화소, 평균 / 90번째 백분위)", "",
                  "| 구간 | 기준 | 새 판 | 판정 |", "|---|---|---|---|"]
        for k in wk:
            wb, wn = B["seqs"].get(k, {}).get("water_wobble"), N["seqs"].get(k, {}).get("water_wobble")
            f = flag(wb["mean"] if wb else None, wn["mean"] if wn else None, abs_=0.002)
            if f == "나빠짐":
                flags.append(f"{k} 물의 위치 떨림 {wb['mean']} → {wn['mean']}")
            sb_ = f"{wb['mean']:.3f} / {wb['p90']:.3f}" if wb else "-"
            sn_ = f"{wn['mean']:.3f} / {wn['p90']:.3f}" if wn else "-"
            lines.append(f"| {k} | {sb_} | {sn_} | {f} |")
    # 그리는 양
    lines += ["", "## 그리는 양", "", "| 장면 | 기준 삼각형 | 새 판 | 기준 그리기 호출 | 새 판 |", "|---|---|---|---|---|"]
    for k in sorted(set(B["perf"]) | set(N["perf"])):
        pb, pn = B["perf"].get(k, {}), N["perf"].get(k, {})
        lines.append(f"| {k} | {fmt(pb.get('primitives'))} | {fmt(pn.get('primitives'))} | {fmt(pb.get('draw_calls'))} | {fmt(pn.get('draw_calls'))} |")
        if pb and pn:
            if pn["primitives"] > pb["primitives"] * 1.10:
                flags.append(f"{k} 삼각형 {pb['primitives']:,} → {pn['primitives']:,} (+10% 넘음)")
            if pn["draw_calls"] > pb["draw_calls"] * 1.10 + 2:
                flags.append(f"{k} 그리기 호출 {pb['draw_calls']} → {pn['draw_calls']} (+10% 넘음)")
    # 화풍: 참고 그림과의 거리
    sb, sn = style_check(B["stills"], B["reference"]), style_check(N["stills"], N["reference"])
    lines += ["", "## 화풍 (해 날씨, 높은 화질의 엽서 장면: 밝기 L과 채도 C의 중앙값, 참고 그림의 범위 ±25%)", "",
              "| 묶음 | 참고 L | 참고 C | 기준 L / C | 새 판 L / C | 새 판이 범위를 벗어난 정도 (L, C) |", "|---|---|---|---|---|---|"]
    for g in REF_MAP:
        a, b = sb.get(g), sn.get(g)
        if not b:
            continue
        rl = f"{b['ref_L'][0]:.0f}~{b['ref_L'][1]:.0f}" if b["ref_L"] else "-"
        rc = f"{b['ref_C'][0]:.0f}~{b['ref_C'][1]:.0f}" if b["ref_C"] else "-"
        lines.append(f"| {g} | {rl} | {rc} | {a['L'] if a else '-'} / {a['C'] if a else '-'} | {b['L']} / {b['C']} | {b['off_L']}, {b['off_C']} |")
        if a and (abs(b["off_L"]) > abs(a["off_L"]) + 2 or abs(b["off_C"]) > abs(a["off_C"]) + 2):
            flags.append(f"화풍: {g}가 참고 그림에서 더 멀어짐")
    # 엽서 장면마다의 지표
    lines += ["", "## 엽서 장면 (높은 화질, 해)", "",
              "| 장면 | 날아간 화소 | 뭉개진 화소 | 하늘의 띠 | 벼랑의 고른 타일 | 먼 산의 결 | 풀의 결 |", "|---|---|---|---|---|---|---|"]
    for k in sorted(N["stills"]):
        if not k.startswith("high-sun/"):
            continue
        a, b = B["stills"].get(k, {}), N["stills"][k]

        def pair(key, pct=False):
            return f"{fmt(a.get(key), pct)} → {fmt(b.get(key), pct)}"

        def det(g):
            x, y = a.get("groups", {}).get(g, {}).get("detail"), b["groups"].get(g, {}).get("detail")
            return f"{fmt(x)} → {fmt(y)}"
        lines.append(f"| {k.split('/')[1]} | {pair('blown', True)} | {pair('crushed', True)} | {pair('sky_banding')} | "
                     f"{pair('cliff_flat')} | {det('far')} | {det('grass')} |")
    # 비교 그림
    imgs = []
    for qm in ["high-sun", "high-cloud", "low-sun"]:
        names = sorted({k.split("/")[1] for k in N["stills"] if k.startswith(qm + "/")})
        # 기준선에 없는 장면(새로 더한 장면)은 왼쪽을 비워 둔다. 이름표는 그림과 같은 목록에서 뽑는다.
        # (처음에는 기준선에 있는 그림만 거르고 이름표는 거르기 전의 목록에서 뽑아서, 새 장면 뒤로 이름표가 한 칸씩 밀렸다.)
        items = [(n, (base / "img" / qm / f"{n}.png", new / "img" / qm / f"{n}.png")) for n in names
                 if (new / "img" / qm / f"{n}.png").exists()]
        if items:
            for i in range(0, len(items), 6):
                p = out / f"compare-{qm}-{i // 6 + 1}.jpg"
                chunk = items[i:i + 6]
                sheet([c[1] for c in chunk], [c[0] for c in chunk], p,
                      title=f"{qm}: 왼쪽 기준 {B['meta']['sha'][:8]}, 오른쪽 새 판")
                imgs.append(p.name)
    heat = []
    for k in sorted(N["seqs"]):
        a, b = base / "img" / "seq" / k / "heat.png", new / "img" / "seq" / k / "heat.png"
        if a.exists() and b.exists():
            heat.append(((a, b), k))
    if heat:
        sheet([h[0] for h in heat], [h[1] for h in heat], out / "flicker-heat.jpg",
              title="깜박이는 자리 (밝을수록 많이 깜박임): 왼쪽 기준, 오른쪽 새 판")
        imgs.append("flicker-heat.jpg")
    if (new / "tests.json").exists():
        t = json.load(open(new / "tests.json"))
        flags += [f"놀이의 시험 {n}: {v['last']}" for n, v in t.items() if not v["ok"]]
        lines += ["", "## 놀이의 시험", ""] + [f"- {n}: {'통과' if v['ok'] else '**실패** ' + v['last']}" for n, v in t.items()]
    lines = lines[:6] + ["## 나빠진 지표", ""] + ([f"- {f}" for f in flags] or ["- 없음"]) + [""] + lines[6:]
    lines += ["", "## 그림", ""] + [f"- `{i}`" for i in imgs]
    (out / "report.md").write_text("\n".join(lines) + "\n")
    json.dump({"flags": flags, "images": imgs}, open(out / "summary.json", "w"), ensure_ascii=False, indent=1)
    print(f"보고: {out / 'report.md'}  (나빠진 지표 {len(flags)}개)")
    return flags


def blind(base, new, out, seed=None):
    """독립 평가: 장면마다 기준과 새 판을 A, B로 섞어 나란히 놓는다. 어느 쪽이 새 판인지는 key.json에만 적는다."""
    base, new, out = Path(base), Path(new), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(seed if seed is not None else time.time())
    key = {}
    font = korean_font(26)
    for qm in ["high-sun", "high-cloud", "low-sun"]:
        for p in sorted((new / "img" / qm).glob("*.png")):
            if p.name.endswith("-mask.png"):
                continue
            q = base / "img" / qm / p.name
            if not q.exists():
                continue
            flip = rnd.random() < 0.5
            A, Bp = (p, q) if flip else (q, p)
            ia, ib = Image.open(A).convert("RGB"), Image.open(Bp).convert("RGB")
            w, h = ia.size
            o = Image.new("RGB", (w, h * 2 + 80), (15, 15, 15))
            o.paste(ia, (0, 40))
            o.paste(ib, (0, h + 80))
            d = ImageDraw.Draw(o)
            d.text((10, 6), "A", fill=(255, 255, 255), font=font)
            d.text((10, h + 46), "B", fill=(255, 255, 255), font=font)
            name = f"{qm}-{p.stem}.jpg"
            o.save(out / name, quality=90)
            key[name] = {"A": "new" if flip else "base", "B": "base" if flip else "new"}
    json.dump(key, open(out / "key.json", "w"), indent=1)
    print(f"A/B 그림 {len(key)}장: {out} (답은 key.json, 평가자에게 주지 않는다)")


def accept(run, note=""):
    run = Path(run)
    m = get_metrics(run)
    sha = m["meta"]["sha"]
    if m["meta"].get("work") and "dirty" in m["meta"]["work"]:
        raise SystemExit("커밋하지 않은 판은 기준선으로 삼을 수 없다. 커밋한 뒤 다시 굽는다.")
    dst = CACHE / "runs" / sha[:12]
    if run.resolve() != dst.resolve():
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(run, dst)
    json.dump({"sha": sha, "accepted": datetime.date.today().isoformat(), "note": note,
               "motion_ok": m["meta"]["motion_ok"],
               "seqs": {k: v["groups"] for k, v in m["seqs"].items()},
               "perf": m["perf"]}, open(REVIEW_DIR / "baseline.json", "w"), indent=1, ensure_ascii=False)
    print(f"기준선: {sha[:12]} ({REVIEW_DIR / 'baseline.json'})")


def run_all(report=None, quick=False, on_phone=True):
    bad = check_mipmaps()
    if bad:
        sys.exit("밉맵 없이 불러들인 그림이 있다. .import에서 mipmaps/generate=true로 바꾸고 다시 불러들인다: " + ", ".join(bad))
    bad = check_specular()
    if bad:
        sys.exit("SPECULAR를 적지 않은 셰이더가 있다(엔진은 0.5를 쓴다). 값을 적는다: " + ", ".join(bad))
    bad = check_raw_textures()
    if bad:
        sys.exit("압축하지 않고 불러들인 그림이 있다. .import에서 compress/mode=2로 바꾸거나 RAW_OK에 까닭과 함께 넣는다: " + ", ".join(bad))
    bad = check_sky()
    if bad:
        sys.exit("하늘의 셰이더가 %s을 읽는다. 전역 값(haze_time, sky_eye)을 쓴다" % ", ".join(bad))
    sha, wid = work_id()
    new = CACHE / "runs" / (wid + ("-quick" if quick else ""))
    if not (new / "meta.json").exists():
        render(new, quick=quick)
    play(new)
    if on_phone and not quick:
        phone(new)
    get_metrics(new)
    bl = json.load(open(REVIEW_DIR / "baseline.json"))
    base = cached_render(bl["sha"], quick=quick)
    fill_missing(base, new)
    if on_phone and not quick:
        phone_base(base)
    get_metrics(base)
    report = Path(report or CACHE / "reports" / datetime.datetime.now().strftime("%Y%m%d-%H%M"))
    flags = compare(base, new, report)
    return report, flags


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("run"); a.add_argument("--report"); a.add_argument("--quick", action="store_true")
    a.add_argument("--no-phone", action="store_true", help="폰 조건의 구간을 굽지 않는다")
    a = sp.add_parser("render"); a.add_argument("--out", required=True); a.add_argument("--sha"); a.add_argument("--quick", action="store_true")
    a = sp.add_parser("measure"); a.add_argument("run")
    a = sp.add_parser("phone"); a.add_argument("run")
    a = sp.add_parser("compare"); a.add_argument("base"); a.add_argument("new"); a.add_argument("--out", required=True)
    a = sp.add_parser("blind"); a.add_argument("base"); a.add_argument("new"); a.add_argument("--out", required=True); a.add_argument("--seed", type=int)
    a = sp.add_parser("accept"); a.add_argument("run"); a.add_argument("--note", default="")
    a = ap.parse_args()
    if a.cmd == "run":
        run_all(a.report, a.quick, not a.no_phone)
    elif a.cmd == "render":
        render(a.out, a.sha, a.quick)
    elif a.cmd == "measure":
        measure(a.run)
    elif a.cmd == "phone":
        phone_base(a.run)
    elif a.cmd == "compare":
        compare(a.base, a.new, a.out)
    elif a.cmd == "blind":
        blind(a.base, a.new, a.out, a.seed)
    elif a.cmd == "accept":
        accept(a.run, a.note)


if __name__ == "__main__":
    main()
