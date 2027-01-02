"""gownmake.py: 드레스를 처음부터 끝까지 명령 하나로 만든다.

    python3 pipeline/body/gownmake.py <설정.json> <몸의 작업 폴더> <몸 glb> <몸 살 텍스처.png> <나갈 폴더> [--gown=이미 지은 npz]

설정 파일 하나(`gown` 아래)로 여섯 단계를 차례로 돌린다. 다른 옷을 만들 때에는 설정과 그림만 바꾼다.
  gown.py      형태(윗옷, 소매, 치마, 허리띠)
  gowntile.py  무늬 조각
  gowntex.py   천의 그림과 가벼운 메시
  gownshoe.py  신
  gownglb.py   몸에 입히기(가린 살을 잘라 낸다)
  gownmove.py  걸을 때와 서 있을 때의 치마
몸의 작업 폴더는 make.py가 남긴 shape.npz와 down.npz가 있는 곳이다. --gown을 주면 첫 단계를 건너뛴다.
나갈 폴더에는 lady-swim.glb, lady-swim-limb.png, lady-cloth*.png가 남는다. 중간 결과는 그 아래의 steps/에 둔다."""
import glob, os, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))


def step(name, *a):
    t = time.time(); r = subprocess.run([sys.executable, os.path.join(HERE, name + ".py"), *a], capture_output=True, text=True, env={**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"})
    if r.returncode: sys.exit("%s 실패\n%s" % (name, r.stderr[-1500:]))
    print("%-9s %4.0f초  %s" % (name, time.time() - t, (r.stdout.strip().splitlines() or [""])[-1][:150]), flush=True)


def main(cfg, work, body, skin, dst, *opt):
    tmp = dst + "/steps"; cloth = tmp + "/cloth"; os.makedirs(cloth, exist_ok=True); have = next((o[7:] for o in opt if o.startswith("--gown=")), None); gown, tiles, worn = have or tmp + "/gown.npz", tmp + "/tiles.npz", tmp + "/worn"
    if not have: step("gown", cfg, work, body, gown)
    step("gowntile", cfg, tiles); step("gowntex", cfg, gown, tiles, cloth); step("gownshoe", cfg, body, cloth); step("gownglb", cfg, gown, cloth, body, skin, worn)
    step("gownmove", cfg, worn + "/lady-swim.glb", cloth, body, dst + "/lady-swim.glb"); shutil.copy(worn + "/lady-swim-limb.png", dst); [shutil.copy(f, dst) for f in glob.glob(cloth + "/lady-cloth*.png")]


if __name__ == "__main__": main(*sys.argv[1:])
