# backup.py

## 파일 정보
- 파일명: backup.py
- 언어: Python
- 원본 파일: backup.py

## 소스 코드

````python
"""
기록 백업·복원 (%LOCALAPPDATA%\\DesktopPets 의 *.json).

- 하루 한 번 자동 백업 (최근 7개만 남김), 트레이에서 '지금 백업'도 가능
- 백업은 backups\\backup-YYYYMMDD-HHMMSS[-이유].zip
- 복원하기 전에 지금 상태를 먼저 백업해 둠 (되돌릴 수 있게)
- 기록 파일이 깨져서 읽을 수 없으면, 깨진 파일은 .broken 으로 남기고 가장 최근 백업에서 그 파일을 꺼내 씀
  (캡처 그림·크롤링·리포트처럼 큰 폴더는 백업하지 않음)
"""
import json
import os
import re
import shutil
import time
import traceback
import zipfile

DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "DesktopPets")
BACKUP_DIR = os.path.join(DATA_DIR, "backups")
KEEP_AUTO = 7                 # 자동 백업은 이만큼만 남김
KEEP_OTHER = 20               # 직접 만든·복원 전 백업
NAME = re.compile(r"backup-(\d{8})-(\d{6})(?:-(\w+))?\.zip$")
LABELS = {"auto": "자동", "manual": "직접", "before_restore": "복원 전", "repair": "복구 전"}


def data_files():
    try:
        return sorted(f for f in os.listdir(DATA_DIR)
                      if f.endswith(".json") and os.path.isfile(os.path.join(DATA_DIR, f)))
    except OSError:
        return []


def list_backups():
    """[{path, name, time, reason, label, size, files}] 최근 것 먼저."""
    out = []
    try:
        names = os.listdir(BACKUP_DIR)
    except OSError:
        return out
    for n in names:
        m = NAME.match(n)
        if not m:
            continue
        p = os.path.join(BACKUP_DIR, n)
        try:
            t = time.mktime(time.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S"))
            with zipfile.ZipFile(p) as z:
                files = [i.filename for i in z.infolist() if i.filename.endswith(".json")]
            size = os.path.getsize(p)
        except (OSError, ValueError, zipfile.BadZipFile):
            continue
        reason = m.group(3) or "manual"
        out.append({"path": p, "name": n, "time": t, "reason": reason, "label": LABELS.get(reason, reason),
                    "size": size, "files": files})
    out.sort(key=lambda b: b["time"], reverse=True)
    return out


def make_backup(reason="manual"):
    """백업 zip 경로 (기록 파일이 하나도 없으면 None)."""
    files = data_files()
    if not files:
        return None
    os.makedirs(BACKUP_DIR, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = os.path.join(BACKUP_DIR, f"backup-{stamp}-{reason}.zip")
    n = 1
    while os.path.exists(path):                    # 같은 초에 두 번
        n += 1
        path = os.path.join(BACKUP_DIR, f"backup-{stamp}-{reason}{n}.zip")
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            try:
                z.write(os.path.join(DATA_DIR, f), f)
            except OSError:
                traceback.print_exc()
    os.replace(tmp, path)
    prune()
    return path


def prune():
    auto = [b for b in list_backups() if b["reason"].startswith("auto")]
    other = [b for b in list_backups() if not b["reason"].startswith("auto")]
    for b in auto[KEEP_AUTO:] + other[KEEP_OTHER:]:
        try:
            os.remove(b["path"])
        except OSError:
            pass


def daily_backup():
    """오늘 자동 백업이 없으면 만듦. 만든 경로 또는 None."""
    today = time.strftime("%Y%m%d")
    if any(time.strftime("%Y%m%d", time.localtime(b["time"])) == today and b["reason"].startswith("auto")
           for b in list_backups()):
        return None
    try:
        return make_backup("auto")
    except OSError:
        traceback.print_exc()
        return None


def restore(path):
    """백업을 되살림. 먼저 지금 상태를 '복원 전' 백업으로 남김. 되살린 파일 이름 목록."""
    with zipfile.ZipFile(path) as z:
        names = [i.filename for i in z.infolist()
                 if i.filename.endswith(".json") and "/" not in i.filename and "\\" not in i.filename
                 and ".." not in i.filename]
        good = {}
        for n in names:
            data = z.read(n)
            json.loads(data.decode("utf-8"))           # 깨진 백업이면 여기서 ValueError, 아무것도 안 바꿈
            good[n] = data
    make_backup("before_restore")
    for n, data in good.items():
        dst = os.path.join(DATA_DIR, n)
        tmp = dst + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, dst)
    return sorted(good)


def recover(path):
    """깨진 기록 파일(path)을 가장 최근 백업의 같은 파일로 되살림. 성공하면 읽은 값, 아니면 None."""
    base = os.path.basename(path)
    if os.path.dirname(os.path.abspath(path)) != os.path.abspath(DATA_DIR):
        return None
    for b in list_backups():
        if base not in b["files"]:
            continue
        try:
            with zipfile.ZipFile(b["path"]) as z:
                raw = z.read(base)
            data = json.loads(raw.decode("utf-8"))
        except (OSError, ValueError, KeyError, zipfile.BadZipFile):
            continue
        try:
            shutil.copy2(path, path + ".broken")       # 깨진 파일은 남겨 둠
            with open(path + ".tmp", "wb") as f:
                f.write(raw)
            os.replace(path + ".tmp", path)
        except OSError:
            traceback.print_exc()
        print(f"[backup] {base} 가 깨져서 {b['name']} 에서 되살렸어요")
        return data
    return None


def fmt_backup(b):
    when = time.strftime("%m/%d %H:%M", time.localtime(b["time"]))
    return f"{when}  {b['label']}  ({len(b['files'])}개 파일, {max(1, b['size'] // 1024)}KB)"
````
