# Desktop Pets — 새 세션 인수인계 요약

> 기준: `main` == `origin/main` @ `4fcb3dd` (커밋 21개), 2026-12-02
> 저장소: `https://github.com/Han-Jae-Won/desktop-pet` (**private**), 릴리스 v1.0.0 · v1.1.0

윈도우 바탕화면 위를 돌아다니는 픽셀풍 펫들과, 펫마다 역할을 하나씩 맡긴 **오프라인 규칙 기반 챗봇 비서**가 들어 있는 트레이 프로그램입니다. 펫을 왼쪽 클릭하면 채팅 창이 열리고, 펫 중 한 마리는 왕관을 쓴 **슈퍼 비서**가 되어 다른 펫을 불러 일을 맡깁니다.

---

## 1. 언어 · 라이브러리

| 구분 | 내용 |
|---|---|
| 언어 | Python 3.12.0 (Windows 11 전용) |
| UI | `tkinter` (투명 최상위 창, 투명색 키 `#ff00ff`) |
| 트레이 | `pystray` 0.19.5 (`pystray._win32`) |
| 그림 | `Pillow` 13.0.0 (스프라이트, 아이콘, 캡처, PDF) |
| 윈도우 API | `ctypes`(user32/kernel32/shell32), `winreg`, `winsound` |
| 인터넷 | 표준 `urllib` 만 사용 (요청할 때만, 설정에서 끌 수 있음) |
| 빌드 | PyInstaller 6.17.0 onefile (`build.py`) |
| 도구 전용 | `rembg`(isnet-general-use, `%USERPROFILE%\.rembg` 약 180MB), `opencv-python`, `numpy` — 앱 실행에는 필요 없음 |
| 외부 프로그램·서비스 | Git Bash(`bash.exe`, WSL 아님), PowerShell WinRT OCR(한국어), Open-Meteo 날씨·지오코딩(키 없음, CC BY 4.0), Google News RSS, `gh` CLI(`C:\Program Files\GitHub CLI\gh.exe`, 릴리스용) |

---

## 2. 디렉터리 구조

```
desktop_pet/
├── pet.pyw                    진입점 + App 뼈대 (초기화·loop·second_tick·단축키·얼음·종료), App = 6개 Mixin 조합
├── winapi.py / config.py / art.py   Win32 도우미 / 저장 위치·DEFAULT_SETTINGS / 그림·그룹·CHAR_ANIM·성장
├── petbody.py / toys.py       Pet 한 마리 / Ball·Battle·SnowLayer
├── app_tray / app_focus / app_work / app_tools / app_fun / app_pets .py   App 기능 Mixin
├── backup.py / alerts.py / desktop.py / autostart.py   백업·복구 / 알림 팝업 / 바탕화면 더블클릭 / 자동 실행·재시작
├── productivity.py    1782줄  통계·할 일·메모·일지·단축키, 공용 Window 기반 창들, 설정 창, 날짜 해석
├── chatbot.py         1455줄  오프라인 챗봇 Brain, ROLES, NOUNS, ChatWindow
├── extras.py           874줄  타임박싱, 습관, 회의록, 출근 세트, 빠른 실행(Launcher), 클립보드 기록, 다운로드 정리
├── capture.py          418줄  영역 캡처, 캡처 창, PDF 만들기, OCR, 이미지 복사
├── net.py              296줄  fetch/safe_url/robots/crawl/news/Task(스레드)/open_url
├── phrases.py          283줄  명언·영어 회화·책 제목 저장소와 창
├── programs.py         255줄  프로그램·.sh 등록 저장소와 창
├── fun.py              202줄  빠른 타이머·물/스트레칭·클립보드 변환·날씨·시간 반응 (계산만)
├── shell.py            168줄  Git Bash 찾기, 안전한 실행(popen/startfile), Job(60초), RISKY, run_script
├── build.py             34줄  PyInstaller 빌드 스크립트
├── README.md                  기능 설명 + 비상업 안내
├── NOTICE.md                  저작권·비상업 고지, Open-Meteo 출처 (exe 안에도 포함)
├── .gitignore                 build/ dist/ *.spec __pycache__ *.pyc ad/stills/ ad/bgm.wav .claude/ *.log
├── chars/
│   ├── *.png (16)             1그룹 캐릭터 (치이카와 계열 — 저작권 주의)
│   ├── chars.json             캐릭터 이름·설정
│   ├── groups.json            그룹 8개 정의
│   ├── dino/ (7)              직접 그린 공룡
│   └── cars/ robots/ stationery/ space/ garden/ dessert/   (각 16, 사용자 이미지에서 잘라냄)
├── tools/
│   ├── make_dinos.py   328줄  공룡 픽셀아트 생성
│   ├── slice_chars.py  154줄  시트 이미지 → 캐릭터 PNG
│   ├── slice_photo.py  353줄  rembg + GrabCut 으로 사진 배경 제거·자르기
│   └── sources/*.webp (6)     원본 이미지
└── ad/                        홍보 키트 (다른 세션 작업: 4be0f8e, ba9e9eb)
    ├── make_ad.py, make_cover.py, music.py(numpy), instagram_kit.md
    └── 영상·커버 (stills/, bgm.wav 는 git 제외)
```

