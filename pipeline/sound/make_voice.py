#!/usr/bin/env python3
"""말 걸기의 대사를 목소리로 만들고 다듬는다 (#72). 영어로 만든다 (사용자가 정함).

  python3 pipeline/sound/make_voice.py --audition [--out 폴더]   목소리를 고르기 위한 견본: 같은 줄을 후보마다 만든다
  python3 pipeline/sound/make_voice.py                            대본이 바뀐 줄만 만들어 게임에 넣는다
  python3 pipeline/sound/make_voice.py --check                    만든 소리를 글로 되돌려 대본과 견준다
  python3 pipeline/sound/make_voice.py --engine supertonic        다른 엔진으로 만든다 (기본은 gemini)
  python3 pipeline/sound/make_voice.py --polish 폴더              이미 있는 wav(<줄의 번호>.wav)를 다듬어 넣는다

대본은 game/godot/data/talk.json(tools/make_talk.py가 만든다)이다. 결과는 game/godot/assets/voice/<줄의 번호>.ogg와
game/godot/data/voice.json이다. voice.json에는 줄마다 말한 글과 지문, 길이, 목소리, 만든 날을 적는다. 게임은 글이 대본과 같은 줄만 들려준다.

엔진은 둘이다.
- supertonic: 이 컴퓨터에서 돈다. 열쇠가 필요 없다. 말투의 지시는 듣지 않고, 줄마다 여러 번 만들어 대본과 가장 같게 들리는 것을 고른다.
- gemini: 말투의 지시(style)를 듣는다. API 열쇠가 있어야 한다. 무료 몫은 1분에 세 번이다.
API 열쇠는 이 파일이나 저장소에 적지 않는다. 클라우드 환경의 네트워크 비밀(generativelanguage.googleapis.com의 x-goog-api-key)이나
환경 변수 GEMINI_API_KEY에서 온다. 실제 사람의 목소리를 흉내 내거나 복제하지 않는다.
"""
import argparse, base64, datetime, difflib, hashlib, io, json, os, pathlib, re, subprocess, sys, time
import numpy as np
import scipy.signal as ss
from scipy.io import wavfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
GAME = ROOT / "game/godot"
sys.path.insert(0, str(GAME / "tools"))
from check_sound import blocks, kweight, loud  # noqa: E402  (게임의 소리를 재는 것과 같은 식을 쓴다)

MODELS = {"supertonic": "Supertone/supertonic-3", "gemini": "gemini-3.8-flash-tts", "gemini-lite": "gemini-3.8-flash-lite-tts"}
ENGINE = "gemini"
HEARD = "large-v3-turbo"  # 만든 소리를 글로 되돌리는 Whisper의 모델
KEEP = ""      # 자르기 전의 소리를 남길 폴더 (--keep)
TAKES = {"supertonic": 4, "gemini": 2, "gemini-lite": 2}  # 대본과 다르게 들리면 이만큼까지 다시 만든다
SR = 24000
LOUD = -20.0   # 한 줄의 크기(LUFS). 물가와 화덕의 소리보다 크고, 크기를 맞춘 뒤 봉우리가 PEAK를 넘지 않는다
PEAK = -2.0
HEAD, TAIL = 0.04, 0.12  # 말의 앞뒤에 남기는 시간(초)

# 사람마다의 목소리. 엔진마다 첫째를 쓴다. speed는 supertonic의 빠르기다. 사용자가 견본을 듣고 고르기 전이다 (#70)
CAST = {
    "hero": {"gemini": ["Orus"], "gemini-lite": ["Orus"], "supertonic": ["M2", "M5"], "speed": 0.95, "style": "A farmer and former raider in his forties in Viking Age Norway. Low, rough-edged, weathered voice with gravel in it. A man of few words: guarded, tired, dry, with real tenderness underneath. Speaks quietly, close, never performs."},
    "wife": {"gemini": ["Achernar", "Sulafat"], "gemini-lite": ["Achernar", "Sulafat"], "supertonic": ["F3", "F4"], "speed": 1.0, "style": "A farmer's wife in her twenties in Viking Age Norway. Warm, clear, down to earth. Speaks easily and fondly to her husband."},
    "lady": {"gemini": ["Leda", "Aoede"], "gemini-lite": ["Leda", "Aoede"], "supertonic": ["F1", "F2"], "speed": 1.0, "style": "A chieftain's young wife in her early twenties in Viking Age Norway. Youthful, bright and lively, with a sparkle and a smile in the voice, yet well-bred: poised, gracious, never childish or shrill."},
}
STAGE = "Natural, understated film acting in soft British English. Talking quietly to someone an arm's length away; never like narration or reading aloud."
AUDITION = ["wife-greet-home-2", "wife-chat-wind-3", "lady-greet-quiet-2", "lady-chat-fjord-1", "lady-chat-bread-3", "lady-chat-winter-a2"]


