"""
펫 챗봇 (AI 서버 없이 PC 안에서 정해진 말만 알아들음. 인터넷은 검색·크롤링·뉴스를 시켰을 때만 씀)

- 펫마다 담당 하나 (ROLES): 할 일·메모·알림·뽀모도로·일정·습관·통계·프로그램 실행·
  구글 검색·웹 크롤링·뉴스·화면 캡처·
  문장(명언·영어·책). 자기 담당만 처리
- 화면의 펫 중 한 마리는 슈퍼 비서(SUPER): 무슨 일이든 받아 담당 펫을 불러 시키고, 친구도 부름
- 지우기처럼 되돌릴 수 없는 일은 한 번 물어본 뒤에 함
- Brain 은 화면을 모르는 순수한 대화 처리, ChatWindow 는 대화 창
"""
import ast
import datetime as dt
import operator
import os
import re
import time
import tkinter as tk

import capture as cap
import extras as ex
import fun
import llm
import net
import phrases as ph
import productivity as prod
import shell
from productivity import DAY_NAMES, FONT, SMALL, Window, fmt_when, parse_due, parse_when, today_str

SUPER = "super"
ALIASES_FILE = os.path.join(prod.DATA_DIR, "aliases.json")
MAX_ALIASES = 100
# '그거 지워', '방금 거 완료' : 바로 앞에 만든 것을 가리키는 말
FOLLOW = re.compile(r"^(?:그거|그것|그건|그걸|이거|방금\s*(?:거|것|그거|추가한\s*거|적은\s*거|만든\s*거|건)|"
                    r"아까\s*(?:거|그거|건))\s*(?:좀\s*|다시\s*)?(?P<verb>지워|삭제|취소|빼|없애|완료|끝|했어|다\s*했어)"
                    r"\S*(?:\s*(?:해|줘|주세요|줄래|봐)\S*)*[.!~?]*$")
# 오타 고치기에 쓰는 낱말 (편집 거리 1 이내면 이 말로 봄)
VOCAB = ["할일", "메모", "알림", "뽀모도로", "집중", "타이머", "일정", "습관", "통계", "프로그램", "실행",
         "구글", "크롤링", "뉴스", "스트레칭", "캡처", "명언", "영어", "날씨", "브리핑", "도움말", "클립보드",
         "목록", "추가", "삭제", "완료", "시작", "보여줘", "알려줘", "스크린샷", "리마인더", "헤드라인"]


def edit1(a, b):
    """a, b 가 글자 하나만 다름(바꿈·빠짐·더함·옆 글자 바꿈)?"""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        return len(diff) == 1 or (len(diff) == 2 and diff[1] == diff[0] + 1
                                  and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]])
    if len(a) > len(b):
        a, b = b, a
    return any(b[:i] + b[i + 1:] == a for i in range(len(b)))


def jamo(s):
    """한글을 자모로 풀어 씀 ('메묘' -> ㅁㅔㅁㅛ): 받침·모음 하나 틀린 것도 한 글자 차이로 보려고."""
    out = []
    for ch in s:
        c = ord(ch) - 0xAC00
        if 0 <= c < 11172:
            out += [chr(0x1100 + c // 588), chr(0x1161 + c % 588 // 28)] + ([chr(0x11A7 + c % 28)] if c % 28 else [])
        else:
            out.append(ch)
    return "".join(out)


def close_word(a, b):
    """a 가 b 의 오타인가 (자모 기준 한 글자 차이, 너무 짧은 말은 빼고)."""
    ja, jb = jamo(a), jamo(b)
    return len(jb) >= 4 and len(ja) >= 4 and edit1(ja, jb)


def fix_typos(text):
    """오타를 고친 말 (고칠 게 없으면 None). 조사가 붙은 낱말도 앞부분으로 비교."""
    out, changed = [], False
    for w in text.split():
        best = w
        if len(w) >= 2 and not re.search(r"\d", w):
            for v in VOCAB:
                if w == v:
                    break
                stem = w[:len(v) + 1]
                for cand, tail in ((w, ""), (stem, w[len(stem):]), (w[:len(v)], w[len(v):])):
                    if cand and close_word(cand, v):
                        best = v + tail
                        break
                if best != w:
                    break
        changed |= best != w
        out.append(best)
    if not changed:
        return None
    return re.sub(r"할일", "할 일", " ".join(out))
# 담당: (이름, 첫인사, 바로 눌러 볼 말)
ROLES = {
    "todo": ("할 일", "할 일을 적고, 끝내고, 마감을 챙겨요.",
             ["할 일 목록", "할 일 추가: ", "1번 완료"]),
    "memo": ("메모", "메모를 적고 찾아 드려요.", ["메모 목록", "메모: ", "메모 찾기 "]),
    "reminder": ("알림", "시간을 말하면 그때 알려 드려요.", ["알림 목록", "30분 뒤에 스트레칭 알려줘"]),
    "pomo": ("뽀모도로", "집중 타이머를 맡고 있어요.", ["집중 시작", "일시정지", "얼마나 남았어?", "라면 3분", "10분 타이머"]),
    "health": ("건강", "물과 스트레칭을 기록하고 챙겨요.", ["물 마셨어", "스트레칭 했어", "오늘 물 몇 잔?"]),
    "timebox": ("일정", "오늘 시간표를 관리해요.", ["오늘 일정", "15시에 회의 1시간 일정 추가"]),
    "habit": ("습관", "매일 하는 습관을 챙겨요.", ["습관 목록", "습관 추가: "]),
    "stats": ("통계", "집중 기록과 통계를 알려 드려요.", ["오늘 통계", "이번 주 통계"]),
    "run": ("실행", "등록해 둔 프로그램과 bash 명령을 실행해요.", ["프로그램 목록", "프로그램 등록", "bash: "]),
    "search": ("구글 검색", "구글에서 찾아 브라우저로 열어 드려요.", ["구글: "]),
    "crawl": ("웹 크롤링", "웹 페이지의 글을 모아 파일로 저장해요.", ["크롤링 폴더 열어줘", "크롤링: "]),
    "news": ("뉴스", "최신 뉴스와 날씨를 알려 드려요.", ["오늘 뉴스", "오늘 날씨", "뉴스: "]),
    "capture": ("캡처", "화면을 캡처해서 PDF나 글자로 바꿔 드려요.", ["영역 캡처", "PDF로 만들어줘", "텍스트 추출"]),
    "phrase": ("문장", "명언·영어 회화·책 제목을 들려 드려요.", ["명언 보여줘", "영어 보여줘", "책 보여줘",
                "명언 추가: ", "영어 추가: ", "책 추가: "]),
}
SUPER_HINTS = ["오늘 브리핑", "모두 모여!", "도움말"]
EXAMPLE_HEADS = {"💬 이렇게 말해 보세요", "이렇게도 말할 수 있어요:", "이렇게 말해 보세요:"}
# 대화 속 링크: 웹 주소, 파일·폴더 경로 (C:\..., %LOCALAPPDATA%\...)
LINK_RE = re.compile(r"https?://[^\s<>\"']+|(?:[A-Za-z]:\\|%[A-Za-z_]+%\\)[^\s<>\"'|?*]+")
UNDO = re.compile(r"\s*(?:방금\s*(?:지운\s*(?:거|것)?\s*)?|지운\s*(?:거|것)\s*)?(?:되돌려|되살려|살려|복구해|원래대로)\S*(?:\s*(?:줘|주세요|줄래))?[.!~?]*\s*"
                  r"|\s*(?:삭제|지우기)\s*(?:취소|되돌리기)\S*[.!~?]*\s*|\s*실행\s*취소[.!~?]*\s*")
HELP_ASK = re.compile(r"도움말|도와줘|뭘? ?할 수 있|사용법|어떻게\s*(?:써|사용)")
ALL_ASK = re.compile(r"전체\s*(?:기능|도움말)|모든\s*기능|기능\s*(?:전체|목록|다\s*보여|모아)|뭐\s*뭐\s*할\s*수")
# 담당별 도움말: (한 줄 소개, [(이렇게 말하면, 이렇게 돼요)], 알아 두면 좋은 것)
HELP = {
    "todo": ("해야 할 일을 적어 두고, 끝내면 지워 드려요.", [
        ("할 일 추가: 우유 사기", "할 일 목록에 넣어요"),
        ("할 일 추가: 보고서 금요일까지", "마감일도 같이 적어요"),
        ("할 일 목록", "남은 일을 번호와 함께 보여 줘요"),
        ("2번 완료", "2번 일을 끝낸 걸로 표시해요"),
        ("2번 집중", "2번 일로 25분 집중을 시작해요"),
        ("2번 마감 내일", "마감일을 바꿔요"),
        ("2번 삭제", "지워요 (먼저 물어봐요)")],
        "번호는 '할 일 목록'에 나와요. 방금 넣은 건 '그거 완료'라고 해도 돼요."),
    "memo": ("떠오른 생각을 바로 적어 두고, 나중에 찾아 드려요.", [
        ("메모: 회의실은 3층", "메모를 남겨요"),
        ("메모: 장보기 #집", "#태그를 붙이면 메모 목록에서 모아 볼 수 있어요"),
        ("메모 목록", "최근 메모를 보여 줘요"),
        ("메모 찾기 회의", "'회의'가 들어간 메모를 찾아요"),
        ("1번 메모 고정해줘", "중요한 메모를 맨 위에 둬요"),
        ("2번 삭제", "지워요 (먼저 물어봐요)")],
        "메모 목록 창에서 클릭하면 고칠 수 있고, 마크다운 파일로 내보낼 수도 있어요."),
    "reminder": ("정한 시간이 되면 알려 드려요.", [
        ("3시에 회의 알려줘", "오늘 오후 3시에 알려요 (5분 전에도 한 번)"),
        ("30분 뒤에 빨래 꺼내라고 알려줘", "30분 뒤에 알려요"),
        ("평일 9시에 출근 기록 알려줘", "월~금 아침마다 알려요"),
        ("50분마다 물 마시기 알려줘", "50분마다 계속 알려요"),
        ("알림 목록", "예약한 알림을 보여 줘요"),
        ("1번 취소", "알림을 지워요 (먼저 물어봐요)")],
        "알림이 울리면 오른쪽 아래 팝업에서 '5분 뒤'를 누르거나, '10분 뒤에 다시 알려줘'라고 하면 미뤄요."),
    "pomo": ("집중 시간(25분)과 쉬는 시간(5분)을 재 드려요. 짧은 타이머도 맡아요.", [
        ("집중 시작", "25분 집중을 시작해요. 친구가 남은 시간 팻말을 들고 다녀요"),
        ("얼마나 남았어?", "남은 시간을 알려 줘요"),
        ("일시정지 / 계속", "잠깐 멈추거나 다시 시작해요"),
        ("건너뛰기 / 중지", "이번 단계를 넘기거나 그만해요"),
        ("라면 3분", "3분 타이머를 맞춰요"),
        ("10분 타이머", "10분 뒤에 알려요 (타이머는 5개까지)"),
        ("타이머 취소", "타이머를 꺼요")],
        "집중하는 동안에는 친구들이 조용히 해요. 시간은 트레이 → 생산성 설정에서 바꿔요."),
    "health": ("물 마시기와 스트레칭을 세어 드려요.", [
        ("물 마셨어", "물 한 잔을 기록해요"),
        ("물 2잔", "두 잔을 한 번에 기록해요"),
        ("스트레칭 했어", "스트레칭 한 번을 기록해요"),
        ("오늘 물 몇 잔?", "오늘 기록과 목표를 알려 줘요"),
        ("물 목표 10잔", "하루 목표를 바꿔요"),
        ("물 한 잔 취소", "잘못 적은 걸 빼요")],
        "목표를 채우면 친구들이 다 같이 축하해 줘요."),
    "timebox": ("오늘 하루 시간표를 짜 드려요.", [
        ("오늘 일정", "오늘 시간표를 보여 줘요"),
        ("15시에 회의 1시간 일정 추가", "오후 3시부터 1시간을 회의로 잡아요"),
        ("1번 삭제", "일정을 지워요"),
        ("일정 창 열어줘", "끌어다 놓는 시간표 창을 열어요")],
        "일정 시간이 되면 친구가 알려 줘요."),
    "habit": ("매일 하고 싶은 일을 챙겨 드려요.", [
        ("습관 추가: 물 마시기", "새 습관을 만들어요"),
        ("습관 목록", "오늘 한 것과 안 한 것을 보여 줘요"),
        ("1번 완료", "오늘 했다고 표시해요"),
        ("1번 삭제", "습관을 지워요")],
        "며칠 연속으로 했는지 세어 주고, 저녁에 안 한 습관을 알려 줘요."),
    "stats": ("얼마나 집중했는지 숫자로 알려 드려요.", [
        ("오늘 통계", "오늘 집중 시간·뽀모도로·할 일을 알려 줘요"),
        ("이번 주 통계", "이번 주를 모아서 알려 줘요"),
        ("통계 창 열어줘", "그래프가 있는 창을 열어요")],
        "트레이 → 하루 기록 → '이번 주 리포트 열기'로 그래프 리포트도 볼 수 있어요."),
    "run": ("등록해 둔 프로그램을 켜 드려요. bash 명령도 실행해요.", [
        ("프로그램 등록", "켤 프로그램을 고르는 창을 열어요"),
        ("프로그램 목록", "등록한 프로그램을 보여 줘요"),
        ("메모장 실행", "등록한 이름으로 켜요"),
        ("1번 실행", "번호로 켜요"),
        ("실행", "번호를 물어봐요 ('네'라고 하면 ★기본 프로그램)"),
        ("2번 기본으로", "기본 프로그램으로 정해요"),
        ("쉘 등록: 업데이트 = git pull", "쉘 명령을 이름 붙여 등록해요 (파워쉘 등록:, cmd 등록: 도 돼요)"),
        ("bash: ls -la", "bash 명령을 실행하고 결과를 보여 줘요 (Git 설치 필요)"),
        ("bash 중지", "돌고 있는 명령을 멈춰요")],
        "실행 담당을 오른쪽 클릭하면 ★기본 프로그램이 바로 켜져요 (메뉴는 Shift+오른쪽 클릭이나 이름표 오른쪽 클릭)."),
    "search": ("구글에서 찾아 브라우저로 열어 드려요.", [
        ("구글: 제주도 맛집", "구글 검색 결과를 열어요"),
        ("파이썬 정규식 검색해줘", "이렇게 말해도 돼요")],
        "이때만 인터넷을 써요. 트레이 → 설정에서 인터넷 기능을 끌 수 있어요."),
    "crawl": ("웹 페이지의 글을 모아 파일로 저장해 드려요.", [
        ("크롤링: https://example.com", "그 페이지의 글을 모아요"),
        ("크롤링: https://example.com 5페이지", "같은 사이트에서 5쪽까지 모아요 (최대 20쪽)"),
        ("크롤링 폴더 열어줘", "모은 파일이 있는 폴더를 열어요"),
        ("크롤링 중지", "멈춰요")],
        "사이트의 규칙(robots.txt)을 지키고, 로그인해야 하는 곳은 못 모아요."),
    "news": ("최신 뉴스와 날씨를 알려 드려요.", [
        ("오늘 뉴스", "주요 뉴스 제목을 보여 줘요"),
        ("뉴스: 반도체", "그 주제의 뉴스를 찾아요"),
        ("1번 열어줘", "기사를 브라우저로 열어요"),
        ("오늘 날씨", "지금 날씨와 오늘 기온을 알려 줘요"),
        ("날씨 지역 강남구", "날씨 지역을 바꿔요 (구 이름도 돼요)")],
        "뉴스와 날씨를 가져올 때만 인터넷을 써요."),
    "capture": ("화면을 찍고, PDF나 글자로 바꿔 드려요.", [
        ("캡처", "마우스로 끌어서 찍을 곳을 골라요"),
        ("전체 화면 캡처", "화면 전체를 찍어요"),
        ("텍스트 추출", "사진 속 글자를 뽑아서 복사해 둬요"),
        ("PDF로 만들어줘", "찍은 것을 PDF로 묶어요"),
        ("캡처 목록", "찍은 것을 보여 줘요")],
        "캡처 창의 '표시하기'로 화살표·네모·형광펜을 그릴 수 있어요. 글자 뽑기는 인터넷 없이 해요."),
    "phrase": ("명언·영어 회화·책 제목을 들려 드려요.", [
        ("명언 보여줘", "명언 하나를 들려줘요"),
        ("영어 보여줘", "영어 회화 문장을 들려줘요"),
        ("책 보여줘", "책 제목을 들려줘요"),
        ("명언 추가: 시작이 반이다 = 속담", "내 문장을 넣어요 (= 뒤는 덧붙이는 말)"),
        ("문장 창 열어줘", "넣고 고치고 지우는 창을 열어요")],
        "트레이 → '명언 · 영어 회화 · 책 제목'에서 보여 주는 간격과 종류를 골라요."),
}
NOUNS = {   # 담당을 알아보는 낱말
    "todo": r"할\s?일|투두|todo", "memo": r"메모", "reminder": r"알림|리마인더",
    "pomo": r"뽀모도로|뽀모|집중|타이머", "timebox": r"일정|스케줄|시간표",
    "habit": r"습관", "stats": r"통계|기록", "run": r"프로그램|실행|쉘\s*명령|셸\s*명령|(?:쉘|셸|파워\s*쉘|파워\s*셸|powershell|cmd)\s*(?:명령\s*)?(?:추가|등록)",
    "search": r"구글|인터넷\s*검색|웹\s*검색", "crawl": r"크롤링|크롤|스크랩", "news": r"뉴스|헤드라인",
    "health": r"스트레칭|체조|물\s*(?:몇|목표|기록)",
    "capture": r"캡처|캡쳐|스크린샷|(?:텍스트|글자)\s*(?:추출|인식)|ocr|pdf",
    "phrase": r"명언|영어\s*(?:회화|문장|표현|추가|등록|목록|보여|하나|들려)|책\s*제목|(?<![가-힣])책\s*(?:추가|등록|추천|목록|보여|하나|들려)|문장\s*담당",
}

# 지우기·열기·부르기는 문장 끝에 올 때만 명령 ("예약 취소하라고 알려줘" 의 취소는 내용)
TAIL = r"(?!\S*(?:라고|다고))\S*(?:\s+(?:해|줘|주세요|줄래|봐|좀|와)\S*)*[.!~?]*\s*$"
DEL = re.compile(r"(?:^|\s)(?:삭제|지워|지우|취소|없애)" + TAIL)
DONE = re.compile(r"완료|끝냈|끝났|끝내|다\s?했|했어|체크")
LIST = re.compile(r"목록|보여|뭐|무엇|몇|있어|남은|남았|확인|알려|어때|\?")
FIND = re.compile(r"찾|검색")
ADD = re.compile(r"추가|등록|저장|적어|만들|넣어")
ADD_END = re.compile(r"(?:^|\s)(?:추가|등록|저장|적어|만들어|넣어)" + TAIL + r"|메모\s*(?:좀\s*)?(?:해|남겨)" + TAIL)
WAKE_END = re.compile(r"(?:알려|깨워)" + TAIL)
RUN = re.compile(r"(?:실행|켜|띄워|열어|시작)" + TAIL)
RUN_WORD = re.compile(r"실행" + TAIL)
OPEN = re.compile(r"(?:열어|창\s*(?:띄|켜))" + TAIL)
YES = re.compile(r"(?:네|넵|예|응|어|ㅇㅇ|ㅇ|그래|좋아|좋아요|ok|okay|yes|y|해|해줘|지워|지워줘|맞아)[.!~ ]*", re.I)
NO = re.compile(r"(?:아니|아니요|아니오|아뇨|ㄴㄴ|no|n|취소|됐어|하지\s?마|그만)[.!~ ]*", re.I)
CALL = re.compile(r"(?:불러|호출|와\s?봐|이리\s?와|데려와|모여|집합)" + TAIL)
SEND = re.compile(r"(?:돌려\s*)?(?:보내|들여보내|쉬게\s*(?:해|하|보내)|퇴근시켜|집에\s*가|쉬러\s*가)" + TAIL)
ALL_WORD = re.compile(r"모두|다들|전부|모든\s*(?:친구|펫)|다\s+(?=보내|들여|쉬게)")
EXPORT_GO = r".*(?:내보내|뽑아|저장|만들어|파일로)"
EXPORT_ICS = re.compile(r"(?:캘린더|달력|ics|아웃룩|outlook)" + EXPORT_GO + r"|일정\s*(?:을|를)?\s*내보내", re.I)
EXPORT_MD = re.compile(r"(?:마크다운|markdown|\bmd\b|옵시디언|obsidian|노션|notion)" + EXPORT_GO
                       + r"|기록\s*(?:을|를)?\s*내보내", re.I)
AI_WORD = r"(?:로컬\s*)?(?:ai|에이아이|llm|올라마|ollama)"
AI_ON = re.compile(AI_WORD + r"\s*(?:를|을)?\s*(?:켜|사용|쓸래|써\s*줘|연결)", re.I)
AI_OFF = re.compile(AI_WORD + r"\s*(?:를|을)?\s*(?:꺼|끄|그만|쓰지\s*마|사용\s*안)", re.I)
AI_MODEL = re.compile(AI_WORD + r"\s*모델\s*[:：=]?\s*(\S*)\s*$", re.I)
AI_ASK = re.compile(r"^\s*(?:ai|에이아이|AI)\s*[:：,]\s*(.+)$|^\s*(?:ai|에이아이)(?:한테|에게)\s*(?:물어\s*(?:봐|줘)?)?\s*[:：,]?\s*(.+)$",
                    re.I | re.S)
ANY_NOUN = "|".join(NOUNS.values())
LEAD = re.compile(r"\s*(?:" + ANY_NOUN + r")(?:[가-힣\s]{0,8}?[:：]"
                  r"|(?:에다가|에다|에|으로|로|을|를)?\s*(?:추가|등록|저장)\s+\S)", re.I)

SEARCH_END = re.compile(r"(?:^|\s)검색" + TAIL)
URL = re.compile(r"https?://\S+|(?<![\w@.])(?:[\w-]+\.)+[a-z]{2,}(?::\d+)?(?:/\S*)?", re.I | re.A)

# ---------------------------------------------------------------- 날짜·시각 --
CLOCK = r"(?:(?:오전|오후|아침|저녁|밤|낮|새벽)\s*)?(?:\d{1,2}\s*:\s*\d{2}|\d{1,2}\s*시(?!\s*간)(?:\s*\d{1,2}\s*분|\s*반)?)"
AFTER = r"(?:\d+\s*시간\s*\d+\s*분|\d+\s*시간|\d+\s*분)\s*(?:후|뒤|있다가)"
DAY = (r"오늘|내일|모레|글피|\d+\s*일\s*(?:후|뒤)|(?:(?:다음\s?주|담주|이번\s?주)\s*)?[월화수목금토일]요일"
       r"|\d{4}[-./]\d{1,2}[-./]\d{1,2}|\d{1,2}\s*월\s*\d{1,2}\s*일|\d{1,2}/\d{1,2}")
EVERY = (r"매주\s*[월화수목금토일](?:요일)?(?:마다)?|매일|날마다|평일(?:마다)?|주말(?:마다)?"
         r"|\d+\s*(?:분|시간)\s*마다")


def cut(pattern, text):
    """(찾은 글 또는 None, 그 글과 바로 뒤 조사를 뺀 나머지)"""
    m = re.search(r"(?<!\d)(?:" + pattern + r")", text)
    if not m:
        return None, text
    rest = text[:m.start()] + " " + re.sub(r"^\s*(?:에는|에|부터|까지|쯤)(?=\s|$)", "", text[m.end():])
    return m.group(0), " ".join(rest.split())


def find_time(text, now=None):
    """문장에서 시각을 찾음. 반환: (시각 또는 None, 반복, 나머지 글, 문제 또는 None).
    시각이라고 할 만한 말이 없으면 문제도 None."""
    now = time.time() if now is None else now
    every, rest = cut(EVERY, text)
    rep = {"type": "none"}
    if every:
        m = re.match(r"(\d+)\s*(분|시간)", every)
        if m:
            minutes = int(m.group(1)) * (60 if m.group(2) == "시간" else 1)
            if not 1 <= minutes <= 24 * 60:
                return None, rep, rest, "몇 분마다는 1분에서 24시간 사이로 말해 주세요."
            return now + minutes * 60, {"type": "interval", "minutes": minutes}, rest, None
        m = re.match(r"매주\s*(.)", every)
        rep = ({"type": "weekly", "days": [DAY_NAMES.index(m.group(1))]} if m else
               {"type": "weekdays" if every.startswith("평일") else
                "weekends" if every.startswith("주말") else "daily"})
    after, rest2 = cut(AFTER, rest)
    if after:
        return parse_when(after, now), rep, rest2, None
    clock, rest2 = cut(CLOCK, rest)
    if not clock:
        if every:
            return None, rep, rest, f"'{every}' 몇 시에 알려 드릴까요? 예: {every} 9시에 물 마시기 알려줘"
        return None, rep, text, None
    day, rest2 = cut(DAY, rest2)
    if rep["type"] != "none":                    # 반복: '9시'는 늘 아침 9시 (지금 시각에 따라 바뀌지 않게)
        lt = time.localtime(now)
        at = parse_when(clock, time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1)) - 1)
        if at and at <= now:
            at = prod.add_day(at)
    elif day in ("내일", "모레"):
        at = parse_when(f"{day} {clock}", now)
    elif day == "오늘":
        at = parse_when(clock, now)
        if at and today_str(at) != today_str(now):
            return None, rep, rest2, "그 시각은 오늘 이미 지났어요. '내일'을 붙여서 말해 주세요."
    elif day:
        date = parse_due(day, now)
        at = None
        if date:
            d = dt.date.fromisoformat(date)
            base = time.mktime((d.year, d.month, d.day, 0, 0, 0, 0, 0, -1))
            at = parse_when(clock, base - 1)
        if at and at <= now:
            return None, rep, rest2, f"{day} {clock}은(는) 이미 지났어요."
    else:
        at = parse_when(clock, now)
    if not at:
        return None, rep, rest2, f"'{clock}'을(를) 시각으로 알아듣지 못했어요. 예: 오후 3시 30분"
    return prod.align_to_repeat(at, rep), rep, rest2, None


