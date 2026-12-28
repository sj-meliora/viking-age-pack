#!/usr/bin/env python3
"""말 걸기의 대사를 목소리로 만들고 다듬는다 (#72).

  python3 pipeline/sound/make_voice.py --audition [--out 폴더]   목소리를 고르기 위한 견본: 같은 줄을 후보마다 만든다
  python3 pipeline/sound/make_voice.py                            대본이 바뀐 줄만 만들어 게임에 넣는다
  python3 pipeline/sound/make_voice.py --check                    만든 소리를 글로 되돌려 대본과 견준다
  python3 pipeline/sound/make_voice.py --polish 폴더              이미 있는 wav(<줄의 번호>.wav)를 다듬어 넣는다

대본은 game/godot/data/talk.json(tools/make_talk.py가 만든다)이다. 결과는 game/godot/assets/voice/<줄의 번호>.ogg와
game/godot/data/voice.json이다. voice.json에는 줄마다 말한 글과 지문, 길이, 목소리, 만든 날을 적는다. 게임은 글이 대본과 같은 줄만 들려준다.

API 열쇠는 이 파일이나 저장소에 적지 않는다. 클라우드 환경의 네트워크 비밀(generativelanguage.googleapis.com의 x-goog-api-key)이나
환경 변수 GEMINI_API_KEY에서 온다. 실제 사람의 목소리를 흉내 내거나 복제하지 않는다.
"""
import argparse, base64, datetime, hashlib, io, json, os, pathlib, re, subprocess, sys, time
import numpy as np
import scipy.signal as ss
from scipy.io import wavfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
GAME = ROOT / "game/godot"
sys.path.insert(0, str(GAME / "tools"))
from check_sound import blocks, kweight, loud  # noqa: E402  (게임의 소리를 재는 것과 같은 식을 쓴다)

MODEL = "gemini-3.8-flash-tts"
HEARD = "gemini-flash-latest"  # 만든 소리를 글로 되돌리는 모델
SR = 24000
LOUD = -20.0   # 한 줄의 크기(LUFS). 물가와 화덕의 소리보다 크고, 크기를 맞춘 뒤 봉우리가 PEAK를 넘지 않는다
PEAK = -2.0
HEAD, TAIL = 0.04, 0.12  # 말의 앞뒤에 남기는 시간(초)

# 사람마다의 목소리. picks의 첫째를 쓴다. 사용자가 견본을 듣고 고르기 전이다 (#70)
CAST = {
    "hero": {"picks": ["Algenib", "Orus"], "style": "한국어. 9세기 노르웨이의 농부이자 전사인 30대 남자. 낮고 굵고 조금 거칠다. 말이 적고 서두르지 않는다."},
    "wife": {"picks": ["Sulafat", "Achernar"], "style": "한국어. 농장의 안주인인 20대 여자. 따뜻하고 또렷하다. 남편에게 편하고 다정하게 말한다."},
    "lady": {"picks": ["Gacrux", "Vindemiatrix"], "style": "한국어. 영주의 부인인 30대 여자. 조금 낮고 차분하다. 천천히, 품위 있게 말한다."},
}
STAGE = "바로 앞에 선 사람에게 나누는 대화다. 성우의 해설이나 글을 읽는 것처럼 하지 않는다."
AUDITION = ["wife-greet-home-1", "wife-chat-wind-a1", "wife-greet-home-2", "wife-chat-wind-3", "lady-greet-quiet-2", "lady-chat-fjord-3"]


def script():
    out = {}
    for t in json.loads((GAME / "data/talk.json").read_text())["talks"]:
        for l in t["lines"] + [x for a in t.get("ask", []) for x in a["lines"]]: out[l["id"]] = l
    return out


def mark(line, voice, model=MODEL):
    c = CAST[line["by"]]
    return hashlib.sha256("|".join([model, voice, c["style"], STAGE, line["tone"], line["text"]]).encode()).hexdigest()[:16]


