#!/usr/bin/env python3
"""로포텐 앞바다가 언제 거칠어지는지 ERA5 재분석 자료로 잰다 (원해의 궂은 날, wiki/world/sea-weather.md).

  python3 pipeline/terrain/sea_climate.py <받은 자료를 둘 파일.npz>     # 처음에는 약 5분, 다음부터는 바로

- 자료: ERA5, 유럽중기예보센터(ECMWF)의 코페르니쿠스 기후변화서비스. 구글 클라우드의 공개 저장소(ARCO-ERA5)에서 필요한 시각만 받는다.
- 조건: 코페르니쿠스 상품의 이용 조건(출처를 적으면 자유롭게 쓴다). 자료는 저장소에 넣지 않고, 여기서 셈한 평균만 위키에 적는다.
- 2010~2019년을 61시간마다 한 번씩 본다(1,437번). 61은 24와 서로소라서 하루의 모든 시각을 고르게 지난다.
- 필요한 것: pip install numpy numcodecs
"""
import datetime as D, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
import numpy as np

BASE = "https://storage.googleapis.com/gcp-public-data-arco-era5/ar/full_37-1h-0p25deg-chunk-1.zarr-v3"
VARS = {"hs": "significant_height_of_combined_wind_waves_and_swell", "u": "10m_u_component_of_wind", "v": "10m_v_component_of_wind", "tp": "total_precipitation"}
NORTH, WEST, NY, NX = 70.0, 9.0, 17, 33 # 북위 70~66도, 동경 9~17도, 0.25도 간격
T0 = D.datetime(1900, 1, 1)
SPOTS = {"베스트피오르의 어장 (북위 68.0, 동경 14.25)": (68.0, 14.25), "로포텐 서쪽 먼바다 (북위 68.0, 동경 11.0)": (68.0, 11.0)}
SEASONS = {"봄": (3, 4, 5), "여름": (6, 7, 8), "가을": (9, 10, 11), "겨울": (12, 1, 2)}


def fetch(path):
    from numcodecs import Blosc
    c = Blosc()
    y, x = int((90 - NORTH) / 0.25), int(WEST / 0.25)
    hours = np.arange(int((D.datetime(2010, 1, 1) - T0).total_seconds() // 3600), int((D.datetime(2020, 1, 1) - T0).total_seconds() // 3600), 61)

    def one(job):
        n, t = job
        for k in range(4):
            try:
                r = urllib.request.urlopen(f"{BASE}/{VARS[n]}/{t}.0.0", timeout=60).read()
                return np.frombuffer(c.decode(r), np.float32).reshape(721, 1440)[y:y + NY, x:x + NX].copy()
            except OSError:
                time.sleep(1 + k)
        return np.full((NY, NX), np.nan, np.float32)

    out = {"t": hours}
    with ThreadPoolExecutor(24) as ex:
        for n in VARS: out[n] = np.stack(list(ex.map(one, [(n, t) for t in hours])))
    np.savez_compressed(path, **out)


def main():
    if len(sys.argv) < 2: sys.exit(__doc__)
    if not os.path.exists(sys.argv[1]): fetch(sys.argv[1])
    z = np.load(sys.argv[1])
    month = np.array([(T0 + D.timedelta(hours=int(t))).month for t in z["t"]])
    for name, (la, lo) in SPOTS.items():
        i, j = int((NORTH - la) / 0.25), int((lo - WEST) / 0.25)
        hs, tp = z["hs"][:, i, j], z["tp"][:, i, j] * 1000
        w = np.hypot(z["u"][:, i, j], z["v"][:, i, j])
        print(f"\n{name}\n      유의파고 평균  상위10%  가장큼 | 바람 평균  13.9 m/s 넘음 | 비 0.1 mm/h 넘음  1 mm/h 넘음")
        rows = [(f"{k:2d}월", month == k) for k in range(1, 13)] + [(k, np.isin(month, v)) for k, v in SEASONS.items()]
        for k, q in rows:
            print(f"{k:4s} {np.nanmean(hs[q]):10.2f} {np.nanpercentile(hs[q], 90):8.2f} {np.nanmax(hs[q]):7.2f} | {w[q].mean():8.1f} {100 * (w[q] > 13.9).mean():11.1f}% | {100 * (tp[q] > 0.1).mean():11.0f}% {100 * (tp[q] > 1).mean():11.1f}%")


if __name__ == "__main__":
    main()