def has_time(text):
    return any(cut(p, text)[0] for p in (CLOCK, AFTER, EVERY))


def norm(text):
    """별명 비교용: 띄어쓰기·끝 문장부호·대소문자 무시."""
    return re.sub(r"[\s.!~?]+", "", text).casefold()


def is_add(text):
    """새로 적어 달라는 말인지. 이때는 내용에 든 '취소'·'찾기'·'모여' 같은 낱말을 명령으로 보지 않음."""
    return bool(LEAD.match(text) or ADD_END.search(text) or (has_time(text) and WAKE_END.search(text)))


def command(pattern, text):
    return not is_add(text) and bool(pattern.search(text))


# ---------------------------------------------------------------- 글 다듬기 --
def content(text, noun):
    """명령에서 내용만: '할 일 추가: 우유' / "우유 할 일에 추가해 줘" / 따옴표 안의 글 -> '우유'"""
    m = re.search(r"[\"'“‘](.+?)[\"'”’]", text, re.S)
    if m:
        return m.group(1).strip()
    m = re.match(r"\s*(?:" + noun + r")[가-힣\s]{0,8}?[:：]\s*(.*)", text, re.S | re.I)
    if m:
        return m.group(1).strip()
    s = re.sub(r"^\s*(?:" + noun + r")(?:에다가|에다|에|으로|로|을|를)?(?=\s|$)", "", text, flags=re.I)
    if s == text:                                # 앞에 없으면 뒤에서: '우유 사기 할 일에 추가해 줘'
        s = re.sub(r"\s(?:" + noun + r")(?:에다가|에다|에|으로|로|을|를)?(?=\s+(?:추가|등록|저장|적어|만들|넣어)|\s*$)",
                   " ", text, flags=re.I)
    verb = r"(?:새로\s*)?(?:추가|등록|저장|적어|만들어|넣어)\s*(?:해)?\s*(?:줘|주세요|줄래|놔|둬)?(?:요)?"
    s = re.sub(r"^\s*" + verb + r"(?=\s)", "", s)
    s = re.sub(r"(?:^|\s)" + verb + r"[.!~?]*\s*$", "", s)
    return s.strip()


def target(text, noun):
    """고를 대상의 글만 남김 (담당 낱말·동사·조사를 뺌)."""
    m = re.search(r"[\"'“‘](.+?)[\"'”’]", text)
    if m:
        return m.group(1).strip()
    s = re.sub(r"(?:" + noun + r")(?:에서|을|를|은|는)?(?=\s|$)", " ", text, flags=re.I)
    s = re.sub(r"(?:^|\s)(?:삭제|지워|지우기|취소|없애|완료|끝냈어|끝났어|끝내기|다\s?했어|했어|체크|찾아|찾기|검색|집중)"
               r"\S*(?:\s*(?:해|줘|주세요|했어|처리|시작)\S*)*[.!~?]*\s*$", " ", s)
    s = " ".join(s.split())
    return re.sub(r"(?<=\S\S)(?:을|를)$", "", s)


def bash_command(text):
    """'bash: ls -la', 'bash ls', '$ ls', 'ls -la bash로 실행해줘' -> 명령. bash 얘기가 아니면 None, 명령이 비면 ''."""
    t = text.strip()
    m = re.match(r"(?:bash|배시|배쉬)\s*(?:명령어?)?\s*(?:실행)?\s*[:：]\s*(.*)", t, re.I | re.S) or \
        re.match(r"\$\s+(.+)", t, re.S)
    if m:
        return m.group(1).strip()
    m = re.match(r"(.+?)\s*(?:을|를)?\s+(?:bash|배시|배쉬)(?:로|에서)\s*실행\S*(?:\s+(?:해|줘|주세요)\S*)*\s*$", t, re.I | re.S)
    if m:
        return m.group(1).strip()
    if re.fullmatch(r"(?:bash|배시|배쉬)(?:\s*명령어?)?(?:를|을)?(?:\s*실행\S*)?(?:\s*(?:해|줘|주세요)\S*)*", t, re.I):
        return ""
    m = re.match(r"bash\s+(.+)", t, re.S)          # 'bash a.sh', 'bash -c ..' 는 그대로 bash 의 인자
    if m:
        c = m.group(1).strip()
        return "bash " + c if re.match(r"-\w|\S+\.sh(?:\s|$)", c) else c
    return None


def josa(text):
    """'우유을(를)' -> '우유를' (앞 글자의 받침을 보고 고름)"""
    pairs = {"을(를)": "을를", "은(는)": "은는", "이(가)": "이가", "와(과)": "과와", "과(와)": "과와"}

    def pick(m):
        c = m.group(1)
        if "가" <= c <= "힣":
            batchim = (ord(c) - 0xAC00) % 28 > 0
        elif c in "0136780":
            batchim = True
        elif c.isdigit():
            batchim = False
        else:
            return m.group(0)                    # 영어·기호는 '을(를)' 그대로
        return c + m.group(2) + pairs[m.group(3)][0 if batchim else 1]
    return re.sub(r"(.)(['\"]?)(을\(를\)|은\(는\)|이\(가\)|와\(과\)|과\(와\))", pick, text)


def number(text):
    m = re.search(r"(?<!\d)(\d{1,3})\s*번(?!째)", text)
    return int(m.group(1)) if m else None


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Mod: operator.mod, ast.USub: operator.neg, ast.UAdd: operator.pos}


def calc(text):
    """'12*3+4 계산해줘' -> '40'. 계산식이 아니면 None (거듭제곱 같은 무거운 식은 받지 않음)."""
    s = re.sub(r"(?:은|는|얼마\S*|계산\S*|[=?])", "", text).replace("×", "*").replace("÷", "/")
    s = s.replace("x", "*").replace(",", "").strip()
    if len(s) > 60 or not re.fullmatch(r"[\d\s.+\-*/%()]+", s) or not re.search(r"\d\s*[+\-*/%]\s*[\d(.+-]", s):
        return None

    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError
    try:
        v = ev(ast.parse(s, mode="eval").body)
    except ZeroDivisionError:
        return "0으로는 나눌 수 없어요."
    except (ValueError, SyntaxError, OverflowError, RecursionError, MemoryError):
        return None
    return f"{v:,.10g}" if isinstance(v, float) else f"{v:,}"


