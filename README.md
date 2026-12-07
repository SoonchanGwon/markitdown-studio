# MarkItDown Studio

`markitdown` 의 모든 CLI 기능을 **버튼으로** 쓸 수 있게 만든 오프라인 데스크톱 앱입니다.
Python + Tkinter 로 만들었고, 네트워크를 쓰지 않고 동작합니다(온라인 기능은 직접 켜야 합니다).

탭 구성: ① 파일 변환 · ② 폴더 일괄 · ③ 고급 옵션 · ④ 환경 점검 (+ 하단 CLI 명령 미리보기)

## 다운로드

[![Release](https://img.shields.io/github/v/release/SoonchanGwon/markitdown-studio?label=download)](https://github.com/SoonchanGwon/markitdown-studio/releases/latest)

**[MarkItDownStudio-v1.0.0-win64.zip](https://github.com/SoonchanGwon/markitdown-studio/releases/download/v1.0.0/MarkItDownStudio-v1.0.0-win64.zip)** (122MB)

압축을 풀고 `MarkItDownStudio.exe` 를 실행하면 됩니다. Python 설치 불필요, 설치 과정 없음 (Windows 64-bit).

## 실행

소스에서 직접 실행하려면:

```bat
run.bat            :: 콘솔 창과 함께 실행 (디버깅용)
run-silent.vbs     :: 콘솔 없이 실행 (평상시)
```

또는 직접:

```bat
python main.py
```

### 요구 사항

- Python 3.10 이상 (검증: 3.14.4)
- `pip install "markitdown[all]"`

`run.bat` 은 PATH 의 `python` 을 자동으로 찾습니다. 다른 인터프리터를 쓰려면
`MDSTUDIO_PYTHON` 환경 변수에 경로를 지정하세요.

## CLI 옵션 대응표

| markitdown CLI | 이 앱에서 |
| --- | --- |
| `markitdown file.pdf` | ① 파일 변환 → 파일 선택 → **변환하기** |
| `-o out.md` | ①의 출력 영역 (원본과 같은 폴더 / 지정 폴더) |
| `markitdown < file` , `cat x \| markitdown` | ③ 고급 → **스트림 변환** (붙여넣은 내용을 변환) |
| `-x .pdf` | ③ 고급 → **파일 힌트 → 확장자** |
| `-m application/pdf` | ③ 고급 → **MIME** |
| `-c utf-8` | ③ 고급 → **문자셋** |
| `-d` / `--use-docintel` | ③ 고급 → **Document Intelligence** 엔드포인트 입력 |
| `-e ENDPOINT` | 같은 칸 (엔드포인트) |
| `--use-cu` | ③ 고급 → **Content Understanding** 엔드포인트 입력 |
| `--cu-endpoint` | 같은 칸 |
| `--cu-analyzer` | 같은 영역의 **--cu-analyzer** |
| `--cu-file-types` | 같은 영역의 **--cu-file-types** |
| `-p` / `--use-plugins` | ③ 고급 → **3rd-party 플러그인 사용** 체크 |
| `--list-plugins` | ③ 고급 → **설치된 플러그인 보기** 버튼 |
| `--keep-data-uris` | ③ 고급 → **data URI 유지** 체크 |
| `-h` / `-v` | ④ 환경 점검 탭의 버전/의존성/컨버터 목록 |

화면 하단에는 **실제로 대응되는 markitdown 명령 문자열**이 항상 표시됩니다.
CLI 와 똑같이 동작하는지 눈으로 확인하고 [복사]로 그대로 쓸 수 있습니다.

## 폴더 일괄 변환

PowerShell 한 줄과 같은 일을 버튼으로 합니다.

```powershell
Get-ChildItem *.pdf | ForEach-Object { markitdown $_.FullName -o ($_.BaseName + ".md") }
```

② 폴더 일괄 탭에서:

1. 폴더 선택
2. 형식 체크박스 선택 (문서/스프레드시트/슬라이드/웹·텍스트/압축/미디어 6그룹, 28개)
3. **전체 선택 / 전체 해제**로 한 번에 토글
4. `하위 폴더 포함` 체크 (선택)
5. 출력 위치 선택 — `원본과 같은 폴더` 또는 `지정 폴더`(하위 구조 유지)
6. 충돌 정책 — `건너뛰기` / `덮어쓰기` / `이름 자동 변경`
7. **일괄 변환 시작**

진행 중에는 진행률과 파일별 로그가 나오고, **취소**를 누르면 현재 파일이 끝난 뒤 멈춥니다.
파일 하나가 `타임아웃(기본 300초)`을 넘기면 그 파일만 실패로 기록하고 계속 진행합니다.

실패가 있으면 출력 폴더에 `.mdstudio-failed.txt` (`파일경로<TAB>오류`)가 생깁니다.

## 지원 형식

markitdown 0.1.9 의 실제 컨버터 기준입니다.

| 그룹 | 확장자 |
| --- | --- |
| 문서 | `.pdf` `.docx` `.epub` `.msg` `.ipynb` |
| 스프레드시트 | `.xlsx` `.xls` `.csv` |
| 프레젠테이션 | `.pptx` |
| 웹·텍스트 | `.html` `.htm` `.txt` `.text` `.md` `.markdown` `.json` `.jsonl` `.xml` `.rss` `.atom` |
| 압축 | `.zip` (내부 파일 재귀 변환) |
| 미디어 | `.jpg` `.jpeg` `.png` `.wav` `.mp3` `.m4a` `.mp4` |

### 지원하지 않는 형식

`.doc` `.rtf` `.odt` `.hwp` `.hwpx` `.ppt` `.xlsm` 등은 markitdown 이 읽지 못합니다.
③ 고급 탭 아래의 **위임 변환** 버튼은 LibreOffice(`soffice`) 또는 `pandoc` 이 설치되어
있을 때만 동작하며, 먼저 `.docx` 로 바꾼 뒤 markitdown 으로 변환합니다.

## 알아둘 제약

- **OCR 없음.** 스캔 이미지 PDF 는 빈 결과가 나옵니다. 필요하면 Azure Document Intelligence(`-d`)를 쓰세요.
- **이미지 설명 없음.** markitdown 은 exiftool 메타데이터만 읽습니다. 캡션은 온라인 LLM 옵션이 필요합니다.
- **오디오 전사**는 SpeechRecognition 엔진에 따라 네트워크를 씁니다. exiftool 이 없으면 태그도 비어 있습니다.
- `.md` 파일은 일괄 변환에서 자동으로 건너뜁니다(자기 자신을 덮어쓰지 않도록).

## 안전 설계

- **API 키·엔드포인트는 디스크에 저장하지 않습니다.** 종료하면 사라집니다.
  저장되는 것은 출력 모드, 충돌 정책, 확장자 필터, 창 크기, 마지막 폴더뿐입니다
  (`%APPDATA%\markitdown-gui\settings.json`).
- 파일 하나를 변환할 때마다 **별도 프로세스**를 띄웁니다. 그래서
  - 타임아웃 시 그 프로세스만 강제 종료 (앱은 계속 동작)
  - 깨진 파일이 앱 전체를 죽이지 않음
  - 취소가 즉시 반영됨
- 온라인 칸을 비우면 네트워크 코드 경로를 아예 타지 않습니다.

## 파일 구조

```
markitdown-gui/
├─ main.py                  진입점 (GUI / exe 워커 모드)
├─ run.bat                  콘솔과 함께 실행
├─ run-silent.vbs           콘솔 없이 실행
└─ mdstudio/
   ├─ app.py                Tkinter UI (탭 4개)
   ├─ engine.py             워커 실행·타임아웃·취소·경로 계산
   ├─ worker.py             파일 1개 변환 전용 서브프로세스
   ├─ formats.py            지원 형식/그룹 정의
   ├─ settings.py           설정 저장 (민감정보 화이트리스트 차단)
   └─ diagnostics.py        환경 점검
```

## 창 크기 조절

창을 마우스로 줄여도 버튼이 가려지지 않습니다.

- **최소 크기 760×520** — 이보다 작게 줄어들지 않습니다.
- **버튼 줄은 자동 줄바꿈** — 폭이 좁아지면 [변환하기]·[결과 복사]·… 처럼 한 줄에 있던 버튼이 다음 줄로 내려갑니다.
- **형식 필터는 열 수 자동 조정** — 3열 → 2열 → 1열로 바뀌며 세로로 길어집니다.
- **② 폴더 일괄** — 위쪽 설정(폴더/출력/필터)만 스크롤되고, [일괄 변환 시작]·[취소] 버튼 줄과 로그는 항상 보입니다.
- **③ 고급 옵션** — 내용이 길어 세로 스크롤되며, 아주 좁으면 가로 스크롤바도 나타납니다(Shift+휠).
- **①/④ 미리보기·환경 점검** — 남는 공간을 자동으로 채우고 줄어듭니다.

즉 레이아웃은 "재배치(줄바꿈·열 조정) → 그래도 모자라면 스크롤" 순서로 동작합니다.

## 문제가 생기면

1. ④ 환경 점검 탭에서 `✗` 항목 확인
2. `%APPDATA%\markitdown-gui\last-run.log` 확인
3. `run.bat` 으로 실행해 콘솔 오류 확인

`markitdown` 이 안 보이면:

```bat
python -m pip show markitdown
python -m pip install --upgrade "markitdown[all]"
```

## exe 로 빌드

```bat
python build_exe.py
```

`dist\MarkItDownStudio\MarkItDownStudio.exe` 가 만들어집니다 (약 227MB, 폴더째 배포).
빌드는 PyInstaller `--onedir` 이며, torch/scipy/matplotlib 같은 무관한 대형 패키지를 제외합니다.
빌드된 exe 는 파일 1개 변환마다 자기 자신을 `--worker` 모드로 다시 실행하므로
타임아웃·취소·크래시 격리가 동일하게 동작합니다.

## 라이선스

이 프로젝트는 MIT 라이선스를 따릅니다.
변환 엔진인 [markitdown](https://github.com/microsoft/markitdown) (MIT, Microsoft) 을 사용합니다.
