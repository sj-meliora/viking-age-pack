"""APK를 서명한 인증서의 SHA-256 지문을 읽는다.

    python3 -I game/review/apk_key.py <a.apk>

v1(META-INF)과 v2, v3(APK 서명 블록)의 지문을 모두 읽고, 아는 키인지 적는다. 셋이 서로 다르거나 모르는 키이면 1로 끝난다.
이 환경에는 진짜 Android SDK가 없다. 스크래치에 둔 apksigner는 내보내기 과정만 시험하려고 만든 빈 스크립트라서, 아무것도
검사하지 않고 0으로 끝난다. 그것으로 서명을 확인하지 않는다.
"""
import hashlib
import struct
import subprocess
import sys
import zipfile

# 0.1.107부터는 main의 릴리즈와 모든 브랜치의 사전 릴리즈가 같은 키를 쓴다. 키가 다른 판은 앱을 지우고 깔아야 한다.
KNOWN = {
    "9F86FFE999678A20BD9669D1450E49B3A6F55F79EA1238F35F8CFFF3FD156AA5": "지금의 키 (main과 모든 브랜치)",
    "22F413A82453A9A2FB3C4F60636F996759B54F56CA305EC7FE154FF3FC21F1FF": "예전 작업 브랜치의 키 (0.1.100~0.1.106)",
}
IDS = {0x7109871A: "v2", 0xF05368C0: "v3", 0x1B93AD61: "v3.1"}


def digest(der):
    return hashlib.sha256(der).hexdigest().upper()


def field(b, o=0):
    n = struct.unpack_from("<I", b, o)[0]
    return b[o + 4:o + 4 + n], o + 4 + n


def fingerprints(path):
    out = []
    z = zipfile.ZipFile(path)
    for name in z.namelist():
        if name.startswith("META-INF/") and name.endswith((".RSA", ".EC", ".DSA")):
            pem = subprocess.run(["openssl", "pkcs7", "-inform", "DER", "-print_certs"], input=z.read(name), capture_output=True, check=True).stdout
            out.append(("v1", digest(subprocess.run(["openssl", "x509", "-outform", "DER"], input=pem, capture_output=True, check=True).stdout)))
    d = open(path, "rb").read()
    cd = struct.unpack_from("<I", d, d.rfind(b"PK\x05\x06") + 16)[0]
    if d[cd - 16:cd] == b"APK Sig Block 42":
        o, end = cd - struct.unpack_from("<Q", d, cd - 24)[0], cd - 24
        while o < end:
            n, kind = struct.unpack_from("<QI", d, o)
            if kind in IDS:
                signed, _ = field(field(field(d[o + 12:o + 8 + n])[0])[0])
                certs, _ = field(signed, field(signed)[1])
                out.append((IDS[kind], digest(field(certs)[0])))
            o += 8 + n
    return out


if __name__ == "__main__":
    got = fingerprints(sys.argv[1])
    for scheme, h in got:
        print(scheme, ":".join(h[i:i + 2] for i in range(0, 64, 2)), KNOWN.get(h, "모르는 키"))
    if not got:
        print("서명을 찾지 못했다")
    sys.exit(0 if len({h for _, h in got}) == 1 and got[0][1] in KNOWN else 1)
