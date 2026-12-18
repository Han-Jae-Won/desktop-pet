"""
판매자 전용 라이선스 키 발급 · 검증 · 이력 관리 GUI (절대 구매자에게 배포하지 마세요!).

실행: pythonw tools/keygen_gui.py  또는  dist_seller/LicenseKeygen.exe
- 개인키(keys/license_private.pem)는 exe에 내장하지 않고 외부 파일에서 로드합니다.
- 발급 이력은 개인키와 같은 폴더의 issued_log.csv 에 자동 기록됩니다.
"""
import base64
import csv
import datetime as dt
import json
import os
import re
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from cryptography.hazmat.primitives import serialization

# 프로젝트 루트 모듈(licensing, theme, config) import 경로 설정
if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
    ROOT_DIR = os.path.dirname(APP_DIR)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
    ROOT_DIR = os.path.dirname(APP_DIR)
    if ROOT_DIR not in sys.path:
        sys.path.insert(0, ROOT_DIR)

import config  # noqa: E402
import licensing  # noqa: E402
import theme  # noqa: E402

MID_RE = re.compile(r"^DP-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}$")
PREFS_FILE = os.path.join(os.path.dirname(config.SAVE_FILE), "seller_keygen_prefs.json")
CSV_HEADER = ["issued_at", "mid", "buyer", "plan", "exp", "max_runs", "key"]


# ---------------------------------------------------------------- 순수 로직 (테스트 가능) --
def load_prefs(path=PREFS_FILE):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_prefs(data, path=PREFS_FILE):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except OSError:
        pass


def find_default_private_key(prefs_path=PREFS_FILE):
    """저장된 경로 -> 실행 폴더 -> 상위 폴더 -> 현재 작업 폴더 순으로 license_private.pem 탐색."""
    prefs = load_prefs(prefs_path)
    candidates = [
        prefs.get("private_key_path", ""),
        os.path.join(APP_DIR, "keys", "license_private.pem"),
        os.path.join(APP_DIR, "license_private.pem"),
        os.path.join(ROOT_DIR, "keys", "license_private.pem"),
        os.path.join(os.getcwd(), "keys", "license_private.pem"),
    ]
    for p in candidates:
        if p and os.path.isfile(p):
            return os.path.abspath(p)
    return ""


def load_private_key_file(priv_path):
    if not priv_path or not os.path.isfile(priv_path):
        raise FileNotFoundError("개인키 파일(license_private.pem)을 찾을 수 없습니다.")
    with open(priv_path, "rb") as f:
        return serialization.load_pem_private_key(f.read(), password=None)


def public_key_b64_of(priv_key) -> str:
    raw = priv_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def private_key_matches_app(priv_key, expected_pub_b64=None) -> bool:
    expected = (expected_pub_b64 or licensing.PUBLIC_KEY_B64).strip()
    return public_key_b64_of(priv_key) == expected


def log_path_for(priv_path: str) -> str:
    base = os.path.dirname(os.path.abspath(priv_path)) if priv_path else os.path.join(ROOT_DIR, "keys")
    return os.path.join(base, "issued_log.csv")


