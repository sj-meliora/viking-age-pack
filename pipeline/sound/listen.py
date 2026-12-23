#!/usr/bin/env python3
"""만든 소리가 무엇으로 들리는지 공개된 소리 분류기에 물어본다 (#38). Claude는 소리를 들을 수 없어서 이 값으로 고른다.

  python3 pipeline/sound/listen.py <yamnet.tflite> <소리 파일> ...

- 분류기: YAMNet (Google, Apache-2.0, AudioSet의 521개 항목). 저장소에는 넣지 않는다. 받는 곳:
  https://storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/1/yamnet.tflite
- 필요한 것: pip install ai-edge-litert numpy, ffmpeg
- 값은 0~1이다. 실제 녹음도 값이 높지 않다(장작불의 녹음은 Fire 0.14, Crackle 0.11). 녹음의 값과 견줘서 읽는다.
- 이 값은 "무엇으로 들리는가"만 말한다. 듣기 좋은지, 거슬리는지는 사용자가 듣고 판정한다.
"""
import subprocess, sys, zipfile
import numpy as np


def load(p, sr=16000):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32)


class Listener:
    N = 15600 # 0.975초

    def __init__(self, model):
        from ai_edge_litert.interpreter import Interpreter
        self.net = Interpreter(model)
        self.net.allocate_tensors()
        self.i = self.net.get_input_details()[0]
        self.o = self.net.get_output_details()[0]
        self.labels = zipfile.ZipFile(model).read("yamnet_label_list.txt").decode().strip().split("\n")

    def scores(self, x):
        x = x / (np.sqrt(np.mean(x ** 2)) + 1e-9) * 0.06 # 크기는 맞춰 놓고 결만 듣는다
        if len(x) < self.N: x = np.pad(x, (0, self.N - len(x)))
        out = []
        for a in range(0, len(x) - self.N + 1, self.N // 2):
            b = np.clip(x[a:a + self.N], -1, 1).astype(np.float32).reshape(self.i["shape"])
            self.net.set_tensor(self.i["index"], b)
            self.net.invoke()
            out.append(self.net.get_tensor(self.o["index"]).ravel().copy())
        return np.mean(out, 0)


if __name__ == "__main__":
    if len(sys.argv) < 3: sys.exit(__doc__)
    l = Listener(sys.argv[1])
    for f in sys.argv[2:]:
        y = l.scores(load(f))
        print(f"{f.split('/')[-1]:16s}", ", ".join(f"{l.labels[k]} {y[k]:.2f}" for k in np.argsort(-y)[:5]))
