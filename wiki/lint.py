#!/usr/bin/env python3
"""위키를 점검한다 (wiki/README.md의 "점검").

쓰는 법:
  python3 wiki/lint.py            # 점검만 한다. 오류가 있으면 1로 끝난다.
  python3 wiki/lint.py --index    # index.md를 쪽들의 앞머리와 요약에서 다시 만든 뒤 점검한다.
  python3 wiki/lint.py --open [낱말]  # 모든 쪽의 "남은 문제"를 모아 보여 준다. 낱말을 주면 그 낱말이 든 것만 보여 준다.
  python3 wiki/lint.py --stale    # 쪽의 updated보다 뒤에 바뀐 원본 자료(커밋 날짜)를 보여 준다. 낡았는지는 읽고 정한다.

보는 것:
  - 앞머리: title, kind, status, updated, sources가 있고 값이 규칙에 맞는지
  - 링크: 위키 안의 상대 링크가 있는 파일을 가리키는지
  - index.md: 모든 쪽이 들어 있고, 쪽들에서 다시 만든 것과 같은지
  - 외톨이: index.md와 폴더의 README.md 말고는 어디에서도 가리키지 않는 쪽 (경고)
  - 넣지 않는 것: 전자 우편 주소처럼 보이는 글 (오류)
쪽 사이의 모순과 오래된 주장은 스크립트가 보지 못한다. Claude가 쪽을 읽으면서 찾는다.
"""
import re
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
KINDS = {"주제", "부품", "결정", "교훈", "방법", "자료", "깨달음", "개선"}
STATUS = {"지금", "지난것"}
FOLDERS = [("insights", "깨달음과 개선"), ("hero", "주인공"), ("world", "세계"), ("game", "게임"), ("method", "방법")]
SPECIAL = {"README.md", "index.md", "log.md"}
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def pages():
    for folder, _ in FOLDERS:
        d = ROOT / folder
        if d.is_dir():
            for p in sorted(d.glob("*.md")):
                if p.name not in SPECIAL:
                    yield p


def front(text):
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---\n", 4)
    if end < 0:
        return None, text
    try:
        meta = yaml.safe_load(text[4:end]) or {}
    except yaml.YAMLError as e:
        return {"_error": str(e)}, text[end + 5:]
    return meta, text[end + 5:]


def summary(body):
    """# 제목 다음의 첫 문단에서 첫 문장을 뽑는다."""
    lines = body.splitlines()
    para = []
    seen_title = False
    for ln in lines:
        if ln.startswith("# "):
            seen_title = True
            continue
        if not seen_title:
            continue
        if ln.strip() == "":
            if para:
                break
            continue
        if ln.startswith(("#", "|", "-", ">", "```")) and not para:
            continue
        para.append(ln.strip())
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", " ".join(para))  # 요약 안의 링크는 글만 남긴다
    m = re.search(r"(.+?[다요](\([^)]*\))?\.)(\s|$)", text)
    s = m.group(1) if m else text
    return s if len(s) <= 220 else s[:217] + "..."


def build_index(found):
    out = [
        "# 위키 목록",
        "",
        "위키의 모든 쪽과 한 줄 요약이다. 질의할 때 가장 먼저 읽는다. 이 파일은 `python3 wiki/lint.py --index`가 쪽들의",
        "앞머리(title, status)와 첫 문단에서 만든다. 손으로 고치지 않는다.",
        "",
    ]
    for folder, label in FOLDERS:
        items = [(p, m, b) for p, m, b in found if p.parent.name == folder]
        if not items:
            continue
        out.append(f"## {label} (`{folder}/`)")
        out.append("")
        for p, m, b in items:
            mark = " (지난것)" if m.get("status") == "지난것" else ""
            out.append(f"- [{m.get('title', p.stem)}]({folder}/{p.name}){mark}: {summary(b)}")
        out.append("")
    return "\n".join(out)


def open_problems(word):
    hit = 0
    for p in pages():
        on = False
        for ln in p.read_text(encoding="utf-8").splitlines():
            if ln.startswith("## "):
                on = ln.startswith("## 남은 문제")
            elif on and ln.startswith("- ") and (not word or word in ln):
                print(f"{p.relative_to(ROOT)}: {ln[2:]}")
                hit += 1
    print(f"남은 문제 {hit}개" + (f" ('{word}'가 든 것)" if word else ""))


