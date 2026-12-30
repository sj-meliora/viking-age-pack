"""plain.py: 우리가 원본에 없이 더한 굴곡(빗장뼈, 어깨뼈 등 설정의 fine.reliefs와 shoulder_round.clavicle)과 일부러 키운 가슴(fine.bust.forward)을 뺀 몸의 자리를 적어 둔다

    python3 pipeline/body/plain.py <설정.json> <작업 폴더>          → <작업 폴더>/plain.npz (pos: 게임의 glb에 든 limb의 점과 같은 차례)

사용자(12-29): "몸 채점 시에는, 견갑골이나 쇄골 같이 우리가 추가한 개념들 때문에 점수가 떨어져서는 안돼."
bodyscore.py와 bodypaint.py가 이 자리로 더한 굴곡이 만든 명암과 윤곽의 차이를 셈해서 뺀다. 굴곡의 높이만 0으로 하고 같은 glb를 다시 만들므로 점의 수와 차례가 같다.
"""
import copy, json, os, subprocess, sys, tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import judge as J

if __name__ == "__main__":
    cfg_path, work = sys.argv[1:3]; cfg = json.load(open(cfg_path)); c = copy.deepcopy(cfg)
    for r in c["fine"]["reliefs"].values(): r["height"] = 0.0
    if "clavicle" in c.get("shoulder_round", {}): q = c["shoulder_round"]["clavicle"]; q["height"] = 0.0; q.get("groove", {}).update(depth=0.0)
    if "bust" in c["fine"]: c["fine"]["bust"]["forward"] = 0.0
    with tempfile.TemporaryDirectory() as d:
        tmp = os.path.join(os.path.dirname(os.path.abspath(cfg_path)), ".plain-%d.json" % os.getpid()); json.dump(c, open(tmp, "w"), ensure_ascii=False)
        try: subprocess.run([sys.executable, os.path.join(HERE, "glb.py"), tmp, work, d], check=True, stdout=subprocess.DEVNULL)
        finally: os.remove(tmp)
        g = next(f for f in os.listdir(d) if f.endswith(".glb")); p = next(p for p in J.Glb(os.path.join(d, g)).prims if p["name"] == "limb")
    np.savez_compressed(os.path.join(work, "plain.npz"), pos=p["pos"].astype(np.float32), tri=p["tri"].astype(np.int32)); print("적음:", os.path.join(work, "plain.npz"), len(p["pos"]))
