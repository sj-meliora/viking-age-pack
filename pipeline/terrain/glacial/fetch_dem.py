"""실제 피요르드 네 곳의 높이 타일을 내려받는다 (AWS의 공개 Terrain Tiles, Terrarium 형식, 확대 13 = 약 9 m 격자).
곳마다 5 x 5 타일(11~13 km 네모)이고, glacial/dem/에 둔다. 재는 데에만 쓰고 repo에는 올리지 않는다 (.gitignore).
사용: python3 pipeline/terrain/glacial/fetch_dem.py"""
import os
import ssl
import urllib.request

from dem_load import D, SITES

URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"


def main(z=13):
    os.makedirs(D, exist_ok=True)
    ctx = ssl.create_default_context(cafile=os.environ.get("SSL_CERT_FILE") or None)
    for name, (x0, y0, _) in SITES.items():
        for ty in range(y0, y0 + 5):
            for tx in range(x0, x0 + 5):
                path = os.path.join(D, f"{name}_{z}_{tx}_{ty}.png")
                if os.path.exists(path):
                    continue
                with urllib.request.urlopen(URL.format(z=z, x=tx, y=ty), context=ctx, timeout=60) as r:
                    data = r.read()
                with open(path, "wb") as f:
                    f.write(data)
        print(name, "ok")


if __name__ == "__main__":
    main()
