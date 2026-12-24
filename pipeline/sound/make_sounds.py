#!/usr/bin/env python3
"""게임의 바람, 물, 불의 소리를 만든다 (#38).

모두 실제 녹음을 다듬어 쓴다 (Claude가 정한 결정). 처음에는 모두 합성했는데, 사용자가
"공통적으로 배경에 들리는 지지직거리는 노이즈가 엄청 크고 거슬려"라고 판정했다. 합성한 바람과 물은 잡음을 걸러 만든 것이라
빈틈없는 잡음 바닥이 늘 깔렸고, 낮은 소리를 못 내는 폰 스피커에서는 그 바닥만 남았다. 녹음은 소리와 소리 사이가 조용하다.

  python3 pipeline/sound/make_sounds.py [나갈 폴더]     # 기본: game/godot/assets/sound

녹음은 우분투 저장소의 blanket과 minetest-data 꾸러미에서 받는다. 만든 사람과 사용 조건은 README.md의 표에 있다.
minetest-data를 풀 때 dpkg-deb를 쓰므로 데비안 계열의 리눅스에서 돌린다.
"""
import hashlib, os, shutil, subprocess, sys, tarfile, tempfile, urllib.request, zipfile
import numpy as np
import scipy.signal as ss

SR = 44100
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "../../game/godot/assets/sound")
POOL = "https://archive.ubuntu.com/ubuntu/pool/universe/"
PACKS = [
    # 주소, 지문(SHA-256), {꾸러미 속의 길의 끝: 부르는 이름}
    ("b/blanket/blanket_0.8.0.orig.tar.gz", "46bc401182a738d9b4986b7491dfe330127117a511c24b81309b49ed5b9e6e83",
     {"sounds/wind.ogg": "wind", "sounds/stream.ogg": "stream", "sounds/waves.ogg": "waves"}),
    ("m/minetest/minetest-data_5.6.1+dfsg+~1.9.0mt8+dfsg-4build3_all.deb", "64cacc715fc86f51f25aa6da4c3b8bf6255eb7ee62bdcfc14252d4f47ed4a7f9",
     {"sounds/env_sounds_water.%d.ogg" % i: "water%d" % i for i in range(1, 5)} | {"sounds/fire_fire.%d.ogg" % i: "fire%d" % i for i in range(1, 4)} | {"sounds/fire_small.ogg": "small"} | {"sounds/default_grass_footstep.%d.ogg" % i: "grass%d" % i for i in range(1, 4)}),
]
# 0 A.D.의 소리는 꾸러미 속의 zip에 들어 있다 (꾸러미 1.4 GB, zip 3.3 GB). 처음 한 번만 받는다
ZERO_AD = ("0/0ad-data/0ad-data_0.0.26-1_all.deb", "public/public.zip", {
    # 꾸러미 속의 길: (부르는 이름, 지문)
    "audio/ambient/weather/windleaves_10.ogg": ("leaves0", "1934ce4125ff721640473f741926ee406bdc87040d8fb073052d4c0f4dc5d8f2"),
    "audio/ambient/weather/windleaves_11.ogg": ("leaves1", "0595028d9c9245fb059ea81efb9ca9f29cc7614410fde0777b23d2f27d144397"),
    "audio/attack/fire/sz11.ogg": ("sz0", "d42a85f1d49b059887e6a55ff1e79ba5e12005d8b3a1198e3a02f1c24157f97c"),
    "audio/attack/fire/sz12.ogg": ("sz1", "29359663893ee537cb05d167f2cfe0a109df6bdedf9f3d0a67fa53c17a5070c6"),
    "audio/attack/fire/sz13.ogg": ("sz2", "06666168545c398f510f45927246bb216d2787d34b44a63b32a34ccaecff9699"),
    "audio/attack/fire/sz14.ogg": ("sz3", "b044bfc173d780ce0342bc54b00fe3fdb4310ea9fe5a1b19a8e2e4eede0a387b"),
    "audio/attack/fire/sz15.ogg": ("sz4", "70e56a93750bfde6992b04b0456e7efee49427396c752c5a6ce96ef28f411c9d"),
})


