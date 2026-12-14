"""
다른 생산성 앱으로 내보내기.

- 캘린더(.ics): 오늘 일정(타임박싱) 블록과 마감이 있는 할 일 -> Google 캘린더·Outlook 에서 가져오기
- Markdown(.md): 날짜별 계획·일정·회고·집중 시간·습관 + 남은 할 일 -> Obsidian·Notion 에 붙여넣기
파일은 %LOCALAPPDATA%\\DesktopPets\\reports 에 저장 (인터넷을 쓰지 않음)
"""
import datetime as dt
import os
import time

import productivity as prod
from productivity import DAY_NAMES, fmt_minutes, today_str

ICS_PAST_DAYS = 14                 # 지난 일정은 이만큼까지
MD_DAYS = 7


def _ics_text(s):
    """iCalendar TEXT 값 이스케이프."""
    return (str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def _fold(line):
    """한 줄 75바이트 넘으면 접기 (RFC 5545)."""
    data = line.encode("utf-8")
    if len(data) <= 75:
        return line
    out, cur = [], b""
    for ch in line:
        b = ch.encode("utf-8")
        if len(cur) + len(b) > (75 if not out else 74):
            out.append(cur.decode("utf-8"))
            cur = b""
        cur += b
    out.append(cur.decode("utf-8"))
    return "\r\n ".join(out)


def _local(date, hm):
    y, mo, d = (int(x) for x in date.split("-"))
    h, m = (int(x) for x in hm.split(":"))
    return dt.datetime(y, mo, d, h, m)


def build_ics(journal, todos, today=None, past_days=ICS_PAST_DAYS):
    """일정 블록(시간 있는 일정)과 마감 있는 할 일(종일 일정)을 iCalendar 글로."""
    today = today or today_str()
    first = (dt.date.fromisoformat(today) - dt.timedelta(days=past_days)).isoformat()
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    ev = []
    for date in sorted(journal.data):
        if date < first:
            continue
        for i, b in enumerate(journal.data[date].get("blocks") or []):
            try:
                start = _local(date, b["start"])
                end = start + dt.timedelta(minutes=int(b.get("minutes", 60)))
            except (KeyError, ValueError, TypeError):
                continue
            ev += ["BEGIN:VEVENT", f"UID:pet-block-{date}-{i}-{b['start'].replace(':', '')}@desktoppets",
                   f"DTSTAMP:{stamp}",
                   f"DTSTART:{start:%Y%m%dT%H%M%S}", f"DTEND:{end:%Y%m%dT%H%M%S}",
                   f"SUMMARY:{_ics_text(b.get('text', '일정'))}",
                   "CATEGORIES:타임박싱", "END:VEVENT"]
    for it in todos.items:
        due = it.get("due")
        if it.get("done") or not due:
            continue
        try:
            d0 = dt.date.fromisoformat(due)
        except ValueError:
            continue
        star = "★" * int(it.get("star", 0) or 0)
        ev += ["BEGIN:VEVENT", f"UID:pet-todo-{it['id']}-{due.replace('-', '')}@desktoppets",
               f"DTSTAMP:{stamp}",
               f"DTSTART;VALUE=DATE:{d0:%Y%m%d}", f"DTEND;VALUE=DATE:{d0 + dt.timedelta(days=1):%Y%m%d}",
               f"SUMMARY:{_ics_text(('[할 일] ' + star + ' ' if star else '[할 일] ') + it['text'])}",
               "CATEGORIES:할 일", "TRANSP:TRANSPARENT", "END:VEVENT"]
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//DesktopPets//KO", "CALSCALE:GREGORIAN",
             "X-WR-CALNAME:데스크톱 펫 일정"] + ev + ["END:VCALENDAR"]
    return "\r\n".join(_fold(x) for x in lines) + "\r\n", sum(1 for x in ev if x == "BEGIN:VEVENT")


def build_markdown(journal, todos, stats, habits=None, today=None, days=MD_DAYS):
    today = today or today_str()
    d_today = dt.date.fromisoformat(today)
    dates = [(d_today - dt.timedelta(days=k)).isoformat() for k in range(days - 1, -1, -1)]
    out = [f"# 데스크톱 펫 기록 ({dates[0]} ~ {dates[-1]})", ""]
    for date in dates:
        j = journal.data.get(date, {})
        s = stats.data.get(date)
        wd = DAY_NAMES[dt.date.fromisoformat(date).weekday()]
        body = []
        if s:
            d = stats.day(date)
            parts = []
            if d["pomo"]:
                parts.append(f"뽀모도로 {d['pomo']}번")
            if d["focus_min"]:
                parts.append(f"집중 {fmt_minutes(d['focus_min'])}")
            if d["todos_done"]:
                parts.append(f"할 일 {d['todos_done']}개 끝냄")
            if parts:
                body.append("- 기록: " + " · ".join(parts))
        if j.get("plan"):
            body.append("- 계획")
            body += [f"  - [ ] {p}" for p in j["plan"]]
        blocks = sorted(j.get("blocks") or [], key=lambda b: b.get("start", ""))
        if blocks:
            body.append("- 일정")
            for b in blocks:
                try:
                    end = _local(date, b["start"]) + dt.timedelta(minutes=int(b.get("minutes", 60)))
                    body.append(f"  - {b['start']}–{end:%H:%M} {b.get('text', '')}")
                except (KeyError, ValueError, TypeError):
                    continue
        if habits and habits.items:
            done = [h["name"] for h in habits.items if date in h["days"]]
            if done:
                body.append("- 습관: " + ", ".join(done))
        if j.get("review") or j.get("mood"):
            body.append(f"- 회고 ({j.get('mood', '')}): {j.get('review', '')}".replace(" ()", ""))
        if body:
            out += [f"## {date} ({wd})", ""] + body + [""]
    pending = todos.pending_sorted()
    if pending:
        out += ["## 남은 할 일", ""]
        for it in pending:
            extra = []
            if it.get("due"):
                extra.append(f"📅 {it['due']}")
            if it.get("star"):
                extra.append("⭐" * int(it["star"]))
            out.append(f"- [ ] {it['text']}" + (("  " + " ".join(extra)) if extra else ""))
        out.append("")
    if habits and habits.items:
        out += ["## 습관 (최근 7일)", "", "| 습관 | " + " | ".join(d[5:] for d in dates[-7:]) + " |",
                "|---|" + "---|" * len(dates[-7:])]
        for h in habits.items:
            out.append(f"| {h['name']} | " + " | ".join("✅" if d in h["days"] else " " for d in dates[-7:]) + " |")
        out.append("")
    return "\n".join(out)


def save(name, text, newline=""):
    os.makedirs(prod.REPORTS_DIR, exist_ok=True)
    path = os.path.join(prod.REPORTS_DIR, name)
    with open(path, "w", encoding="utf-8", newline=newline) as f:
        f.write(text)
    return path


def export_ics(journal, todos):
    text, n = build_ics(journal, todos)
    return save(f"일정_{today_str()}.ics", text), n


def export_markdown(journal, todos, stats, habits=None, days=MD_DAYS):
    return save(f"기록_{today_str()}.md", build_markdown(journal, todos, stats, habits, days=days), newline="\n")