빌드 결과: `dist/DesktopPets.exe` (+ NOTICE.md 와 함께 zip, git 제외).

---

## 3. 사용자 데이터 (`%LOCALAPPDATA%\DesktopPets`)

`pets.json`, `settings.json`, `todos.json`, `memos.json`, `stats.json`, `reminders.json`, `journal.json`, `phrases.json`, `programs.json`, 습관·Launcher 파일, `captures/`, `crawl/`, `reports/`, `error.log`(pet.pyw 맨 위에서 stderr 기록), `backups/`(하루 한 번 *.json zip), `aliases.json`(내가 정한 말), `snippets.json`(고정한 클립보드 글).

---

## 4. 구현된 기능

### 펫 · 그룹 · 성장
- 그룹 8개(기본/공룡/자동차/로봇/문구/우주/정원/디저트)를 트레이에서 골라 소환.
- 레벨업 시 최대 **3배**까지 성장 (원래 5배에서 변경).
- 캐릭터마다 고유 애니메이션 `CHAR_ANIM` = 걸음새(gait) / 특기(move) / 효과(fx). 픽셀 효과 스프라이트 `FX_ART`, `show_xform`, `sig_step`, `spawn_fx`.
- 공놀이(Ball), 대결(Battle), 눈 내리기(SnowLayer).
- 먹이 주기는 **제거됨**.
- 역할 말풍선을 펫끼리 번갈아 표시. 긴 글은 페이지로 나눔(`say_long`, `pages`). `talkers()` 로 지금 말할 수 있는 펫 선택.
- 왕관(슈퍼 비서), 비 올 때 우산(`UMBRELLA`), 타이머 표지판(`set_sign`) 덮개.

### 챗봇 (오프라인, 규칙 기반)
- 펫 왼쪽 클릭 → 채팅 창(힌트 버튼 3열 격자).
- 한 마리는 슈퍼 비서: 모든 말을 받아 담당 펫을 불러와(`come_to`) 맡김(`via()`).
- 나머지는 담당 하나씩 — `ROLES`: super, todo, memo, reminder, pomo, health, timebox, habit, stats, run, search, crawl, news, capture, phrase.
- `Brain.handle` → bash / tools / answer. `detect()` 명사 매칭, `TAIL` 정규식(삭제·열기·호출 동사는 문장 끝에서만), `is_add`, `command()`, `ask()` 확인(`pending` 이 네/아니요 대기), `josa()` 조사 고르기, 숫자만 말해도 `recent` 목록에서 고름.

### 생산성
- 할 일, 알림(`parse_when`/`parse_due`), 뽀모도로, 집중 통계, 일지, 계획/회고, 타임박싱, 습관, 회의록·후속 할 일, 출근 세트.
- 메모: 목록 창에서 클릭하면 수정, 검색, **Enter=줄바꿈 / Shift+Enter=저장**, 최대 2000자.
- 전역 단축키: P 뽀모도로, R 알림, H 숨기기, L 할 일, S 통계, M 메모, W 출근 세트, Space 빠른 실행, V 클립보드 기록, T 오늘 일정.

### 실행 · 셸
- 윈도우 프로그램 경로 등록 → "실행 담당" 펫이 실행 (`programs.json`).
- bash 명령 실행, `.sh` 스크립트 등록·실행 (Git Bash, 60초 제한, 프로세스 트리 종료, `RISKY` 명령은 확인).
- exe 에서 실행한 프로그램이 앱 임시 폴더(_MEI)를 붙잡지 않도록 `shell.popen`/`shell.startfile` 가 `_PYI*`/`_MEI*` 환경변수·PATH·DLL 디렉터리를 비움.

### 인터넷 (요청할 때만, 끌 수 있음)
- 구글 검색 펫(브라우저로 열기), 웹 크롤링 펫(robots.txt 준수, 1초 간격, 최대 20쪽, `crawl/` 에 저장), 뉴스 펫(Google News RSS).
- 날씨: Open-Meteo. 지명 + 시/군/구/광역시 붙여 찾고, 사람 사는 곳(PPL) 중 인구 많은 곳 우선.

### 캡처
- 영역 선택 캡처, 여러 장 → PDF, Windows OCR(한국어) 텍스트 추출, 이미지 클립보드 복사.

### 글귀
- 명언 / 영어 회화 / 책 제목 랜덤 표시(셔플 백), 등록·삭제 창. "영어 보여줘", "책 보여줘".

### 귀여운 · 편의 기능
- 날씨 반응(비·눈·더위·추위 말풍선, 우산), 시간 반응(점심·간식·월요일·불금·밤, 하루 한 번).
- 빠른 타이머("라면", "10분 타이머", 최대 5개, 펫 머리 위 표지판).
- 물·스트레칭 기록("물 2잔 마셨어", 취소 가능, 통계 반영).
- 클립보드 꺼내 쓰기: 대문자/소문자/공백 정리/한 줄로/글자 수, 클립보드 기록 창.
- 다운로드 폴더 정리(휴지통으로).

