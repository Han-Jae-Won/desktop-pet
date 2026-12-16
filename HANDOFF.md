# Desktop Pets — 새 세션 인수인계 요약

> 기준: `main` (`c1b6b70` 이후 정비 포함), 2026-12-16
> 저장소: `https://github.com/Han-Jae-Won/desktop-pet` (**private**), 릴리스 v1.0.0 · v1.1.0

윈도우 바탕화면 위를 돌아다니는 캐릭터 펫들과, 펫마다 역할을 하나씩 맡긴 **오프라인 규칙 기반 챗봇 비서**(선택적 로컬 LLM 연동)가 들어 있는 트레이 프로그램입니다. 펫을 왼쪽 클릭하면 채팅 창이 열리고, 펫 중 한 마리는 왕관을 쓴 **슈퍼 비서**가 되어 다른 펫을 불러 일을 맡깁니다.

---

## 1. 언어 · 라이브러리

| 구분 | 내용 |
|---|---|
| 언어 | Python 3.12.0 (Windows 11 전용) |
| UI | `tkinter` (투명 최상위 창, 투명색 키 `#ff00ff`) |
| 트레이 | `pystray` 0.19.5 (`pystray._win32`) |
| 그림 | `Pillow` 13.0.0 (스프라이트, 아이콘, 캡처, 주석, PDF) |
| OCR | `rapidocr` 3.10.1 + `numpy` (ONNX 한국어 PP-OCRv5 모바일 모델 `ocr_models/`, 실패 시 PowerShell WinRT OCR 폴백) |
| 윈도우 API | `ctypes`(user32/kernel32/shell32/ole32/oleacc/oleaut32), `winreg`, `winsound` |
| 인터넷 | 표준 `urllib` 만 사용 (요청할 때만, 설정에서 끌 수 있음) |
| 로컬 AI | 선택 기능(기본 꺼짐): `localhost` Ollama(`/api/chat`, 모델 프리로딩·30분 keep_alive) 및 OpenAI 호환(`/v1`, LM Studio 등) |
| 빌드 | PyInstaller 6.17.0 onefile (`build.py`, `pyi_hooks/hook-cv2.py`), 의존성 목록은 `requirements.txt` |
| 도구 전용 | `rembg`(isnet-general-use), `opencv-python` — `tools/slice_photo.py` 전용, 앱 실행 불필요 |
| 외부 프로그램·서비스 | Git Bash(`bash.exe`, WSL 아님), PowerShell/cmd, Open-Meteo 날씨·지오코딩(키 없음, CC BY 4.0), Google News RSS, `gh` CLI |

---

## 2. 디렉터리 구조

