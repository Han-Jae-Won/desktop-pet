# 데스크톱 펫 (DesktopPets)

바탕화면 위를 걷고, 창을 타고, 대화하며 자라는 캐릭터 친구들 + 뽀모도로·할 일·알림·회의 감지까지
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
| `programs.py` | 프로그램 등록·실행 (실행 담당 펫) |
| `shell.py` | bash 명령·`.sh` 스크립트 실행 (Git for Windows 필요) |
| `chatbot.py` | 펫 챗봇 (오프라인): 슈퍼 비서, 담당 펫, 대화 창 |
| `chars/` | 1번 그룹 캐릭터 그림 (`tools/slice_chars.py` 로 한 장짜리 이미지에서 잘라 냄), `groups.json` 그룹 목록 |
| `chars/dino/` | 2번 그룹 '공룡 친구들' 7종 (`tools/make_dinos.py` 로 그림) |
| `chars/cars/` … `chars/dessert/` | 3~8번 그룹 자동차·로봇·문구·우주·정원·디저트 친구들 각 16종 (`tools/slice_photo.py` 로 `tools/sources/` 사진에서 오려 냄, `pip install rembg` 필요) |
| `ad/` | 인스타 릴스 광고 영상·커버·음악 만들기 (`make_ad.py`, `make_cover.py`, `music.py`) |

## 펫 챗봇
펫을 **왼쪽 클릭**하면 대화 창이 열려요. 인터넷을 쓰지 않고 정해진 말만 알아들어요 (`도움말`이라고 하면 예를 보여 줘요).

- **슈퍼 비서** (왕관을 쓴 한 마리): 무슨 일이든 받아 담당 펫을 불러 시켜요. `오늘 브리핑`, `모두 모여`,
  `메모 담당 불러줘`, 시각·날짜·간단한 계산도 해요. 담당이 화면에 없으면 직접 처리해요.
- **담당 펫**: 할 일·메모·알림·뽀모도로·일정·습관·통계·실행 중 하나만 맡아요. 예: `할 일 추가: 보고서 금요일까지`,
  `메모 찾기 회의`, `평일 9시에 출근 기록 알려줘`, `집중 시작`, `15시에 회의 1시간 일정 추가`
- 지울 때는 먼저 물어봐요. 맡은 일은 오른쪽 클릭 **맡은 일 바꾸기**에서 바꿔요. 대화 내용은 저장하지 않아요.

- **실행 담당**: 등록해 둔 윈도우 프로그램을 켜요. 트레이나 펫 오른쪽 클릭 **프로그램 실행 > 프로그램 등록·편집...** 에서
  등록하고 `메모장 실행`, `1번 실행`처럼 말하거나 메뉴에서 골라요. 등록한 것만 실행해요.
  `.sh` 스크립트도 등록할 수 있고 새 콘솔 창에서 Git Bash로 실행해요.
- **bash 명령**: 실행 담당이나 슈퍼 비서에게 `bash: ls -la` 또는 `$ git status`처럼 말하면 실행하고 결과를 대화 창에 적어요
  (홈 폴더, 최대 60초, `bash 중지`로 멈춤). 지우기·옮기기·덮어쓰기처럼 위험해 보이는 명령은 먼저 물어봐요.
  이 확인은 실수 방지용이라 모든 위험한 명령을 걸러내지는 못해요. 명령이 인터넷을 쓰면 그때는 인터넷에 접속해요.
- 10초마다 한 마리씩 돌아가며 맡은 일과 말하는 예를 풍선으로 알려 줘요 (집중·회의 중엔 쉬어요).
  트레이 **설정 > 맡은 일 풍선 도움말**에서 꺼요.

## 캐릭터 그룹
트레이 메뉴 **캐릭터 그룹** 또는 캐릭터 오른쪽 클릭 메뉴에서 그룹을 고르면 그 그룹 친구들만 나와요
(`모두 섞기`도 있어요). 다른 그룹 친구들은 레벨 그대로 쉬다가, 그 그룹을 다시 고르면 돌아와요.
'친구 추가'와 '다른 캐릭터로 바꾸기'도 고른 그룹 안에서만 골라요.

새 그룹 등록:
- 함께 배포할 그룹: `chars/<폴더>/` 에 PNG(투명 배경, 얼굴은 왼쪽)와 `chars.json` 을 넣고 `chars/groups.json` 에 `{"id", "name", "dir"}` 한 줄 추가
- 내 PC에서만 쓸 그룹: `%LOCALAPPDATA%\DesktopPets\groups\<그룹 이름>\` 에 PNG와 `chars.json` 을 넣으면 다음 실행 때 자동 등록

`chars.json` 은 `[{"id": "그림 파일 이름", "name": "이름", "mbti": "", "desc": "소개", "hello": "인사", "lines": ["말버릇", ...]}]`
(`mbti`·`hello`·`lines` 는 없어도 돼요).

## 캐릭터별 움직임
캐릭터마다 **걸음걸이**·**특기**·**효과**가 달라요. 가끔 저절로 특기를 보여 주고, 오른쪽 클릭
**특기 보여줘!** 나 트레이 **모두 특기 자랑!** 으로 볼 수도 있어요. 걷거나 서 있을 때도 효과가 가끔 나와요
(자동차 매연, 커피 김, 구름 비 등).

- 걸음걸이: waddle(뒤뚱) hop(깡충) drive(바퀴 덜덜) robot(뻣뻣) stomp(쿵쿵) inch(꼬물) sway(흔들) float(둥실) fly(날기)
- 특기: dash(돌진) hop(콩콩) spin(빙글) roll(데굴) shake(부르르) wiggle(흔들춤) pulse(두근두근) boing(띠용) float(둥실) bow(꾸벅) stretch(쭉)
- 효과: smoke dust fire steam notes sparkle stars bubbles drops rain leaves petals flakes zap confetti hearts siren

정해 둔 값은 `pet.pyw` 의 `CHAR_ANIM` 에 있고, 직접 등록한 그룹은 `chars.json` 에
`"anim": "hop/wiggle/notes"` 처럼 적으면 돼요.

모든 기록은 `%LOCALAPPDATA%\DesktopPets` 에만 저장되고 인터넷으로 보내지 않아요.
