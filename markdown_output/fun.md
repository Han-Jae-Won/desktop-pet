# fun.py

## 파일 정보
- 파일명: fun.py
- 언어: Python
- 원본 파일: fun.py

## 소스 코드

````python
"""
편의·귀여운 기능의 계산 부분 (화면과 따로)

- 빠른 타이머: '라면 3분', '10분 타이머' 를 알아들음
- 물·스트레칭: '물 마셨어', '물 2잔', '스트레칭 했어' 를 알아들음
- 클립보드: 복사한 글 정리 (대문자·소문자·공백·줄바꿈·글자 수)
- 날씨: Open-Meteo (키 없음, CC BY 4.0) 에서 지금 날씨와 오늘 기온
- 시간 반응: 점심·간식·금요일·월요일 같은 때 한 번씩 하는 말
"""
import re
import urllib.parse

import json
import net

# ---------------------------------------------------------------- 빠른 타이머 --
MAX_TIMERS = 5
DUR = re.compile(r"(\d+)\s*(시간|분|초)")
PRESETS = {"라면": 180, "컵라면": 180}


def parse_timer(text):
    """(초, 이름) 또는 None. '30분 뒤에 …' 처럼 '뒤·후' 가 붙으면 알림이라 타이머가 아님."""
    t = " ".join(text.split())
    if re.search(r"뒤|후에|후\s|있다가|집중|뽀모|휴식|마다|매일|평일", t) or re.search(r"[:：]", t):
        return None
    secs = sum(int(n) * {"시간": 3600, "분": 60, "초": 1}[u] for n, u in DUR.findall(t))
    label_src = DUR.sub(" ", t)
    has_word = re.search(r"타이머|맞춰|재\s*줘|재줘|알람", t)
    preset = next((k for k in sorted(PRESETS, key=len, reverse=True) if k in t), None)
    if not secs and preset and len(t) <= 12:
        secs = PRESETS[preset]
    if not secs:
        return None
    if not has_word and not preset:            # '3분' 만 있는 짧은 말: '빨래 3분' 같은 것만
        if len(t) > 16 or not re.fullmatch(r"[가-힣a-zA-Z\s]{0,10}(?:\d+\s*(?:시간|분|초)\s*)+(?:만|짜리)?", t):
            return None
    label = re.sub(r"타이머\S*|맞춰\S*|재\s*줘|재줘|알람\S*|시작\S*|해\s*줘|해주세요|좀|짜리|만|후", " ", label_src)
    label = " ".join(re.sub(r"(?<=\S\S)(?:을|를|에|로)(?=\s|$)", "", label).split())[:12] or "타이머"
    if secs > 24 * 3600:
        return None
    return secs, label


