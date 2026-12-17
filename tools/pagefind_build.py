"""본문 전체 찾기 색인(Pagefind)을 만든다: docs/pagefind/<묶음>/

한국어는 낱말에 조사가 붙어(섭리를, 섭리가 …) 낱말 수가 아주 많다. 사이트 전체를 한 색인으로 만들면
메모리가 모자라므로 저자 폴더를 몇 묶음으로 나눠 따로 만들고, 찾기 쪽에서 묶음들을 합쳐 찾는다.
묶음은 저자 폴더 이름으로 정해지므로(칼빈은 따로, 나머지는 이름의 해시로 넷 중 하나) 새 저자가 늘어도
다른 묶음의 파일은 바뀌지 않는다. Pagefind는 같은 내용이면 같은 파일을 내므로, 본문이 바뀌지 않은 묶음은
저장소에 새로 쌓이지 않는다.

사용: python tools/pagefind_build.py [docs 폴더]   (pip install "pagefind[extended]" 필요)
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

# 따로 색인할 큰 저자(쪽 수가 많아 한 묶음을 차지)
따로 = ["calvin"]
나머지묶음수 = 4


def 묶음이름(폴더: str) -> str:
    if 폴더 in 따로:
        return 폴더
    return f"g{int(hashlib.md5(폴더.encode('utf-8')).hexdigest(), 16) % 나머지묶음수}"


def 만들기(docs: Path) -> list:
    """색인 대상(data-pagefind-body가 있는 한국어 쪽)이 있는 맨 위 폴더를 묶음별로 모아 차례로 색인한다"""
    폴더들 = {}
    for d in sorted(p for p in docs.iterdir() if p.is_dir() and p.name not in ("en", "assets", "data", "pagefind")):
        if any("data-pagefind-body" in f.read_text(encoding="utf-8", errors="ignore") for f in d.rglob("*.html")):
            폴더들.setdefault(묶음이름(d.name), []).append(d.name)
    출력 = docs / "pagefind"
    if 출력.exists():
        shutil.rmtree(출력)
    묶음 = []
    for 이름, 목록 in sorted(폴더들.items()):
        glob = (목록[0] if len(목록) == 1 else "{" + ",".join(목록) + "}") + "/**/*.html"
        r = subprocess.run([sys.executable, "-m", "pagefind", "--site", str(docs), "--glob", glob,
                            "--output-subdir", f"pagefind/{이름}"], capture_output=True, text=True)
        if r.returncode != 0:
            print(r.stdout[-2000:], r.stderr[-2000:])
            raise SystemExit(f"Pagefind 색인 실패: {이름}")
        쪽수 = next((l.split()[1] for l in r.stdout.splitlines() if l.strip().startswith("Indexed") and "pages" in l), "?")
        print(f"  색인 {이름}: {', '.join(목록)} ({쪽수}쪽)")
        묶음.append(이름)
    # 찾기 쪽이 읽을 묶음 목록. 칼빈(가장 큰 묶음)을 맨 앞에 두어 기본 색인으로 쓴다
    묶음.sort(key=lambda x: (x not in 따로, x))
    (출력 / "groups.json").write_text(json.dumps(묶음), encoding="utf-8")
    return 묶음


if __name__ == "__main__":
    만들기(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "docs")
