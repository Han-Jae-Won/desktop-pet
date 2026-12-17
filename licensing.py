"""
상용 라이선스 · 무료 체험(30회) · 기기 바인딩(Ed25519) · 다중 저장소 변조 방지 모듈.

- 기기 코드(Machine ID): Windows MachineGuid + CPU + HwProfileGuid + C: 볼륨 시리얼 조합 SHA-256
  (예: DP-A3F9-7C12-8E4B-91D0) — 다른 PC로 exe/키를 복사해도 실행 불가
- 라이선스 키 포맷: DP1.<payload_b64>.<ed25519_sig_b64>
  · 앱에는 공개키만 내장 (판매자 개인키 없이 키 위조 불가)
  · payload: {v, mid, plan, buyer, exp, max_runs, iat}
- 무료 체험 30회:
  · 실행 횟수 토큰을 3곳(%LOCALAPPDATA%, %APPDATA%, Windows 레지스트리)에 HMAC 서명해 분산 저장
  · 한 곳을 지우거나 되돌려도 나머지 저장소의 최댓값으로 자동 복구
"""
import base64
import ctypes
import datetime as dt
import hashlib
import hmac
import json
import os
import time
import tkinter as tk
import winreg

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import ed25519

import config
import theme

# ----- 상수
TRIAL_MAX_RUNS = 30
KEY_PREFIX = "DP1"
REG_PATH = rf"Software\{config.APP_NAME}\State"
REG_VALUE = "RunToken"
LICENSE_FILE = os.path.join(os.path.dirname(config.SAVE_FILE), "license.key")
PRIMARY_STATE_FILE = os.path.join(os.path.dirname(config.SAVE_FILE), ".runstate.dat")
MIRROR_STATE_FILE = os.path.join(
    os.environ.get("APPDATA", os.path.expanduser("~")),
    "Microsoft", config.APP_NAME, ".state.dat",
)

# Ed25519 공개키 (32바이트 Raw -> Base64). 개인키는 판매자 PC의 keys/license_private.pem 에만 보관.
# tools/keygen.py init --apply 로 새 키쌍 발급 시 자동 갱신됩니다.
PUBLIC_KEY_B64 = "PFBm_7K6SZmeHBHa1ZOQ9ra93f5JfzacqBSQce9KnjI"

_HWID_SALT = b"DesktopPets-HWID-v1-2026"
_STATE_PEPPER = b"DesktopPets-State-HMAC-v1-9f3c7a2e"


# ---------------------------------------------------------------- 기기 코드 --
def _reg_str(root, path, name):
    try:
        with winreg.OpenKey(root, path) as k:
            val, _ = winreg.QueryValueEx(k, name)
            return str(val).strip()
    except OSError:
        return ""


def _volume_serial(drive="C:\\"):
    try:
        serial = ctypes.c_uint32(0)
        ok = ctypes.windll.kernel32.GetVolumeInformationW(
            drive, None, 0, ctypes.byref(serial), None, None, None, 0
        )
        if ok:
            return f"{serial.value:08X}"
    except Exception:
        pass
    return ""