def script():
    out = {}
    for t in json.loads((GAME / "data/talk.json").read_text())["talks"]:
        for l in t["lines"] + [x for a in t.get("ask", []) for x in a["lines"]]:
            if "en" in l: out[l["id"]] = l
    return out


def mark(line, voice):
    c = CAST[line["by"]]
    how = [str(c["speed"])] if ENGINE == "supertonic" else [c["style"], STAGE, line["style"]] # 소리를 바꾸는 것만 넣는다
    return hashlib.sha256("|".join([MODELS[ENGINE], voice, *how, line["en"]]).encode()).hexdigest()[:16]


_client = None


def client():
    global _client
    if _client is None:
        from google import genai  # pip install "google-genai>=2.24.0"
        _client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY", "set-by-the-environment"), http_options={"api_version": "v1beta", "timeout": 60000, "retry_options": {"attempts": 1}})
    return _client


def patient(f):
    """너무 자주 불렀다는 답이 오면 기다렸다가 다시 한다."""
    for k in range(8):
        try: return f()
        except Exception as e:
            code = getattr(e, "code", None) or getattr(e, "status_code", None)
            if code not in (429, 500, 503) or k == 7 or "per day" in str(e): raise
            w = re.search(r"retry in (\d+)", str(e))
            time.sleep(int(w[1]) + 1 if w else min(60, 8 * 2 ** k))


_tts = None


def supertonic(line, voice):
    global _tts
    if _tts is None:
        from supertonic import TTS  # pip install supertonic. 처음에는 모델 400 MB를 huggingface.co에서 받는다
        _tts = TTS(auto_download=True)
    w, _ = _tts.synthesize(line["en"], voice_style=_tts.get_voice_style(voice_name=voice), total_steps=12, speed=CAST[line["by"]]["speed"], lang="en")
    return np.ravel(w).astype(float), _tts.sample_rate


def best(line, voice):
    """다듬은 소리와, 글로 되돌렸을 때 대본과 다른 몫. supertonic은 만들 때마다 조금씩 달라서 여러 번 만들어 고른다."""
    top = None
    for _ in range(TAKES[ENGINE]):
        x = polish(*speak(line, voice))
        t = heard(x)
        d = apart(line["en"], t) + 0.2 * len(faults(x, line))
        if top is None or d < top[1]: top = (x, d, t)
        if d < 0.03: break
    return top


BATCH = 12  # gemini에 한 번에 보내는 줄. 무료 몫은 줄이 아니라 요청의 수로 센다(하루 10번)


def together(lines, voice):
    """여러 줄을 한 번에 말하게 하고, 받아 적은 말의 때를 대본과 맞춰 줄 사이의 가장 조용한 자리에서 자른다."""
    c = CAST[lines[0]["by"]]
    r = patient(lambda: client().interactions.create(
        model=MODELS[ENGINE],
        input=[{"type": "text", "text": l["en"] + " <long pause>", "annotations": [{"type": "speech_metadata", "style": f"{c['style']} {STAGE} This line: {l['style']}."}]} for l in lines],
        response_format={"type": "audio"},
        generation_config={"speech_config": [{"voice": voice}]}))
    raw = base64.b64decode(r.output_audio.data)
    x, sr = read(io.BytesIO(raw)) if raw[:4] == b"RIFF" else (np.frombuffer(raw, "<i2") / 32768.0, SR)
    if KEEP: wavfile.write(pathlib.Path(KEEP) / f"{lines[0]['id']}.wav", sr, (x * 32767).astype("<i2"))
    return split(x, sr, lines)