def issue_license(priv_path: str, mid: str, buyer: str = "", plan: str = "pro",
                  exp: str = "", max_runs: int = 0, log_path: str = None):
    """라이선스 키를 서명 발급하고 issued_log.csv 에 기록. 반환: (key_str, payload, log_file)."""
    priv = load_private_key_file(priv_path)
    clean_mid = (mid or "").strip().upper()
    if not clean_mid:
        raise ValueError("구매자 PC 기기 코드를 입력해 주세요.")
    if clean_mid != "*" and not MID_RE.fullmatch(clean_mid):
        raise ValueError(f"기기 코드 형식이 올바르지 않아요.\n예: DP-A3F9-7C12-8E4B-91D0 (또는 공용 *)")
    clean_exp = (exp or "").strip()
    if clean_exp:
        try:
            dt.date.fromisoformat(clean_exp)
        except ValueError as e:
            raise ValueError("만료일은 YYYY-MM-DD 형식으로 입력해 주세요. (예: 2027-12-31)") from e
    runs_val = max(0, int(max_runs or 0))
    payload = {
        "v": 1,
        "mid": clean_mid,
        "plan": (plan or "pro").strip() or "pro",
        "buyer": (buyer or "").strip(),
        "exp": clean_exp,
        "max_runs": runs_val,
        "iat": dt.date.today().isoformat(),
    }
    key_str = licensing.sign_license(priv, payload)

    csv_file = log_path or log_path_for(priv_path)
    os.makedirs(os.path.dirname(csv_file), exist_ok=True)
    need_header = not os.path.exists(csv_file)
    with open(csv_file, "a", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        if need_header:
            w.writerow(CSV_HEADER)
        w.writerow([
            dt.datetime.now().isoformat(timespec="seconds"),
            clean_mid,
            payload["buyer"],
            payload["plan"],
            clean_exp,
            runs_val,
            key_str,
        ])
    return key_str, payload, csv_file


def load_issued_log(log_file: str):
    """issued_log.csv 를 최신순 dict 목록으로 읽어 반환 (엑셀 저장 CP949 호환)."""
    if not log_file or not os.path.isfile(log_file):
        return []
    for enc in ("utf-8-sig", "cp949"):
        rows = []
        try:
            with open(log_file, "r", encoding=enc, newline="") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    if row and row.get("key"):
                        rows.append({
                            "issued_at": row.get("issued_at", ""),
                            "mid": row.get("mid", ""),
                            "buyer": row.get("buyer", ""),
                            "plan": row.get("plan", ""),
                            "exp": row.get("exp", ""),
                            "max_runs": row.get("max_runs", "0"),
                            "key": row.get("key", ""),
                        })
            rows.reverse()
            return rows
        except UnicodeDecodeError:
            continue
        except (OSError, csv.Error):
            return []
    return []


def format_buyer_message(key_str: str, mid: str, buyer: str = "", exp: str = "", max_runs: int = 0) -> str:
    """구매자에게 바로 전송할 수 있는 정품 등록 안내문 생성."""
    who = f"{buyer}님, " if buyer else ""
    exp_line = f"· 사용 기한: {exp}까지" if exp else "· 사용 기한: 영구 사용"
    runs_line = f"· 실행 제한: {max_runs}회" if int(max_runs or 0) > 0 else "· 실행 제한: 무제한"
    mid_line = "· 적용 PC: 공용 (*)" if mid == "*" else f"· 적용 기기 코드: {mid}"
    return (
        f"[데스크톱 펫 정품 라이선스 안내]\n"
        f"{who}구매해 주셔서 감사합니다!\n\n"
        f"{mid_line}\n"
        f"{exp_line}\n"
        f"{runs_line}\n\n"
        f"■ 라이선스 키 (아래 한 줄 전체를 복사해 주세요)\n"
        f"{key_str}\n\n"
        f"■ 등록 방법\n"
        f"1. DesktopPets.exe 실행 (또는 트레이 아이콘 우클릭 → '라이선스...').\n"
        f"2. '📋 붙여넣기' 클릭 후 '✓ 라이선스 등록'을 누르면 바로 적용됩니다."
    )


# ---------------------------------------------------------------- GUI 앱 --
class KeygenApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("데스크톱 펫 — 판매자 전용 라이선스 발급기")
        self.root.minsize(780, 650)

        self.theme_mode = "high_contrast_dark"
        self.font_scale = "large"
        self.font_family = "auto"
        self.priv_path = find_default_private_key()
        self.priv_key = None
        self.last_issued = None
        self.log_rows = []

        self._build_ui()
        self._load_key_path(self.priv_path, silent=True)
        self._apply_theme()
        self._center()

    def _build_ui(self):
        outer = tk.Frame(self.root, padx=16, pady=12)
        outer.pack(fill="both", expand=True)

        # 헤더
        head = tk.Frame(outer)
        head.pack(fill="x", pady=(0, 8))
        tk.Label(head, text="🔑 데스크톱 펫 판매자 전용 라이선스 발급기",
                 font=("Malgun Gothic", 14, "bold"), anchor="w").pack(side="left")
        tk.Button(head, text="내 PC 코드 복사", font=("Malgun Gothic", 9), cursor="hand2",
                  command=self._copy_my_mid).pack(side="right")

        # 개인키 상태 바
        kbox = tk.Frame(outer, padx=10, pady=8, relief="groove", bd=1)
        kbox.pack(fill="x", pady=(0, 10))
        top_k = tk.Frame(kbox)
        top_k.pack(fill="x")
        tk.Label(top_k, text="개인키 파일:", font=("Malgun Gothic", 9, "bold")).pack(side="left")
        self.priv_var = tk.StringVar(value=self.priv_path or "(선택 안 됨)")
        tk.Entry(top_k, textvariable=self.priv_var, state="readonly",
                 font=("Consolas", 9)).pack(side="left", fill="x", expand=True, padx=(6, 6))
        tk.Button(top_k, text="파일 선택...", font=("Malgun Gothic", 9), cursor="hand2",
                  command=self._browse_key).pack(side="left")
        self.key_status_lbl = tk.Label(kbox, text="", font=("Malgun Gothic", 9, "bold"), anchor="w")
        self.key_status_lbl.pack(fill="x", pady=(4, 0))

        # 탭
        self.nb = ttk.Notebook(outer)
        self.nb.pack(fill="both", expand=True)
        self._build_tab_issue()
        self._build_tab_verify()
        self._build_tab_history()

        # 하단 상태바
        self.status_lbl = tk.Label(outer, text="준비됨 · 절대 이 프로그램과 개인키(license_private.pem)를 구매자에게 전달하지 마세요.",
                                   font=("Malgun Gothic", 9), anchor="w")
        self.status_lbl.pack(fill="x", pady=(8, 0))

    # ----- 탭 1: 라이선스 발급
    def _build_tab_issue(self):
        tab = tk.Frame(self.nb, padx=14, pady=12)
        self.nb.add(tab, text="  🔑 라이선스 발급  ")

        # 기기 코드
        r1 = tk.Frame(tab)
        r1.pack(fill="x", pady=(0, 8))
        tk.Label(r1, text="구매자 기기 코드", font=("Malgun Gothic", 10, "bold"), width=15, anchor="w").pack(side="left")
        self.mid_var = tk.StringVar()
        self.mid_entry = tk.Entry(r1, textvariable=self.mid_var, font=("Consolas", 11, "bold"), width=26)
        self.mid_entry.pack(side="left", fill="x", expand=True, ipady=3)
        tk.Button(r1, text="📋 붙여넣기", font=("Malgun Gothic", 9), cursor="hand2",
                  command=self._paste_mid).pack(side="left", padx=(6, 0))
        tk.Button(r1, text="내 PC", font=("Malgun Gothic", 9), cursor="hand2",
                  command=lambda: self.mid_var.set(licensing.machine_id())).pack(side="left", padx=(4, 0))
        self.univ_var = tk.BooleanVar(value=False)
        tk.Checkbutton(r1, text="공용(*)", variable=self.univ_var, font=("Malgun Gothic", 9),
                       command=self._toggle_universal).pack(side="left", padx=(6, 0))

        # 구매자 / 플랜
        r2 = tk.Frame(tab)
        r2.pack(fill="x", pady=(0, 8))
        tk.Label(r2, text="구매자 / 메모", font=("Malgun Gothic", 10, "bold"), width=15, anchor="w").pack(side="left")
        self.buyer_var = tk.StringVar()
        tk.Entry(r2, textvariable=self.buyer_var, font=("Malgun Gothic", 10)).pack(side="left", fill="x", expand=True, ipady=3)
        tk.Label(r2, text="플랜", font=("Malgun Gothic", 10, "bold")).pack(side="left", padx=(12, 4))
        self.plan_var = tk.StringVar(value="pro")
        ttk.Combobox(r2, textvariable=self.plan_var, values=("pro", "standard", "corp", "trial_ext"),
                     width=11, font=("Malgun Gothic", 10)).pack(side="left")

        # 만료일
        r3 = tk.Frame(tab)
        r3.pack(fill="x", pady=(0, 8))
        tk.Label(r3, text="만료일 (선택)", font=("Malgun Gothic", 10, "bold"), width=15, anchor="w").pack(side="left")
        self.exp_var = tk.StringVar(value="")
        tk.Entry(r3, textvariable=self.exp_var, font=("Consolas", 10), width=14).pack(side="left", ipady=3)
        for label, days in (("영구", 0), ("+30일", 30), ("+90일", 90), ("+1년", 365)):
            tk.Button(r3, text=label, font=("Malgun Gothic", 9), cursor="hand2",
                      command=lambda d=days: self._set_exp_days(d)).pack(side="left", padx=(5, 0))

        # 최대 실행 횟수
        r4 = tk.Frame(tab)
        r4.pack(fill="x", pady=(0, 10))
        tk.Label(r4, text="최대 실행 횟수", font=("Malgun Gothic", 10, "bold"), width=15, anchor="w").pack(side="left")
        self.runs_var = tk.StringVar(value="0")
        tk.Entry(r4, textvariable=self.runs_var, font=("Consolas", 10), width=10).pack(side="left", ipady=3)
        for label, val in (("무제한(0)", "0"), ("50회", "50"), ("100회", "100"), ("500회", "500")):
            tk.Button(r4, text=label, font=("Malgun Gothic", 9), cursor="hand2",
                      command=lambda v=val: self.runs_var.set(v)).pack(side="left", padx=(5, 0))

        # 발급 실행 버튼 행
        r5 = tk.Frame(tab)
        r5.pack(fill="x", pady=(2, 10))
        self.auto_copy_var = tk.BooleanVar(value=True)
        tk.Checkbutton(r5, text="발급 시 키 자동 복사", variable=self.auto_copy_var,
                       font=("Malgun Gothic", 9)).pack(side="left")
        tk.Button(r5, text="✨ 라이선스 키 발급", font=("Malgun Gothic", 11, "bold"),
                  bg="#eef4ff", padx=16, pady=4, cursor="hand2",
                  command=self._do_issue).pack(side="right")

        # 발급 결과 영역
        tk.Label(tab, text="발급된 라이선스 키 (DP1...)", font=("Malgun Gothic", 9, "bold"),
                 anchor="w").pack(fill="x")
        self.out_txt = tk.Text(tab, font=("Consolas", 10), height=5, wrap="char", padx=8, pady=6)
        self.out_txt.pack(fill="both", expand=True, pady=(4, 8))

        act = tk.Frame(tab)
        act.pack(fill="x")
        tk.Button(act, text="📋 키만 복사", font=("Malgun Gothic", 10), cursor="hand2",
                  command=self._copy_last_key).pack(side="left")
        tk.Button(act, text="💬 구매자 안내문 포함 복사", font=("Malgun Gothic", 10, "bold"),
                  bg="#eef4ff", cursor="hand2", padx=10,
                  command=self._copy_last_buyer_msg).pack(side="left", padx=(8, 0))
        tk.Button(act, text="입력 초기화", font=("Malgun Gothic", 9), cursor="hand2",
                  command=self._clear_issue_form).pack(side="right")

        self.mid_entry.bind("<Return>", lambda _e: self._do_issue())

    # ----- 탭 2: 키 검증
    def _build_tab_verify(self):
        tab = tk.Frame(self.nb, padx=14, pady=12)
        self.nb.add(tab, text="  🔍 키 검증  ")

        tk.Label(tab, text="검증할 라이선스 키 (DP1...)", font=("Malgun Gothic", 10, "bold"), anchor="w").pack(fill="x")
        self.ver_key_txt = tk.Text(tab, font=("Consolas", 10), height=4, wrap="char", padx=8, pady=6)
        self.ver_key_txt.pack(fill="x", pady=(4, 8))

        row = tk.Frame(tab)
        row.pack(fill="x", pady=(0, 10))
        tk.Label(row, text="대상 기기 코드 (비우면 키 내부 코드로 검증)", font=("Malgun Gothic", 9, "bold")).pack(side="left")
        self.ver_mid_var = tk.StringVar()
        tk.Entry(row, textvariable=self.ver_mid_var, font=("Consolas", 10), width=24).pack(side="left", padx=(8, 6), ipady=2)
        tk.Button(row, text="내 PC", font=("Malgun Gothic", 9), cursor="hand2",
                  command=lambda: self.ver_mid_var.set(licensing.machine_id())).pack(side="left", padx=(0, 6))
        tk.Button(row, text="🔍 검증하기", font=("Malgun Gothic", 10, "bold"), bg="#eef4ff", cursor="hand2",
                  padx=12, command=self._do_verify).pack(side="right")

        tk.Label(tab, text="검증 결과", font=("Malgun Gothic", 10, "bold"), anchor="w").pack(fill="x")
        self.ver_out = tk.Text(tab, font=("Malgun Gothic", 10), height=8, wrap="word", padx=10, pady=8, state="disabled")
        self.ver_out.pack(fill="both", expand=True, pady=(4, 0))

    # ----- 탭 3: 발급 이력
    def _build_tab_history(self):
        tab = tk.Frame(self.nb, padx=14, pady=12)
        self.nb.add(tab, text="  📋 발급 이력  ")

        top = tk.Frame(tab)
        top.pack(fill="x", pady=(0, 8))
        tk.Label(top, text="검색 (구매자·기기코드):", font=("Malgun Gothic", 9, "bold")).pack(side="left")
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._refresh_history_view())
        tk.Entry(top, textvariable=self.search_var, font=("Malgun Gothic", 10), width=26).pack(side="left", padx=(6, 8), ipady=2)
        tk.Button(top, text="↻ 새로고침", font=("Malgun Gothic", 9), cursor="hand2",
                  command=self._reload_history).pack(side="left")
        tk.Button(top, text="📁 keys 폴더 열기", font=("Malgun Gothic", 9), cursor="hand2",
                  command=self._open_keys_folder).pack(side="right")

        cols = ("issued_at", "buyer", "mid", "plan", "exp", "max_runs")
        self.tree = ttk.Treeview(tab, columns=cols, show="headings", height=12)
        headers = [
            ("issued_at", "발급일시", 145),
            ("buyer", "구매자", 145),
            ("mid", "기기 코드", 185),
            ("plan", "플랜", 65),
            ("exp", "만료일", 95),
            ("max_runs", "최대횟수", 70),
        ]
        for cid, title, w in headers:
            self.tree.heading(cid, text=title)
            self.tree.column(cid, width=w, anchor="w")
        sb = ttk.Scrollbar(tab, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        bot = tk.Frame(self.nb)  # placeholder avoided; attach inside tab via wrapper
        bot.destroy()
        # 버튼 바를 하단에 배치하기 위해 frame 재정렬
        self.tree.pack_forget()
        sb.pack_forget()
        mid_wrap = tk.Frame(tab)
        mid_wrap.pack(fill="both", expand=True)
        self.tree.pack(in_=mid_wrap, side="left", fill="both", expand=True)
        sb.pack(in_=mid_wrap, side="right", fill="y")

        hbar = tk.Frame(tab)
        hbar.pack(fill="x", pady=(8, 0))
        tk.Button(hbar, text="📋 선택한 키 복사", font=("Malgun Gothic", 10), cursor="hand2",
                  command=self._copy_selected_history_key).pack(side="left")
        tk.Button(hbar, text="💬 선택한 안내문 복사", font=("Malgun Gothic", 10), bg="#eef4ff", cursor="hand2",
                  command=self._copy_selected_history_msg).pack(side="left", padx=(8, 0))
        self.hist_count_lbl = tk.Label(hbar, text="총 0건", font=("Malgun Gothic", 9))
        self.hist_count_lbl.pack(side="right")

    # ----- 동작 메서드
    def _apply_theme(self):
        theme.apply_window(self.root, self.theme_mode, self.font_scale, self.font_family)
        self._update_key_badge()

    def _center(self):
        self.root.update_idletasks()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        ww, wh = self.root.winfo_reqwidth(), self.root.winfo_reqheight()
        self.root.geometry(f"+{max(0, (sw - ww) // 2)}+{max(0, (sh - wh) // 4)}")

    def _set_status(self, msg):
        self.status_lbl.config(text=msg)

    def _browse_key(self):
        init_dir = os.path.dirname(self.priv_path) if self.priv_path else ROOT_DIR
        path = filedialog.askopenfilename(
            parent=self.root,
            title="판매자 개인키(license_private.pem) 선택",
            initialdir=init_dir,
            filetypes=[("PEM 개인키", "*.pem"), ("모든 파일", "*.*")],
        )
        if path:
            self._load_key_path(path, silent=False)

    def _load_key_path(self, path, silent=False):
        self.priv_path = path or ""
        self.priv_var.set(self.priv_path or "(선택 안 됨)")
        self.priv_key = None
        if self.priv_path and os.path.isfile(self.priv_path):
            try:
                self.priv_key = load_private_key_file(self.priv_path)
                prefs = load_prefs()
                prefs["private_key_path"] = os.path.abspath(self.priv_path)
                save_prefs(prefs)
            except Exception as e:
                if not silent:
                    messagebox.showerror("개인키 오류", f"개인키를 불러오지 못했어요:\n{e}", parent=self.root)
        self._update_key_badge()
        self._reload_history()

    def _update_key_badge(self):
        pal = theme.palette(self.theme_mode)
        if not self.priv_key:
            self.key_status_lbl.config(
                text="⚠ 개인키가 로드되지 않았어요. '파일 선택...'에서 keys/license_private.pem 을 지정해 주세요.",
                fg=pal["warn"],
            )
        elif private_key_matches_app(self.priv_key):
            self.key_status_lbl.config(
                text="✓ 개인키 준비 완료 (DesktopPets.exe 내장 공개키와 일치)",
                fg=pal["ok"],
            )
        else:
            self.key_status_lbl.config(
                text="⚠ 주의: 이 개인키의 공개키가 현재 앱 내장 공개키와 다릅니다! (다른 버전용 키인지 확인하세요)",
                fg=pal["warn"],
            )

    def _copy_my_mid(self):
        mid = licensing.machine_id()
        self.root.clipboard_clear()
        self.root.clipboard_append(mid)
        self._set_status(f"✓ 내 PC 기기 코드를 복사했어요: {mid}")

    def _paste_mid(self):
        try:
            clip = self.root.clipboard_get().strip()
        except tk.TclError:
            self._set_status("클립보드에 텍스트가 없어요.")
            return
        self.univ_var.set(clip == "*")
        self.mid_var.set(clip.upper())
        self._set_status("기기 코드를 붙여넣었어요.")

    def _toggle_universal(self):
        if self.univ_var.get():
            self.mid_var.set("*")
        elif self.mid_var.get().strip() == "*":
            self.mid_var.set("")

    def _set_exp_days(self, days: int):
        if days <= 0:
            self.exp_var.set("")
        else:
            self.exp_var.set((dt.date.today() + dt.timedelta(days=days)).isoformat())

    def _do_issue(self):
        if not self.priv_key or not self.priv_path:
            messagebox.showwarning("개인키 필요", "먼저 상단에서 판매자 개인키(license_private.pem)를 선택해 주세요.", parent=self.root)
            return
        try:
            max_runs = int((self.runs_var.get() or "0").strip())
        except ValueError:
            messagebox.showerror("입력 오류", "최대 실행 횟수는 숫자로 입력해 주세요. (무제한은 0)", parent=self.root)
            return
        try:
            key_str, payload, csv_file = issue_license(
                priv_path=self.priv_path,
                mid=self.mid_var.get(),
                buyer=self.buyer_var.get(),
                plan=self.plan_var.get(),
                exp=self.exp_var.get(),
                max_runs=max_runs,
            )
        except Exception as e:
            messagebox.showerror("발급 실패", str(e), parent=self.root)
            return

        self.last_issued = (key_str, payload)
        self.out_txt.delete("1.0", "end")
        self.out_txt.insert("1.0", key_str)
        if self.auto_copy_var.get():
            self.root.clipboard_clear()
            self.root.clipboard_append(key_str)
            self._set_status(f"✓ 발급 및 클립보드 복사 완료! ({payload['buyer'] or payload['mid']}) · 이력 저장: {os.path.basename(csv_file)}")
        else:
            self._set_status(f"✓ 발급 완료! ({payload['buyer'] or payload['mid']})")
        self._reload_history()

    def _copy_last_key(self):
        key_str = self.out_txt.get("1.0", "end").strip()
        if not key_str:
            self._set_status("복사할 라이선스 키가 없어요.")
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(key_str)
        self._set_status("✓ 라이선스 키를 클립보드에 복사했어요.")

    def _copy_last_buyer_msg(self):
        if not self.last_issued:
            self._set_status("먼저 라이선스 키를 발급해 주세요.")
            return
        key_str, p = self.last_issued
        msg = format_buyer_message(key_str, p["mid"], p["buyer"], p["exp"], p["max_runs"])
        self.root.clipboard_clear()
        self.root.clipboard_append(msg)
        self._set_status("✓ 구매자 안내문과 라이선스 키를 함께 복사했어요! (카톡/메시지에 바로 붙여넣으세요)")

    def _clear_issue_form(self):
        self.univ_var.set(False)
        self.mid_var.set("")
        self.buyer_var.set("")
        self.exp_var.set("")
        self.runs_var.set("0")
        self.out_txt.delete("1.0", "end")
        self.last_issued = None
        self.mid_entry.focus_set()

    def _do_verify(self):
        key_str = self.ver_key_txt.get("1.0", "end").strip()
        target_mid = self.ver_mid_var.get().strip().upper()
        pub_b64 = public_key_b64_of(self.priv_key) if self.priv_key else licensing.PUBLIC_KEY_B64

        # 대상 기기 코드를 비웠으면 키 내부 payload 의 mid 를 읽어 서명·만료 검증
        if not target_mid and key_str:
            try:
                parts = "".join(key_str.split()).split(".")
                if len(parts) == 3:
                    pad = "=" * ((4 - len(parts[1]) % 4) % 4)
                    obj = json.loads(base64.urlsafe_b64decode(parts[1] + pad).decode("utf-8"))
                    target_mid = str(obj.get("mid", "")).strip().upper()
            except Exception:
                pass

        ok, res = licensing.verify_license_key(key_str, cur_mid=target_mid or licensing.machine_id(), pub_b64=pub_b64)
        self.ver_out.configure(state="normal")
        self.ver_out.delete("1.0", "end")
        if ok:
            lines = [
                "✅ 유효한 정품 라이선스 키입니다!",
                "",
                f"· 대상 기기 코드: {res['mid']}",
                f"· 구매자: {res['buyer'] or '(미기재)'}",
                f"· 플랜: {res['plan']}",
                f"· 만료일: {res['exp'] or '영구 사용'}",
                f"· 최대 실행 횟수: {res['max_runs'] or '무제한'}",
                f"· 발급일: {res['iat'] or '-'}",
            ]
            self.ver_out.insert("1.0", "\n".join(lines))
            self._set_status("✓ 유효한 라이선스 키로 확인되었어요.")
        else:
            self.ver_out.insert("1.0", f"❌ 검증 실패\n\n사유: {res}")
            self._set_status("✗ 라이선스 검증에 실패했어요.")
        self.ver_out.configure(state="disabled")

    def _reload_history(self):
        self.log_rows = load_issued_log(log_path_for(self.priv_path)) if self.priv_path else []
        self._refresh_history_view()

    def _refresh_history_view(self):
        q = self.search_var.get().strip().lower()
        for item in self.tree.get_children():
            self.tree.delete(item)
        shown = []
        for idx, r in enumerate(self.log_rows):
            hay = f"{r['buyer']} {r['mid']} {r['plan']} {r['issued_at']}".lower()
            if q and q not in hay:
                continue
            shown.append((idx, r))
            self.tree.insert("", "end", iid=str(idx), values=(
                r["issued_at"],
                r["buyer"] or "-",
                r["mid"],
                r["plan"],
                r["exp"] or "영구",
                "무제한" if str(r["max_runs"]) in ("0", "") else f"{r['max_runs']}회",
            ))
        self.hist_count_lbl.config(text=f"표시 {len(shown)}건 / 전체 {len(self.log_rows)}건")

    def _selected_history_row(self):
        sel = self.tree.selection()
        if not sel:
            self._set_status("이력 표에서 항목을 먼저 선택해 주세요.")
            return None
        idx = int(sel[0])
        return self.log_rows[idx] if 0 <= idx < len(self.log_rows) else None

    def _copy_selected_history_key(self):
        r = self._selected_history_row()
        if not r:
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(r["key"])
        self._set_status(f"✓ 선택한 키를 복사했어요 ({r['buyer'] or r['mid']})")

    def _copy_selected_history_msg(self):
        r = self._selected_history_row()
        if not r:
            return
        msg = format_buyer_message(r["key"], r["mid"], r["buyer"], r["exp"], int(r["max_runs"] or 0))
        self.root.clipboard_clear()
        self.root.clipboard_append(msg)
        self._set_status(f"✓ 선택한 구매자 안내문을 복사했어요 ({r['buyer'] or r['mid']})")

    def _open_keys_folder(self):
        folder = os.path.dirname(os.path.abspath(self.priv_path)) if self.priv_path else os.path.join(ROOT_DIR, "keys")
        os.makedirs(folder, exist_ok=True)
        try:
            os.startfile(folder)
        except OSError as e:
            self._set_status(f"폴더를 열지 못했어요: {e}")

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    KeygenApp().run()