def stale():
    repo = ROOT.parent
    n = 0
    for p in pages():
        meta, _ = front(p.read_text(encoding="utf-8"))
        for src in (meta or {}).get("sources") or []:
            for name in re.findall(r"[\w./-]+\.(?:md|py|gd|gdshader|json|yml|sh)", str(src)):
                f = repo / name
                if not f.is_file():
                    continue
                day = subprocess.run(["git", "log", "-1", "--format=%cs", "--", name], cwd=repo,
                                     capture_output=True, text=True).stdout.strip()
                if day > str(meta.get("updated")):
                    n += 1
                    print(f"{p.relative_to(ROOT)} (updated {meta['updated']}): {name}가 {day}에 바뀌었다")
    print(f"원본이 뒤에 바뀐 것 {n}개")


def main():
    if "--open" in sys.argv:
        rest = sys.argv[sys.argv.index("--open") + 1:]
        return open_problems(rest[0] if rest else "")
    if "--stale" in sys.argv:
        return stale()
    errors, warns = [], []
    found = []
    for p in pages():
        rel = p.relative_to(ROOT)
        text = p.read_text(encoding="utf-8")
        meta, body = front(text)
        if meta is None:
            errors.append(f"{rel}: 앞머리(--- ... ---)가 없다")
            continue
        if "_error" in meta:
            errors.append(f"{rel}: 앞머리를 읽지 못한다: {meta['_error']}")
            continue
        for k in ("title", "kind", "status", "updated", "sources"):
            if k not in meta or meta[k] in (None, "", []):
                errors.append(f"{rel}: 앞머리에 {k}가 없다")
        if meta.get("kind") and meta["kind"] not in KINDS:
            errors.append(f"{rel}: kind '{meta['kind']}'는 {sorted(KINDS)} 가운데 하나여야 한다")
        if meta.get("status") and meta["status"] not in STATUS:
            errors.append(f"{rel}: status '{meta['status']}'는 지금 또는 지난것이어야 한다")
        if meta.get("updated") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(meta["updated"])):
            errors.append(f"{rel}: updated '{meta['updated']}'는 YYYY-MM-DD여야 한다")
        if not isinstance(meta.get("sources", []), list):
            errors.append(f"{rel}: sources는 목록이어야 한다")
        if not re.search(r"^# ", body, re.M):
            errors.append(f"{rel}: '# 제목' 줄이 없다")
        found.append((p, meta, body))

    # index.md
    want = build_index(found)
    idx = ROOT / "index.md"
    if "--index" in sys.argv:
        idx.write_text(want + "\n", encoding="utf-8")
        print(f"index.md를 다시 만들었다 ({len(found)}쪽)")
    if not idx.exists():
        errors.append("index.md가 없다 (python3 wiki/lint.py --index)")
    elif idx.read_text(encoding="utf-8").strip() != want.strip():
        errors.append("index.md가 쪽들과 맞지 않는다 (python3 wiki/lint.py --index로 다시 만든다)")

    # 링크와 외톨이
    all_md = sorted(ROOT.rglob("*.md"))
    linked_from = {p.resolve(): set() for p, _, _ in found}
    for f in all_md:
        text = f.read_text(encoding="utf-8")
        for m in EMAIL.finditer(text):
            if not m.group(0).endswith("@anthropic.com"):
                errors.append(f"{f.relative_to(ROOT)}: 전자 우편 주소처럼 보이는 글이 있다 ({m.group(0)})")
        for target in LINK.findall(text):
            if re.match(r"^[a-z]+:", target) or target.startswith("#"):
                continue
            path = target.split("#", 1)[0]
            if not path:
                continue
            dest = (f.parent / path).resolve()
            if not dest.exists():
                errors.append(f"{f.relative_to(ROOT)}: 끊긴 링크 {target}")
                continue
            if dest in linked_from and f.name not in ("index.md",) and not (f.name == "README.md" and f.parent != ROOT):
                if dest != f.resolve():
                    linked_from[dest].add(f)
    for p, _, _ in found:
        if not linked_from[p.resolve()]:
            warns.append(f"{p.relative_to(ROOT)}: index.md와 폴더의 README.md 말고는 가리키는 쪽이 없다")

    for w in warns:
        print("경고:", w)
    for e in errors:
        print("오류:", e)
    print(f"쪽 {len(found)}개, 오류 {len(errors)}개, 경고 {len(warns)}개")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
