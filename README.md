# KCCL 한국어 기독교 고전 도서관

저작권 보호 기간이 만료된 기독교 고전을 원문과 한국어 번역으로 나란히 읽는 무료 공개 도서관의 원본 저장소입니다.
번역문은 CC0 1.0으로 공개합니다.

## 폴더 구조

| 폴더·파일 | 내용 |
|---|---|
| site.json | 사이트 이름, 소개 문구, 주소(base_url), 연락처. 이름이나 도메인이 바뀌면 여기만 고칩니다. |
| catalog/library.json | 저자, 총서와 갈래, 소식 |
| catalog/co.json | 칼빈 전집(CO) 1–59권 지도 |
| catalog/bible.json | 성경 66권별 주석·설교 대조 |
| catalog/en.json | 영문판(/en/) 화면용 영어 자료: 저자, 저작 제목·소개, 총서, 소식, 성경 책 이름 등 |
| content/저자/저작/work.json | 저작 정보(제목, 권 구성, CO 권, 오프라인 번역 범위) |
| content/저자/저작/ko/NNN.txt | 한국어 원고 |
| content/저자/저작/orig/NNN.txt | 원문(⟦n⟧ 쪽 표시) |
| assets/ | 공통 스타일과 스크립트 |
| build.py | 사이트 생성 스크립트 |
| docs/ | 생성된 사이트. GitHub Pages가 이 폴더를 게시합니다. 직접 고치지 않습니다. |

## 번역을 더할 때

1. 원고를 `content/calvin/job-sermons/ko/` 에 넣습니다(예: 072.txt).
2. 원문이 있으면 `content/calvin/job-sermons/orig/` 에 같은 이름으로 넣습니다.
3. `python build.py` 를 실행합니다.
4. 바뀐 내용을 GitHub에 올립니다.

홈 숫자, 총서 표, CO 지도, 성경별, 진행 현황은 원고 파일을 보고 자동으로 다시 계산됩니다.

## 본문 전체 찾기(Pagefind)

`python build.py` 는 사이트를 만든 뒤 `tools/pagefind_build.py` 로 찾기 색인(docs/pagefind/)을 만듭니다. 먼저 `pip install "pagefind[extended]"` 로 설치해 두십시오. 설치되어 있지 않으면 색인만 건너뜁니다(찾기 쪽은 제목·구절 찾기만 됩니다). 색인을 건너뛰려면 `python build.py --no-search`.

- 색인 대상: 한국어 번역 본문(읽기 쪽)과 칼럼. 원문, 성경 본문, 쪽 표시, 안내 문구는 뺍니다.
- 한국어 낱말에는 조사가 붙어 낱말 수가 많으므로, 저자 폴더를 묶음(calvin, g0~g3)으로 나눠 따로 색인하고 찾기 쪽에서 합쳐 찾습니다. 같은 본문이면 같은 파일이 나오므로 본문이 바뀌지 않은 묶음은 저장소에 새로 쌓이지 않습니다.
- 한 묶음을 만드는 데 메모리가 3GB 안팎 듭니다.

## 영문판(/en/)

`python build.py` 는 한국어판(docs/)과 영문판(docs/en/)을 함께 만듭니다. 머리줄 오른쪽의 KOREAN / ENGLISH 단추로 같은 쪽의 다른 언어판으로 오갑니다.
영문판은 메뉴, 안내, 표제만 영어이고, 번역 원고·PDF·악보·성경 본문은 한국어판과 같은 파일을 함께 씁니다.
새 저작이나 소식을 더하면 `catalog/en.json` 에 영어 제목·소개를 적습니다. 적지 않으면 영문판에 한국어 그대로 보입니다.

## 새 저작을 더할 때

저작 폴더에 `intro.txt`(저자, 시대 배경, 신학을 다룬 책 소개. ## 머리글·각주 가능)를 두면 저작 쪽(도서 상세) 요약 아래에 「책 소개」 접는 상자로 실립니다. 본문 편으로는 올라가지 않습니다.

`content/calvin/<저작이름>/work.json` 을 만듭니다. `content/calvin/job-sermons/work.json` 을 본떠 쓰면 됩니다.

## 처음 공개하는 법 (GitHub Pages, 무료)

1. GitHub에 무료 계정을 만들고 새 공개 저장소(예: kccl)를 만듭니다.
2. 이 폴더 전체를 그 저장소에 올립니다.
3. 저장소 Settings → Pages → Branch 를 main, 폴더를 /docs 로 정하고 저장합니다.
4. 몇 분 뒤 https://계정이름.github.io/kccl/ 에서 사이트가 열립니다.
5. site.json 의 base_url 에 그 주소를 적고 다시 빌드하면 sitemap.xml 이 생겨 검색엔진에 잘 잡힙니다.

## 미리보기

- `python build.py --one` 을 실행하면 모든 쪽을 하나로 합친 docs_preview.html 도 만들어집니다.
- 실제 사이트처럼 보려면 docs 폴더에서 `python -m http.server` 를 실행하고 브라우저로 http://localhost:8000 을 엽니다.