def fmt_left(secs):
    secs = max(0, int(secs + 0.999))
    h, rest = divmod(secs, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def fmt_dur(secs):
    h, rest = divmod(int(secs), 3600)
    m, s = divmod(rest, 60)
    return " ".join(x for x in (f"{h}시간" if h else "", f"{m}분" if m else "", f"{s}초" if s else "") if x) or "0초"


# ---------------------------------------------------------------- 물·스트레칭 --
NUM = {"한": 1, "하나": 1, "두": 2, "둘": 2, "세": 3, "셋": 3, "네": 4, "넷": 4, "다섯": 5}


def parse_health(text):
    """('water'|'stretch', 몇 번(음수=취소)) 또는 None."""
    t = " ".join(text.split())
    kind = "water" if re.search(r"물(?!건|론|어|티슈)", t) and not re.search(r"메모|할\s?일|알림", t) else \
        "stretch" if re.search(r"스트레칭|체조", t) else None
    if not kind:
        return None
    if not re.search(r"마셨|마심|먹었|했어|했음|했다|완료|추가|한\s*잔|\d+\s*잔|[한두세네]\s*잔|기록|취소|빼|잘못", t) \
            or re.search(r"몇|얼마|목표|습관|할\s?일|메모|알림|일정|목록|타이머", t):
        return None
    m = re.search(r"(\d+)\s*(?:잔|번|회|컵)", t) or re.search(r"(한|두|세|네|다섯)\s*(?:잔|번|컵)", t)
    n = (int(m.group(1)) if m.group(1).isdigit() else NUM[m.group(1)]) if m else 1
    if not 1 <= n <= 20:
        return None
    return kind, -n if re.search(r"취소|빼|잘못", t) else n


# ---------------------------------------------------------------- 클립보드 --
CLIP = re.compile(r"클립보드|복사한\s*(?:거|것|글|내용|텍스트|문장)|방금\s*복사")


def clip_transform(text, how):
    """(바뀐 글, 설명). how: upper/lower/space/oneline/count"""
    if how == "upper":
        return text.upper(), "대문자로 바꿨어요"
    if how == "lower":
        return text.lower(), "소문자로 바꿨어요"
    if how == "space":
        lines = [" ".join(s.split()) for s in text.splitlines()]
        out = "\n".join(lines)
        return re.sub(r"\n{3,}", "\n\n", out).strip(), "공백을 정리했어요"
    if how == "oneline":
        return " ".join(text.split()), "한 줄로 합쳤어요"
    n, no_space = len(text), len(re.sub(r"\s", "", text))
    return None, (f"글자 {n:,}자 (공백 빼고 {no_space:,}자), 낱말 {len(text.split()):,}개, "
                  f"줄 {len(text.splitlines()) or 1:,}줄이에요")


# ---------------------------------------------------------------- 날씨 --
WEATHER_API = "https://api.open-meteo.com/v1/forecast"
GEO_API = "https://geocoding-api.open-meteo.com/v1/search"
CREDIT = "날씨 정보: Open-Meteo.com"
CODES = [((0,), "맑음", "clear"), ((1,), "대체로 맑음", "clear"), ((2,), "구름 조금", "cloud"), ((3,), "흐림", "cloud"),
         ((45, 48), "안개", "fog"), ((51, 53, 55, 56, 57), "이슬비", "rain"), ((61, 63, 65, 66, 67, 80, 81, 82), "비", "rain"),
         ((71, 73, 75, 77, 85, 86), "눈", "snow"), ((95, 96, 99), "천둥번개", "storm")]


def code_info(code):
    for codes, name, kind in CODES:
        if code in codes:
            return name, kind
    return "알 수 없음", "cloud"


def weather(lat, lon):
    """{temp, feel, code, name, kind, tmin, tmax, rain_pct}"""
    q = urllib.parse.urlencode({"latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 1,
                                "current": "temperature_2m,apparent_temperature,weather_code",
                                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max"})
    try:
        d = json.loads(net.fetch(f"{WEATHER_API}?{q}")[3])
        cur, day = d["current"], d["daily"]
        name, kind = code_info(int(cur["weather_code"]))
        return {"temp": float(cur["temperature_2m"]), "feel": float(cur["apparent_temperature"]),
                "code": int(cur["weather_code"]), "name": name, "kind": kind,
                "tmin": float(day["temperature_2m_min"][0]), "tmax": float(day["temperature_2m_max"][0]),
                "rain_pct": day.get("precipitation_probability_max", [None])[0]}
    except (ValueError, KeyError, IndexError, TypeError):
        raise net.NetError("날씨 정보를 읽지 못했어요")


# 구 좌표 (구청 근처). Open-Meteo 지명 검색에는 한국의 '구'가 없어서 앱에 넣어 둠: {도시: {구: (위도, 경도)}}
DISTRICTS = {
    "서울": {"종로구": (37.573, 126.979), "중구": (37.564, 126.998), "용산구": (37.532, 126.990),
           "성동구": (37.563, 127.037), "광진구": (37.538, 127.082), "동대문구": (37.574, 127.040),
           "중랑구": (37.606, 127.093), "성북구": (37.589, 127.017), "강북구": (37.640, 127.026),
           "도봉구": (37.669, 127.047), "노원구": (37.654, 127.056), "은평구": (37.603, 126.929),
           "서대문구": (37.579, 126.937), "마포구": (37.566, 126.902), "양천구": (37.517, 126.866),
           "강서구": (37.551, 126.850), "구로구": (37.495, 126.888), "금천구": (37.457, 126.896),
           "영등포구": (37.526, 126.896), "동작구": (37.512, 126.940), "관악구": (37.478, 126.952),
           "서초구": (37.484, 127.033), "강남구": (37.517, 127.047), "송파구": (37.515, 127.106),
           "강동구": (37.530, 127.124)},
    "부산": {"중구": (35.106, 129.032), "서구": (35.098, 129.024), "동구": (35.129, 129.045),
           "영도구": (35.091, 129.068), "부산진구": (35.163, 129.053), "동래구": (35.205, 129.084),
           "남구": (35.137, 129.084), "북구": (35.197, 128.990), "해운대구": (35.163, 129.164),
           "사하구": (35.104, 128.975), "금정구": (35.243, 129.092), "강서구": (35.212, 128.981),
           "연제구": (35.176, 129.080), "수영구": (35.146, 129.113), "사상구": (35.153, 128.991),
           "기장군": (35.245, 129.222)},
    "대구": {"중구": (35.869, 128.606), "동구": (35.887, 128.636), "서구": (35.872, 128.559),
           "남구": (35.846, 128.598), "북구": (35.886, 128.583), "수성구": (35.858, 128.631),
           "달서구": (35.830, 128.533), "달성군": (35.775, 128.431), "군위군": (36.243, 128.573)},
    "인천": {"중구": (37.474, 126.622), "동구": (37.474, 126.643), "미추홀구": (37.464, 126.650),
           "연수구": (37.410, 126.678), "남동구": (37.447, 126.731), "부평구": (37.507, 126.722),
           "계양구": (37.538, 126.738), "서구": (37.545, 126.676), "강화군": (37.747, 126.488)},
    "광주": {"동구": (35.146, 126.923), "서구": (35.152, 126.890), "남구": (35.133, 126.902),
           "북구": (35.174, 126.912), "광산구": (35.140, 126.794)},
    "대전": {"동구": (36.312, 127.455), "중구": (36.326, 127.421), "서구": (36.355, 127.384),
           "유성구": (36.362, 127.356), "대덕구": (36.347, 127.416)},
    "울산": {"중구": (35.570, 129.333), "남구": (35.544, 129.330), "동구": (35.505, 129.417),
           "북구": (35.583, 129.361), "울주군": (35.522, 129.243)},
    "수원": {"장안구": (37.304, 127.010), "권선구": (37.258, 126.972), "팔달구": (37.282, 127.020),
           "영통구": (37.260, 127.072)},
    "성남": {"수정구": (37.450, 127.146), "중원구": (37.430, 127.137), "분당구": (37.383, 127.119)},
    "고양": {"덕양구": (37.637, 126.832), "일산동구": (37.659, 126.774), "일산서구": (37.675, 126.751)},
    "용인": {"처인구": (37.234, 127.201), "기흥구": (37.280, 127.115), "수지구": (37.322, 127.098)},
    "안양": {"만안구": (37.387, 126.932), "동안구": (37.393, 126.951)},
    "안산": {"상록구": (37.301, 126.846), "단원구": (37.320, 126.806)},
    "부천": {"원미구": (37.504, 126.766), "소사구": (37.483, 126.795), "오정구": (37.528, 126.792)},
    "청주": {"상당구": (36.635, 127.489), "서원구": (36.637, 127.469), "흥덕구": (36.642, 127.430),
           "청원구": (36.652, 127.494)},
    "천안": {"동남구": (36.807, 127.150), "서북구": (36.878, 127.155)},
    "전주": {"완산구": (35.812, 127.120), "덕진구": (35.829, 127.134)},
    "포항": {"남구": (36.009, 129.359), "북구": (36.042, 129.366)},
    "창원": {"의창구": (35.254, 128.640), "성산구": (35.198, 128.703), "마산합포구": (35.197, 128.567),
           "마산회원구": (35.221, 128.579), "진해구": (35.133, 128.710)},
}


def find_district(name):
    """'강남구', '서울 강남구', '부산 해운대구', '부산중구' -> (이름, 위도, 경도) 또는 None.
    도시 없이 '중구'처럼 여러 곳에 있는 이름은 앞에 적힌 도시(서울 먼저)로 고르고 이름에 도시를 붙임."""
    s = "".join(name.split())

    def gu_of(rest, gus):                            # '해운대' 처럼 '구'를 빼고 말해도
        return rest if rest in gus else rest + "구" if len(rest) >= 2 and rest + "구" in gus else None
    for city, gus in DISTRICTS.items():
        for full_city in (city + "특별시", city + "광역시", city + "시", city):
            gu = gu_of(s[len(full_city):], gus) if s.startswith(full_city) else None
            if gu:
                return f"{city} {gu}", *gus[gu]
    hits = [(city, gu_of(s, gus)) for city, gus in DISTRICTS.items() if gu_of(s, gus)]
    if not hits:
        return None
    city, gu = hits[0]
    return f"{city} {gu}", *DISTRICTS[city][gu]


def find_place(name):
    """(이름, 위도, 경도) 또는 NetError. 한국 지역을 먼저, 같은 이름이면 사람이 많이 사는 곳.
    '부산'처럼 짧게 말해도 '부산광역시'를 찾도록 '시·군·구'를 붙여서도 찾아봄 (산·강 같은 곳은 뺌)."""
    name = " ".join(name.split())
    local = find_district(name)                  # 구는 앱 안 표에서 (인터넷 없이)
    if local:
        return local
    tails = ("특별시", "광역시", "특별자치시", "특별자치도", "시", "군", "구")
    names = [name] + ([name + t for t in tails]
                      if re.fullmatch(r"[가-힣]{1,5}", name) and not name.endswith(tails) else [])
    found = []
    for n in names:
        q = urllib.parse.urlencode({"name": n, "count": 10, "language": "ko", "format": "json"})
        try:
            found += json.loads(net.fetch(f"{GEO_API}?{q}")[3]).get("results") or []
        except ValueError:
            raise net.NetError("지역을 찾지 못했어요")
    towns = [x for x in found if str(x.get("feature_code", "")).startswith("PPL")]
    korean = re.search(r"[가-힣]", name)
    pick = ([x for x in towns if x.get("country_code") == "KR"] if korean else []) or towns
    if not pick:
        raise net.NetError(f"'{name}' 지역을 찾지 못했어요")
    rank = {"PPLC": 6, "PPLA": 5, "PPLA2": 4, "PPLA3": 3, "PPLA4": 2}       # 수도 > 도청 > 시·군·구 > 마을
    r = max(pick, key=lambda x: (x.get("population") or 0, rank.get(x.get("feature_code"), 0)))
    label = r.get("name", name) + (f" ({r['admin1']})" if r.get("admin1") and r.get("admin1") != r.get("name") else "")
    return label, float(r["latitude"]), float(r["longitude"])


def describe(w, place):
    rain = f", 비·눈 올 확률 {w['rain_pct']}%" if w.get("rain_pct") is not None else ""
    return (f"{place} 지금 {w['temp']:.0f}°C (체감 {w['feel']:.0f}°C), {w['name']}. "
            f"오늘 {w['tmin']:.0f}~{w['tmax']:.0f}°C{rain}.")


def weather_mood(w):
    """날씨에 맞는 (상태, 펫이 할 말) — 상태가 바뀔 때만 말함."""
    if w["kind"] == "storm":
        return "storm", "천둥 쳐요! 무서워… 실내에 있어요"
    if w["kind"] == "rain":
        return "rain", "비 와요! 나갈 땐 우산 챙겨요"
    if w["kind"] == "snow":
        return "snow", "눈 와요! 미끄러우니 조심해요"
    if w["temp"] >= 30:
        return "hot", f"{w['temp']:.0f}도래요, 너무 더워~ 물 많이 마셔요"
    if w["temp"] <= -5:
        return "cold", f"{w['temp']:.0f}도래요, 너무 추워~ 따뜻하게 입어요"
    if w["kind"] == "clear":
        return "clear", "오늘 날씨 맑아요! 기분 좋다"
    return "calm", None


# ---------------------------------------------------------------- 시간 반응 --
# (이름, 요일(0=월, None=매일), 시작 시, 시작 분, 끝 시, 끝 분, 할 말들, 특기를 할지)
MOMENTS = [
    ("lunch", None, 11, 50, 12, 40, ["점심시간이에요! 맛있는 거 먹어요", "밥 먹었어요? 든든하게 먹어요"], True),
    ("snack", None, 15, 0, 15, 40, ["오후 세 시! 잠깐 쉬면서 간식 어때요?", "기지개 한 번 쭉~ 하고 해요"], True),
    ("monday", 0, 9, 0, 11, 0, ["월요일이에요. 천천히 시작해요", "한 주 시작! 같이 힘내요"], False),
    ("friday", 4, 16, 30, 18, 30, ["불금이에요! 조금만 더 힘내요", "금요일이다~ 주말까지 얼마 안 남았어요"], True),
    ("night", None, 22, 0, 23, 0, ["오늘 하루도 수고했어요", "슬슬 쉴 준비 해요~"], False),
]


def due_moments(lt, done):
    """지금(lt: struct_time) 할 시간 반응들. done: {이름: 마지막 날짜}"""
    today = f"{lt.tm_year:04d}-{lt.tm_mon:02d}-{lt.tm_mday:02d}"
    now = lt.tm_hour * 60 + lt.tm_min
    return [m for m in MOMENTS if done.get(m[0]) != today and (m[1] is None or m[1] == lt.tm_wday)
            and m[2] * 60 + m[3] <= now < m[4] * 60 + m[5]], today


UMBRELLA = ["....KKK....", "..KBBBBBK..", ".KBBWBBBBK.", "KBBBBBBBBBK", "K.K.K.K.K.K", ".....K.....",
            ".....K.....", ".....K..K..", "......KK..."]
UMBRELLA_PAL = {"K": "#3a2a20", "B": "#4aa3e8", "W": "#bfe6ff"}
````
