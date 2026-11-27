# 데스크톱 펫 (DesktopPets)

바탕화면 위를 걷고, 창을 타고, 간식을 먹으며 자라는 캐릭터 친구들 + 뽀모도로·할 일·알림·회의 감지까지
챙겨 주는 Windows 트레이 프로그램.

## 실행
```powershell
pip install pystray pillow numpy
pythonw pet.pyw
```

## exe 빌드
```powershell
pip install pyinstaller
python build.py          # -> dist\DesktopPets.exe
```

## 구성
| 파일 | 내용 |
|---|---|
| `pet.pyw` | 캐릭터 엔진(이동·벽 타기·곡예·전투·성장), 트레이, 뽀모도로, 알림 |
| `productivity.py` | 할 일, 통계, 리포트, 회의 감지, 배경음, 단축키, 설정 창 |
| `extras.py` | 타임박싱, 습관, 회의 메모, 출근 세트, 빠른 실행, 클립보드, 다운로드 정리 |
| `chars/` | 캐릭터 그림 (`tools/slice_chars.py` 로 한 장짜리 이미지에서 잘라 냄) |
| `ad/` | 인스타 릴스 광고 영상·커버·음악 만들기 (`make_ad.py`, `make_cover.py`, `music.py`) |

모든 기록은 `%LOCALAPPDATA%\DesktopPets` 에만 저장되고 인터넷으로 보내지 않아요.