### 기타
- 트레이 "저작권 안내"(NOTICE.md), README 비상업 고지.

---

## 5. 파일별 핵심 역할

| 파일 | 핵심 내용 |
|---|---|
| `pet.pyw` (+ `app_*.py` Mixin) | `App` 이 tk 루프·트레이·모든 창과 펫을 묶음. `app.tasks` 큐로 백그라운드 결과를 tk 스레드에서 처리, `app.chat_post` 로 채팅에 결과 전달. 캐릭터 애니메이션, 역할 배정, 타이머·건강·날씨·시간 반응·캡처·글귀 연결. |
| `productivity.py` | `Stats`(KEYS 에 water·stretch 포함), `TodoList`, `MemoStore`(index/update/search), `Journal`, `Hotkeys`/`HOTKEYS`, 공용 `Window` 기반, `NoticeWindow`, 할 일/통계/알림/메모(입력·수정·목록)/계획/회고/일지/설정 창. |
| `chatbot.py` | `Brain`(펫 한 마리의 두뇌), `ROLES`, `NOUNS`, `ChatWindow`. 오인식 방지 규칙(TAIL, RUN_WORD 등)이 여기에. |
| `extras.py` | `TimeboxWindow`, `HabitStore/Window`, 회의록·후속, `WorksetWindow`, `Launcher/LauncherWindow`(`shell.startfile` 사용), `Clipboard/ClipWindow`, `DownloadsWindow`(SHFileOperation 휴지통). |
| `capture.py` | `RegionPicker`(드래그 선택, None 박스 방어), `CaptureWindow`, `make_pdf`, `ocr`(PowerShell WinRT), `copy_image`. |
| `net.py` | `fetch`(일반 UA, 크기 제한), `safe_url`, `Robots`, `crawl`, `news`, `Task`(스레드), `open_url`, `NetError`. |
| `phrases.py` | `PhraseStore`(기본 글귀+사용자 글귀, 셔플 백), `PhraseWindow`, `show()`, `split_note`. |
| `programs.py` | `ProgramStore`, `ProgramForm`, `ProgramWindow`. `.sh` 는 `shell.run_script` 로. |
| `fun.py` | 화면과 분리된 순수 계산: `parse_timer`, `fmt_left/fmt_dur`, `parse_health`, `CLIP`/`clip_transform`, `weather`/`find_place`/`describe`/`weather_mood`, `MOMENTS`/`due_moments`, 우산 픽셀. |
| `shell.py` | `find_bash`, `popen`, `startfile`, `Job`, `RISKY`, `run_script`. PyInstaller 환경 정리 담당. |
| `build.py` | `--onefile --windowed`, `--hidden-import pystray._win32`, `--add-data chars`, `--add-data NOTICE.md`, 첫 캐릭터로 아이콘 생성. |

---

## 6. 작업 방식 (지금까지의 관례)

- **테스트**: `LOCALAPPDATA` 를 임시 폴더로 바꾼 채 실제 `App` 을 띄워 검사하는 스크립트(스크래치패드, 저장소 밖). 마지막 통과 수: chat 154, fun 69, net 83, sh 89, run 71, ph 64, show 34, cap 49, tip 13, memo 22.
- **빌드**: `python build.py` → `dist/DesktopPets.exe`. 앱이 실행 중이면 exe 가 잠겨 실패하니 먼저 종료.
- **Git**: 기능 브랜치 → main 에 fast-forward 병합 → push. **사용자가 말할 때만** 커밋·병합·push. PowerShell 5.1 따옴표 문제로 커밋 메시지는 파일로(`git commit -F`). 끝에 `Co-Authored-By` 줄.
- **릴리스**: exe + NOTICE.md 를 zip 으로 묶어 `gh release create`. v1.0.0(a78c6c7), v1.1.0(ca2bb72).
- 설치·다운로드는 먼저 사용자에게 묻기. 외부 요청에 사용자 이름·이메일을 넣지 않음(UA 는 `Mozilla/5.0 (compatible; personal-page-reader)`).

---

## 7. 알려진 한계 · 위험

- **저작권**: 1그룹(치이카와 계열)과 자동차 그룹의 폭스바겐 로고 등 타인 IP 가 들어 있음. NOTICE.md 비상업 고지로 해결되지 않음. `ad/` 홍보 키트가 공개 다운로드 페이지(toybox-seven.vercel.app)를 언급함 — 공개 배포 전 교체 권장.
- 날씨 지오코딩이 "강남구" 같은 구 단위를 못 찾는 경우가 있음.
- OCR 정확도는 Windows OCR 수준.
- `shell.startfile` 의 DLL 디렉터리 정리는 환경변수 부분만 직접 검증, Notepad++ 로 실측은 안 함.
- 챗봇은 규칙 기반이라 새 표현은 `chatbot.py` 규칙 추가가 필요.

## 8. 남은 일 (사용자가 "나중에"라고 한 것)

- 새 릴리스(v1.2.0) — v1.1.0 이후 편의 기능·글귀·캡처·실행 수정이 아직 릴리스에 없음.
- 로컬에 남은 기능 브랜치 16개 정리.
