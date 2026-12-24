"""설정을 읽는다. `<설정.json>#<옷차림>`이라고 적으면 설정의 wear.<옷차림>을 겹쳐 쓴다(값이 null이면 그 항목을 지운다)."""
import copy
import json


LENS = None        # 도는 영상을 찍은 카메라까지의 거리(mm). turn/common.py의 proj가 읽는다. 없으면 원근감이 없는 카메라다


def merge(a, b):
    for k, v in b.items():
        if v is None:
            a.pop(k, None)
        elif isinstance(v, dict) and isinstance(a.get(k), dict):
            merge(a[k], v)
        else:
            a[k] = copy.deepcopy(v)
    return a


def load(arg):
    global LENS
    path, _, wear = arg.partition("#")
    c = json.load(open(path)); w = c.pop("wear", {})
    c["outfit"] = wear or "day"; LENS = c.get("turn", {}).get("distance")
    return merge(c, w[wear]) if wear else c
