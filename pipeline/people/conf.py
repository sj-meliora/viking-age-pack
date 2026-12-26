"""설정을 읽는다. `<설정.json>#<옷차림>`이라고 적으면 설정의 wear.<옷차림>을 겹쳐 쓴다(값이 null이면 그 항목을 지운다)."""
import copy
import json


LENS = None        # 도는 영상을 찍은 카메라까지의 거리(mm). turn/common.py의 proj가 읽는다. 없으면 원근감이 없는 카메라다
LOOK = {}          # 인물마다의 눈매(눈꺼풀의 곡선, 그늘, 맺힌 빛). turn/flat.glsl과 게임의 skin.gdshader가 같은 이름으로 읽는다


def merge(a, b):
    for k, v in b.items():
        if v is None:
            a.pop(k, None)
        elif isinstance(v, dict) and isinstance(a.get(k), dict):
            merge(a[k], v)
        else:
            a[k] = copy.deepcopy(v)
    return a


def joined(cfg):
    """도는 영상의 크기로 만든 머리를 옷 입은 그림의 몸에 얹는 자리로 옮기는 함수. 설정에 join이 없으면 그대로 둔다."""
    j = cfg.get("join")
    if not j: return lambda X: X
    import numpy as np
    a, b = (np.array([0, *j[k]], float) for k in ("from", "to")); return lambda X: (np.asarray(X, float) - a) * j["scale"] + b


def load(arg):
    global LENS, LOOK
    path, _, wear = arg.partition("#")
    c = json.load(open(path)); w = c.pop("wear", {})
    c["outfit"] = wear or "day"; LENS = c.get("turn", {}).get("distance"); LOOK = {k: tuple(v) if isinstance(v, list) else v for k, v in c.get("look", {}).items() if k != "note"}
    return merge(c, w[wear]) if wear else c