# ---------------------------------------------------------------- 녹음
def fetch(packs=None):
    """꾸러미를 받아 지문을 확인하고, 녹음만 꺼낸다"""
    out = {}
    for url, sha, names in packs or PACKS:
        path = os.path.join(tempfile.gettempdir(), os.path.basename(url))
        if not os.path.exists(path) or hashlib.sha256(open(path, "rb").read()).hexdigest() != sha:
            data = urllib.request.urlopen(POOL + url, timeout=600).read()
            assert hashlib.sha256(data).hexdigest() == sha, "받은 꾸러미의 지문이 다르다: " + url
            open(path, "wb").write(data)
        p = subprocess.Popen(["dpkg-deb", "--fsys-tarfile", path] if path.endswith(".deb") else ["gzip", "-dc", path], stdout=subprocess.PIPE)
        with tarfile.open(fileobj=p.stdout, mode="r|") as t:
            for m in t:
                k = next((k for k in names if m.name.endswith("/" + k)), None)
                if k and m.isfile(): out[names[k]] = decode(t.extractfile(m).read())
        p.stdout.close()
        p.wait()
    return out


def fetch_0ad():
    """0 A.D.의 나뭇잎과 잔불의 녹음. 한 번 받으면 임시 폴더에 두고 다시 쓴다"""
    url, inner, names = ZERO_AD
    keep = {k: os.path.join(tempfile.gettempdir(), "0ad_" + os.path.basename(k)) for k in names}
    if not all(os.path.exists(p) for p in keep.values()):
        with tempfile.TemporaryDirectory() as d:
            deb, z = os.path.join(d, "a.deb"), os.path.join(d, "public.zip")
            urllib.request.urlretrieve(POOL + url, deb)
            p = subprocess.Popen(["dpkg-deb", "--fsys-tarfile", deb], stdout=subprocess.PIPE)
            with tarfile.open(fileobj=p.stdout, mode="r|") as t, open(z, "wb") as f:
                for m in t:
                    if m.name.endswith("/" + inner): shutil.copyfileobj(t.extractfile(m), f)
            p.wait()
            with zipfile.ZipFile(z) as f:
                for k, q in keep.items(): open(q, "wb").write(f.read(k))
    out = {}
    for k, q in keep.items():
        data = open(q, "rb").read()
        assert hashlib.sha256(data).hexdigest() == names[k][1], "녹음의 지문이 다르다: " + k
        out[names[k][0]] = decode(data)
    return out


def decode(data):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", "-", "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"], input=data, capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2).astype(float)


# ---------------------------------------------------------------- 다듬기
def lp(x, f, k=2): return ss.sosfiltfilt(ss.butter(k, f, "lp", fs=SR, output="sos"), x, axis=0)
def hp(x, f, k=2): return ss.sosfiltfilt(ss.butter(k, f, "hp", fs=SR, output="sos"), x, axis=0)


def loop(x, fade=2.5):
    """끝의 fade초를 처음에 겹쳐서 이음매 없이 되풀이되게 한다"""
    k = int(fade * SR)
    a = np.sin(np.linspace(0, np.pi / 2, k))[:, None]
    y = x[:-k].copy()
    y[:k] = y[:k] * a + x[-k:] * a[::-1]
    return y


def chain(parts, fade=0.6):
    """짧은 녹음들을 같은 크기로 맞춰 겹치며 잇는다"""
    k = int(fade * SR)
    a = np.sin(np.linspace(0, np.pi / 2, k))[:, None]
    parts = [q / np.sqrt((q ** 2).mean()) for q in parts]
    out = parts[0]
    for q in parts[1:]:
        q = q.copy()
        q[:k] = q[:k] * a + out[-k:] * a[::-1]
        out = np.vstack([out[:-k], q])
    return out


def env(x, secs):
    k = int(secs * SR)
    e = np.sqrt(ss.fftconvolve((x ** 2).mean(1), np.hanning(k) / np.hanning(k).sum(), "same").clip(0))
    return e


def expand(x, split, p, top=97):
    """녹음에 섞인 바닥 잡음 줄이기: split Hz 위에서, 소리가 작은 때를 더 작게 한다. 튀는 소리는 그대로 남고 사이가 조용해진다"""
    h = hp(x, split, 1)
    e = env(h, 0.012)
    return x - h + h * np.clip(e / np.percentile(e, top), 0.02, 1)[:, None] ** p