def split(x, sr, lines):
    said = [(plain(w.word), w.start, w.end) for q in listen(x, sr, words=True) for w in q.words]
    said = [w for w in said if w[0]]
    want = [(k, w) for k, l in enumerate(lines) for w in map(plain, re.split(r"[\s.]+", l["en"])) if w]
    m = difflib.SequenceMatcher(None, [w for _, w in want], [w[0] for w in said], autojunk=False)
    span = {}
    for a, b, n in m.get_matching_blocks():
        for j in range(n):
            k = want[a + j][0]
            s0, s1 = span.get(k, (np.inf, 0))
            span[k] = (min(s0, said[b + j][1]), max(s1, said[b + j][2]))
    if len(span) < len(lines): raise ValueError(f"찾지 못한 줄: {[l['id'] for k, l in enumerate(lines) if k not in span]}")
    n = int(0.05 * sr)
    e = np.convolve(x ** 2, np.ones(n) / n, "same")
    cut = [0]
    for k in range(len(lines) - 1):  # 앞줄의 끝과 뒷줄의 처음 사이에서 가장 긴 조용한 때의 가운데
        a, b = int(max(0, span[k][1] - 0.3) * sr), int((span[k + 1][0] + 0.3) * sr)
        still = np.concatenate([[0], (e[a:b] < e.max() * 1e-5).astype(int), [0]])
        d = np.diff(still)
        on, off = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
        if not len(on): raise ValueError(f"{lines[k]['id']} 뒤에 쉬는 때가 없다")
        j = np.argmax(off - on)
        cut.append(a + (on[j] + off[j]) // 2)
    cut.append(len(x))
    return [(x[a:b], sr) for a, b in zip(cut, cut[1:])]


def plain(s):
    return re.sub(r"[^0-9a-z]", "", s.lower().replace("color", "colour"))


def speak(line, voice):
    if ENGINE == "supertonic": return supertonic(line, voice)
    c = CAST[line["by"]]
    r = patient(lambda: client().interactions.create(
        model=MODELS[ENGINE],
        input=[{"type": "text", "text": line["en"], "annotations": [{"type": "speech_metadata", "style": f"{c['style']} {STAGE} This line: {line['style']}."}]}],
        response_format={"type": "audio"},
        generation_config={"speech_config": [{"voice": voice}]}))
    raw = base64.b64decode(r.output_audio.data)
    if raw[:4] != b"RIFF": return np.frombuffer(raw, "<i2") / 32768.0, SR
    return read(io.BytesIO(raw))


def read(f):
    sr, x = wavfile.read(f)
    x = x / (np.iinfo(x.dtype).max + 1.0) if x.dtype.kind == "i" else x.astype(float)
    return (x.mean(axis=1) if x.ndim > 1 else x), sr


def lufs(x, sr):
    k = kweight(x[:, None], sr)[:, 0]
    n, h = int(0.4 * sr), int(0.1 * sr)
    if len(k) < n: k = np.pad(k, (0, n - len(k)))
    p = np.array([np.mean(k[i:i + n] ** 2) for i in range(0, len(k) - n + 1, h)])
    p = p[loud(p) > -70]
    return -99.0 if not len(p) else float(loud(np.mean(p[loud(p) > loud(np.mean(p)) - 10])))


def tighten(x, longest=0.5):
    """말 사이의 쉬는 때가 longest(초)보다 길면 그만큼으로 줄인다. 조용한 한가운데를 덜어 내고 이은 자리를 겹쳐 잇는다."""
    n, f = int(0.02 * SR), int(0.02 * SR)
    e = np.sqrt(np.convolve(x ** 2, np.ones(n) / n, "same"))
    d = np.diff(np.r_[0, (e < e.max() * 0.012).astype(int), 0])
    out, at = [], 0
    ramp = np.linspace(0, 1, f)
    for a, b in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)):
        cut = (b - a) - int(longest * SR)
        if cut <= 2 * f or a == 0 or b >= len(x): continue
        m = (a + b) // 2
        p, q = m - cut // 2, m + cut - cut // 2
        out.append(x[at:p])
        out.append(x[p:p + f] * (1 - ramp) + x[q:q + f] * ramp)
        at = q + f
    return np.concatenate(out + [x[at:]])


