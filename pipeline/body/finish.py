"""finish.py: 게임 파일을 쓴 뒤의 마무리. 몸의 텍스처와 속눈썹을 손질하는 스크립트들을 설정에 있는 것만 차례대로 돌린다.

쓰는 법: python3 pipeline/body/finish.py <설정.json> <작업 폴더> <결과 폴더>      (make.py의 마지막 단계)

차례: neckgrain(목의 살결) → skinpatch limb(그림이 어긋나 남은 자국) → strappaint(어깨끈) → lashes(속눈썹의 메시)
- 전에는 이 넷을 손으로 돌려서, make.py만으로는 게임에 넣은 파일이 다시 나오지 않았다(12-29).
- neckgrain.py는 정면 사진에서 턱을 찾는 모델이 필요하다(환경 변수 MODELS, facescore.py와 같다).
"""
import json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, "..", "..")


def main(cfg_path, work, out):
    cfg = json.load(open(cfg_path)); name = cfg["export"]["name"]; limb, glb = (os.path.join(out, name + e) for e in ("-limb.png", ".glb"))
    def run(script, *args):
        r = subprocess.run([sys.executable, os.path.join(HERE, script + ".py"), cfg_path, *args], capture_output=True, text=True); lines = [x for x in r.stdout.splitlines() if x.strip()]
        if r.returncode: sys.exit("%s 실패:\n%s" % (script, r.stderr[-2000:]))
        print("%s: %s" % (script, lines[-1] if lines else "됨"), flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        new = os.path.join(tmp, "new.png")
        if "neck_grain" in cfg:
            run("neckgrain", glb, os.path.join(ROOT, cfg["neck_grain"]["skin"]), limb, tmp); shutil.copy(os.path.join(tmp, name + "-limb.png"), limb)
        if cfg.get("skin_patch", {}).get("limb"): run("skinpatch", limb, new, "limb"); shutil.copy(new, limb)
        if "shoulder_strap" in cfg: run("strappaint", work, limb, new); shutil.copy(new, limb)
        if "lashes" in cfg: run("lashes", glb, os.path.join(tmp, "new.glb")); shutil.copy(os.path.join(tmp, "new.glb"), glb)


if __name__ == "__main__": main(*sys.argv[1:4])