def slow(n, rng, period):
    """둥글고 느린 흔들림 (0~1). 끝과 처음이 저절로 이어진다"""
    f = np.fft.rfftfreq(n, 1 / SR)
    x = np.fft.irfft((rng.standard_normal(len(f)) + 1j * rng.standard_normal(len(f))) * np.where(f > 0, 1 / (1 + (f * period) ** 4), 0), n)
    return 0.5 + 0.5 * np.tanh((x - x.mean()) / x.std() * 0.8)


def level(x, secs=6.0, amount=0.7):
    """천천히 커지고 작아지는 것을 고르게 한다. 되풀이될 때 같은 자리가 또 커지면 귀에 걸린다"""
    e = env(x, secs)
    return x * (np.sqrt((e ** 2).mean()) / (e + 1e-6))[:, None] ** amount


# ---------------------------------------------------------------- 바람, 물
def wind(rec):
    """잔잔할 때의 바람: 낮고 조용하다"""
    return loop(lp(hp(level(rec["wind"], 5.0), 70), 1400, 1), 3.0)


def gust(rec, secs=21):
    """지나가는 센 바람: 낮은 우 소리 위에서, 세질 때마다 나무와 풀에 걸리는 중간 높이가 일어난다"""
    n = secs * SR
    rng = np.random.default_rng(3)
    w = loop(level(rec["wind"], 5.0), 3.0)
    e = 0.7 * slow(n, rng, 3.2) + 0.3 * slow(n, rng, 1.1)
    a = hp(np.tile(w, (3, 1))[:n], 140)
    b = hp(np.tile(ss.resample_poly(w, 1, 2, axis=0), (5, 1))[:n], 350)
    a, b = a / np.sqrt((a ** 2).mean()), b / np.sqrt((b ** 2).mean())
    k = int(0.02 * SR)
    x = 0.30 * lp(a, 600, 1) * (0.5 + e)[:, None] + 1.2 * lp(b, 2400, 1) * (0.12 + e ** 1.7)[:, None]
    x[:k] *= np.linspace(0, 1, k)[:, None]; x[-k:] *= np.linspace(1, 0, k)[:, None]
    return x.mean(1)


def brook(rec):
    """개울: 돌 사이로 졸졸 흐른다. 녹음 넷을 잇는다. 녹음마다 끝이 작아지므로 0.8초씩 잘라 낸다"""
    k = int(0.8 * SR)
    return loop(lp(hp(chain([rec["water%d" % i][k:-k] for i in (1, 3, 2, 4)]), 220), 6500, 1), 0.6).mean(1)