_client = None


def client():
    global _client
    if _client is None:
        from google import genai  # pip install "google-genai>=2.24.0"
        _client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY", "set-by-the-environment"), http_options={"api_version": "v1beta"})
    return _client


def patient(f):
    """너무 자주 불렀다는 답이 오면 기다렸다가 다시 한다."""
    for k in range(6):
        try: return f()
        except Exception as e:
            code = getattr(e, "code", None) or getattr(e, "status_code", None)
            if code not in (429, 500, 503) or k == 5: raise
            time.sleep(min(60, 8 * 2 ** k))


def speak(line, voice):
    c = CAST[line["by"]]
    r = patient(lambda: client().interactions.create(
        model=MODEL,
        input=[{"type": "text", "text": line["text"], "annotations": [{"type": "speech_metadata", "style": f"{c['style']} {STAGE} 이 줄은 {line['tone']}."}]}],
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


def polish(x, sr):
    """말의 앞뒤를 자르고, 낮은 웅웅거림을 빼고, 크기를 맞춘다."""
    if sr != SR: x = ss.resample_poly(x, SR, sr)
    x = ss.sosfiltfilt(ss.butter(2, 70, "hp", fs=SR, output="sos"), x)
    n = int(0.01 * SR)
    e = np.sqrt(np.convolve(x ** 2, np.ones(n) / n, "same"))
    on = np.flatnonzero(e > e.max() * 10 ** (-42 / 20))
    x = x[max(0, on[0] - int(HEAD * SR)):on[-1] + int(TAIL * SR)].copy()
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
    secs, n = len(x) / SR, len(re.sub(r"[^가-힣]", "", line["text"]))
    if not 2.2 <= n / secs <= 9.5: out.append(f"빠르기 {n / secs:.1f}자/초")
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


def heard(path):
    from google.genai import types
    r = patient(lambda: client().models.generate_content(model=HEARD, contents=[
        types.Part.from_bytes(data=path.read_bytes(), mime_type="audio/ogg"), "이 한국어 말소리를 들리는 그대로 받아 적는다. 받아 적은 글만 답한다."]))
    return (r.text or "").strip()


def apart(a, b):
    """두 글이 다른 글자의 몫 (띄어쓰기와 문장 부호는 뺀다)."""
    a, b = (re.sub(r"[^0-9A-Za-z가-힣]", "", q) for q in (a, b))
    d = list(range(len(b) + 1))
    for i, p in enumerate(a, 1):
        q, d[0] = d[0], i
        for j, c in enumerate(b, 1): q, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, q + (p != c))
    return d[-1] / max(len(a), 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audition", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--polish")
    ap.add_argument("--out", default=str(GAME))
    a = ap.parse_args()
    lines, out = script(), pathlib.Path(a.out)
    if a.audition:
        for who, c in CAST.items():
            for v in c["picks"]:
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
            d = apart(o["text"], t)
            if d > 0.1:
                bad += 1
                print(f"{i}: 다름 {d:.0%}\n  대본: {o['text']}\n  들림: {t}")
        print(f"{len(old)}줄 가운데 {bad}줄이 대본과 다르게 들린다")
        return
    new, made, size = {}, 0, 0
    for i, l in lines.items():
        f = out / f"assets/voice/{i}.ogg"
        v = "polish" if a.polish else CAST[l["by"]]["picks"][0]
        m = mark(l, v)
        if i in old and old[i]["mark"] == m and f.exists() and not a.polish: new[i] = old[i]
        else:
            src = pathlib.Path(a.polish or "") / f"{i}.wav"
            if a.polish and not src.exists(): continue
            x = polish(*(read(src) if a.polish else speak(l, v)))
            write(x, f)
            made += 1
            new[i] = {"text": l["text"], "secs": round(len(x) / SR, 3), "voice": v, "model": "" if a.polish else MODEL, "made": str(datetime.date.today()), "mark": m}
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