def detect(text):
    """문장이 어느 담당의 일인지. 모르겠으면 None."""
    if re.match(r"\s*메모\s*[:：]", text):
        return "memo"
    for role, pat in NOUNS.items():              # '할 일 추가 …', '… 할 일에 추가해 줘'
        if (LEAD.match(text) and re.match(r"\s*(?:" + pat + r")", text, re.I)) or re.search(
                r"(?:" + pat + r")(?:에다가|에다|에|으로|로)\s*(?:추가|등록|저장|적어|넣어)" + TAIL, text, re.I):
            return role
    wake = re.search(r"알려|알림|깨워|리마인", text)
    if has_time(text) and wake:
        return "reminder"
    if re.search(r"통계", text) or re.search(r"(?:집중|뽀모도로|오늘|이번\s?주).{0,8}(?:얼마나 했|몇 (?:시간|개).{0,3}했|기록)", text):
        return "stats"
    best = None
    for role, pat in NOUNS.items():
        m = re.search(pat, text, re.I)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), role)
    if best:
        return best[1]
    if wake and re.search(r"깨워|리마인", text):
        return "reminder"
    if re.search(r"일시\s?정지|휴식", text):
        return "pomo"
    return None


# ---------------------------------------------------------------- 두뇌 -----
class Brain:
    """대화 하나의 처리와 기억 (마지막에 보여 준 목록, 물어본 일)."""

    def __init__(self, app):
        self.app = app
        self.last = {}                           # 담당 -> 마지막 목록에 보여 준 것들 (번호로 고르기)
        self.pending = None                      # '네'를 기다리는 일
        self.recent = None                       # 마지막으로 처리한 담당
        self.pet = self.worker = None
        self.last_made = None                    # ('todo'|'memo'|'reminder', 그것) — '그거 지워'
        self.suggestions = []                    # [(단추 글, 보낼 말)] 못 알아들었을 때 대화 창에 보여 줌
        self.offered = {}                        # 보낼 말 -> 원래 말 (단추를 누르면 '기억할까요?')

    # ----- 들어온 말
    def handle(self, text, role, pet=None):
        """반환: [(말한 펫 또는 None(=대화 중인 펫), 글)]"""
        self.pet, self.worker = pet, None        # 뒤에서 하는 일의 결과를 적을 곳
        cmd = bash_command(text)
        stop = re.fullmatch(r"\s*(?:bash|배시|배쉬|명령어?)(?:을|를)?\s*(?:중지|그만|멈춰|취소)\S*(?:\s*(?:해|줘|주세요)\S*)*\s*", text, re.I)
        if cmd is not None or stop:
            self.pending = None
            return [(who, josa(answer)) for who, answer in self.bash(cmd, bool(stop), role, pet)]
        return [(who, josa(answer)) for who, answer in self.answer(text, role, pet)]

    # ----- bash 명령 (실행 담당·슈퍼 비서)
    def bash(self, cmd, stop, role, pet):
        app = self.app
        if role not in (SUPER, "run"):
            boss = app.super_pet()
            return [(None, "bash 명령은 실행 담당 일이에요." + (f" 슈퍼 비서 {boss.species}에게 말해 주세요!" if boss else ""))]
        self.recent = "run"
        if stop:
            return [(None, "명령을 멈출게요." if app.stop_bash() else "지금 돌고 있는 명령이 없어요.")]
        if not cmd:
            return [(None, "어떤 명령을 실행할까요? 예: bash: ls -la")]
        worker = app.role_pet("run") if role == SUPER else None
        worker = worker if worker is not pet else None

        def go():
            return app.start_bash(cmd, pet, worker)
        if shell.RISKY.search(cmd):
            return [(None, self.ask(f"이 명령을 실행할까요? 파일을 바꾸거나 되돌리기 어려울 수 있어요.\n$ {cmd}\n", go))]
        answer = go()
        if worker:
            worker.come_to(pet, "명령 실행할게!")
            return [(None, f"실행 담당 {worker.species}을(를) 불렀어요!"), (worker, answer)]
        return [(None, answer)]
    
    def answer(self, text, role, pet):
        text = " ".join(text.split()) if "\n" not in text else text.strip()
        if not text:
            return []

        # ----- cl / clear 입력 시 대화창 비우기 및 인삿말 재출력 -----
        if text.casefold() in ("cl", "clear", "대화 지우기", "대화지우기"):
            if pet:
                pet.chat_log.clear()
                w = self.app.chats.get(pet)
                greeting_msg = w.greeting() if w else f"{pet.hello} 대화 내역을 지웠어요!"
                return [(pet, greeting_msg)]
            return [(None, "대화 창을 깨끗이 지웠어요!")]
        # -------------------------------------------------------------

        self.suggestions = []
        self.suggest_title = "이걸 말한 건가요?"
        if self.pending:
            todo, self.pending = self.pending, None
            if YES.fullmatch(text):
                return [(None, todo())]
            if NO.fullmatch(text):
                return [(None, "알겠어요, 하지 않을게요.")]
        alias = self.alias_cmd(text)
        if alias is not None:
            return [(None, alias)]
        orig = self.offered.pop(text, None)
        self.offered = {}
        said = text
        text = self.aliases().get(norm(text), text)  # 내가 정한 말
        if UNDO.fullmatch(text):
            return [(None, self.app.undo_delete())]
        follow = self.follow_up(text, role)
        if follow is not None:
            return [(None, follow)]
        snooze = self.snooze(text, role, pet)
        if snooze is not None:
            return snooze
        out = None if (HELP_ASK.search(text) or ALL_ASK.search(text)) and not is_add(text) else \
            self.tools(text, role, pet)              # 타이머·물·클립보드·날씨 ('날씨 도움말'은 도움말로)
        if out is None:
            out = self.super(text, pet) if role == SUPER else [(None, self.specialist(text, role))]
        if orig and out and not self.pending and len(norm(orig)) <= 40:
            out = out[:-1] + [(out[-1][0], out[-1][1] + f"\n\n앞으로 '{orig}'라고 해도 이렇게 알아들을까요?")]
            self.pending = lambda: self.alias_add(orig, said)
            out[-1] = (out[-1][0], out[-1][1] + " (네 / 아니요)")
        return out
        
    # ----- 내가 정한 말 (별명): '말 등록: 퇴근 = 오늘 요약'
    def aliases(self):
        data = prod.load_json(ALIASES_FILE, {})
        return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)} if isinstance(data, dict) else {}

    def alias_add(self, said, means):
        k, means = norm(said), " ".join(means.split())
        if not k or not means or k == norm(means):
            return "같은 말은 등록할 필요가 없어요."
        data = self.aliases()
        if k not in data and len(data) >= MAX_ALIASES:
            return f"정한 말은 {MAX_ALIASES}개까지예요. '말 목록'에서 안 쓰는 걸 지워 주세요."
        data[k] = means
        prod.save_json(ALIASES_FILE, data)
        return f"기억했어요! 앞으로 '{said}'라고 하면 '{means}'로 알아들을게요. ('말 목록'에서 볼 수 있어요)"

    def alias_cmd(self, text):
        m = re.fullmatch(r"(?:말|별명|단축어)\s*(?:등록|추가)\s*[:：]?\s*(.+?)\s*(?:=|->|→)\s*(.+)", text)
        if m:
            return self.alias_add(m.group(1).strip("'\" "), m.group(2).strip("'\" "))
        if re.fullmatch(r"(?:말|별명|단축어)\s*(?:등록|추가)\s*[:：]?.*", text):
            return "이렇게 말해 주세요: 말 등록: 퇴근 = 오늘 요약"
        if re.fullmatch(r"(?:내가\s*정한\s*)?(?:말|별명|단축어)\s*(?:목록|보여\S*|뭐\S*)", text):
            data = self.aliases()
            if not data:
                return "정한 말이 없어요. 예: 말 등록: 퇴근 = 오늘 요약"
            return "정한 말이에요.\n" + "\n".join(f"· {k} → {v}" for k, v in list(data.items())[:30])
        m = re.fullmatch(r"(?:말|별명|단축어)\s*(?:삭제|지워\S*|빼\S*)\s*[:：]?\s*(.+)", text)
        if m:
            data = self.aliases()
            k = norm(m.group(1).strip("'\" "))
            if k not in data:
                return f"'{m.group(1)}'은(는) 정한 말에 없어요."
            del data[k]
            prod.save_json(ALIASES_FILE, data)
            return f"'{m.group(1)}'을(를) 지웠어요."
        return None

    # ----- 방금 울린 알림 미루기: '5분 뒤에 다시 알려줘', '10분만 미뤄줘'
    def snooze(self, text, role, pet):
        last = self.app.last_alert
        if not last or time.time() - last["time"] > 30 * 60:
            return None
        if not re.search(r"다시\s*알려|미뤄|미루|스누즈|이따가?\s*(?:다시\s*)?알려|좀\s*있다가\s*알려", text):
            return None
        m = re.search(r"(\d+)\s*분", text)
        n = int(m.group(1)) if m else 5
        if last["kind"] == "timer":
            if role not in (SUPER, "pomo"):
                return self.refuse("pomo")
            self.app.last_alert = None
            return self.via("pomo", self.app.start_timer(n * 60, last["text"]) or f"{last['text']} {n}분 더 잴게요.", pet)
        if role not in (SUPER, "reminder"):
            return self.refuse("reminder")
        return self.via("reminder", self.app.snooze(last["text"], n), pet)

    # ----- 이어 말하기: '그거 지워', '방금 거 완료'
    def follow_up(self, text, role):
        m = FOLLOW.match(text)
        if not m:
            return None
        if not self.last_made:
            return "무엇을 말하는지 모르겠어요. 번호나 이름으로 말해 주세요."
        kind, it = self.last_made
        if role not in (SUPER, kind):
            return None                              # 다른 담당이 만든 것: 원래 처리로
        done = re.match(r"완료|끝|했어|다", m.group("verb"))
        app = self.app
        if kind == "todo":
            if not any(t is it for t in app.todos.items):
                return "그 할 일은 이미 없어요."
            if done:
                self.last_made = None
                app.todo_set_done(it["id"], True)
                return f"'{it['text']}' 완료! 남은 할 일은 {len(app.todos.pending())}개예요."

            def remove():
                self.last_made = None
                app.todo_delete(it["id"])
                return f"'{it['text']}'을(를) 지웠어요. ('되돌려줘'라고 하면 다시 살려요)"
            return self.ask(f"방금 추가한 할 일 '{it['text']}'을(를) 지울까요?", remove)
        if done:
            return "완료는 할 일에만 있어요."
        if kind == "memo":
            if app.memos.index(it) < 0:
                return "그 메모는 이미 없어요."

            def remove():
                i = app.memos.index(it)
                if i < 0:
                    return "이미 지워진 메모예요."
                self.last_made = None
                app.memo_delete(i)
                return "방금 메모를 지웠어요."
            return self.ask(f"방금 메모 '{self.short(it['text'])}'을(를) 지울까요?", remove)
        if not any(r is it for r in app.reminders):
            return "그 알림은 이미 없어요."

        def remove():
            self.last_made = None
            app.delete_reminder(it["id"])
            return "방금 알림을 지웠어요."
        return self.ask(f"방금 알림 '{self.reminder_label(it)}'을(를) 지울까요?", remove)

    # ----- 편의 기능 (fun.py): 담당이 있으면 그 친구가, 슈퍼 비서는 담당을 불러서
    def via(self, role, answer, pet):
        worker = self.app.role_pet(role) if pet and pet.role == SUPER else None
        if worker and worker is not pet:
            worker.come_to(pet, josa(answer.split("\n")[0]))
            return [(None, f"{ROLES[role][0]} 담당 {worker.species}을(를) 불렀어요!"), (worker, answer)]
        return [(None, answer)]

    def refuse(self, role):
        boss = self.app.super_pet()
        return [(None, f"그건 {ROLES[role][0]} 담당 일이에요." + (f" 슈퍼 비서 {boss.species}에게 말해 주세요!" if boss else ""))]

    def tools(self, text, role, pet):
        """다른 담당보다 먼저 알아볼 편의 기능. 아니면 None."""
        app = self.app
        if is_add(text) and not fun.CLIP.search(text):
            return None
        # 빠른 타이머
        quick = fun.parse_timer(text)
        ctl = app.timers and re.search(r"타이머", text) and not re.search(r"뽀모|집중", text) and \
            re.search(r"취소|그만|멈춰|중지|꺼|목록|남았|얼마|몇", text)
        if quick or ctl:
            if role not in (SUPER, "pomo"):
                return self.refuse("pomo")
            if quick:
                worker = app.role_pet("pomo") if role == SUPER else pet
                return self.via("pomo", app.start_timer(*quick, prefer=worker), pet)
            if re.search(r"취소|그만|멈춰|중지|꺼", text):
                return self.via("pomo", app.cancel_timer(text), pet)
            return self.via("pomo", app.timer_status(), pet)
        # 물·스트레칭
        h = fun.parse_health(text)
        goal = re.search(r"(물|스트레칭|체조)\s*목표\s*(\d+)", text)
        ask = re.search(r"(?:물|스트레칭|체조).{0,8}(?:몇|얼마)|(?:오늘|지금)\s*(?:물|스트레칭)", text) and not h
        if h or goal or ask:
            if role not in (SUPER, "health"):
                return self.refuse("health")
            if goal:
                kind = "water" if goal.group(1) == "물" else "stretch"
                n = int(goal.group(2))
                if not 1 <= n <= 30:
                    return [(None, "목표는 1에서 30 사이로 정해 주세요.")]
                app.settings[kind + "_goal"] = n
                app.save_settings()
                return self.via("health", f"{'물' if kind == 'water' else '스트레칭'} 목표를 하루 {n}{'잔' if kind == 'water' else '번'}으로 정했어요. "
                                + app.health_status(), pet)
            if h:
                return self.via("health", app.record_health(*h), pet)
            return self.via("health", app.health_status(), pet)
        # 클립보드
        if fun.CLIP.search(text):
            return self.clip(text, role, pet)
        # 날씨
        if re.search(r"날씨|기온|우산\s*(?:챙|필요)|비\s*(?:와|오|올)", text) and not re.search(r"뉴스|검색|구글", text):
            if role not in (SUPER, "news"):
                return self.refuse("news")
            m = re.search(r"(?:날씨\s*)?(?:지역|위치|동네)\s*(?:을|를)?\s*(?:바꿔\S*|변경\S*|설정\S*)?\s*[:：]?\s*([가-힣A-Za-z][가-힣A-Za-z .-]{0,30}?)\s*(?:으로|로)?\s*(?:바꿔\S*|변경\S*|설정\S*|해\s*줘)?$", text)
            if m and re.search(r"지역|위치|동네", text):
                answer = app.set_weather_place(m.group(1).strip(), self.pet, self.worker_for("news", pet))
            else:
                answer = app.weather_report(self.pet, self.worker_for("news", pet))
            return self.via("news", answer, pet)
        return None

    def worker_for(self, role, pet):
        w = self.app.role_pet(role) if pet and pet.role == SUPER else None
        return w if w is not pet else None

    def clip(self, text, role, pet):
        app = self.app
        to_memo = re.search(r"메모", text)
        to_todo = re.search(r"할\s?일", text)
        if role not in (SUPER, "memo", "todo") or (role == "memo" and not to_memo) or (role == "todo" and not to_todo):
            boss = app.super_pet()
            return [(None, "복사한 글은 슈퍼 비서가 정리해요." + (f" {boss.species}에게 말해 주세요!" if boss else ""))]
        c = app.clip
        if re.search(r"멈춰|멈춤|중지|일시\s*정지|그만", text) and not re.search(r"다시|재개|풀어", text):
            m = re.search(r"(\d+)\s*분", text)
            n = min(240, max(1, int(m.group(1)))) if m else 10
            c.pause(n)
            return [(None, f"클립보드 기록을 {n}분 동안 멈출게요. 이 동안 복사한 글은 남기지 않아요.")]
        if re.search(r"다시\s*(?:시작|기록)|재개|멈춤\s*풀", text):
            c.pause(0)
            return [(None, "클립보드 기록을 다시 시작했어요.")]
        if re.search(r"고정\s*(?:목록|보여|뭐)", text):
            if not c.snippets:
                return [(None, "고정한 글이 없어요. '방금 복사한 거 고정해줘'라고 해 보세요.")]
            return [(None, "고정한 글이에요 (Ctrl+Alt+V 창에서 골라 붙여 넣어요)\n"
                     + "\n".join(f"{i}. {self.short(s['text'], 40)}" for i, s in enumerate(c.snippets[:10], 1)))]
        try:
            got = app.root.clipboard_get()
        except tk.TclError:
            return [(None, "클립보드에 글이 없어요. (그림이나 파일은 다룰 수 없어요)")]
        if not got.strip():
            return [(None, "클립보드가 비어 있어요.")]
        secret = ex.looks_sensitive(got)
        if re.search(r"고정", text):
            ok, why = c.pin(got)
            return [(None, why + (". Ctrl+Alt+V 창 맨 위에 늘 있어요." if ok else "."))]
        if to_memo or to_todo:
            if to_todo:
                body = " ".join(got.split())
                if len(body) > 120:
                    return [(None, f"할 일은 120자까지예요. (복사한 글은 {len(body)}자) 메모로 저장해 보세요.")]
                if secret:
                    return [(None, self.ask("비밀번호나 카드 번호처럼 보여요. 그래도 할 일에 넣을까요?", lambda: self.todo_add(body)))]
                return self.via("todo", self.todo_add(body), pet) if role == SUPER else [(None, self.todo_add(body))]
            if secret:
                return [(None, self.ask("비밀번호나 카드 번호처럼 보여요. 메모는 PC에 그대로 저장돼요. 그래도 메모할까요?",
                                        lambda: self.memo_add(got.strip())))]
            return self.via("memo", self.memo_add(got.strip()), pet) if role == SUPER else [(None, self.memo_add(got.strip()))]
        how = ("upper" if re.search(r"대문자", text) else "lower" if re.search(r"소문자", text) else
               "space" if re.search(r"공백|띄어쓰기|빈칸", text) else "oneline" if re.search(r"한\s*줄|줄바꿈", text) else
               "count" if re.search(r"글자\s*수|몇\s*자|세\s*줘|길이", text) else None)
        if how:
            new, msg = fun.clip_transform(got, how)
            if new is not None:
                app.root.clipboard_clear()
                app.root.clipboard_append(new)
                return [(None, f"복사한 글을 {msg}. 붙여 넣으면 바뀐 글이 나와요." + ("" if secret else f"\n{self.short(new, 80)}"))]
            return [(None, msg + ".")]
        if secret:
            return [(None, f"비밀번호나 개인 정보처럼 보여서 보여 주지 않을게요. (글자 {len(got)}자)")]
        return [(None, f"방금 복사한 글이에요 ({len(got):,}자).\n" + (got if len(got) <= 1500 else got[:1500] + "…") +
                 "\n\n'복사한 거 메모해줘', '대문자로', '공백 정리', '글자 수 세줘'라고 할 수 있어요.")]

    def detect(self, text, role=None):
        """'메모장 실행'처럼 등록한 프로그램 이름이 나오면 실행 담당, 아니면 낱말로 판단."""
        if command(RUN, text) and self.app.programs.find_names(text):
            return "run"
        if command(RUN_WORD, text) and not re.search(NOUNS["pomo"], text):
            return "run"                         # 등록 안 된 '메모장 실행'을 메모 담당의 일로 보지 않게
        if role == "run" and not is_add(text) and any(
                i["name"].casefold() == text.casefold() for i in self.app.programs.items):
            return "run"                         # 실행 담당에게 이름만
        if URL.search(text) and re.search(NOUNS["crawl"], text) and not is_add(text):
            return "crawl"                       # 주소 안의 낱말(todo 등)에 끌려가지 않게
        want = detect(text)
        if want is None and role in (None, "search") and command(SEARCH_END, text):
            return "search"                      # '날씨 검색해줘' (메모 담당에게는 메모 찾기)
        return want

    def specialist(self, text, role):
        small = self.small_talk(text)
        if small:
            return small
        if not is_add(text) and ALL_ASK.search(text):
            return self.help_all()
        if not is_add(text) and HELP_ASK.search(text):
            topic = self.help_topic(text)
            if topic and topic != role:                   # 다른 담당 도움말도 보여 주고, 누가 맡았는지 알려 줌
                p = self.app.role_pet(topic)
                who = f"{p.name}가 맡고 있어요. 그 친구나 슈퍼 비서에게 말해 주세요." if p else "슈퍼 비서에게 말해 주세요."
                return self.help(topic, asked_super=True) + f"\n({ROLES[topic][0]} 일은 {who})"
            return self.help(role)
        want = self.detect(text, role)
        if want and want != role:
            boss = self.app.super_pet()
            return (f"그건 {ROLES[want][0]} 담당 일이에요. 저는 {ROLES[role][0]}만 맡고 있어요."
                    + (f" 슈퍼 비서 {boss.species}에게 말해 주세요!" if boss else ""))
        return self.run(role, text, plain=want is None)

    def super(self, text, pet):
        if not is_add(text) and ALL_ASK.search(text):
            return [(None, self.help_all())]
        if not is_add(text) and HELP_ASK.search(text):
            topic = self.help_topic(text)
            if topic:
                p = self.app.role_pet(topic)
                who = f"{p.species}가 맡고 있어요." if p else "맡은 친구가 화면에 없으면 제가 대신 해요."
                return [(None, self.help(topic, asked_super=True) + f"\n({ROLES[topic][0]} 일은 {who})")]
            return [(None, self.help(SUPER))]
        tools = self.tool_commands(text, pet)
        if tools:
            return [(None, tools)]
        if command(CALL, text):
            called = self.call(text, pet)
            if called:
                return [(None, called)]
        if command(SEND, text):
            sent = self.send_away(text, pet)
            if sent:
                return [(None, sent)]
        if not is_add(text) and re.search(r"브리핑|오늘 어때|하루 요약|오늘 요약", text):
            return [(None, self.briefing())]
        want = self.detect(text)
        if number(text) is not None and self.recent and (
                want is None or (self.recent == "todo" and want == "pomo"
                                 and not re.search(r"뽀모|타이머", text))):
            want = self.recent                   # '1번 완료'처럼 번호만: 방금 하던 담당의 일
        if want:
            return self.delegate(want, text, pet)
        answer = self.small_talk(text) or self.clock(text) or calc(text)
        if answer:
            return [(None, answer)]
        if self.app.settings.get("llm_on"):              # 모르는 말: 로컬 AI 에게
            return [(None, self.ask_llm(text, pet))]
        return [(None, self.did_you_mean(text))]

    # ----- 내보내기·로컬 AI
    def tool_commands(self, text, pet):
        """캘린더·Markdown 내보내기와 로컬 AI 명령. 아니면 None."""
        app = self.app
        if is_add(text):
            return None
        if EXPORT_ICS.search(text):
            try:
                path, n = app.export_calendar()
            except OSError:
                return "캘린더 파일을 저장하지 못했어요."
            if not n:
                return (f"내보낼 일정이 없어서 빈 캘린더 파일을 만들었어요.\n{path}\n"
                        "'오늘 일정'에 블록을 넣거나 할 일에 마감을 붙이면 들어가요.")
            return (f"일정 {n}개를 캘린더 파일로 저장했어요. 폴더를 열어 드렸어요.\n{path}\n"
                    "Google 캘린더: 설정 → 가져오기 / Outlook: 파일 → 열기 및 내보내기 → 가져오기")
        if EXPORT_MD.search(text):
            try:
                path = app.export_markdown()
            except OSError:
                return "Markdown 파일을 저장하지 못했어요."
            return (f"최근 7일 계획·일정·회고·습관과 남은 할 일을 Markdown 으로 저장해서 열어 드렸어요.\n{path}\n"
                    "Obsidian 금고 폴더에 넣거나 Notion 에 그대로 붙여 넣으면 돼요.")
        if re.search(r"아이콘.*(?:구경|놀러|가\s*봐|가\s*볼래)|바탕\s*화면\s*(?:구경|탐험)", text):
            return app.icon_visit(tell=True)
        m = AI_ASK.match(text)
        if m:
            q = (m.group(1) or m.group(2) or "").strip()
            if not app.settings.get("llm_on"):
                return ("로컬 AI 가 꺼져 있어요. 'AI 켜줘'라고 하거나 트레이 → 설정 → '로컬 AI(Ollama)로 대답'을 켜 주세요.\n"
                        "Ollama 나 LM Studio 를 내 PC 에 먼저 설치해 두어야 해요.")
            return self.ask_llm(q, pet) if q else "무엇을 물어볼까요? 예: AI: 오늘 저녁 메뉴 추천해 줘"
        m = AI_MODEL.search(text)
        if m:
            name = m.group(1).strip()
            app.settings["llm_model"] = name
            app.save_settings()
            return f"로컬 AI 모델을 '{name}'(으)로 바꿨어요." if name else "로컬 AI 모델을 서버의 첫 모델로 쓸게요."
        if AI_OFF.search(text):
            app.set_llm(False)
            return "로컬 AI 를 껐어요. 이제 모르는 말은 다시 단추로 골라 드려요."
        if AI_ON.search(text):
            app.set_llm(True, pet)
            return (f"로컬 AI 를 켰어요. 알아듣지 못한 말은 {app.settings['llm_url']} 에 물어볼게요. "
                    "연결을 확인하고 모델을 미리 GPU 에 올려 둘게요 (처음엔 1분쯤 걸려요)…\n"
                    "대화는 내 PC 의 AI 서버로만 가요. 'AI 모델: llama3.2'로 모델을, 'AI 꺼줘'로 끌 수 있어요.")
        return None

    def ask_llm(self, question, pet):
        """로컬 AI 에게 뒤에서 물어보고, 대답은 대화 창에 이어서 적음."""
        app = self.app
        if getattr(app, "llm_task", None):
            return "🤖 로컬 AI 가 앞의 질문에 대답하는 중이에요. 조금만 기다려 주세요."
        warming = getattr(app, "llm_warming", False)
        msgs = llm.history(pet.chat_log, pet)
        if msgs and msgs[-1]["role"] == "user":
            msgs[-1]["content"] = question
        else:
            msgs.append({"role": "user", "content": question})
        url, model = app.settings.get("llm_url", ""), app.settings.get("llm_model", "")
        name, role = pet.name, app.role_label(pet)

        def finish(result, why):
            app.llm_task = None
            if why:
                app.chat_post(pet, None, f"🤖 {why}", "로컬 AI 에 묻지 못했어요.", "데스크톱 펫 - AI")
            elif result and result[0]:
                answer, used = result
                app.chat_post(pet, None, f"{answer}\n(로컬 AI · {used})", "대답 왔어요!", "데스크톱 펫 - AI")
        app.llm_task = net.Task("로컬 AI", lambda stop: llm.ask(url, model, msgs, name, role, stop),
                                lambda task, result, why: app.tasks.put(lambda: finish(result, why)))
        return ("🤖 로컬 AI 가 아직 모델을 올리는 중이라 조금 걸려요. 대답이 오면 여기에 적을게요." if warming
                else "🤖 로컬 AI 에게 물어보는 중이에요… 대답이 오면 여기에 적을게요.")

    def did_you_mean(self, text):
        """못 알아들은 말: 오타를 고친 말, 할 일·메모로 넣기, 도움말을 단추로 보여 줌."""
        sugg = []
        fixed = fix_typos(text)
        if fixed and (self.detect(fixed) or re.search(r"브리핑|도움말", fixed)):
            sugg.append((f"'{self.short(fixed, 18)}'", fixed))
        body = " ".join(text.split())
        if len(body) <= 120 and not re.fullmatch(r"[\W\d_]+", body):
            sugg.append(("할 일로 추가", f"할 일 추가: {body}"))
        if len(body) <= self.app.memos.MAX_LEN:
            sugg.append(("메모로 저장", f"메모: {body}"))
        sugg.append(("도움말", "도움말"))
        self.suggestions = sugg[:4]
        self.offered = {send: text for label, send in sugg if label.startswith("'")}
        head = (f"혹시 '{fixed}'인가요? " if sugg and sugg[0][0].startswith("'") else "") + "아직 알아듣지 못하는 말이에요."
        return (head + " 아래 단추에서 골라 주세요.\n"
                "이렇게도 말할 수 있어요:\n· 30분 뒤에 빨래 꺼내라고 알려줘\n· 할 일 추가: 보고서 쓰기\n"
                "· 말 등록: 퇴근 = 오늘 요약  (내가 정한 말)")

    def delegate(self, role, text, pet):
        """담당 펫을 불러 시킴. 화면에 없으면 슈퍼 비서가 직접."""
        worker = self.app.role_pet(role)
        self.worker = worker if worker is not pet else None
        answer = self.run(role, text)
        if worker and worker is not pet:
            worker.come_to(pet, josa(answer))
            return [(None, f"{ROLES[role][0]} 담당 {worker.species}을(를) 불렀어요!"), (worker, answer)]
        return [(None, answer + f"\n({ROLES[role][0]} 담당이 화면에 없어서 제가 했어요. "
                                f"'{ROLES[role][0]} 담당 불러줘'라고 하면 데려올게요)")]

    def call(self, text, pet):
        """친구 부르기: '모두 모여', '메모 담당 불러줘', '티노 불러줘'"""
        app = self.app
        if re.search(r"모두|다들|전부|모여|집합", text):
            others = [p for p in app.pets if p is not pet]
            for p in others:
                p.come_to(pet)
            return f"{len(others)}명을 모두 불렀어요!" if others else "지금은 저 혼자 있어요. 친구를 추가해 주세요!"
        rest_nicks = {d["nick"]: d["species"] for d in app.resting if d.get("nick")}
        names = [p.nick for p in app.pets if getattr(p, "nick", "")] + [p.species for p in app.pets] + \
            list(rest_nicks) + list(app.char_list())
        name = max((n for n in names if n in text), key=len, default=None)
        if name:
            here = next((p for p in app.pets if getattr(p, "nick", "") == name), None) or \
                next((p for p in app.pets if p.species == name), None)
            if here is None and name in rest_nicks:          # 쉬고 있는 별명 친구
                here = app.summon_resting(nick=name)
            if here is pet:
                return "저 여기 있어요!"
            here = here or app.summon(species=name)
            if not here:
                return "화면에 친구가 너무 많아서 더 부를 수 없어요."
            here.come_to(pet)
            return f"{name}을(를) 불렀어요! ({app.role_label(here)})"
        role = next((r for r, pat in NOUNS.items() if re.search(pat, text, re.I)), None)
        if role is None and re.search(r"검색", text):
            role = "search"
        if role is None:                             # '건강 담당 불러줘'처럼 담당 이름으로
            role = next((r for r, v in ROLES.items() if re.search(re.escape(v[0]) + r"\s*담당", text)), None)
        if role:
            here = app.role_pet(role) or app.summon(role=role)
            if not here:
                return "화면에 친구가 너무 많아서 더 부를 수 없어요."
            here.come_to(pet)
            return f"{ROLES[role][0]} 담당 {here.species}을(를) 불렀어요!"
        return "누구를 부를까요? 담당이나 캐릭터 이름으로 말해 주세요. 예: 메모 담당 불러줘, 모두 모여"

    def find_pet(self, text, me=None):
        """문장에서 화면의 펫 하나 찾기: 별명·캐릭터 이름 > '메모 담당'·'메모 친구' 같은 담당 이름. 없으면 None.
        ('할 일 목록 보내줘' 같은 말에 할 일 담당을 보내지 않도록, 담당 낱말만으로는 고르지 않음)"""
        app = self.app
        names = [(p.nick, p) for p in app.pets if getattr(p, "nick", "")] + [(p.species, p) for p in app.pets]
        hit = max(((n, p) for n, p in names if n and n in text), key=lambda x: len(x[0]), default=None)
        if hit:
            return hit[1]
        role = next((r for r, v in ROLES.items() if re.search(re.escape(v[0]) + r"\s*(?:담당|친구|펫)", text)), None)
        if role is None and re.search(r"담당|친구|펫", text):
            role = next((r for r, pat in NOUNS.items() if re.search(f"(?:{pat})\\s*(?:담당|친구|펫)", text, re.I)), None)
        return app.role_pet(role) if role else None

    def send_away(self, text, pet):
        """친구 보내기(쉬게 하기): '메모 담당 보내줘', '콩이 쉬게 해줘', '모두 보내줘'. 못 찾으면 None."""
        app = self.app
        if ALL_WORD.search(text):
            others = [p for p in app.pets if p is not pet]
            if not others:
                return "지금은 저 혼자 있어요."

            def go():
                left = [p for p in app.pets if p is not pet]
                for p in left:
                    app.remove_pet(p)
                return f"{len(left)}명을 쉬게 보냈어요. 다시 부를 땐 '메모 담당 불러줘'처럼 불러 주세요."
            return self.ask(f"저만 남기고 {len(others)}명을 모두 쉬게 보낼까요?", go)
        target = self.find_pet(text, pet)
        if target is None:
            return None
        return self.send_pet(target, pet)

    def send_pet(self, target, me):
        """펫 하나를 쉬게 보냄 (쉬는 친구로 보관). 반환: 대답."""
        app = self.app
        if target is me:
            return "저는 슈퍼 비서라 여기 남아 있을게요. 다른 친구를 골라 주세요." if me.role == SUPER \
                else "저를 쉬게 하려면 오른쪽 클릭 > '이 친구 쉬게 하기'를 눌러 주세요."
        if target not in app.pets:
            return "그 친구는 이미 쉬고 있어요."
        name, role = target.name, app.role_label(target)
        target.say("그럼 쉬러 갈게요~ 안녕!", 40)
        app.remove_pet(target)
        return f"{name}({role})을(를) 쉬게 보냈어요. 다시 부를 땐 '{name} 불러줘'라고 하세요."

    def run(self, role, text, plain=False):
        self.recent = role
        return getattr(self, "do_" + role)(text, plain)

    # ----- 공통 대화
    def small_talk(self, text):
        t = re.sub(r"[\s.!~?^ㅎㅋ]+", "", text)
        if re.fullmatch(r"안녕(?:하세요)?|하이|hi|hello|반가워(?:요)?", t, re.I):
            return "안녕하세요! 무엇을 도와드릴까요?"
        if re.fullmatch(r"고마워(?:요)?|고맙습니다|감사(?:해요|합니다)?|땡큐|thanks", t, re.I):
            return "도움이 됐다니 기뻐요!"
        if re.fullmatch(r"잘했어(?:요)?|최고(?:야|예요)?|똑똑하네(?:요)?|귀여워(?:요)?|귀엽다", t):
            return "헤헤, 고마워요!"
        if re.fullmatch(r"잘자(?:요)?|잘있어(?:요)?|바이|bye|수고했어(?:요)?", t, re.I):
            return "또 불러 주세요!"
        return None

    def clock(self, text):
        if re.search(r"몇\s?시|지금 시간|현재 시간", text):
            return f"지금은 {time.strftime('%H:%M')}이에요."
        if re.search(r"며칠|무슨 요일|오늘 날짜", text):
            lt = time.localtime()
            return f"오늘은 {lt.tm_year}년 {lt.tm_mon}월 {lt.tm_mday}일 {DAY_NAMES[lt.tm_wday]}요일이에요."
        return None

    def help(self, role, asked_super=False):
        """쉬운 도움말: 무엇을 하는지 한 줄, '이렇게 말하면 → 이렇게 돼요', 알아 두면 좋은 것."""
        if role == SUPER:
            here = [f"{ROLES[r][0]}({p.species})" for r in ROLES for p in [self.app.role_pet(r)] if p]
            self.suggestions = [("📚 전체 기능", "전체 기능 도움말")] + self.help_buttons()
            self.suggest_title = "자세히 보기:"
            return "\n".join([
                "저는 슈퍼 비서예요. 하고 싶은 일을 편하게 말하면, 그 일을 맡은 친구를 불러서 해 줘요.",
                "",
                "💬 이렇게 말해 보세요",
                "· 할 일 추가: 보고서 쓰기",
                "· 30분 뒤에 빨래 꺼내라고 알려줘",
                "· 메모: 회의실은 3층",
                "· 라면 3분",
                "· 오늘 브리핑  → 오늘 할 일·일정·날씨를 한 번에",
                "· 모두 모여 / 메모 담당 불러줘  → 친구 부르기",
                "· 메모 담당 보내줘 / 모두 보내줘  → 친구를 쉬게 보내기 (아래 '친구 보내기' 단추도 있어요)",
                "· 일정 캘린더로 내보내줘 / 기록 마크다운으로 내보내줘  → .ics·.md 파일 (구글 캘린더·Outlook·Obsidian·Notion)",
                "· AI 켜줘 / AI: 질문  → 내 PC 의 로컬 AI(Ollama·LM Studio)에게 묻기 (기본은 꺼져 있어요)",
                "",
                "✨ 알아 두면 편해요",
                "· 방금 넣은 건 '그거 지워', '그거 완료'로 가리켜요",
                "· 자주 쓰는 말은 '말 등록: 퇴근 = 오늘 브리핑'처럼 줄여요",
                "· 못 알아들으면 아래에 고를 수 있는 단추가 나와요",
                "· 바탕화면 빈 곳을 더블클릭하면 친구들이 멈춰요 (다시 더블클릭하면 움직여요)",
                "",
                "📖 더 자세히: '할 일 도움말', '알림 도움말'처럼 물어보세요. 모든 기능은 '전체 기능 도움말' (아래 단추도 있어요)",
                "지금 화면의 담당: " + (", ".join(here) if here else "아직 없어요"),
            ])
        intro, examples, tip = HELP[role]
        self.suggestions = [("📚 전체 기능", "전체 기능 도움말")] + self.help_buttons(skip=role)
        self.suggest_title = "다른 도움말:"
        lines = [f"저는 {ROLES[role][0]} 담당이에요. {intro}", "", "💬 이렇게 말해 보세요"]
        for s, d in examples:
            lines += [f"· {s}", f"    → {d}"]
        lines += ["", "💡 " + tip]
        if not asked_super:
            lines.append("지우거나 바꿀 땐 먼저 물어봐요. 다른 일은 왕관 쓴 슈퍼 비서에게 말해 주세요.")
        return "\n".join(lines)

    def help_all(self):
        """전체 기능 한눈에: 맡은 일마다 한 줄 + 예문(누르면 입력 칸에), 그 밖의 쓰는 법."""
        from petbody import ROLE_LOOK
        self.suggestions = self.help_buttons()
        self.suggest_title = "담당별 자세히:"
        lines = ["📚 전체 기능이에요. 초록 밑줄 예문을 누르면 입력 칸에 들어가요.", "", "💬 이렇게 말해 보세요"]
        for r, (label, what, _) in ROLES.items():
            says = " / ".join(s for s, _ in HELP[r][1][:2])
            lines.append(f"· {says}  → {ROLE_LOOK.get(r, ('', ''))[0]} {label}: {what}")
        lines += ["· 오늘 브리핑 / 모두 모여  → 👑 슈퍼 비서: 무엇이든 받아 담당 친구를 불러요",
                  "· 되돌려줘  → 방금 지운 할 일·메모·알림 되살리기",
                  "· 말 등록: 퇴근 = 오늘 브리핑  → 자주 쓰는 말 줄이기",
                  "",
                  "🖱 펫 다루기",
                  "· 클릭: 대화 창 · 오른쪽 클릭: 맡은 일 바로가기와 메뉴 (실행 담당은 ★기본 프로그램 실행)",
                  "· 마우스를 올려 두면 맡은 일 설명 · 발밑 이름표와 색 고리로 담당 구분",
                  "· 끌어서 옮기기 · 오른쪽 클릭 > 이름 붙이기 / 이 친구만 멈추기 / 여기 머무르기",
                  "· 바탕화면 빈 곳 더블클릭: 모두 멈춤 / 다시 움직임",
                  "",
                  "🔗 연동 (슈퍼 비서에게)",
                  "· 일정 캘린더로 내보내줘 → .ics (구글 캘린더·Outlook) · 기록 마크다운으로 내보내줘 → .md (Obsidian·Notion)",
                  "· AI 켜줘 / AI: 질문 → 내 PC 의 로컬 AI(Ollama·LM Studio)에게 묻기 · AI 꺼줘",
                  "· 아이콘 구경 가 → 친구가 바탕화면 아이콘 옆으로 놀러 가요",
                  "· Windows 방해 금지 중엔 알림 팝업·혼잣말을 쉬어요",
                  "",
                  "⚙ 트레이 아이콘",
                  "· 클릭: 숨기기/보이기 · 오른쪽 클릭: 설정, 프로그램 실행, 백업, 친구 추가",
                  "· 설정 > 생산성 설정: 창 크기, 뽀모도로 시간, 물 목표 등",
                  "",
                  "⌨ 대화 창",
                  "· ↑/↓ 보낸 말 다시 쓰기 · Esc 입력 지우기 · 목록 번호(1.) 누르면 '1번' 입력"]
        return "\n".join(lines)

    @staticmethod
    def help_buttons(skip=None):
        """맡은 일마다 '…도움말' 단추 [(아이콘 이름, 보낼 말)]."""
        from petbody import ROLE_LOOK
        return [(f"{ROLE_LOOK.get(r, ('', ''))[0]} {label}".strip(), f"{label} 도움말")
                for r, (label, _, _) in ROLES.items() if r != skip]

    def help_topic(self, text):
        """'할 일 도움말', '타이머 어떻게 써?' -> 담당 (없으면 None)."""
        t = re.sub(r"도움말|도와줘|사용법|어떻게\s*(?:써|사용)\S*|뭘? ?할 수 있\S*", " ", text)
        if not t.strip():
            return None
        for r, (label, _, _) in ROLES.items():
            if label in t:
                return r
        if re.search(r"날씨", t):
            return "news"
        if re.search(r"타이머|라면", t):
            return "pomo"
        if re.search(r"물|스트레칭", t):
            return "health"
        if re.search(r"bash|배시", t, re.I):
            return "run"
        return detect(t)

    def briefing(self):
        app = self.app
        parts = []
        todos = app.todos.pending_sorted()
        parts.append(f"할 일 {len(todos)}개" + (f" (먼저: {', '.join(i['text'] for i in todos[:3])})" if todos else ""))
        rem = [r for r in self.reminders() if today_str(r["at"]) == today_str()]
        parts.append("오늘 알림 " + (", ".join(f"{fmt_when(r['at'])} {r['text']}" for r in rem[:3]) if rem else "없음"))
        left = [b for b in self.blocks() if not b.get("ended")]
        parts.append("일정 " + (", ".join(f"{b['start']} {b['text']}" for b in left[:3]) if left else "없음"))
        parts.append(f"남은 습관 {len(app.habits.undone_today())}개")
        parts.append("뽀모도로 " + app.pomo_status())
        return "오늘 브리핑이에요.\n" + "\n".join("· " + p for p in parts)

    def ask(self, question, action):
        self.pending = action
        return question + " (네 / 아니요)"

    def choose(self, role, text, items, key, noun):
        """번호(마지막 목록) 또는 글로 하나 고름. 반환: (고른 것 또는 None, 못 골랐을 때 할 말)"""
        n = number(text)
        if n is not None:
            shown = self.last.get(role) or items
            it = shown[n - 1] if 1 <= n <= len(shown) else None
            if it is not None and any(x is it for x in items):
                return it, None
            return None, f"{n}번이 없어요. '{ROLES[role][0]} 목록'으로 번호를 확인해 주세요."
        q = target(text, noun).casefold()
        if not q:
            return None, f"어떤 걸 말하는지 번호나 이름으로 알려 주세요. ('{ROLES[role][0]} 목록'을 보면 번호가 있어요)"
        exact = [i for i in items if key(i).casefold() == q]
        hits = exact or [i for i in items if q in key(i).casefold()]
        if len(hits) == 1:
            return hits[0], None
        if not hits:
            return None, f"'{q}'을(를) 찾지 못했어요."
        self.last[role] = hits
        return None, "여러 개가 있어요. 번호로 말해 주세요.\n" + self.numbered(hits, key)

    @staticmethod
    def numbered(items, label, limit=10):
        out = [f"{i}. {label(x)}" for i, x in enumerate(items[:limit], 1)]
        if len(items) > limit:
            out.append(f"… 외 {len(items) - limit}개")
        return "\n".join(out)

    def unknown(self, role):
        return f"{ROLES[role][0]} 담당으로서 잘 못 알아들었어요. '도움말'이라고 해 보세요."

    @staticmethod
    def short(s, n=30):
        s = " ".join(s.split())
        return s if len(s) <= n else s[:n - 1] + "…"

    # ----- 할 일
    def do_todo(self, text, plain):
        app, noun = self.app, NOUNS["todo"]
        items = app.todos.sorted_items()

        def label(i):
            due = prod.due_label(i.get("due"))[0]
            return ("✓ " if i["done"] else "") + i["text"] + (f" ({due})" if due else "")
        if re.match(r"\s*(?:" + noun + r")[가-힣\s]{0,8}?[:：]", text, re.I):
            return self.todo_add(content(text, noun))
        if command(OPEN, text):
            app.open_window("todo")
            return "할 일 창을 열었어요."
        if command(DEL, text):
            it, why = self.choose("todo", text, items, lambda i: i["text"], noun)
            if not it:
                return why

            def remove():
                app.todo_delete(it["id"])
                return f"'{it['text']}'을(를) 지웠어요. ('되돌려줘'라고 하면 다시 살려요)"
            return self.ask(f"할 일 '{it['text']}'을(를) 지울까요?", remove)
        if not is_add(text) and re.search(r"마감", text) and number(text) is not None:
            it, why = self.choose("todo", text, items, lambda i: i["text"], noun)
            if not it:
                return why
            day, _ = cut(DAY, text)
            if not day or not parse_due(day):
                return "마감일을 말해 주세요. 예: 2번 마감 금요일"
            app.todo_set_due(it["id"], day)
            return f"'{it['text']}' 마감을 {it['due']}({prod.due_label(it['due'])[0]})로 정했어요."
        if is_add(text):
            return self.todo_add(content(text, noun))
        if re.search(r"집중", text):
            it, why = self.choose("todo", text, app.todos.pending_sorted(), lambda i: i["text"], noun)
            if not it:
                return why
            if not app.pets:
                return "집중 타이머를 들 친구가 없어요."
            app.todo_focus(it["id"])
            return f"'{it['text']}'에 집중을 시작했어요. {app.pomo_status()}"
        if command(DONE, text) and not re.search(r"목록|몇", text):
            it, why = self.choose("todo", text, app.todos.pending_sorted(), lambda i: i["text"], noun)
            if not it:
                return why
            app.todo_set_done(it["id"], True)
            return f"'{it['text']}' 완료! 남은 할 일은 {len(app.todos.pending())}개예요."
        if not plain or LIST.search(text):
            left = app.todos.pending_sorted()
            self.last["todo"] = left[:10]
            return (f"남은 할 일 {len(left)}개예요.\n" + self.numbered(left, label)) if left else "남은 할 일이 없어요!"
        return self.ask(f"'{self.short(text)}'을(를) 할 일에 추가할까요?", lambda: self.todo_add(text))

    def todo_add(self, body):
        m = re.search(r"(?:^|\s)(" + DAY + r")\s*까지(?=\s|$)", body)
        due = m.group(1) if m and parse_due(m.group(1)) else None
        if due:
            body = " ".join((body[:m.start()] + " " + body[m.end():]).split())
        if not body:
            return "무엇을 추가할까요? 예: 할 일 추가: 우유 사기"
        if len(body) > 120:
            return f"할 일은 120자까지예요. (지금 {len(body)}자) 긴 내용은 메모에 적어 주세요."
        self.app.todo_add(body)
        it = self.app.todos.items[-1]
        self.last_made = ("todo", it)
        if due:
            self.app.todo_set_due(it["id"], due)
        return f"할 일에 '{it['text']}'을(를) 추가했어요." + (f" 마감: {it['due']}" if due else "")

    # ----- 메모
    def do_memo(self, text, plain):
        app, noun = self.app, NOUNS["memo"]
        items = app.memos.items
        if re.match(r"\s*메모[가-힣\s]{0,8}?[:：]", text):
            return self.memo_add(content(text, noun))
        if command(OPEN, text):
            app.open_window("memos")
            return "메모 목록을 열었어요."
        if command(FIND, text):
            q = re.sub(r"(?:메모(?:에서|를|을)?|찾아\S*|찾기|검색\S*|줘|주세요|해)(?=\s|$)", " ", text)
            q = " ".join(q.split())
            if not q:
                return "무엇을 찾을까요? 예: 메모 찾기 회의"
            hits = [m for _, m in app.memos.search(q)]
            self.last["memo"] = hits[:10]
            return (f"'{q}' 메모 {len(hits)}개예요.\n" + self.numbered(hits, lambda m: self.short(m["text"], 60))
                    if hits else f"'{q}'이(가) 들어 있는 메모가 없어요.")
        if command(DEL, text):
            it, why = self.choose("memo", text, items, lambda m: m["text"], noun)
            if not it:
                return why

            def remove():
                i = app.memos.index(it)
                if i < 0:
                    return "이미 지워진 메모예요."
                app.memo_delete(i)
                return "메모를 지웠어요. ('되돌려줘'라고 하면 다시 살려요)"
            return self.ask(f"메모 '{self.short(it['text'])}'을(를) 지울까요?", remove)
        if re.search(r"고정", text) and not is_add(text):
            it, why = self.choose("memo", text, items, lambda m: m["text"], noun + r"|고정\S*|풀어\S*|해제\S*")
            if not it:
                return why
            want = not re.search(r"풀어|해제|빼", text)
            if bool(it.get("pinned")) != want:
                app.memos.toggle_pin(it)
                app.after_memo_change()
            return f"메모 '{self.short(it['text'])}'을(를) " + ("맨 위에 고정했어요." if want else "고정에서 풀었어요.")
        n = number(text)
        if n is not None and LIST.search(text):
            it, why = self.choose("memo", text, items, lambda m: m["text"], noun)
            return it["text"] if it else why
        if is_add(text):
            body = re.sub(r"(?:이?라?고\s*)?메모\s*(?:좀\s*)?(?:해|남겨)\s*(?:줘|주세요|둬)?(?:요)?[.!~]*\s*$", "", text)
            return self.memo_add(content(body, noun))
        if LIST.search(text) or re.fullmatch(r"메모", text):
            self.last["memo"] = items[:10]
            return (f"메모 {len(items)}개 중 최근 것이에요.\n"
                    + self.numbered(items[:10], lambda m: self.short(m["text"], 60))) if items else "메모가 없어요."
        body = content(text, noun)
        return self.ask(f"'{self.short(body)}'을(를) 메모할까요?", lambda: self.memo_add(body))

    def memo_add(self, body):
        if not body:
            return "무엇을 메모할까요? 예: 메모: 회의실은 3층"
        if len(body) > self.app.memos.MAX_LEN:
            return f"메모는 {self.app.memos.MAX_LEN}자까지 적을 수 있어요. (지금 {len(body)}자)"
        self.app.memo_add(body)
        if self.app.memos.items:
            self.last_made = ("memo", self.app.memos.items[0])
        return f"메모했어요: {self.short(body, 60)}"

    # ----- 알림
    def reminders(self):
        return sorted(self.app.reminders, key=lambda r: r["at"])

    @staticmethod
    def reminder_label(r):
        rep = prod.repeat_label(r["repeat"])
        return f"{fmt_when(r['at'])} {r['text']}" + (f" ({rep})" if rep else "")

    def do_reminder(self, text, plain):
        app, noun = self.app, NOUNS["reminder"]
        if command(DEL, text):
            at, _, rest, _ = find_time(text)
            same = [r for r in self.reminders() if at and abs(r["at"] - at) < 60]
            if same and not target(rest, noun):      # '내일 15시 알림 취소해줘': 시각으로 고름
                if len(same) > 1:
                    self.last["reminder"] = same
                    return "여러 개가 있어요. 번호로 말해 주세요.\n" + self.numbered(same, self.reminder_label)
                it, why = same[0], None
            else:
                it, why = self.choose("reminder", text, self.reminders(), lambda r: r["text"], noun)
            if not it:
                return why

            def remove():
                app.delete_reminder(it["id"])
                return "알림을 지웠어요. ('되돌려줘'라고 하면 다시 살려요)"
            return self.ask(f"알림 '{self.reminder_label(it)}'을(를) 지울까요?", remove)
        at, rep, rest, problem = find_time(text)
        if problem:
            return problem
        if at:
            body = self.reminder_text(rest)
            app.add_reminder(at, body, rep)
            self.last_made = ("reminder", app.reminders[-1])
            label = prod.repeat_label(rep)
            return f"{fmt_when(at)}에 '{body}' 알려 드릴게요." + (f" ({label})" if label else "")
        if command(OPEN, text):
            app.open_reminder_form()
            return "알림 추가 창을 열었어요."
        if ADD.search(text) or re.search(r"알려\s*(?:줘|주세요).*(?:라고|하고)|깨워", text):
            return "언제 알려 드릴까요? 예: 오후 3시에 회의 알려줘, 30분 뒤에 빨래 알려줘"
        if LIST.search(text) or not plain:
            items = self.reminders()
            self.last["reminder"] = items[:10]
            return (f"알림 {len(items)}개예요.\n" + self.numbered(items, self.reminder_label)) if items else "예약된 알림이 없어요."
        return "언제 알려 드릴까요? 예: 3시에 " + self.short(text, 20) + " 알려줘"

    @staticmethod
    def reminder_text(s):
        m = re.search(r"[\"'“‘](.+?)[\"'”’]", s)
        if m:
            return m.group(1).strip()[:200]
        s = re.sub(r"^\s*(?:알림|리마인더)(?:을|를)?\s*(?:추가|등록)?\s*[:：]?\s*", "", s)
        s = re.sub(r"\s*(?:알림|리마인더)?(?:을|를)?\s*(?:좀\s*|꼭\s*)?(?:알려\s*(?:줘|주세요|줄래|달라)\S*|알려|"
                   r"(?:추가|등록|설정|예약)\s*(?:해)?\s*(?:줘|주세요)?|깨워\s*(?:줘|주세요)?|맞춰\s*(?:줘|주세요)?|"
                   r"울려\s*(?:줘|주세요)?)?(?:요)?[.!~?]*\s*$", "", s)
        s = re.sub(r"(?:달라고|이라고|라고|다고)$", "", s.strip())
        return s.strip()[:200] or "알림"

    # ----- 뽀모도로
    def do_pomo(self, text, plain):
        app = self.app
        running = app.pomo_phase is not None
        if re.search(r"건너|스킵|skip", text, re.I):
            if not running:
                return "지금은 타이머가 돌고 있지 않아요."
            app.pomo_skip()
            return "이번 단계를 건너뛰었어요. " + app.pomo_status()
        if re.search(r"일시\s?정지|잠깐|잠시|멈춰", text):
            if not running:
                return "지금은 타이머가 돌고 있지 않아요."
            if app.pomo_paused is None:
                app.pomo_toggle_pause()
            return app.pomo_status()
        if re.search(r"중지|그만|종료|꺼|취소|끝내", text):
            if not running:
                return "지금은 타이머가 돌고 있지 않아요."
            app.pomo_stop()
            return "타이머를 중지했어요."
        if re.search(r"계속|재개|다시", text) and running:
            if app.pomo_paused is not None:
                app.pomo_toggle_pause()
            return app.pomo_status()
        if re.search(r"시작|하자|켜|할래|해\s?줘|돌려", text) and not re.search(r"언제|얼마", text):
            phase = "break" if re.search(r"휴식|쉬", text) else "focus"
            if running and (app.pomo_phase == phase or app.pomo_paused is not None):
                if app.pomo_paused is not None:
                    return "일시정지 중이에요. '계속'이나 '중지'라고 말해 주세요. " + app.pomo_status()
                return "이미 하고 있어요. " + app.pomo_status()
            if not app.pets:
                return "타이머를 들 친구가 없어요."
            app.pomo_start(phase=phase)
            m = re.search(r"(\d+)\s*분", text)
            mins = app.pomo_minutes(phase)
            note = f" ({m.group(1)}분이 아니라 설정된 {mins}분이에요. 시간은 생산성 설정에서 바꿔요)" \
                if m and int(m.group(1)) != mins else ""
            return f"{mins}분 {app.POMO_LABEL[phase]} 시작!" + note
        if LIST.search(text) or not plain or re.search(r"얼마|상태", text):
            return app.pomo_status()
        return self.unknown("pomo")

    # ----- 오늘 일정
    def blocks(self):
        return self.app.journal.day().setdefault("blocks", [])

    @staticmethod
    def block_label(b):
        return f"{b['start']}~{ex.min_to_hm(ex.hm_to_min(b['start']) + b['minutes'])} {b['text']}"

    def do_timebox(self, text, plain):
        app, noun = self.app, NOUNS["timebox"]
        blocks = self.blocks()
        if command(OPEN, text):
            app.open_window("timebox")
            return "오늘 일정 창을 열었어요."
        if command(DEL, text):
            it, why = self.choose("timebox", text, blocks, lambda b: b["text"], noun)
            if not it:
                return why

            def remove():
                now = self.blocks()
                i = next((i for i, b in enumerate(now) if b is it), -1)
                if i < 0:
                    return "이미 없는 일정이에요."
                del now[i]
                self.save_blocks()
                return "일정을 지웠어요."
            return self.ask(f"일정 '{self.block_label(it)}'을(를) 지울까요?", remove)
        day, _ = cut(DAY, text)
        if day and day != "오늘":
            return "저는 오늘 일정만 관리해요. 다른 날은 알림으로 부탁해 주세요. 예: 내일 3시에 회의 알려줘"
        clock, rest = cut(CLOCK, text)
        if clock and not re.search(r"목록|보여|뭐", text):
            return self.add_block(clock, rest)
        if ADD.search(text):
            return "몇 시 일정인가요? 예: 15시에 회의 1시간 일정 추가"
        if LIST.search(text) or not plain:
            self.last["timebox"] = list(blocks[:10])
            return ("오늘 일정이에요.\n" + self.numbered(blocks, self.block_label)) if blocks else "오늘 일정이 없어요."
        return "몇 시 일정인가요? 예: 15시에 " + self.short(text, 20)

    def add_block(self, clock, rest):
        # 오늘 안의 시각으로: 자정 기준으로 풀면 '3시'는 15시, '9시'는 9시
        lt = time.localtime()
        base = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
        at = parse_when(clock, base - 1)
        if not at:
            return f"'{clock}'을(를) 시각으로 알아듣지 못했어요. 예: 15시, 오후 3시 30분"
        t = time.localtime(at)
        start = t.tm_hour * 60 + t.tm_min
        if not ex.TimeboxWindow.START <= start < ex.TimeboxWindow.END:
            return f"오늘 일정은 {ex.min_to_hm(ex.TimeboxWindow.START)}~{ex.min_to_hm(ex.TimeboxWindow.END)} 사이에만 넣을 수 있어요."
        minutes = 60
        m = re.search(r"(?<!\d)(?:(\d{1,2})\s*시간(?:\s*(반)|\s*(\d{1,2})\s*분)?|(\d{1,3})\s*분)(?:\s*(?:동안|짜리|간))?", rest)
        if m:
            minutes = int(m.group(1) or 0) * 60 + (30 if m.group(2) else 0) + int(m.group(3) or m.group(4) or 0)
            rest = rest[:m.start()] + " " + rest[m.end():]
        if not 5 <= minutes <= 8 * 60 or start + minutes > 24 * 60:
            return "일정 길이는 5분에서 8시간 사이로, 자정을 넘지 않게 말해 주세요."
        rest = " ".join(re.sub(r"(?:^|\s)오늘(?=\s|$)", " ", rest).split())
        body = content(rest, NOUNS["timebox"])
        body = re.sub(r"\s*(?:" + NOUNS["timebox"] + r")(?:을|를|으로|에)?$", "", body).strip()[:60]
        if not body:
            return "무슨 일정인지도 말해 주세요. 예: 15시에 회의 1시간 일정 추가"
        block = {"start": ex.min_to_hm(start), "minutes": minutes, "text": body, "todo": None,
                 "fired": False, "ended": False}
        clash = [b for b in self.blocks() if ex.hm_to_min(b["start"]) < start + minutes
                 and start < ex.hm_to_min(b["start"]) + b["minutes"]]
        self.blocks().append(block)
        self.blocks().sort(key=lambda b: b["start"])
        self.save_blocks()
        note = f"\n'{self.block_label(clash[0])}'와(과) 시간이 겹쳐요." if clash else ""
        if at + minutes * 60 <= time.time():
            note += "\n이미 지난 시각이에요."
        return f"오늘 일정에 '{self.block_label(block)}'을(를) 넣었어요." + note

    def save_blocks(self):
        app = self.app
        app.journal.save()
        app.after_timebox_change()
        w = app.ui_windows.get("timebox")
        if w and w.alive():
            w.refresh()

    # ----- 습관
    def do_habit(self, text, plain):
        app, noun = self.app, NOUNS["habit"]
        items = app.habits.items

        def label(i):
            s = app.habits.streak(i)
            return ("✓ " if app.habits.done_today(i) else "□ ") + i["name"] + (f" (연속 {s}일)" if s > 1 else "")
        if re.match(r"\s*습관[가-힣\s]{0,8}?[:：]", text):
            return self.habit_add(content(text, noun))
        if command(OPEN, text):
            app.open_window("habits")
            return "습관 창을 열었어요."
        if command(DEL, text):
            it, why = self.choose("habit", text, items, lambda i: i["name"], noun)
            if not it:
                return why

            def remove():
                app.habits.delete(it["id"])
                self.refresh_habits()
                return "습관을 지웠어요."
            return self.ask(f"습관 '{it['name']}'과(와) 그동안의 기록을 지울까요?", remove)
        if is_add(text):
            return self.habit_add(content(text, noun))
        if command(DONE, text):
            it, why = self.choose("habit", text, items, lambda i: i["name"], noun)
            if not it:
                return why
            if app.habits.done_today(it):
                return f"'{it['name']}'은(는) 오늘 이미 했어요!"
            app.habit_toggle(it["id"])
            return f"'{it['name']}' 완료! 연속 {app.habits.streak(it)}일이에요."
        if LIST.search(text) or not plain:
            self.last["habit"] = list(items[:10])
            return ("오늘 습관이에요.\n" + self.numbered(items, label)) if items else "아직 습관이 없어요. 예: 습관 추가: 물 마시기"
        return self.ask(f"'{self.short(text)}'을(를) 습관에 추가할까요?", lambda: self.habit_add(text))

    def habit_add(self, body):
        if not body:
            return "어떤 습관을 추가할까요? 예: 습관 추가: 물 마시기"
        if len(body) > 40:
            return f"습관 이름은 40자까지예요. (지금 {len(body)}자)"
        self.app.habits.add(body)
        self.refresh_habits()
        return f"습관에 '{body}'을(를) 추가했어요."

    def refresh_habits(self):
        self.app.tray.update_menu()
        w = self.app.ui_windows.get("habits")
        if w and w.alive():
            w.refresh()

    # ----- 통계
    def do_stats(self, text, plain):
        app = self.app
        if command(OPEN, text):
            app.open_window("stats")
            return "통계 창을 열었어요."
        if re.search(r"이번\s?주|주간|일주일", text):
            days = [d for _, _, d in app.stats.week_days()]
            pomo, focus = sum(d["pomo"] for d in days), sum(d["focus_min"] for d in days)
            return (f"이번 주 뽀모도로 {pomo}개, 집중 {prod.fmt_minutes(focus)}, "
                    f"할 일 {sum(d['todos_done'] for d in days)}개를 끝냈어요.")
        if re.search(r"연속", text):
            n = app.stats.streak(app.settings["goal_pomos"], app.settings["workday_weekdays"])
            return f"하루 목표를 {n}일 연속 달성했어요."
        if LIST.search(text) or not plain or re.search(r"오늘|통계|얼마", text):
            goal = app.settings["goal_pomos"]
            return app.stats.summary() + (f" 하루 목표는 {goal}개예요." if goal else "")
        return self.unknown("stats")

    # ----- 프로그램 실행
    def do_run(self, text, plain):
        app, store = self.app, self.app.programs
        items, noun = store.items, NOUNS["run"]
        m = re.match(r"\s*(쉘|셸|파워\s*쉘|파워\s*셸|powershell|cmd)\s*(?:명령\s*)?(?:추가|등록)(?:\s*[:：]\s*|\s+|$)(.*)",
                     text, re.S | re.I)
        if m:
            return self.shell_add(m.group(1), m.group(2).strip())
        m = re.match(r"\s*(?:프로그램|실행)(?:을|를|에)?\s*(?:추가|등록|저장)(?:\s*[:：]\s*|\s+|$)(.*)", text, re.S)
        if m:
            body = re.sub(r"^(?:해|해줘|해주세요|할래|하기|하자|줘)[.!~?]*$", "", m.group(1).strip())
            return self.program_add(body)
        if is_add(text):
            return self.program_add("")
        # ----- 기본 프로그램
        if re.search(r"기본", text):
            d = store.default()
            if re.search(r"해제|없애|빼|취소|지워|안\s*써", text):
                store.set_default(None)
                app.after_program_change()
                return "기본 프로그램을 없앴어요." if d else "기본 프로그램이 원래 없어요."
            if re.search(r"기본\s*(?:으로|프로그램으로|지정|설정|정해|바꿔)", text):
                it, why = self.choose("run", text, items, lambda i: i["name"],
                                      noun + r"|기본\S*|지정\S*|설정\S*|정해\S*|바꿔\S*|으로|해\s*줘|해줘")
                if not it:
                    return why
                store.set_default(it["id"])
                app.after_program_change()
                return (f"'{it['name']}'을(를) 기본 프로그램으로 정했어요. "
                        "실행 담당을 오른쪽 클릭하거나 '실행'이라고 한 뒤 '네'라고 하면 바로 켜져요.")
            if command(RUN, text):
                if not d:
                    return "기본 프로그램이 없어요. '1번 기본으로'처럼 정해 주세요."
                return app.run_program(d) or f"기본 프로그램 '{d['name']}'을(를) 실행했어요!"
            return (f"기본 프로그램은 '{d['name']}'이에요. 실행 담당을 오른쪽 클릭하면 바로 켜져요." if d
                    else "기본 프로그램이 없어요. '1번 기본으로'처럼 정해 주세요.")
        # ----- '실행'만: 번호를 물어봄 / 번호만: 방금 보여 준 목록에서
        if re.fullmatch(r"\s*(?:프로그램\s*)?(?:실행|켜|열어)(?:해|해\s*줘|해주세요|줘|좀|하기|할래|볼까)?[.!~?]*\s*", text):
            if not items:
                return "아직 등록한 프로그램이 없어요. '프로그램 등록'이라고 하면 등록 창을 열게요."
            self.last["run"] = list(items[:10])
            listing = self.numbered(items, lambda i: i["name"] + ("  ★기본" if i.get("default") else ""))
            d = store.default()
            if d:
                return self.ask(f"어떤 걸 실행할까요? 번호를 말해 주세요.\n{listing}\n"
                                f"('네'라고 하면 기본 프로그램 '{d['name']}'을(를) 켜요)",
                                lambda: app.run_program(d) or f"'{d['name']}'을(를) 실행했어요!")
            return f"어떤 걸 실행할까요? 번호를 말해 주세요.\n{listing}"
        if re.fullmatch(r"\s*\d{1,2}\s*(?:번)?(?:\s*(?:실행|켜|요))?[.!~?]*\s*", text) and self.last.get("run"):
            it, why = self.choose("run", text, items, lambda i: i["name"], noun)
            return why if not it else app.run_program(it) or f"'{it['name']}'을(를) 실행했어요!"
        if command(DEL, text):
            it, why = self.choose("run", text, items, lambda i: i["name"], noun)
            if not it:
                return why

            def remove():
                if not store.get(it["id"]):
                    return "이미 지워진 프로그램이에요."
                store.delete(it["id"])
                app.after_program_change()
                return f"'{it['name']}' 등록을 지웠어요. 프로그램 자체는 그대로예요."
            return self.ask(f"'{it['name']}' 등록을 지울까요?", remove)
        named = store.find_names(text)
        wants = command(RUN, text)
        if named and (wants or any(i["name"].casefold() == text.casefold() for i in named)):
            return "\n".join(app.run_program(i) or f"'{i['name']}'을(를) 실행했어요!" for i in named)
        if number(text) is not None and wants:
            it, why = self.choose("run", text, items, lambda i: i["name"], noun)
            return why if not it else app.run_program(it) or f"'{it['name']}'을(를) 실행했어요!"
        if re.search(r"창|편집|수정", text) and not re.search(r"목록", text):
            app.open_window("programs")
            return "프로그램 등록 창을 열었어요."
        if not wants and (not plain or LIST.search(text)):
            self.last["run"] = list(items[:10])
            return (f"등록한 프로그램 {len(items)}개예요.\n" + self.numbered(items, lambda i: i["name"] + ("  ★기본" if i.get("default") else ""))) if items \
                else "아직 등록한 프로그램이 없어요. '프로그램 등록'이라고 해 보세요."
        if wants:
            q = RUN.sub(" ", text)
            q = " ".join(re.sub(r"(?:프로그램)(?:을|를|좀)?(?=\s|$)", " ", q).split())
            q = re.sub(r"(?<=\S\S)(?:을|를)$", "", q).strip().casefold()
            if not q:
                return "어떤 프로그램을 실행할까요? '프로그램 목록'으로 볼 수 있어요."
            hits = [i for i in items if q in i["name"].casefold()]
            if len(hits) == 1:
                return app.run_program(hits[0]) or f"'{hits[0]['name']}'을(를) 실행했어요!"
            if hits:
                self.last["run"] = hits[:10]
                return "여러 개가 있어요. 번호로 말해 주세요.\n" + self.numbered(hits, lambda i: i["name"])
            return f"'{q}'은(는) 등록되지 않은 프로그램이에요. '프로그램 등록'이라고 하면 등록 창을 열게요."
        return self.unknown("run")

    def shell_add(self, word, body):
        """'쉘 등록: 이름 = 명령' (새 창에서 실행). 비었으면 쉘 명령 등록 창."""
        app = self.app
        kind = "powershell" if re.search(r"파워|power", word, re.I) else "cmd" if word.lower() == "cmd" else "bash"
        body = re.sub(r"^(?:해|해줘|해주세요|할래|하기|줘)[.!~?]*$", "", body)
        if not body:
            app.open_window("programs").open_form(kind="shell")
            return "쉘 명령 등록 창을 열었어요. 명령과 셸을 골라 저장해 주세요."
        name, sep, cmd = body.partition("=")
        if not sep:
            return "'이름 = 명령'으로 적어 주세요. 예: 쉘 등록: 업데이트 = git pull"
        name, cmd = name.strip(), cmd.strip()
        why = app.programs.shell_problem(name, cmd)
        if why:
            return why
        app.programs.add_shell(name, cmd, kind)
        app.after_program_change()
        return (f"'{name}'을(를) {shell.SHELLS[kind]} 명령으로 등록했어요. '{name} 실행'이라고 말해 주세요.\n"
                "작업 폴더나 '결과를 대화 창에'는 프로그램 등록 창의 '수정'에서 바꿔요.")

    def program_add(self, body):
        """'이름 = 위치' 또는 위치만. 비었으면 등록 창을 엶."""
        app = self.app
        if not body:
            app.open_window("programs")
            return "프로그램 등록 창을 열었어요. '+ 프로그램 등록'을 눌러 주세요."
        name, sep, path = body.partition("=")
        if not sep:
            name, path = "", body
        path = path.strip().strip('"').strip()
        name = name.strip() or path.replace("/", "\\").rsplit("\\", 1)[-1].rsplit(".", 1)[0]
        why = app.programs.problem(name, path)
        if why:
            return why + " 예: 프로그램 추가: 메모장 = C:\\Windows\\notepad.exe"
        app.programs.add(name, path)
        app.after_program_change()
        return f"'{name}'을(를) 등록했어요. '{name} 실행'이라고 말해 주세요."

    # ----- 인터넷 (net.py): 시켰을 때만
    NET_OFF = "인터넷 기능이 꺼져 있어요. 트레이 '설정 > 인터넷 기능'에서 켜 주세요."

    def net_stop(self, text):
        if re.search(r"(?:중지|그만|멈춰|취소)" + TAIL, text) and not re.search(r"[:：]", text):
            return "멈출게요." if self.app.stop_net() else "지금 하고 있는 일이 없어요."
        return None

    def do_search(self, text, plain):
        m = re.match(r"\s*(?:구글|인터넷|웹)?\s*(?:검색)?\s*[:：]\s*(.*)", text, re.S)
        if m:
            q = m.group(1).strip()
        else:
            q = re.sub(r"(?:구글|인터넷|웹)(?:에서|으로|로|에)?(?=\s|$|검색)", " ", text)
            q = re.sub(r"(?:^|\s)(?:검색|찾아)" + TAIL, " ", q)
            q = " ".join(q.split())
            q = re.sub(r"(?<=\S\S)(?:을|를)$", "", q)
        if not q:
            return "무엇을 검색할까요? 예: 구글: 제주도 맛집"
        if plain:
            return self.ask(f"구글에서 '{self.short(q)}'을(를) 검색할까요?", lambda: self.google(q))
        return self.google(q)

    def google(self, q):
        if not self.app.settings["net_on"]:
            return self.NET_OFF
        if len(q) > 300:
            return "검색어는 300자까지예요."
        return (f"구글에서 '{self.short(q, 50)}'을(를) 검색해 브라우저로 열었어요." if net.open_url(net.search_url(q))
                else "브라우저를 열지 못했어요.")

    def do_crawl(self, text, plain):
        app = self.app
        m = URL.search(text)
        if not m:
            stop = self.net_stop(text)
            if stop:
                return stop
            if re.search(r"폴더|저장", text):
                return "크롤링한 글을 모은 폴더를 열었어요." if app.open_crawl_folder() else "아직 크롤링한 것이 없어요."
            return "어떤 페이지를 모을까요? 예: 크롤링: https://example.com 5페이지"
        if not app.settings["net_on"]:
            return self.NET_OFF
        url = re.sub(r"(?<=[\x21-\x7e])(?:을|를|에서|의|로)$", "", m.group(0)).rstrip(".,;'\"”’)")
        if not re.match(r"https?://", url, re.I):
            url = "https://" + url
        rest = text[:m.start()] + " " + text[m.end():]
        n = re.search(r"(\d+)\s*(?:페이지|쪽|장)", rest)
        pages = int(n.group(1)) if n else 1
        if not 1 <= pages <= net.MAX_PAGES:
            return f"한 번에 1~{net.MAX_PAGES}페이지까지 모을 수 있어요."
        try:
            net.safe_url(url)
        except net.NetError as e:
            return str(e)

        def finish(result, why):
            if why:
                return f"{url}\n{why}"
            found, skipped = result
            if not found:
                return f"{url}\n모은 글이 없어요." + (f" ({skipped[0]})" if skipped else "")
            path = net.save_crawl(found)
            p = found[0]
            head = f"'{p['title']}' 등 {len(found)}페이지를 모았어요." if len(found) > 1 else f"'{p['title']}'을 모았어요."
            body = p["text"][:600] + ("…" if len(p["text"]) > 600 else "")
            return (f"{head} 글 {sum(len(x['text']) for x in found):,}자, 링크 {len(p['links'])}개\n\n{body}\n\n저장: {path}"
                    + (f"\n건너뜀 {len(skipped)}개: {skipped[0]}" if skipped else ""))
        return app.start_net("크롤링", lambda stop: net.crawl(url, pages, stop), finish, self.pet, self.worker,
                             f"{url} 모으는 중이에요…" + (f" (최대 {pages}페이지, '크롤링 중지'로 멈춤)" if pages > 1 else ""))

    def do_news(self, text, plain):
        app = self.app
        colon = re.match(r"\s*뉴스\s*[:：]\s*(.*)", text, re.S)
        n = None if colon else number(text)
        if n is not None and (re.search(r"열|보여|읽|자세", text) or re.fullmatch(r"(?:뉴스\s*)?\d+\s*번", text.strip())):
            shown = self.last.get("news") or []
            if not 1 <= n <= len(shown):
                return f"{n}번 뉴스가 없어요. 먼저 '오늘 뉴스'라고 해 보세요."
            if not app.settings["net_on"]:
                return self.NET_OFF
            return f"'{self.short(shown[n - 1]['title'], 50)}' 기사를 브라우저로 열었어요." \
                if net.open_url(shown[n - 1]["url"]) else "브라우저를 열지 못했어요."
        if not colon:
            stop = self.net_stop(text)
            if stop:
                return stop
        if plain and not re.search(r"오늘|최신|알려|보여|검색|찾", text):
            return self.unknown("news")
        if not app.settings["net_on"]:
            return self.NET_OFF
        if colon:
            q = colon.group(1).strip()
        else:
            q = re.sub(r"(?:^|\s)(?:알려|보여|검색|찾아|읽어|가져|모아|들려|뭐|있어)" + TAIL, " ", text)
            q = re.sub(r"(?:뉴스|헤드라인)(?:를|을|는|은|좀|에서)?(?=\s|$|[?!.])|(?:^|\s)(?:오늘|최신|주요|지금|요즘|목록|좀)(?:의)?(?=\s|$)", " ", q)
            q = " ".join(q.split()).strip("?!. ")
        if len(q) > 100:
            return "뉴스 검색어는 100자까지예요."

        def finish(items, why):
            if why:
                return f"뉴스를 가져오지 못했어요. {why}"
            self.last["news"], self.recent = items, "news"
            if not items:
                return f"'{q}' 뉴스를 찾지 못했어요." if q else "뉴스를 찾지 못했어요."

            def label(i):
                tail = ", ".join(x for x in (i["source"], net.ago(i["when"])) if x)
                return i["title"] + (f" ({tail})" if tail else "")
            return (f"'{q}' 뉴스예요." if q else "주요 뉴스예요.") + " (구글 뉴스, '1번 열어줘'로 기사 보기)\n" + self.numbered(items, label)
        return app.start_net("뉴스", lambda stop: net.news(q), finish, self.pet, self.worker, "뉴스를 가져오는 중이에요…")

    # ----- 화면 캡처 (capture.py)
    def do_capture(self, text, plain):
        app = self.app
        items = cap.captures()

        def label(p):
            return os.path.splitext(os.path.basename(p))[0]
        is_pdf = re.search(r"pdf", text, re.I)
        is_ocr = re.search(r"ocr|(?:텍스트|글자)\s*(?:추출|인식|뽑)", text, re.I)
        n = number(text)
        shown = [p for p in (self.last.get("capture") or items)]
        one = None
        if n is not None:
            one = shown[n - 1] if 1 <= n <= len(shown) and os.path.isfile(shown[n - 1]) else None
            if one is None:
                return f"{n}번 캡처가 없어요. '캡처 목록'으로 번호를 확인해 주세요."
        if command(DEL, text) and not is_pdf and not is_ocr:
            if one is None:
                return "몇 번 캡처를 지울까요? '캡처 목록'을 보면 번호가 있어요."

            def remove():
                ok = ex.to_recycle_bin([one])
                self.last.pop("capture", None)
                app.refresh_captures()
                return "캡처를 휴지통으로 보냈어요." if ok else "지우지 못했어요."
            return self.ask(f"캡처 '{label(one)}'을(를) 휴지통으로 보낼까요?", remove)
        if is_pdf or is_ocr:
            if not items:
                return "아직 캡처한 것이 없어요. 먼저 '캡처'라고 해 보세요."
            if is_pdf:
                every = re.search(r"모두|전부|전체|다\s", text)
                paths = [one] if one else (items[::-1] if every else items[:1])
                try:
                    out = cap.make_pdf(paths)
                except cap.CaptureError as e:
                    return str(e)
                return f"캡처 {len(paths)}장으로 PDF를 만들었어요.\n저장: {out}"
            path, pet, worker = one or items[0], self.pet, self.worker

            def done(result, why):
                body = why or (result if result else "글자를 찾지 못했어요.")
                head = "" if why else f"'{label(path)}'에서 뽑은 글자예요. 틀린 곳이 있을 수 있어요.\n\n" if result else ""
                app.chat_post(pet, worker, head + body, "텍스트 추출 " + ("실패했어" if why else "끝!"), "데스크톱 펫 - 텍스트 추출")
            return app.start_ocr(path, done)
        if re.search(r"폴더", text):
            return "캡처 폴더를 열었어요." if app.open_capture_folder() else "아직 캡처한 것이 없어요."
        if one and re.search(r"열|보여", text):
            return "캡처를 열었어요." if ex.launch(one) else "열지 못했어요."
        if re.search(r"목록|몇", text):
            self.last["capture"] = items[:10]
            return (f"캡처 {len(items)}장이에요.\n" + self.numbered(items, label)) if items else "아직 캡처한 것이 없어요."
        if re.search(r"창|열어", text):
            app.open_window("captures")
            return "캡처 창을 열었어요."
        if plain:
            return self.unknown("capture")
        full = bool(re.search(r"전체|전부|모든\s*화면", text))
        self.last.pop("capture", None)
        return app.start_capture(full=full, pet=self.pet, worker=self.worker)

    # ----- 명언·영어 회화·책 제목 (phrases.py)
    def do_phrase(self, text, plain):
        app, store = self.app, self.app.phrases
        kind = next((k for k, w in (("quote", "명언"), ("english", "영어"), ("book", "책")) if w in text), None)
        m = re.match(r"\s*(?:명언|영어(?:\s*(?:회화|문장|표현))?|책(?:\s*제목)?)(?:을|를|에)?\s*(?:추가|등록|저장)(?:\s*[:：]\s*|\s+|$)(.*)",
                     text, re.S) or re.match(r"\s*(?:명언|영어(?:\s*(?:회화|문장|표현))?|책(?:\s*제목)?)\s*[:：]\s*(.*)", text, re.S)
        if m and kind:
            kind = {"명": "quote", "영": "english", "책": "book"}[text.strip()[0]]
            body = re.sub(r"^(?:해|해줘|해주세요|하기|하자|줘)[.!~?]*$", "", m.group(1).strip())
            if not body:
                return self.phrase_window(kind)
            return self.phrase_add(kind, body)
        tail = re.match(r"(.+?)\s+(명언|영어|책)\s*(?:회화|문장|표현|제목)?\s*(?:에|으로|로)\s*(?:추가|등록|저장|넣어)" + TAIL, text, re.S)
        if tail:
            return self.phrase_add({"명언": "quote", "영어": "english", "책": "book"}[tail.group(2)], tail.group(1))
        if re.search(r"창|편집|등록|추가", text):
            return self.phrase_window(kind)

        def label(i):
            return i["text"] + (f" ({i['note']})" if i["note"] else "")
        n = number(text)
        if command(DEL, text) or n is not None:
            k, shown = self.last.get("phrase") or (None, [])
            if kind and kind != k:
                k, shown = kind, store.items[kind]
            if n is None or not k:
                return "몇 번인지 알려 주세요. 예: 명언 목록 → 2번 삭제"
            it = shown[n - 1] if 1 <= n <= len(shown) and store.index(k, shown[n - 1]) >= 0 else None
            if it is None:
                return f"{n}번이 없어요. '{ph.KINDS[k][0]} 목록'으로 번호를 확인해 주세요."
            if not command(DEL, text):
                return ph.show(k, it)

            def remove():
                if store.index(k, it) < 0:
                    return "이미 지워졌어요."
                store.delete(k, [it])
                app.refresh_phrases()
                return f"'{self.short(it['text'])}'을(를) 지웠어요."
            return self.ask(f"{ph.KINDS[k][0]} '{self.short(it['text'])}'을(를) 지울까요?", remove)
        if re.search(r"목록|몇\s*개", text):
            if not kind:
                return "어떤 목록을 볼까요? 명언 목록 / 영어 회화 목록 / 책 제목 목록"
            items = store.items[kind]
            self.last["phrase"] = (kind, items[:])
            return (f"{ph.KINDS[kind][0]} {len(items)}개예요.\n" + self.numbered(items, label, 20)) if items \
                else f"아직 등록한 것이 없어요. 예: {ph.KINDS[kind][0].split()[0]} 추가: ..."
        if plain and not kind and not re.search(r"보여|들려|랜덤|아무|하나|추천", text):
            return self.unknown("phrase")
        got = store.pick([kind] if kind else list(ph.KINDS))
        return ph.show(*got) if got else "아직 등록한 것이 없어요. 예: 명언 추가: 시작이 반이다 = 속담"

    def phrase_window(self, kind):
        w = self.app.open_window("phrases")
        if kind:
            w.kind.set(kind)
            w.change_kind()
        return "명언·영어·책 등록 창을 열었어요."

    def phrase_add(self, kind, body):
        text, note = ph.split_note(body)
        why = self.app.phrases.problem(kind, text, note)
        if why:
            return why
        self.app.phrases.add(kind, text, note)
        self.app.refresh_phrases()
        return f"{ph.KINDS[kind][0]}에 추가했어요: {ph.show(kind, {'text': ph.one_line(text), 'note': ph.one_line(note)})}"


