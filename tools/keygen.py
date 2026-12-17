"""
판매자 전용 라이선스 키 발급 · 검증 CLI 도구 (절대 구매자 배포 패키지에 포함하지 마세요!).

사용 예시:
  1) 최초 키쌍 생성 및 licensing.py 에 공개키 자동 반영:
     python tools/keygen.py init --apply

  2) 구매자에게 기기 바인딩 영구 정품 키 발급:
     python tools/keygen.py issue --mid DP-A3F9-7C12-8E4B-91D0 --buyer "홍길동 (order#1001)"

  3) 기간/횟수 제한 키 발급:
     python tools/keygen.py issue --mid DP-A3F9-7C12-8E4B-91D0 --buyer "체험고객" --exp 2027-06-30 --max-runs 100

  4) 발급한 키 오프라인 검증:
     python tools/keygen.py verify --key "DP1...." --mid DP-A3F9-7C12-8E4B-91D0

  5) 현재 PC 기기 코드 확인:
     python tools/keygen.py my-mid
"""
import argparse
import base64
import csv
import datetime as dt
import os
import re
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import licensing  # noqa: E402

KEYS_DIR = os.path.join(ROOT, "keys")
PRIV_PATH = os.path.join(KEYS_DIR, "license_private.pem")
PUB_PATH = os.path.join(KEYS_DIR, "license_public.b64")
LOG_PATH = os.path.join(KEYS_DIR, "issued_log.csv")
LICENSING_PY = os.path.join(ROOT, "licensing.py")


def cmd_init(args):
    if os.path.exists(PRIV_PATH) and not args.force:
        print(f"이미 개인키가 존재합니다: {PRIV_PATH}")
        print("덮어쓰면 기존에 발급한 모든 라이선스 키가 무효화됩니다. 새로 만들려면 --force 를 붙이세요.")
        return 1
    os.makedirs(KEYS_DIR, exist_ok=True)
    priv = ed25519.Ed25519PrivateKey.generate()
    pub_raw = priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    pub_b64 = base64.urlsafe_b64encode(pub_raw).decode("ascii").rstrip("=")
    pem = priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    with open(PRIV_PATH, "wb") as f:
        f.write(pem)
    with open(PUB_PATH, "w", encoding="utf-8") as f:
        f.write(pub_b64 + "\n")
    print(f"개인키 저장됨 (외부 유출 절대 금지!): {PRIV_PATH}")
    print(f"공개키 Base64: {pub_b64}")

    if args.apply:
        with open(LICENSING_PY, "r", encoding="utf-8") as f:
            src = f.read()
        new_src, n = re.subn(
            r'^PUBLIC_KEY_B64\s*=\s*"[^"]*"',
            f'PUBLIC_KEY_B64 = "{pub_b64}"',
            src,
            count=1,
            flags=re.MULTILINE,
        )
        if n != 1:
            print("경고: licensing.py 에서 PUBLIC_KEY_B64 줄을 찾지 못했습니다.")
            return 1
        with open(LICENSING_PY, "w", encoding="utf-8") as f:
            f.write(new_src)
        print(f"licensing.py 의 PUBLIC_KEY_B64 를 자동 갱신했습니다.")
    return 0


def _load_private_key():
    if not os.path.exists(PRIV_PATH):
        raise FileNotFoundError(f"개인키가 없습니다 ({PRIV_PATH}). 먼저 'python tools/keygen.py init --apply' 를 실행하세요.")
    with open(PRIV_PATH, "rb") as f:
        return serialization.load_pem_private_key(f.read(), password=None)


def cmd_issue(args):
    priv = _load_private_key()
    mid = args.mid.strip().upper()
    if mid != "*" and not re.fullmatch(r"DP-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}", mid):
        print(f"경고: 기기 코드 형식(DP-XXXX-XXXX-XXXX-XXXX)을 확인하세요: {mid}")
    exp = (args.exp or "").strip()
    if exp:
        dt.date.fromisoformat(exp)  # 날짜 형식 검증
    payload = {
        "v": 1,
        "mid": mid,
        "plan": args.plan,
        "buyer": (args.buyer or "").strip(),
        "exp": exp,
        "max_runs": max(0, int(args.max_runs or 0)),
        "iat": dt.date.today().isoformat(),
    }
    key_str = licensing.sign_license(priv, payload)

    # 발급 이력 기록 (유출 시 추적용)
    os.makedirs(KEYS_DIR, exist_ok=True)
    need_header = not os.path.exists(LOG_PATH)
    with open(LOG_PATH, "a", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        if need_header:
            w.writerow(["issued_at", "mid", "buyer", "plan", "exp", "max_runs", "key"])
        w.writerow([dt.datetime.now().isoformat(timespec="seconds"), mid, payload["buyer"],
                    payload["plan"], exp, payload["max_runs"], key_str])

    print("\n===== 발급된 라이선스 키 =====")
    print(key_str)
    print("==============================")
    print(f"대상 기기: {mid} | 구매자: {payload['buyer'] or '-'} | 만료일: {exp or '영구'} | 최대 실행: {payload['max_runs'] or '무제한'}")
    print(f"발급 이력 저장: {LOG_PATH}")
    return 0


def cmd_verify(args):
    ok, res = licensing.verify_license_key(args.key, cur_mid=args.mid or licensing.machine_id())
    if ok:
        print("유효한 라이선스 키입니다:", res)
        return 0
    print("검증 실패:", res)
    return 1


def cmd_my_mid(_args):
    print(licensing.machine_id())
    return 0


def main():
    p = argparse.ArgumentParser(description="DesktopPets 판매자 전용 라이선스 키 발급기")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="새 Ed25519 키쌍 생성")
    p_init.add_argument("--apply", action="store_true", help="licensing.py 에 공개키 자동 반영")
    p_init.add_argument("--force", action="store_true", help="기존 개인키 덮어쓰기")
    p_init.set_defaults(fn=cmd_init)

    p_issue = sub.add_parser("issue", help="구매자 PC 기기 코드용 라이선스 키 발급")
    p_issue.add_argument("--mid", required=True, help="구매자 PC 기기 코드 (DP-XXXX-XXXX-XXXX-XXXX 또는 *)")
    p_issue.add_argument("--buyer", default="", help="구매자 이름·이메일·주문번호 (유출 추적용)")
    p_issue.add_argument("--exp", default="", help="만료일 YYYY-MM-DD (비우면 영구)")
    p_issue.add_argument("--max-runs", type=int, default=0, help="최대 실행 횟수 (0이면 무제한)")
    p_issue.add_argument("--plan", default="pro", help="플랜명 (기본: pro)")
    p_issue.set_defaults(fn=cmd_issue)

    p_ver = sub.add_parser("verify", help="라이선스 키 오프라인 검증")
    p_ver.add_argument("--key", required=True, help="검증할 DP1... 키")
    p_ver.add_argument("--mid", default="", help="검증 대상 기기 코드 (기본: 현재 PC)")
    p_ver.set_defaults(fn=cmd_verify)

    p_mid = sub.add_parser("my-mid", help="현재 PC의 기기 코드 출력")
    p_mid.set_defaults(fn=cmd_my_mid)

    args = p.parse_args()
    sys.exit(args.fn(args))


if __name__ == "__main__":
    main()