```
desktop_pet/
├── pet.pyw                    진입점 + App 뼈대 (초기화·loop·second_tick·단축키·얼음·종료), App = 6개 Mixin 조합
├── winapi.py / config.py / art.py   Win32 도우미 / 저장 위치·DEFAULT_SETTINGS / 그림·그룹·CHAR_ANIM·성장
├── petbody.py / toys.py / petinfo.py   Pet 한 마리 / Ball·Battle / 펫 정보·이름 붙이기 창
├── app_tray / app_focus / app_work / app_tools / app_fun / app_pets .py   App 기능 Mixin 6종
├── backup.py / alerts.py / desktop.py / autostart.py   백업·복구 / 알림 팝업 / 바탕화면 더블클릭 / 자동 실행·재시작
├── winmove.py / desk_icons.py / export.py / llm.py   제목표시줄 더블클릭 모니터 이동 / MSAA 바탕화면 아이콘 조회 / .ics·.md 내보내기 / 로컬 AI
├── productivity.py    1772줄  통계·할 일·메모·일지·단축키, 공용 Window 기반 창들, 설정 창, 날짜 해석
├── chatbot.py         1870줄  오프라인 챗봇 규칙 엔진 Brain, 파서·자모 오타 보정 (chat_data/chat_ui re-export)
├── chat_data.py        177줄  ROLES, HELP, NOUNS, VOCAB, SUPER 등 정적 챗봇 데이터
├── chat_ui.py          375줄  대화 창 UI (ChatWindow: 툴바, 실행 상태/중지 바, 자동완성, 복사·시각, 다크 모드)
├── theme.py            182줄  공통 UI 테마 (라이트/Windows 다크 모드 자동 감지, DWM 다크 타이틀바, ttk 스타일)
├── ui_guides.py        255줄  단축키 치트시트(ShortcutWindow), 단축키 지정 창(HotkeyConfigWindow), 첫 실행 웰컴 가이드(WelcomeWindow)
├── extras.py           928줄  타임박싱, 습관, 회의록, 출근 세트, 빠른 실행(Launcher), 클립보드 기록, 다운로드 정리
├── capture.py          866줄  영역 캡처, 주석 표시, 캡처 창, PDF 만들기, RapidOCR + WinRT OCR, 이미지 복사
├── programs.py         448줄  프로그램·.sh·.ps1·쉘 명령(bash/PowerShell/cmd) 등록 저장소와 창
├── net.py              253줄  fetch/safe_url/robots/crawl/news/Task(스레드)/open_url
├── phrases.py          251줄  명언·영어 회화·책 제목 저장소와 창
├── fun.py              231줄  빠른 타이머·물/스트레칭·클립보드 변환·날씨(국내 구 테이블 포함)·시간 반응
├── shell.py            200줄  Git Bash/PowerShell/cmd 실행, ~/.bashrc alias 지원, _env_lock 보호 popen/startfile, Job(60초), RISKY
├── build.py             52줄  PyInstaller 빌드 스크립트 (ocr_models·pyi_hooks 포함)
├── requirements.txt           런타임·빌드·도구 의존성 목록
├── tests/                     표준 unittest 기반 자동화 테스트 스위트 (`python -m unittest discover -s tests`)
├── ocr_models/                RapidOCR 한국어 인식 모델 (`korean_PP-OCRv5_rec_mobile.onnx`)
├── pyi_hooks/                 PyInstaller 훅 (`hook-cv2.py`, ffmpeg DLL 제외)
├── README.md / NOTICE.md      기능 설명 + 저작권·비상업 고지 (NOTICE.md 는 exe 포함)
├── chars/                     캐릭터 8개 그룹 (기본/dino/cars/robots/stationery/space/garden/dessert) + groups.json
├── tools/                     make_dinos.py, slice_chars.py, slice_photo.py, sources/*.webp
└── ad/                        홍보 키트 (make_ad.py, make_cover.py, music.py, instagram_kit.md)
```

빌드 결과: `dist/DesktopPets.exe` (+ NOTICE.md 와 함께 zip, git 제외).

---

## 3. 사용자 데이터 (`%LOCALAPPDATA%\DesktopPets`)

`pets.json`, `settings.json`, `todos.json`, `memos.json`, `stats.json`, `reminders.json`, `journal.json`, `phrases.json`, `programs.json`, `aliases.json`, `snippets.json`, 습관·Launcher 파일, `captures/`, `crawl/`, `reports/`, `backups/`(하루 한 번 `*.json` zip, 자동 7개 보관), `error.log`.

---

## 4. 구현된 주요 기능

