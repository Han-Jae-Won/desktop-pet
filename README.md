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
| `chars/` | 1번 그룹 캐릭터 그림 (`tools/slice_chars.py` 로 한 장짜리 이미지에서 잘라 냄), `groups.json` 그룹 목록 |
| `chars/dino/` | 2번 그룹 '공룡 친구들' 7종 (`tools/make_dinos.py` 로 그림) |
| `chars/cars/` … `chars/dessert/` | 3~8번 그룹 자동차·로봇·문구·우주·정원·디저트 친구들 각 16종 (`tools/slice_photo.py` 로 `tools/sources/` 사진에서 오려 냄, `pip install rembg` 필요) |
| `ad/` | 인스타 릴스 광고 영상·커버·음악 만들기 (`make_ad.py`, `make_cover.py`, `music.py`) |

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
