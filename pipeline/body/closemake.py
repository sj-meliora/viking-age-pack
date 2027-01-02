"""closemake.py: 수영복 모델의 마감 손질(옆모습의 흠 일곱 가지와 뒷머리의 선)을 처음부터 끝까지 한 번에 다시 한다

    python3 pipeline/body/closemake.py <설정.json> <시작할 모델 폴더> <작업 폴더> <게임의 시험 폴더> <셰이더> <look이 든 json> [시작할 단계]

시작할 모델 폴더에는 jawmeld.py까지 마친 lady-swim.glb와 텍스처가 있다. 작업 폴더의 model이 결과이고, shots-1, shots-2, ...가 단계마다 찍은 그림이다.
찍은 그림을 보고 고치는 단계가 셋이라서, 단계마다 지금의 모델을 게임에서 찍고 다음 단계로 간다. 게임의 시험 폴더는 shoot.py가 쓰는 게임의 복사본이다.
설정 close_make: cams [단계 이름: 카메라 json], steps [[스크립트, 인자, ...], ...]. {cfg} 설정, {m} 모델 폴더, {s} 바로 앞에 찍은 그림, {all} 지금까지 찍은 그림 전부, {start} 시작할 모델 폴더, {look} look json. {b} 시작할 모델을 찍은 그림. "film"은 지금의 모델을, "base"는 시작할 모델을 게임에서 찍는 단계다. 값은 Claude가 정했다
"""
import json, os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main(cfg, start, work, stage, shader, look, first="0"):
    o = json.load(open(cfg))["close_make"]; m = os.path.join(work, "model"); os.makedirs(work, exist_ok=True); first = int(first); film, base = [], ""
    if first == 0: shutil.rmtree(m, ignore_errors=True); shutil.copytree(start, m)
    for i, (name, *args) in enumerate(o["steps"]):
        if name == "base":
            base = os.path.join(work, "base")
            if i >= first: subprocess.run([sys.executable, HERE + "/shoot.py", "shot", stage, base, "--cams=" + args[0], "--scenes=noon", "--model=" + start, "--look=" + look, "--shader=" + shader], check=True)
            continue
        if name == "film":
            d = os.path.join(work, "shots-%d" % (len(film) + 1)); film.append(d)
            if i >= first: subprocess.run([sys.executable, HERE + "/shoot.py", "shot", stage, d, "--cams=" + args[0], "--scenes=" + (args[1] if len(args) > 1 else "noon"), "--model=" + m, "--look=" + look, "--shader=" + shader], check=True)
            continue
        if i < first: continue
        a = [x.format(cfg=cfg, m=m, s=film[-1] if film else "", b=base, all=",".join(film), start=start, look=look) for x in args]; print("== %d %s" % (i, name), flush=True); subprocess.run([sys.executable, os.path.join(HERE, name + ".py"), *a], check=True)
    print("마감 손질 끝:", m)


if __name__ == "__main__": main(*sys.argv[1:8])