def swashes(rec, count):
    """물결 하나하나를 녹음에서 잘라낸다. 앞이 조용하고 봉우리가 뚜렷한 것부터 고른다"""
    x = lp(hp(rec["waves"], 380, 1), 5000, 1).mean(1, keepdims=True)  # 큰 파도의 쿵 하는 낮은 소리를 빼면 피요르드의 잔물결이 된다
    e = env(x, 0.35)
    pk, _ = ss.find_peaks(e, distance=int(1.2 * SR), height=np.percentile(e, 60))
    pre, n = int(1.15 * SR), int(5.0 * SR)
    pk = [p for p in pk if p > pre + SR and p + n < len(e)]
    score = lambda p: 20 * np.log10(e[p] / (e[p - pre:p - pre + SR // 4].mean() + e[p + int(2.2 * SR):p + int(3.4 * SR)].mean() + 1e-6))
    out, used = [], []
    for p in sorted(pk, key=score, reverse=True):
        if any(abs(p - q) < 2.5 * SR for q in used): continue
        used.append(p)
        y = x[p - pre:p - pre + n, 0].copy()
        a, b = int(0.35 * SR), int(2.2 * SR)
        y[:a] *= np.linspace(0, 1, a) ** 2
        y[-b:] *= np.linspace(1, 0, b) ** 2
        out.append(y)
        if len(out) == count: break
    return out


def shore(rec):
    """멀리서 들리는 물가: 녹음 그대로, 높은 소리만 줄인다"""
    x = hp(rec["waves"][int(3 * SR):int(63 * SR)], 150)
    return loop(lp(level(x, 10.0, 0.5), 1300, 1), 3.0).mean(1)


def falls(rec, secs=24):
    """멀리 있는 폭포: 개울의 녹음 여섯 겹을 저마다 1.4~1.75배 느리게 돌려 큰물의 낮은 울림으로 만든다"""
    n = secs * SR
    x = hp(rec["stream"], 200)
    y = np.zeros((n, 2))
    for i, (u, d) in enumerate([(3, 2), (8, 5), (7, 5), (5, 3), (3, 2), (7, 4)]):
        k = i * 17 * SR
        y += ss.resample_poly(x[k:k + 26 * SR][::-1 if i % 2 else 1], u, d, axis=0)[:n]
    return loop(lp(level(y, 3.0, 0.9), 1100, 1), 3.0).mean(1)


def fire(rec):
    """화덕의 장작불: 녹음 셋을 잇고, 튀는 소리 사이의 바닥 잡음을 줄인다"""
    x = chain([rec["fire%d" % i][SR // 20:-SR // 20] for i in (1, 2, 3)], 0.5)
    return loop(lp(expand(hp(x, 130), 800, 0.8), 7000, 1), 0.5).mean(1)


def press(x, amount, secs=0.02):
    """튀는 소리를 눌러서 고르게 한다"""
    e = env(x, secs)
    return x * np.minimum(1, (e / np.percentile(e, 60) + 1e-9) ** -amount)[:, None]


def torch(rec):
    """횃불: 잔불이 타닥거리는 녹음 다섯을 잇고, 작은 불꽃이 펄럭이는 낮은 소리를 받친다"""
    unit = lambda x: x / np.sqrt((x ** 2).mean())
    parts = []
    for i in range(5):
        e = env(rec["sz%d" % i], 0.1)
        on = np.where(e > 0.5 * np.median(e))[0]  # 앞뒤의 조용한 곳을 잘라 낸다
        parts.append(rec["sz%d" % i][on[0]:on[-1]])
    a = unit(lp(hp(chain(parts, 0.5), 400), 5000, 1))
    f = lp(press(hp(rec["small"][SR // 20:-SR // 20], 120), 0.85), 700)
    b = unit(chain([f, f[::-1], f, f[::-1]], 0.4))[:len(a)]
    return loop(a[:len(b)] + b, 0.5).mean(1)


def breezes(rec):
    """산들바람: 나뭇잎이 한 번 일었다가 잦아드는 소리 여섯 가지. 멀리 있는 나무 전체의 녹음 둘을 느리게 돌려 겹친 것은 알갱이가 없어서
    고른 잡음처럼 들린다. 그래서 풀잎이 스치는 녹음을 0.1~0.28초씩 떼어, 크기를 따라 뿌려서 잎 하나하나를 되살린다"""
    unit = lambda x: x / np.sqrt((x ** 2).mean())
    blade = [hp(rec["grass%d" % i], 900).mean(1) for i in (1, 2, 3)]
    out = []
    for i, (u, d, gap) in enumerate([(5, 4, 1.1), (4, 3, 0.7), (7, 6, 1.5), (3, 2, 0.9), (6, 5, 1.8), (7, 5, 1.3)]):
        rng = np.random.default_rng(50 + i)
        a, b = (rec["leaves%d" % ((i + j) % 2)].mean(1) for j in (0, 1))
        a, b = ss.resample_poly(a, u, d), ss.resample_poly(b, u + 1, d)
        k = int(gap * SR)
        y = np.zeros(max(len(a), len(b) + k))
        y[:len(a)] += a
        y[k:k + len(b)] += 0.7 * b
        p = env(y[:, None], 0.35)
        p /= p.max()
        g = np.zeros(len(y) + SR)
        for t in rng.integers(0, len(y), int(50 * len(y) / SR)):
            if rng.random() > p[t] ** 0.8: continue
            q, n, v = blade[rng.integers(3)], int(rng.uniform(0.10, 0.28) * SR), 0.7 * rng.uniform(0.8, 1.25)
            m = int(n * v) + 2
            s = rng.integers(0, max(1, len(q) - m))
            q = np.pad(q[s:s + m], (0, max(0, m - len(q[s:s + m]))))
            w = np.interp(np.arange(n) * v, np.arange(m), q) * np.hanning(n)
            r = np.sqrt((w ** 2).mean())
            if r > 1e-5: g[t:t + n] += w / r * rng.lognormal(0, 0.4) * p[t]
        y = lp(hp((0.5 * unit(y) + unit(g[:len(y)]))[:, None], 350, 1), 3000, 1)[:, 0]
        f = int(0.4 * SR)
        y[:f] *= np.linspace(0, 1, f) ** 2
        y[-f:] *= np.linspace(1, 0, f) ** 2
        out.append(y)
    return out


# ---------------------------------------------------------------- 내보내기
def kweight(x):
    """ITU-R BS.1770의 K 가중과 크기(LUFS, 문턱 없이)"""
    x = x if x.ndim == 2 else x[:, None]
    a = ss.lfilter([1.53512485958697, -2.69169618940638, 1.19839281085285], [1, -1.69065929318241, 0.73248077421585], x, axis=0)
    a = ss.lfilter([1, -2, 1], [1, -1.99004745483398, 0.99007225036621], a, axis=0)
    return -0.691 + 10 * np.log10((a ** 2).mean(0).sum() + 1e-12)


def limit(x, top=0.90):
    """드물게 튀는 봉우리만 둥글게 누른다"""
    k = 0.6 * top
    a = np.abs(x)
    return np.where(a > k, np.sign(x) * (k + (top - k) * np.tanh((a - k) / (top - k))), x)


def save(path, x):
    x = x.astype(np.float32)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", str(x.shape[1] if x.ndim == 2 else 1), "-i", "-", "-map_metadata", "-1",
                    "-fflags", "+bitexact", "-flags:a", "+bitexact", "-c:a", "libvorbis", "-q:a", "4", path], input=x.tobytes(), check=True)


def quiet(x):
    """바닥: 폰 스피커가 내는 500 Hz 위에서, 0.1초마다 잰 크기의 아래 10%와 위 5% (dB). 둘이 벌어질수록 조용한 틈이 있다"""
    y = ss.sosfilt(ss.butter(4, 500, "hp", fs=SR, output="sos"), x if x.ndim == 1 else x.mean(1))
    k = SR // 10
    e = 10 * np.log10((y[:len(y) // k * k].reshape(-1, k) ** 2).mean(1) + 1e-12)
    return np.percentile(e, 10), np.percentile(e, 95)


# 이름, 만드는 함수, 크기(LUFS)
LOOPS = [("wind", wind, -28), ("gust", gust, -25), ("brook", brook, -27), ("falls", falls, -30), ("shore", shore, -30), ("fire", fire, -29), ("torch", torch, -32)]
SWASHES = 7


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else OUT
    os.makedirs(out, exist_ok=True)
    rec = fetch() | fetch_0ad()
    for name, fn, lufs in LOOPS:
        x = fn(rec)
        x = limit(x * 10 ** ((lufs - kweight(x)) / 20))
        save(os.path.join(out, name + ".ogg"), x)
        print(f"{name:7s} {len(x) / SR:5.1f}초 {kweight(x):6.1f} LUFS 최댓값 {np.abs(x).max():.2f} 바닥 %.0f dB, 위 %.0f dB" % quiet(x))
    for i, x in enumerate(swashes(rec, SWASHES)):
        x = limit(x * 10 ** ((-25 - kweight(x)) / 20))
        save(os.path.join(out, f"swash{i}.ogg"), x)
        print(f"swash{i}  {len(x) / SR:5.1f}초 최댓값 {np.abs(x).max():.2f} 바닥 %.0f dB, 위 %.0f dB" % quiet(x))
    for i, x in enumerate(breezes(rec)):
        x = limit(x * 10 ** ((-27 - kweight(x)) / 20))
        save(os.path.join(out, f"breeze{i}.ogg"), x)
        print(f"breeze{i} {len(x) / SR:5.1f}초 최댓값 {np.abs(x).max():.2f} 바닥 %.0f dB, 위 %.0f dB" % quiet(x))


if __name__ == "__main__":
    main()