def machine_id():
    """현재 Windows PC의 고유 기기 코드 (예: 'DP-A3F9-7C12-8E4B-91D0')."""
    parts = [
        _reg_str(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", "MachineGuid"),
        _reg_str(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString"),
        _reg_str(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\IDConfigDB\Hardware Profiles\0001", "HwProfileGuid"),
        _volume_serial("C:\\"),
    ]
    raw = "|".join(parts).encode("utf-8")
    digest = hashlib.sha256(_HWID_SALT + raw).hexdigest().upper()[:16]
    return f"DP-{digest[0:4]}-{digest[4:8]}-{digest[8:12]}-{digest[12:16]}"


# ---------------------------------------------------------------- Base64/Ed25519 --
def _b64e(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64d(text: str) -> bytes:
    s = (text or "").strip()
    pad = "=" * ((4 - len(s) % 4) % 4)
    return base64.urlsafe_b64decode(s + pad)


def load_public_key(pub_b64=None):
    b64 = pub_b64 or PUBLIC_KEY_B64
    raw = _b64d(b64)
    if len(raw) != 32:
        raise ValueError("잘못된 공개키 길이")
    return ed25519.Ed25519PublicKey.from_public_bytes(raw)


def sign_license(private_key, payload: dict) -> str:
    """판매자용: payload 사전을 Ed25519 서명해 'DP1.<payload>.<sig>' 키 문자열로 생성."""
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    p_b64 = _b64e(body)
    signing_input = f"{KEY_PREFIX}.{p_b64}".encode("ascii")
    sig = private_key.sign(signing_input)
    return f"{KEY_PREFIX}.{p_b64}.{_b64e(sig)}"


def verify_license_key(key_str, cur_mid=None, pub_b64=None, today=None):
    """라이선스 키를 오프라인 검증.
    반환: (ok: bool, info_or_reason: dict | str).
    ok=True 면 검증된 payload dict 반환, ok=False 면 한글 실패 사유 문자열 반환."""
    s = "".join((key_str or "").split())
    if not s:
        return False, "라이선스 키를 입력해 주세요."
    parts = s.split(".")
    if len(parts) != 3 or parts[0] != KEY_PREFIX:
        return False, "라이선스 키 형식이 올바르지 않아요. (DP1.으로 시작해야 해요)"
    _, p_b64, sig_b64 = parts
    try:
        pub = load_public_key(pub_b64)
        sig = _b64d(sig_b64)
        pub.verify(sig, f"{KEY_PREFIX}.{p_b64}".encode("ascii"))
        payload = json.loads(_b64d(p_b64).decode("utf-8"))
        if not isinstance(payload, dict):
            return False, "라이선스 데이터가 손상되었어요."
    except (InvalidSignature, ValueError, TypeError, UnicodeDecodeError):
        return False, "유효하지 않거나 변조된 라이선스 키예요."

    target_mid = str(payload.get("mid", "")).strip().upper()
    actual_mid = (cur_mid or machine_id()).strip().upper()
    if target_mid != "*" and target_mid != actual_mid:
        return False, f"다른 PC에 발급된 라이선스 키예요.\n(이 PC 기기 코드: {actual_mid})"

    exp = str(payload.get("exp") or "").strip()
    if exp:
        try:
            exp_date = dt.date.fromisoformat(exp)
            now_date = today or dt.date.today()
            if now_date > exp_date:
                return False, f"사용 기한({exp})이 만료된 라이선스예요."
        except ValueError:
            return False, "라이선스 만료일 형식이 올바르지 않아요."

    return True, {
        "v": int(payload.get("v", 1)),
        "mid": target_mid,
        "plan": str(payload.get("plan", "pro")),
        "buyer": str(payload.get("buyer", "")),
        "exp": exp,
        "max_runs": max(0, int(payload.get("max_runs", 0) or 0)),
        "iat": str(payload.get("iat", "")),
    }


# ---------------------------------------------------------------- 다중 저장소 실행 횟수 --
class RunCounterStore:
    """실행 횟수·마지막 실행 시각을 3곳(로컬 파일, 로밍 미러 파일, 레지스트리)에 HMAC 서명 저장."""

    def __init__(self, mid=None, primary_path=None, mirror_path=None, reg_path=REG_PATH, use_registry=True):
        self.mid = (mid or machine_id()).upper()
        self.primary_path = primary_path or PRIMARY_STATE_FILE
        self.mirror_path = mirror_path or MIRROR_STATE_FILE
        self.reg_path = reg_path
        self.use_registry = use_registry

    def _hmac_key(self):
        return hashlib.sha256(_STATE_PEPPER + self.mid.encode("utf-8")).digest()

    def _encode(self, runs: int, last_ts: int) -> str:
        body = f"{self.mid}|{int(runs)}|{int(last_ts)}".encode("utf-8")
        mac = hmac.new(self._hmac_key(), body, hashlib.sha256).hexdigest()[:32]
        blob = json.dumps({"m": self.mid, "r": int(runs), "t": int(last_ts), "s": mac}, separators=(",", ":"))
        return _b64e(blob.encode("utf-8"))

    def _decode(self, token: str):
        if not token:
            return None
        try:
            obj = json.loads(_b64d(token).decode("utf-8"))
            if not isinstance(obj, dict) or obj.get("m") != self.mid:
                return None
            runs = int(obj["r"])
            last_ts = int(obj["t"])
            body = f"{self.mid}|{runs}|{last_ts}".encode("utf-8")
            expected = hmac.new(self._hmac_key(), body, hashlib.sha256).hexdigest()[:32]
            if not hmac.compare_digest(str(obj.get("s", "")), expected) or runs < 0:
                return None
            return runs, last_ts
        except Exception:
            return None

    def _read_file(self, path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            return None

    def _write_file(self, path, token):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if os.path.exists(path):
                try:
                    ctypes.windll.kernel32.SetFileAttributesW(path, 0x80)  # FILE_ATTRIBUTE_NORMAL
                except Exception:
                    pass
            with open(path, "w", encoding="utf-8") as f:
                f.write(token)
            try:
                ctypes.windll.kernel32.SetFileAttributesW(path, 0x02)  # FILE_ATTRIBUTE_HIDDEN
            except Exception:
                pass
        except OSError:
            pass

    def _read_reg(self):
        if not self.use_registry:
            return None
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.reg_path) as k:
                val, _ = winreg.QueryValueEx(k, REG_VALUE)
                return str(val).strip()
        except OSError:
            return None

    def _write_reg(self, token):
        if not self.use_registry:
            return
        try:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.reg_path) as k:
                winreg.SetValueEx(k, REG_VALUE, 0, winreg.REG_SZ, token)
        except OSError:
            pass

    def read(self):
        """(최대 실행 횟수, 가장 최근 실행 epoch, 변조 의심 여부) 반환."""
        raws = [self._read_file(self.primary_path), self._read_file(self.mirror_path), self._read_reg()]
        valid = []
        tampered = False
        for tok in raws:
            if tok is None:
                continue
            dec = self._decode(tok)
            if dec is None:
                tampered = True
            else:
                valid.append(dec)
        if not valid:
            return 0, 0, tampered
        max_runs = max(r for r, _ in valid)
        max_ts = max(t for _, t in valid)
        return max_runs, max_ts, tampered

    def write(self, runs: int, now_ts=None):
        ts = int(time.time() if now_ts is None else now_ts)
        tok = self._encode(runs, ts)
        self._write_file(self.primary_path, tok)
        self._write_file(self.mirror_path, tok)
        self._write_reg(tok)
        return runs, ts

    def increment(self, now_ts=None):
        """실행 횟수를 1 증가시키고 3곳 저장소를 모두 최신 값으로 동기화."""
        cur, last_ts, tampered = self.read()
        now = int(time.time() if now_ts is None else now_ts)
        clock_rollback = bool(last_ts and now < last_ts - 86400)
        new_runs = cur + 1
        self.write(new_runs, max(now, last_ts))
        return new_runs, tampered, clock_rollback


# ---------------------------------------------------------------- 라이선스 파일 저장/검사 --
def load_saved_key(path=None):
    p = path or LICENSE_FILE
    try:
        with open(p, "r", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def save_license_key(key_str, path=None):
    p = path or LICENSE_FILE
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write("".join((key_str or "").split()))
    return p


def evaluate_license(consume_run=True, key_path=None, counter=None, pub_b64=None, cur_mid=None, today=None):
    """앱 시작/조회 시 라이선스 & 무료 체험 상태를 평가.
    반환 dict:
      {allowed: bool, status: 'licensed'|'trial'|'expired'|'invalid',
       runs: int, max_runs: int, remaining: int|None, mid: str,
       license: dict|None, message: str, clock_rollback: bool}
    """
    mid = (cur_mid or machine_id()).upper()
    store = counter or RunCounterStore(mid=mid)
    saved_key = load_saved_key(key_path)

    # 1) 저장된 정품 키 검증
    if saved_key:
        ok, res = verify_license_key(saved_key, cur_mid=mid, pub_b64=pub_b64, today=today)
        if ok:
            max_runs = int(res.get("max_runs", 0))
            if consume_run:
                runs, _, rollback = store.increment()
            else:
                runs, last_ts, _ = store.read()
                rollback = bool(last_ts and int(time.time()) < last_ts - 86400)
            if rollback and res.get("exp"):
                return {
                    "allowed": False, "status": "invalid", "runs": runs, "max_runs": max_runs,
                    "remaining": 0, "mid": mid, "license": res, "clock_rollback": True,
                    "message": "시스템 날짜가 과거로 되돌려져 기간제 라이선스를 확인할 수 없어요.\nPC 날짜를 정확히 맞춘 뒤 다시 실행해 주세요.",
                }
            if max_runs > 0 and runs > max_runs:
                return {
                    "allowed": False, "status": "expired", "runs": runs, "max_runs": max_runs,
                    "remaining": 0, "mid": mid, "license": res, "clock_rollback": rollback,
                    "message": f"라이선스 허용 실행 횟수({max_runs}회)를 모두 사용했어요.\n새 라이선스 키를 등록해 주세요.",
                }
            rem = (max(0, max_runs - runs) if max_runs > 0 else None)
            buyer = res.get("buyer") or "정품 사용자"
            exp_txt = f" · 만료일 {res['exp']}" if res.get("exp") else " · 영구 라이선스"
            return {
                "allowed": True, "status": "licensed", "runs": runs, "max_runs": max_runs,
                "remaining": rem, "mid": mid, "license": res, "clock_rollback": rollback,
                "message": f"정품 등록됨 ({buyer}{exp_txt})",
            }
        # 저장된 키가 무효/다른 PC -> 체험 잔여 여부 확인 대신 명확히 안내 (체험 남았으면 체험으로 폴백하지 않고 등록 유도)
        runs, _, _ = store.read()
        return {
            "allowed": False, "status": "invalid", "runs": runs, "max_runs": TRIAL_MAX_RUNS,
            "remaining": max(0, TRIAL_MAX_RUNS - runs), "mid": mid, "license": None, "clock_rollback": False,
            "message": res,
        }

    # 2) 무료 체험 모드 (30회 실행 제한)
    cur_runs, _, tampered = store.read()
    if tampered and cur_runs == 0:
        # 모든 저장소가 변조되어 유효한 카운트가 없는 경우 만료 처리
        return {
            "allowed": False, "status": "expired", "runs": TRIAL_MAX_RUNS, "max_runs": TRIAL_MAX_RUNS,
            "remaining": 0, "mid": mid, "license": None, "clock_rollback": False,
            "message": "체험 실행 기록이 손상되어 확인할 수 없어요.\n정품 라이선스 키를 등록해 주세요.",
        }
    if consume_run:
        if cur_runs >= TRIAL_MAX_RUNS:
            return {
                "allowed": False, "status": "expired", "runs": cur_runs, "max_runs": TRIAL_MAX_RUNS,
                "remaining": 0, "mid": mid, "license": None, "clock_rollback": False,
                "message": f"무료 체험 {TRIAL_MAX_RUNS}회를 모두 사용했어요.\n정품 라이선스 키를 등록하면 제한 없이 계속 사용할 수 있어요!",
            }
        runs, _, rollback = store.increment()
    else:
        runs, rollback = cur_runs, False
        if runs >= TRIAL_MAX_RUNS:
            return {
                "allowed": False, "status": "expired", "runs": runs, "max_runs": TRIAL_MAX_RUNS,
                "remaining": 0, "mid": mid, "license": None, "clock_rollback": False,
                "message": f"무료 체험 {TRIAL_MAX_RUNS}회를 모두 사용했어요.\n정품 라이선스 키를 등록하면 제한 없이 계속 사용할 수 있어요!",
            }
    rem = max(0, TRIAL_MAX_RUNS - runs)
    return {
        "allowed": True, "status": "trial", "runs": runs, "max_runs": TRIAL_MAX_RUNS,
        "remaining": rem, "mid": mid, "license": None, "clock_rollback": rollback,
        "message": f"무료 체험 중 ({runs}/{TRIAL_MAX_RUNS}회 사용 · {rem}회 남음)",
    }


def activate_license_key(key_str, key_path=None, cur_mid=None, pub_b64=None):
    """사용자가 입력한 라이선스 키를 검증하고 저장. 반환: (ok, info_or_err)."""
    ok, res = verify_license_key(key_str, cur_mid=cur_mid, pub_b64=pub_b64)
    if not ok:
        return False, res
    save_license_key(key_str, path=key_path)
    return True, res


RESTART_TOKEN_ENV = "DESKTOPPETS_RESTART_TOKEN"


def make_restart_token(now_ts=None, cur_mid=None):
    """내부 재시작(relaunch) 전용 단기 서명 토큰 생성 (CLI --restart 우회 방지)."""
    mid = (cur_mid or machine_id()).upper()
    ts = int(time.time() if now_ts is None else now_ts)
    key = hashlib.sha256(_STATE_PEPPER + mid.encode("utf-8")).digest()
    mac = hmac.new(key, f"restart|{mid}|{ts}".encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    return f"{ts}.{mac}"


def verify_restart_token(token, now_ts=None, cur_mid=None, max_age=60):
    """단기 재시작 토큰 검증 (기본 60초 이내 발급분만 인정)."""
    try:
        ts_s, mac = (token or "").strip().split(".", 1)
        ts = int(ts_s)
    except (ValueError, AttributeError):
        return False
    now = int(time.time() if now_ts is None else now_ts)
    if abs(now - ts) > max_age:
        return False
    mid = (cur_mid or machine_id()).upper()
    key = hashlib.sha256(_STATE_PEPPER + mid.encode("utf-8")).digest()
    expected = hmac.new(key, f"restart|{mid}|{ts}".encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    return hmac.compare_digest(mac, expected)


# ---------------------------------------------------------------- 라이선스 등록 UI --
def show_license_dialog(parent=None, status_info=None, blocking=False, theme_mode="high_contrast_dark",
                        font_scale="large", font_family="auto", on_activated=None):
    """라이선스 상태 확인 및 키 등록 창.
    blocking=True(시작 게이트)면 모달로 실행해 등록 성공 시 True, 닫기 시 False 반환."""
    own_root = parent is None
    root = tk.Tk() if own_root else parent
    if own_root:
        root.withdraw()

    info = status_info or evaluate_license(consume_run=False)
    result = {"ok": False, "info": info}

    w = tk.Toplevel(root)
    w.title("데스크톱 펫 — 라이선스 정보 · 정품 등록")
    w.minsize(560, 440)
    w.attributes("-topmost", True)

    body = tk.Frame(w, padx=18, pady=16)
    body.pack(fill="both", expand=True)

    status = info["status"]
    head_txt = {
        "licensed": "✅ 정품 라이선스가 등록되어 있어요",
        "trial": f"🎁 무료 체험 중 ({info['runs']} / {info['max_runs']}회 사용)",
        "expired": "🔒 무료 체험이 종료되었어요",
        "invalid": "⚠ 라이선스 확인이 필요해요",
    }.get(status, "라이선스 정보")
    tk.Label(body, text=head_txt, font=("Malgun Gothic", 13, "bold"), anchor="w").pack(fill="x")
    tk.Label(body, text=info["message"], font=("Malgun Gothic", 10), justify="left",
             wraplength=520, anchor="w", fg="#777777").pack(fill="x", pady=(4, 12))

    # 기기 코드 영역
    mid_box = tk.Frame(body)
    mid_box.pack(fill="x", pady=(0, 10))
    tk.Label(mid_box, text="내 PC 기기 코드 (판매자에게 전달해 키를 발급받으세요)",
             font=("Malgun Gothic", 9, "bold"), anchor="w").pack(fill="x")
    mrow = tk.Frame(mid_box)
    mrow.pack(fill="x", pady=(4, 0))
    mid_entry = tk.Entry(mrow, font=("Consolas", 11, "bold"), width=30)
    mid_entry.insert(0, info["mid"])
    mid_entry.configure(state="readonly")
    mid_entry.pack(side="left", fill="x", expand=True, ipady=4)

    def copy_mid():
        w.clipboard_clear()
        w.clipboard_append(info["mid"])
        msg_lbl.config(text="✓ 내 PC 기기 코드를 클립보드에 복사했어요!")

    tk.Button(mrow, text="📋 기기 코드 복사", font=("Malgun Gothic", 10), bg="#eef4ff", cursor="hand2",
              padx=10, command=copy_mid).pack(side="left", padx=(8, 0))

    # 라이선스 키 입력 영역
    tk.Label(body, text="발급받은 라이선스 키 (DP1.로 시작)", font=("Malgun Gothic", 9, "bold"),
             anchor="w").pack(fill="x", pady=(6, 4))
    key_txt = tk.Text(body, font=("Consolas", 10), height=4, width=54, wrap="char", padx=8, pady=6)
    key_txt.pack(fill="both", expand=True)
    existing = load_saved_key()
    if existing:
        key_txt.insert("1.0", existing)

    msg_lbl = tk.Label(body, text=" ", font=("Malgun Gothic", 9), fg="#c62828", anchor="w",
                       justify="left", wraplength=520)
    msg_lbl.pack(fill="x", pady=(6, 0))

    bar = tk.Frame(body)
    bar.pack(fill="x", pady=(10, 0))

    def paste_key():
        try:
            clip = w.clipboard_get().strip()
        except tk.TclError:
            msg_lbl.config(text="클립보드에 텍스트가 없어요.")
            return
        key_txt.delete("1.0", "end")
        key_txt.insert("1.0", clip)
        msg_lbl.config(text="붙여넣었어요. '등록' 버튼을 눌러 주세요.")

    def do_activate():
        raw = key_txt.get("1.0", "end").strip()
        ok, res = activate_license_key(raw)
        if not ok:
            msg_lbl.config(text=f"✗ {res}")
            return
        result["ok"] = True
        result["info"] = evaluate_license(consume_run=False)
        if on_activated:
            on_activated(result["info"])
        w.destroy()

    def do_close():
        w.destroy()

    tk.Button(bar, text="📋 붙여넣기", font=("Malgun Gothic", 10), cursor="hand2",
              command=paste_key).pack(side="left")
    tk.Button(bar, text="종료" if blocking else "닫기", font=("Malgun Gothic", 10), width=8, cursor="hand2",
              command=do_close).pack(side="right")
    tk.Button(bar, text="✓ 라이선스 등록" + (" 및 시작" if blocking else ""), font=("Malgun Gothic", 10, "bold"),
              bg="#eef4ff", cursor="hand2", padx=12, command=do_activate).pack(side="right", padx=(0, 8))

    w.protocol("WM_DELETE_WINDOW", do_close)
    w.bind("<Escape>", lambda e: do_close())
    theme.apply_window(w, theme_mode, font_scale, font_family)

    # 화면 가운데 배치
    w.update_idletasks()
    sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
    ww, wh = w.winfo_reqwidth(), w.winfo_reqheight()
    w.geometry(f"+{max(0, (sw - ww) // 2)}+{max(0, (sh - wh) // 3)}")
    w.focus_force()

    if blocking:
        w.grab_set()
        root.wait_window(w)
        if own_root:
            root.destroy()
        return result["ok"]
    return w