def edges(x, lead=0.12, rest=0.45):
    """말 앞뒤에 남은 옅은 숨소리를 자른다. 말이 자막보다 늦게 시작하거나, 말이 끝난 뒤에 자막이 남지 않게 한다."""
    n = int(0.02 * SR)
    e = np.sqrt(np.convolve(x ** 2, np.ones(n) / n, "same"))
    on = np.flatnonzero(e > e.max() * 10 ** (-30 / 20))
    a = on[0] - int(0.05 * SR) if on[0] > lead * SR else 0
    b = on[-1] + int(0.25 * SR) if len(x) - on[-1] > rest * SR else len(x)
    return x[max(0, a):b].copy()


def polish(x, sr):
    """말의 앞뒤를 자르고, 낮은 웅웅거림을 빼고, 크기를 맞춘다."""
    if sr != SR: x = ss.resample_poly(x, SR, sr)
    x = ss.sosfiltfilt(ss.butter(2, 70, "hp", fs=SR, output="sos"), x)
    n = int(0.01 * SR)
    e = np.sqrt(np.convolve(x ** 2, np.ones(n) / n, "same"))
    on = np.flatnonzero(e > e.max() * 10 ** (-42 / 20))
    x = tighten(x[max(0, on[0] - int(HEAD * SR)):on[-1] + int(TAIL * SR)])
    x = edges(x)
    a, b = int(0.012 * SR), int(0.06 * SR)
    x[:a] *= np.linspace(0, 1, a); x[-b:] *= np.linspace(1, 0, b) ** 2
    x *= 10 ** ((LOUD - lufs(x, SR)) / 20)
    top = 10 ** (PEAK / 20)
    if np.abs(x).max() > top:  # 튀는 봉우리만 눌러서, 줄 사이의 크기는 그대로 둔다
        w = int(0.004 * SR) | 1
        g = np.minimum(1.0, top / np.maximum(np.abs(x), 1e-9))
        g = np.convolve(np.pad(ss.order_filter(np.pad(g, w), np.ones(2 * w + 1), 0)[w:-w], w // 2, "edge"), np.ones(w) / w, "valid")
        x = x * g
    return np.clip(x, -top, top)


def faults(x, line):
    """들어 보지 않고 찾을 수 있는 흠: 너무 길거나 짧은 말, 말 사이의 긴 틈, 잘린 끝."""
    out = []
    secs, n = len(x) / SR, len(re.sub(r"[^a-z]", "", line["en"].lower()))
    if not 5 <= n / secs <= 19: out.append(f"빠르기 {n / secs:.1f}자/초")
    w = int(0.02 * SR)
    e = np.sqrt(np.mean(x[:len(x) // w * w].reshape(-1, w) ** 2, axis=1))
    run = best = 0
    for q in e < e.max() * 0.012:
        run = run + 1 if q else 0
        best = max(best, run)
    if best * 0.02 > 1.0: out.append(f"말 사이의 틈 {best * 0.02:.1f}초")
    return out


def write(x, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-map_metadata", "-1",
                    "-c:a", "libvorbis", "-q:a", "4", str(path)], input=x.astype("<f4").tobytes(), check=True)


_ear = None


def listen(x, sr, words=False):
    global _ear
    if _ear is None:
        from faster_whisper import WhisperModel  # pip install faster-whisper
        _ear = WhisperModel(HEARD, device="cpu", compute_type="int8")
    x = ss.resample_poly(np.pad(x, (0, int(0.3 * sr))), 16000, sr).astype("f4")
    return list(_ear.transcribe(x, language="en", beam_size=5, condition_on_previous_text=False, word_timestamps=words)[0])


def heard(x):
    if not isinstance(x, np.ndarray):
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(x), "-f", "f32le", "-ar", str(SR), "-ac", "1", "-"], capture_output=True, check=True).stdout
        x = np.frombuffer(raw, "<f4")
    return "".join(q.text for q in listen(np.pad(x, (int(0.3 * SR), 0)), SR)).strip()


def apart(a, b):
    """두 글이 다른 글자의 몫 (띄어쓰기와 문장 부호는 뺀다)."""
    a, b = plain(a), plain(b)
    d = list(range(len(b) + 1))
    for i, p in enumerate(a, 1):
        q, d[0] = d[0], i
        for j, c in enumerate(b, 1): q, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, q + (p != c))
    return d[-1] / max(len(a), 1)


def main():
    global ENGINE, KEEP
    ap = argparse.ArgumentParser()
    ap.add_argument("--audition", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--polish")
    ap.add_argument("--keep", default="", help="자르기 전의 소리를 남길 폴더")
    ap.add_argument("--engine", choices=MODELS, default=ENGINE)
    ap.add_argument("--out", default=str(GAME))
    a = ap.parse_args()
    ENGINE, KEEP = a.engine, a.keep
    lines, out = script(), pathlib.Path(a.out)
    if a.audition:
        for who, c in CAST.items():
            for v in c[ENGINE]:
                part = []
                for i in AUDITION:
                    if lines[i]["by"] == who: part += [polish(*speak(lines[i], v)), np.zeros(int(0.7 * SR))]
                write(np.concatenate(part), out / f"{who}-{v}.ogg")
                print(out / f"{who}-{v}.ogg")
        return
    book = out / "data/voice.json"
    old = json.loads(book.read_text())["lines"] if book.exists() else {}
    if a.check:
        bad = 0
        for i, o in old.items():
            t = heard(out / f"assets/voice/{i}.ogg")
            d = apart(o["said"], t)
            if d > 0.1:
                bad += 1
                print(f"{i}: 다름 {d:.0%}\n  대본: {o['said']}\n  들림: {t}")
        print(f"{len(old)}줄 가운데 {bad}줄이 대본과 다르게 들린다")
        return
    ready = {}  # 여러 줄씩 만든 소리
    if ENGINE != "supertonic" and not a.polish:
        for who, c in CAST.items():
            v = c[ENGINE][0]
            left = [l for i, l in lines.items() if l["by"] == who and not (old.get(i, {}).get("mark") == mark(l, v) and (out / f"assets/voice/{i}.ogg").exists())]
            for k in range(0, len(left), BATCH):
                part = left[k:k + BATCH]
                try: got = together(part, v)
                except Exception as e:  # 한도에 걸리거나 자르지 못하면, 만든 데까지만 바꾸고 나머지는 전의 소리를 둔다
                    print(f"{part[0]['id']}부터 {len(part)}줄을 만들지 못함: {str(e)[:300]}", flush=True)
                    continue
                for l, (x, sr) in zip(part, got):
                    x = polish(x, sr)
                    t = heard(x)
                    ready[l["id"]] = (x, apart(l["en"], t), t)
    new, made, size = {}, 0, 0
    for i, l in lines.items():
        f = out / f"assets/voice/{i}.ogg"
        v = "polish" if a.polish else CAST[l["by"]][ENGINE][0]
        m = mark(l, v)
        if i in old and old[i]["mark"] == m and f.exists() and not a.polish: new[i] = old[i] | {"text": l["text"]}  # 자막만 바뀌었으면 소리는 그대로 쓴다
        elif ENGINE != "supertonic" and not a.polish and i not in ready:
            if i in old and old[i]["said"] == l["en"] and f.exists(): new[i] = old[i] | {"text": l["text"]}
            else: continue
        else:
            src = pathlib.Path(a.polish or "") / f"{i}.wav"
            if a.polish and not src.exists(): continue
            x, off, t = (polish(*read(src)), 0, "") if a.polish else ready[i] if i in ready else best(l, v)
            if off > 0.1: print(f"{i}: 대본과 {off:.0%} 다르게 들림\n  대본: {l['en']}\n  들림: {t}", flush=True)
            write(x, f)
            made += 1
            new[i] = {"text": l["text"], "said": l["en"], "secs": round(len(x) / SR, 3), "voice": v, "model": "" if a.polish else MODELS[ENGINE], "made": str(datetime.date.today()), "mark": m}
            for w in faults(x, l): print(f"{i}: {w}")
        size += f.stat().st_size
        book.parent.mkdir(parents=True, exist_ok=True)
        book.write_text(json.dumps({"lines": new}, ensure_ascii=False, indent=1) + "\n")  # 도중에 멈춰도 만든 줄은 다시 만들지 않는다
    for f in (out / "assets/voice").glob("*.ogg"):  # 대본에서 없어진 줄. Godot이 만든 .import도 함께 지운다
        if f.stem not in lines:
            f.unlink(); pathlib.Path(f"{f}.import").unlink(missing_ok=True)
    print(f"{len(new)}줄 (새로 만든 것 {made}), {size / 1e6:.2f} MB, {sum(q['secs'] for q in new.values()):.0f}초")


if __name__ == "__main__":
    main()
