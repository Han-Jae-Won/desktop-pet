"""저장 파일 위치, 기본 설정, 뽀모도로·건강·풍선 상수, 계절·밤"""
import os
import time


APP_NAME = "DesktopPets"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

SAVE_FILE = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
                         APP_NAME, "pets.json")
SETTINGS_FILE = os.path.join(os.path.dirname(SAVE_FILE), "settings.json")
MAX_RESTING = 60             # 쉬는 친구 보관 수 (그룹마다 키운 친구를 남겨 두려고 넉넉히)
DEFAULT_SETTINGS = {"hide_fullscreen": True,   # 전체 화면 창이 있는 모니터에선 숨기
                    "break_reminder": True,    # 오래 일하면 휴식 알림
                    "break_minutes": 50,
                    "season": "auto",          # 산타 모자: auto(12월) / on / off
                    "pomo_focus": 25,          # 뽀모도로: 집중 / 짧은 휴식 / 긴 휴식(4번마다), 분
                    "pomo_break": 5,
                    "pomo_long": 15,
                    "pomo_auto": False,        # 휴식이 끝나면 다음 집중 자동 시작
                    "pomo_date": "",           # (예전 버전 호환용, 지금은 stats.json 사용)
                    "pomo_count": 0,
                    "pomo_quiet": True,        # 1. 집중 중엔 친구들 조용히
                    "hotkeys": True,           # 2. 전역 단축키
                    "hotkey_map": {},          #    사용자 지정 단축키 {action_id: "Ctrl+Alt+X" 또는 ""}
                    "todo_sign": True,         # 3. 다음 할 일 팻말
                    "track_apps": True,        # 5. 앱 사용 시간 기록
                    "distract_on": True,       # 6. 딴짓 감지
                    "distract_words": ["youtube", "netflix", "twitch", "instagram", "tiktok",
                                       "facebook", "웹툰", "steam"],
                    "health_eye_on": True, "health_eye_min": 20,        # 7. 건강 알림
                    "health_water_on": True, "health_water_min": 60,
                    "health_posture_on": False, "health_posture_min": 45,
                    "workday_on": True,        # 9. 퇴근 카운트다운
                    "workday_end": "18:00",
                    "workday_weekdays": True,
                    "workday_last": "",        # 마지막으로 하루 요약을 알려 준 날짜
                    "pet_count": 3,            # 화면에 나오는 캐릭터 수
                    "char_group": "",          # 고른 캐릭터 그룹 id ("" = 첫 그룹, "all" = 모두 섞기)
                    "net_on": True,            # 검색·크롤링·뉴스 펫이 시켰을 때 인터넷을 씀
                    "water_goal": 8, "stretch_goal": 5,   # 하루 물(잔)·스트레칭(번) 목표
                    "moments_on": True,        # 점심·간식·금요일 같은 때 한마디
                    "moment_last": {},         #    {이름: 마지막으로 한 날짜}
                    "weather_on": True,        # 날씨에 따라 반응 (30분마다 Open-Meteo, 인터넷 기능이 켜져 있을 때)
                    "weather_place": "서울", "weather_lat": 37.5665, "weather_lon": 126.978,
                    "phrase_on": True,         # 명언·영어 회화·책 제목을 풍선으로
                    "phrase_quote": True, "phrase_english": True, "phrase_book": True,
                    "phrase_sec": 30,          # 몇 초마다
                    "role_tips": True,         # 맡은 일을 풍선 도움말로 번갈아 보여 주기
                    "alert_popup": True,       # 알림·타이머가 울리면 오른쪽 아래 팝업 (미루기 단추)
                    "run_rclick_default": True,   # 실행 담당 펫 오른쪽 클릭 = 기본 프로그램 실행 (Shift+오른쪽 클릭은 메뉴)
                    "role_tag": True,          # 발밑 이름표 (아이콘 + 맡은 일)
                    "role_ring": True,         # 발밑 색 고리 (맡은 일마다 색)
                    "role_hover": True,        # 마우스를 올리면 맡은 일 설명
                    "chat_w": 980, "chat_h": 900,   # 대화 창 크기(px)
                    "win_w_pct": 100, "win_h_pct": 100,   # 다른 보조 창 크기(%)
                    "desk_dblclick": True,     # 바탕화면 빈 곳 더블클릭: 펫 멈추기 / 다시 움직이기
                    "ocr_copy": True,          # 캡처에서 글자를 뽑으면 바로 클립보드에 복사
                    "battle_on": True,         # 친구끼리 부딪히면 가끔 한판 승부
                    "meeting_on": True,        # 1. 카메라·마이크를 쓰면 회의 중
                    "meeting_mode": "hide",    #    hide(숨기기) / quiet(조용히만)
                    "meeting_ignore": [],      #    회의로 보지 않을 앱
                    "goal_pomos": 6,           # 2. 하루 뽀모도로 목표 (0 = 끄기)
                    "goal_last": "",           #    목표 달성 축하를 한 날짜
                    "morning_plan": True,      # 4. 아침 계획 / 저녁 회고
                    "evening_review": True,
                    "plan_date": "",
                    "weekly_report": True,     # 5. 금요일 퇴근 때 주간 리포트
                    "focus_sound": "off",      # 7. 집중 배경음 off/rain/white/brown
                    "typing_on": True,         # 8. 쉬지 않고 오래 쓰면 손목 휴식
                    "typing_min": 30,
                    # ---- 추가 생산성 (extras.py)
                    "week_warn": True,         # 주 근무 40/48/52시간 알림
                    "week_limit": 52,
                    "week_warned": "",
                    "heat_suggest": True,      # 집중 잘 되는 시간에 뽀모도로 권하기
                    "heat_last": "",
                    "due_remind": True,        # 할 일 마감 알림
                    "habit_remind": True,      # 습관 저녁 알림
                    "habit_time": "20:00",
                    "habit_last": "",
                    "meeting_notes": True,     # 회의 메모 도우미
                    "workset": [],             # 출근 세트 [{name, target}]
                    "workset_suggest": True,
                    "clip_on": False,          # 클립보드 기록 (기본 끔)
                    "dl_on": True,             # 다운로드 폴더 정리 알림
                    "dl_max_gb": 2,
                    "dl_max_files": 200,
                    "dl_last": "",
                    # ---- 성능·연동
                    "idle_slow": True,         # 모두 자거나 멈추면 틱을 느리게 (CPU 아낌)
                    "dnd_sync": True,          # Windows 방해 금지·집중 모드면 알림·말풍선 쉬기
                    "llm_on": False,           # 로컬 LLM(Ollama 등)으로 모르는 말 대답 (기본 끔)
                    "llm_url": "http://localhost:11434",
                    "llm_model": "",           #    "" = 서버에 있는 첫 모델
                    "icon_visit": True,        # 가끔 바탕화면 아이콘 옆에 놀러 가기
                    # ---- UI · 사용성
                    "theme": "high_contrast_dark",  # 테마: high_contrast_dark / high_contrast_light / dark / light / auto
                    "font_scale": "large",     # 출력 글자 크기: normal / large / xlarge
                    "font_family": "auto",     # 출력 폰트: auto(선명한 고딕) / Malgun Gothic / Noto Sans KR
                    "sticky_on": True,         # 시작할 때 PC 바탕화면 포스트잇(할 일·메모 연동) 보이기
                    "sticky_memo_monitor": -1, # 새 메모 포스트잇을 열 모니터 순번 (-1 = 주 모니터)
                    "pet_alpha": 100,          # 펫 투명도 (50~100%)
                    "welcomed": False}         # 첫 실행 가이드 표시 여부
