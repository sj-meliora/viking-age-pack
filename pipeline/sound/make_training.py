#!/usr/bin/env python3
"""무술 훈련의 소리를 만든다 (#68): 목검과 도끼가 말뚝을 치는 소리, 휘두르는 바람, 방패, 시위, 과녁에 꽂히는 화살.

모두 0 A.D.의 실제 녹음에서 필요한 자리만 잘라 쓴다. 바탕의 잡음이 들리지 않게 짧게 자른다. (Claude가 정한 결정)

  python3 pipeline/sound/make_training.py [나갈 폴더]     # 기본: game/godot/assets/sound. 처음에는 1.4 GB를 받는다

녹음을 만든 사람과 사용 조건은 README.md의 표에 있다.
"""
import glob, os, sys
import numpy as np
import make_sounds as M
import make_life as L

SR = M.SR
FROM = {
    "audio/attack/weapon/bow_attack_01.ogg": ("bow0", "e7a71c944b1705f30cb6ce644c13c9ae8b99a1120e316a85c37f8ba93e64759b"),
    "audio/attack/weapon/bow_attack_04.ogg": ("bow1", "c85a222d55f876a2a3cc9b6352ec97bd133069da33220a968101396813bc4a49"),
    "audio/attack/weapon/bow_attack_07.ogg": ("bow2", "abc21104922ae1cbf2802969bd0ac903024ac7a69f396a027ecd9a0fe07dcbb2"),
    "audio/attack/weapon/bow_attack_10.ogg": ("bow3", "9e6e7a54f711b5c39048b2c56d6532f4bcac3dac44ac027705ef024d1ca1221d"),
    "audio/attack/weapon/pike_attack_01.ogg": ("swing0", "acf6107949b5c03639e4808148504b66fc3d076473dc3c5538fc58dce8108b31"),
    "audio/attack/weapon/pike_attack_03.ogg": ("swing1", "4f1ce1d5d253bd336fd1e425cac10dfa7e4a9701f837d75cb50396b170efadce"),
    "audio/attack/weapon/pike_attack_05.ogg": ("swing2", "c815b1d00d675f51ea4cf1585f19061867e88d2e82ba6114ad00f5c0fb90f01c"),
    "audio/attack/weapon/pike_attack_09.ogg": ("swing3", "7385ae48408ae62a52bf80cf4b07a8ba268c2f2c4edd779aa1a0b0ca153a93fc"),
    "audio/attack/impact/sling_wood_01.ogg": ("wood0", "a46ba3f80b671d21898f4d06d1ba859aca4c7c9f741675ee74abe2fb0ff6d1a9"),
    "audio/attack/impact/sling_wood_03.ogg": ("wood1", "b89696a7c4897ea4dbd037de80b1707a18fa9467d6b48dcf04a789f85a287eeb"),
    "audio/attack/impact/sling_wood_05.ogg": ("wood2", "2534c88632e5d20dbb5fb6163b9210d647913843884044f6977c32ecd243754c"),
    "audio/attack/impact/sling_wood_08.ogg": ("wood3", "0a786d36a733485ec34520ea6804f565bee257923c18505170c8b997fbb7229c"),
    "audio/attack/impact/sling_wood_09.ogg": ("wood4", "f6df982971c13e215e332886e1db542e1c3eefd0cefffbc07824fe31d1af52ff"),
    "audio/resource/lumbering/lumber_tree_01.ogg": ("axe0", "4b65f37e87a22a275bb68ffa31296308f544f10fea2fd756de224fd24bae3604"),
    "audio/resource/lumbering/lumber_tree_05.ogg": ("axe1", "dc25ed5675494bd4c3973f80a64b50cfe579635ce32ceda66c01530e6fd9cdd7"),
    "audio/resource/lumbering/lumber_tree_09.ogg": ("axe2", "2a013be805dbb365ddb2095198a51d6d3c606b155bea9d836805f7b069863626"),
    "audio/resource/lumbering/lumber_tree_14.ogg": ("axe3", "f4c8091e65da282a90c3abe54183126f5a9a2c58c69443b2bd323cb490cb8007"),
    "audio/attack/impact/shield_wood_01.ogg": ("shield0", "a8034fb9e83d159753a99d7650404e7358f3c8468aba4e487c1c2de2ee5e44b8"),
    "audio/attack/impact/shield_wood_03.ogg": ("shield1", "1eeab35906cc07c93aec179ecea72671b2dd5310c89814d410a41431f5c183a6"),
    "audio/attack/impact/shield_wood_08.ogg": ("shield2", "acccacf1a0b5329f0c1e4f7d83d5ad8c4d1af0a3df7b310c34ac4b7f39cbb939"),
    "audio/attack/impact/arrow_dirt_01.ogg": ("dirt0", "926459beea787a6f464ab1348c26fffc958b0b97811595713170b0b9ec56afc7"),
    "audio/attack/impact/arrow_dirt_05.ogg": ("dirt1", "fff1cceb3b098098493201155cb7fbe21dbd4aab80f82c8cf2ca435f471053d2"),
    "audio/attack/impact/arrow_dirt_09.ogg": ("dirt2", "0a39855c5df7f187b6d423aa1ba0150b39e5cfdc6e5f741de2c1e64d4c304b42"),
    "audio/attack/impact/arrow_dirt_11.ogg": ("dirt3", "62cfc9a0b8565989f5461bae9de75e84234b76a155b0be6c83fd1aa897196eeb"),
}
# 만드는 것: (녹음, 가장 큰 때에서 앞으로 남기는 시간, 길이, 잦아드는 시간, 빠르기, 거르는 높이 Hz, 크기 dB)
MAKE = {"hit_wood": ("wood", 0.010, 0.32, 0.16, 0.80, 7000, -15), "hit_axe": ("axe", 0.030, 0.48, 0.25, 1.0, 9000, -14), "hit_shield": ("shield", 0.010, 0.26, 0.14, 0.72, 5000, -17),
        "swing": ("swing", 0.080, 0.42, 0.22, 1.0, 5500, -24), "bow_loose": ("bow", 0.070, 0.85, 0.45, 1.0, 9000, -16), "arrow_hit": ("dirt", 0.030, 0.30, 0.16, 0.95, 6000, -17)}


def rate(y, k): return np.interp(np.arange(0, len(y) - 1, k), np.arange(len(y)), y)


def build(r):
    out = {}
    for n, (src, pre, secs, fade, k, top, db) in MAKE.items():
        for i, key in enumerate(sorted(q for q in r if q.rstrip("0123456789") == src)):
            y = rate(r[key].mean(1), k); e = np.convolve(np.abs(y), np.ones(220) / 220, "same"); at = max(int(np.argmax(e) - pre * SR), 0)
            y = M.lp(M.hp(np.pad(y[at:at + int(secs * SR)], (0, max(0, at + int(secs * SR) - len(y)))), 60), top); a, b = int(0.004 * SR), int(fade * SR)
            y[:a] *= np.linspace(0, 1, a); y[-b:] *= np.cos(np.linspace(0, np.pi / 2, b)) ** 2; out["%s_%d" % (n, i)] = L.level(y, db)
    return out


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else M.OUT; M.ZERO_AD = (M.ZERO_AD[0], M.ZERO_AD[1], FROM); made = build(M.fetch_0ad())
    for g in MAKE:
        for f in glob.glob(os.path.join(out, g + "_*.ogg")): os.remove(f)
    for n, y in made.items(): M.save(os.path.join(out, n + ".ogg"), y); print(f"{n:14s} {len(y) / SR:4.2f}초 가장 큰 값 {np.abs(y).max():.2f}")


if __name__ == "__main__":
    main()