# ---------------------------------------------------------------- 대화 창 --
class ChatWindow(Window):
    """펫을 왼쪽 클릭하면 열리는 대화 창 (펫마다 하나). 크기는 설정(chat_w, chat_h), 끌어서 바꾸면 기억."""
    title = "대화"
    auto_size = False
    centered = False                 # 펫이 있는 모니터의 가운데에 스스로 놓음 (place_centered)

    def __init__(self, app, pet):
        self.pet = pet
        self.hint_role = None
        super().__init__(app)
        self.place_centered()
        self.win.attributes("-topmost", True)        # 열릴 때만 맨 앞으로
        self.win.after(300, self.drop_topmost)
        self.entry.focus_set()

    def build(self):
        w = self.win
        w.minsize(320, 300)
        self.head = tk.Label(w, font=prod.BOLD, anchor="w", padx=12, pady=8)
        self.head.pack(fill="x")
        bar = tk.Frame(w, padx=12)
        bar.pack(side="bottom", fill="x", pady=(0, 12))
        self.entry = tk.Entry(bar, font=FONT)
        self.entry.pack(side="left", fill="x", expand=True, ipady=4)
        self.entry.bind("<Return>", lambda e: self.send())
        self.entry.bind("<Up>", lambda e: self.history_step(-1))
        self.entry.bind("<Down>", lambda e: self.history_step(1))
        self.entry.bind("<Escape>", lambda e: self.entry.delete(0, "end"))
        tk.Button(bar, text="보내기", font=FONT, command=self.send).pack(side="left", padx=(6, 0))
        self.hints = tk.Frame(w, padx=12, pady=6)
        self.hints.pack(side="bottom", fill="x")
        self.sugg = tk.Frame(w, padx=12)                # 못 알아들었을 때 '이걸 말한 건가요?' 단추
        self.sugg.pack(side="bottom", fill="x")
        self.sugg_shown = None
        box = tk.Frame(w, padx=12)
        box.pack(fill="both", expand=True)
        sb = tk.Scrollbar(box, orient="vertical")
        sb.pack(side="right", fill="y")
        self.log = tk.Text(box, font=FONT, width=42, height=15, wrap="word", state="disabled", bg="#fafafa",
                           relief="flat", padx=8, pady=8, spacing3=4, yscrollcommand=sb.set)
        self.log.pack(side="left", fill="both", expand=True)
        sb.config(command=self.log.yview)
        self.log.tag_configure("me", justify="right", foreground="#1a4f8a", lmargin1=60, lmargin2=60)
        self.log.tag_configure("pet", foreground="#222222", rmargin=40, lmargin2=10)
        self.log.tag_configure("name", foreground="#6d5ba8", font=SMALL)
        self.log.tag_configure("url", foreground="#1a5fb4", underline=True)
        self.log.tag_configure("cmd", foreground="#2e7d32", underline=True)
        if not self.pet.chat_log:
            self.pet.chat_log.append((self.pet.species, self.greeting()))
        self.refresh()

    def drop_topmost(self):
        if self.alive():
            self.win.attributes("-topmost", False)

    def greeting(self):
        if self.pet.role == SUPER:
            return f"{self.pet.hello} 슈퍼 비서예요. 무엇이든 시키면 담당 친구를 불러 처리할게요. ('도움말'로 자세히)"
        label, what, _ = ROLES[self.pet.role]
        return f"{self.pet.hello} {label} 담당이에요. {what} ('도움말'로 자세히)"

    def chat_size(self, area):
        s = self.app.settings
        l, t, r, b = area
        return min(s.get("chat_w", 800), r - l - 20), min(s.get("chat_h", 800), b - t - 20)

    def apply_chat_size(self):
        x, y = self.pet.center()
        w, h = self.chat_size(self.app.work_area(x, y))
        self.win.geometry(f"{w}x{h}")

    def on_resize(self, e):
        """사용자가 끌어서 크기를 바꾸면 잠깐 뒤에 설정으로 저장."""
        if e.widget is not self.win or not getattr(self, "placed", False):
            return
        if self.size_job:
            self.win.after_cancel(self.size_job)
        self.size_job = self.win.after(600, self.remember_size)

    def remember_size(self):
        self.size_job = None
        if not self.alive():
            return
        if time.monotonic() - getattr(self, "moved_at", -9) < 2:
            return                                     # 다른 모니터로 옮기느라 맞춰 줄인 크기는 기억하지 않음
        w, h = self.win.winfo_width(), self.win.winfo_height()
        s = self.app.settings
        if (w, h) != (s.get("chat_w"), s.get("chat_h")) and w >= 300 and h >= 280:
            s["chat_w"], s["chat_h"] = w, h
            self.app.save_settings()

    def place_centered(self):
        """펫이 있는 모니터의 가운데에 (설정한 크기로). 다른 대화 창이 열려 있으면 조금씩 비켜서."""
        self.win.update_idletasks()
        x, y = self.pet.center()
        l, t, r, b = self.app.work_area(x, y)
        w, h = self.chat_size((l, t, r, b))
        others = sum(1 for c in self.app.chats.values() if c is not self and c.alive())
        step = 30 * (others % 6)
        left = max(l, min((l + r - w) / 2 + step, r - w))
        top = max(t, min((t + b - h) / 2 + step, b - h))
        geo = f"{int(w)}x{int(h)}+{int(left)}+{int(top)}"
        self.win.geometry(geo)
        self.win.update_idletasks()
        self.win.after(1, lambda: self.alive() and self.win.geometry(geo))    # 창이 뜬 뒤 Windows 가 옮기지 않게
        self.size_job = None
        self.win.after(400, lambda: setattr(self, "placed", True))    # 처음 놓을 때는 기억하지 않음
        self.win.bind("<Configure>", self.on_resize, add="+")

    def refresh(self):
        """이름·담당·대화를 다시 그림."""
        if not self.alive():
            return
        p = self.pet
        from petbody import ROLE_LOOK
        icon = ROLE_LOOK.get(p.role, ("", ""))[0]
        who = f"{icon} {p.name} · {self.app.role_label(p)}".strip()
        self.win.title(who)
        self.head.config(text=who)
        if self.hint_role != p.role:
            self.hint_role = p.role
            for c in self.hints.winfo_children():
                c.destroy()
            hints = SUPER_HINTS if p.role == SUPER else ROLES[p.role][2]
            for i, h in enumerate(hints):   # 한 줄에 셋
                tk.Button(self.hints, text=h.strip(), font=SMALL, relief="groove",
                          command=lambda h=h: self.use_hint(h)).grid(row=i // 3, column=i % 3, sticky="ew",
                                                                     padx=(0, 4), pady=1)
            if p.role == SUPER:                               # 친구 보내기: 누르면 화면의 친구 목록
                mb = tk.Menubutton(self.hints, text="🐾 친구 보내기 ▾", font=SMALL, relief="groove", bg="#eef4ff")
                mb.menu = tk.Menu(mb, tearoff=0, postcommand=lambda mb=mb: self.fill_send_menu(mb.menu))
                mb["menu"] = mb.menu
                mb.grid(row=len(hints) // 3, column=len(hints) % 3, sticky="ew", padx=(0, 4), pady=1)
                self.send_button = mb
        sugg = list(getattr(p.brain, "suggestions", []))
        title = getattr(p.brain, "suggest_title", "이걸 말한 건가요?")
        if sugg != self.sugg_shown:
            self.sugg_shown = sugg
            for c in self.sugg.winfo_children():
                c.destroy()
            if sugg and len(sugg) <= 4:                       # 몇 개면 제목과 한 줄에
                tk.Label(self.sugg, text=title, font=SMALL, fg="#8a4b00").pack(side="left", padx=(0, 4))
                for label, send in sugg:
                    tk.Button(self.sugg, text=label, font=SMALL, relief="groove", bg="#fff4e0",
                              command=lambda s=send: self.use_hint(s)).pack(side="left", padx=(0, 4), pady=(4, 0))
            elif sugg:                                        # 많으면 제목 아래에 다섯 개씩 줄바꿈
                tk.Label(self.sugg, text=title, font=SMALL, fg="#8a4b00").pack(anchor="w", pady=(4, 0))
                box = tk.Frame(self.sugg)
                box.pack(fill="x")
                for c in range(5):
                    box.columnconfigure(c, weight=1, uniform="s")
                for i, (label, send) in enumerate(sugg):
                    tk.Button(box, text=label, font=SMALL, relief="groove", bg="#fff4e0",
                              command=lambda s=send: self.use_hint(s)).grid(row=i // 5, column=i % 5, sticky="ew",
                                                                           padx=(0, 4), pady=(2, 0))
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        for t in self.log.tag_names():
            if t.startswith("L") and t[1:].isdigit():
                self.log.tag_delete(t)
        self.links = 0
        last = max((i for i, (n, _) in enumerate(p.chat_log) if n is not None), default=-1)
        for i, (name, text) in enumerate(p.chat_log):
            if name is None:
                self.log.insert("end", text + "\n", "me")
            else:
                self.log.insert("end", name + "\n", "name")
                self.insert_rich(text, numbers=i == last)
        self.log.config(state="disabled")
        self.log.see("end")

    # ----- 대화 속 링크: 주소·파일은 열고, 예문은 입력 칸에 넣음
    def insert_rich(self, text, numbers=False):
        """numbers: 마지막 대답의 '1. …' 목록 번호를 누를 수 있게 (누르면 입력 칸에 '1번 ')."""
        examples = False
        for line in text.split("\n"):
            stripped = line.strip()
            if stripped in EXAMPLE_HEADS:
                examples = True
            elif not stripped:
                examples = False
            if examples and stripped.startswith("· "):
                body = stripped[2:]
                said = re.split(r"\s{2,}→|\s→\s", body)[0].strip()
                rest = body[len(said):] if body.startswith(said) else ""
                self.log.insert("end", line[:len(line) - len(stripped)] + "· ", "pet")
                parts = said.split(" / ")
                for i, part in enumerate(parts):
                    if i:
                        self.log.insert("end", " / ", "pet")
                    self.add_link(part, "cmd", lambda s=part: self.use_example(s))
                self.log.insert("end", rest + "\n", "pet")
                continue
            m = re.match(r"(\s*)(\d{1,2})\. (?=\S)", line) if numbers else None
            if m:
                self.log.insert("end", m.group(1), "pet")
                self.add_link(f"{m.group(2)}.", "cmd", lambda n=m.group(2): self.use_example(f"{n}번 "))
                line = line[m.end() - 1:]
            self.insert_urls(line + "\n")

    def insert_urls(self, line):
        pos = 0
        for m in LINK_RE.finditer(line):
            target = m.group(0).rstrip(".,)]}'\"…”’>")
            self.log.insert("end", line[pos:m.start()], "pet")
            if target.lower().startswith(("http://", "https://")):
                self.add_link(target, "url", lambda u=target: net.open_url(u))
            else:
                self.add_link(target, "url", lambda p=target: self.open_path(p))
            pos = m.start() + len(target)
        self.log.insert("end", line[pos:], "pet")

    def add_link(self, text, style, action):
        tag = f"L{self.links}"
        self.links += 1
        self.log.insert("end", text, ("pet", style, tag))
        self.log.tag_bind(tag, "<Button-1>", lambda e: action())
        self.log.tag_bind(tag, "<Enter>", lambda e: self.log.config(cursor="hand2"))
        self.log.tag_bind(tag, "<Leave>", lambda e: self.log.config(cursor=""))

    def use_example(self, said):
        """예문을 누르면 입력 칸에 넣음 (Enter 로 보내거나 고쳐서 보내기). ':' 로 끝나면 이어서 적게."""
        said = said.strip()
        self.entry.delete(0, "end")
        self.entry.insert(0, said + (" " if said.endswith((":", "：")) else ""))
        self.entry.icursor("end")
        self.entry.focus_set()

    def open_path(self, path):
        path = os.path.expandvars(path)
        if os.path.exists(path):
            shell.startfile(path)
        else:
            self.app.notify(f"찾을 수 없어요: {path}")

    def use_hint(self, hint):
        """끝이 빈칸이면 이어서 적도록 입력 칸에, 아니면 바로 보냄."""
        self.entry.delete(0, "end")
        self.entry.insert(0, hint)
        self.entry.focus_set()
        if not hint.endswith(" "):
            self.send()

    def fill_send_menu(self, menu):
        """'친구 보내기' 단추의 목록 (누를 때마다 새로)."""
        from petbody import ROLE_LOOK
        menu.delete(0, "end")
        others = [q for q in self.app.pets if q is not self.pet]
        if not others:
            menu.add_command(label="화면에 다른 친구가 없어요", state="disabled")
            return
        for q in others:
            icon = ROLE_LOOK.get(q.role, ("•", ""))[0]
            menu.add_command(label=f"{icon} {q.name} · {self.app.role_label(q)}", command=lambda q=q: self.send_one(q))
        menu.add_separator()
        menu.add_command(label=f"모두 보내기 ({len(others)}명)", command=lambda: self.use_hint("모두 보내줘"))

    def send_one(self, q):
        """단추로 친구 하나 보내기: 대화에도 남김."""
        if q not in self.app.pets:
            return
        reply = self.pet.brain.send_pet(q, self.pet)
        self.pet.chat_log.append((None, f"{q.name} 보내기"))
        self.pet.chat_log.append((self.pet.species, reply))
        self.refresh()

    def history_step(self, d):
        """↑/↓: 이 창에서 보낸 말 다시 불러오기."""
        sent = [t for n, t in self.pet.chat_log if n is None]
        if not sent:
            return "break"
        pos = getattr(self, "hist_pos", None)
        self.hist_pos = max(0, min(len(sent), (len(sent) if pos is None else pos) + d))
        self.entry.delete(0, "end")
        if self.hist_pos < len(sent):
            self.entry.insert(0, sent[self.hist_pos])
        return "break"

    def send(self):
        text = self.entry.get().strip()
        self.hist_pos = None
        if text:
            self.entry.delete(0, "end")
            self.app.chat_send(self.pet, text)
        return "break"