REMINDERS_FILE = os.path.join(os.path.dirname(SAVE_FILE), "reminders.json")
POMO_COLORS = {"focus": "#e0533f", "break": "#2e9d5b", "long": "#2b7bbf", "paused": "#8a8a8a",
               "todo": "#6d5ba8", "workday": "#d9822b"}
HEALTH = {  # 종류: (말풍선, 끝났을 때 말, 끝 말까지 초)
    "eye": ("눈 쉬어요! 20초 동안 먼 곳 보기~", "다 됐어요! 눈이 좀 편해졌죠?", 20),
    "water": ("물 한 잔 마셔요~", None, 0),
    "posture": ("허리 쭉! 자세 바르게 앉아요~", None, 0),
}
AWAY_SECONDS = 180          # 이만큼 입력이 없으면 자리 비움 -> 모두 잠
ROLE_TIP_SECONDS = 10       # 맡은 일 풍선: 이만큼마다 한 마리씩
ROLE_TIP_TICKS = 130        # 풍선이 떠 있는 시간 (약 4초)
BREAK_COUNTS_SECONDS = 300 # 이만큼 자리를 비우면 휴식한 것으로 침


def season_now(mode):
    """산타 모자를 쓸지 (auto 면 12월). 눈 내리기는 화면 합성(GPU)을 많이 써서 뺐음."""
    if mode in ("on", "off"):
        return mode == "on"
    return time.localtime().tm_mon == 12


def is_night():
    h = time.localtime().tm_hour
    return h >= 23 or h < 6