- **펫 · 그룹 · 성장 · 시스템 연동**: 8개 그룹(최대 3배 성장), 캐릭터별 애니메이션(`CHAR_ANIM`)·이펙트, 공놀이·대결(눈 내리기는 GPU 부하로 제거), 발밑 이름표/색 고리/호버 도움말, 슈퍼 비서 친구 보내기, 바탕화면 빈 곳 더블클릭 얼음, 가끔 바탕화면 아이콘 구경(`desk_icons.py`), 유휴 시 틱 감속(30ms→120ms), Windows 방해 금지(DND)·전체화면·회의 감지 연동, 보조 창 제목 표시줄 더블클릭으로 다음 모니터 이동(`winmove.py`).
- **챗봇 & 로컬 AI**: 오프라인 규칙 엔진(`Brain`), 14개 담당 펫 + 슈퍼 비서, 한글 자모 편집거리 오타 보정 및 학습, 사용자 별칭(`aliases.json`), 이어 말하기(`그거 지워`), 삭제 되돌리기, 주제별 도움말/전체 기능 도움말 버튼. 선택적으로 로컬 LLM(`llm.py`, Ollama/LM Studio, 프리로딩·30분 GPU 유지)에 모르는 말 위임.
- **생산성 & 내보내기**: 할 일, 알림(+ 미루기 팝업 `alerts.py`), 뽀모도로, 집중 통계/주간 리포트, 일지·계획·회고, 타임박싱, 습관, 회의록, 출근 세트, 전역 단축키, 클립보드 기록/변환/고정 스니펫, 다운로드 정리, 캘린더(`.ics`)·마크다운(`.md`) 내보내기(`export.py`).
- **실행 · 셸**: 프로그램/스크립트(`.sh`/`.ps1`)/쉘 명령(`bash`/`PowerShell`/`cmd`) 등록·실행, 기본 프로그램 우클릭 즉시 실행, `~/.bashrc` alias 로드, 위험 명령 확인(`RISKY`), 60초 타임아웃 및 프로세스 트리 종료.
- **캡처 & OCR**: 영역/전체 화면 캡처, 주석 그리기, PDF 묶기, RapidOCR 한국어 모델 우선 + Windows OCR 폴백, 해시 캐시 및 자동 복사.
- **인터넷 (선택, 설정에서 끄기 가능)**: 구글 검색, robots.txt 준수 크롤링(최대 20쪽), Google News RSS, Open-Meteo 날씨(국내 구 단위 좌표표 내장) + 날씨/시간 반응, 글귀(명언·영어·책).
- **백업 · 복구**: 하루 한 번 자동 zip 백업, 수동 백업/복원(복원 전 자동 스냅샷), 손상 JSON 발견 시 `.broken` 보존 후 최신 백업 자동 복구(`backup.py`).

---

## 5. 작업 방식 (관례)

- **테스트**: `python -m unittest discover -s tests -v` 로 저장소 내 단위 테스트 실행 (네트워크·실제 사용자 데이터 없이 임시 디렉터리 격리 실행).
- **빌드**: `python build.py` → `dist/DesktopPets.exe`. 앱이 실행 중이면 exe 가 잠겨 실패하니 먼저 종료.
- **Git**: 기능 브랜치 → main 에 fast-forward 병합 → push. **사용자가 말할 때만** 커밋·병합·push. PowerShell 5.1 따옴표 문제로 커밋 메시지는 파일로(`git commit -F`).
- **릴리스**: exe + NOTICE.md 를 zip 으로 묶어 `gh release create`. v1.0.0(a78c6c7), v1.1.0(ca2bb72).
- 외부 패키지 설치·다운로드는 먼저 사용자에게 묻기. 외부 요청 UA 는 `Mozilla/5.0 (compatible; personal-page-reader)`.

---

## 6. 알려진 한계 · 남은 일

- **저작권**: 1그룹(치이카와 계열)과 자동차 그룹 일부 로고 등 타인 IP 가 포함되어 있어 공개 배포 전 교체 권장. `ad/` 홍보 키트 내 공개 다운로드 URL 도 확인 필요.
- **대형 모듈**: `productivity.py`(1,772줄), `petbody.py`(1,764줄), `chatbot.py`(1,870줄)는 여전히 큰 편이므로 추가 확장 시 기능별 분할 고려.
- **새 릴리스(v1.2.0)**: v1.1.0 이후 추가된 기능(모듈 분할, 백업, 알림 팝업, 로컬 AI, RapidOCR, 다중 모니터 이동 등)이 아직 릴리스에 미포함.
