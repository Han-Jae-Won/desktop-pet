"""상용 라이선스 · 30회 무료 체험 · 다중 저장소 변조 방지 단위 테스트."""
import base64
import datetime as dt
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ed25519  # noqa: E402

import licensing  # noqa: E402


def _gen_keypair():
    priv = ed25519.Ed25519PrivateKey.generate()
    pub_raw = priv.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    pub_b64 = base64.urlsafe_b64encode(pub_raw).decode("ascii").rstrip("=")
    return priv, pub_b64


class TestLicensing(unittest.TestCase):
    def test_machine_id_format_and_determinism(self):
        mid1 = licensing.machine_id()
        mid2 = licensing.machine_id()
        self.assertEqual(mid1, mid2)
        self.assertRegex(mid1, r"^DP-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}$")

    def test_ed25519_sign_and_verify_cases(self):
        priv, pub_b64 = _gen_keypair()
        mid_a = "DP-1111-2222-3333-4444"
        mid_b = "DP-AAAA-BBBB-CCCC-DDDD"

        key = licensing.sign_license(priv, {
            "v": 1, "mid": mid_a, "plan": "pro", "buyer": "홍길동",
            "exp": "2027-12-31", "max_runs": 0, "iat": "2026-12-17",
        })
        self.assertTrue(key.startswith("DP1."))

        # 정상 검증
        ok, info = licensing.verify_license_key(key, cur_mid=mid_a, pub_b64=pub_b64, today=dt.date(2026, 12, 18))
        self.assertTrue(ok)
        self.assertEqual(info["buyer"], "홍길동")
        self.assertEqual(info["plan"], "pro")

        # 다른 PC(기기 코드 불일치) 거부 — 불법 복사 차단
        ok_other, msg_other = licensing.verify_license_key(key, cur_mid=mid_b, pub_b64=pub_b64, today=dt.date(2026, 12, 18))
        self.assertFalse(ok_other)
        self.assertIn("다른 PC", msg_other)

        # 기간 만료 거부
        ok_exp, msg_exp = licensing.verify_license_key(key, cur_mid=mid_a, pub_b64=pub_b64, today=dt.date(2028, 1, 1))
        self.assertFalse(ok_exp)
        self.assertIn("만료", msg_exp)

        # 서명/페이로드 변조 거부
        parts = key.split(".")
        tampered = f"{parts[0]}.{parts[1][:-2]}AA.{parts[2]}"
        ok_t, _ = licensing.verify_license_key(tampered, cur_mid=mid_a, pub_b64=pub_b64)
        self.assertFalse(ok_t)

        # 공용 키(mid="*")는 어느 기기에서나 통과
        univ = licensing.sign_license(priv, {"v": 1, "mid": "*", "plan": "corp", "buyer": "팀", "exp": "", "max_runs": 0})
        ok_u, _ = licensing.verify_license_key(univ, cur_mid=mid_b, pub_b64=pub_b64)
        self.assertTrue(ok_u)

    def test_run_counter_anti_reset_and_tamper(self):
        mid = "DP-1234-5678-9ABC-DEF0"
        with tempfile.TemporaryDirectory() as td:
            p1 = os.path.join(td, "local", ".runstate.dat")
            p2 = os.path.join(td, "roaming", ".state.dat")
            store = licensing.RunCounterStore(mid=mid, primary_path=p1, mirror_path=p2, use_registry=False)

            for i in range(1, 6):
                runs, tampered, rollback = store.increment(now_ts=1_700_000_000 + i * 60)
                self.assertEqual(runs, i)
                self.assertFalse(tampered)
                self.assertFalse(rollback)

            # 1차 파일 삭제해도 미러 파일에서 5회 복구
            os.remove(p1)
            runs, _, _ = store.read()
            self.assertEqual(runs, 5)
            runs, _, _ = store.increment(now_ts=1_700_001_000)
            self.assertEqual(runs, 6)
            self.assertTrue(os.path.exists(p1))

            # 1차 파일을 임의 값으로 변조해도 미러의 정상 최댓값(6) 유지
            os.remove(p1)
            with open(p1, "w", encoding="utf-8") as f:
                f.write("forged-token-data")
            runs, _, tampered = store.read()
            self.assertEqual(runs, 6)
            self.assertTrue(tampered)

            # 시스템 시계 과거 되돌림(>24시간) 감지
            _, _, rollback = store.increment(now_ts=1_700_001_000 - 100_000)
            self.assertTrue(rollback)

    def test_trial_30_runs_and_activation_unlock(self):
        priv, pub_b64 = _gen_keypair()
        mid = "DP-CAFE-BABE-0001-0002"
        with tempfile.TemporaryDirectory() as td:
            key_path = os.path.join(td, "license.key")
            store = licensing.RunCounterStore(
                mid=mid,
                primary_path=os.path.join(td, "p1.dat"),
                mirror_path=os.path.join(td, "p2.dat"),
                use_registry=False,
            )

            # 1~30회 무료 체험 허용
            for i in range(1, licensing.TRIAL_MAX_RUNS + 1):
                st = licensing.evaluate_license(
                    consume_run=True, key_path=key_path, counter=store, pub_b64=pub_b64, cur_mid=mid,
                )
                self.assertTrue(st["allowed"])
                self.assertEqual(st["status"], "trial")
                self.assertEqual(st["runs"], i)
                self.assertEqual(st["remaining"], licensing.TRIAL_MAX_RUNS - i)

            # 31회차 차단
            st_block = licensing.evaluate_license(
                consume_run=True, key_path=key_path, counter=store, pub_b64=pub_b64, cur_mid=mid,
            )
            self.assertFalse(st_block["allowed"])
            self.assertEqual(st_block["status"], "expired")
            self.assertEqual(st_block["remaining"], 0)

            # consume_run=False 여도 30회 소진 상태면 여전히 차단
            st_check = licensing.evaluate_license(
                consume_run=False, key_path=key_path, counter=store, pub_b64=pub_b64, cur_mid=mid,
            )
            self.assertFalse(st_check["allowed"])

            # 정품 키 등록 후 즉시 잠금 해제
            valid_key = licensing.sign_license(priv, {
                "v": 1, "mid": mid, "plan": "pro", "buyer": "구매자", "exp": "", "max_runs": 0,
            })
            ok, _ = licensing.activate_license_key(valid_key, key_path=key_path, cur_mid=mid, pub_b64=pub_b64)
            self.assertTrue(ok)

            st_pro = licensing.evaluate_license(
                consume_run=True, key_path=key_path, counter=store, pub_b64=pub_b64, cur_mid=mid,
            )
            self.assertTrue(st_pro["allowed"])
            self.assertEqual(st_pro["status"], "licensed")
            self.assertIsNone(st_pro["remaining"])

    def test_all_stores_tampered_blocks_trial(self):
        mid = "DP-DEAD-BEEF-1111-2222"
        with tempfile.TemporaryDirectory() as td:
            p1 = os.path.join(td, "p1.dat")
            p2 = os.path.join(td, "p2.dat")
            with open(p1, "w", encoding="utf-8") as f:
                f.write("bad1")
            with open(p2, "w", encoding="utf-8") as f:
                f.write("bad2")
            store = licensing.RunCounterStore(mid=mid, primary_path=p1, mirror_path=p2, use_registry=False)
            st = licensing.evaluate_license(
                consume_run=True, key_path=os.path.join(td, "none.key"), counter=store, cur_mid=mid,
            )
            self.assertFalse(st["allowed"])
            self.assertEqual(st["status"], "expired")

    def test_limited_runs_license(self):
        priv, pub_b64 = _gen_keypair()
        mid = "DP-5555-6666-7777-8888"
        with tempfile.TemporaryDirectory() as td:
            key_path = os.path.join(td, "license.key")
            store = licensing.RunCounterStore(
                mid=mid, primary_path=os.path.join(td, "p1.dat"),
                mirror_path=os.path.join(td, "p2.dat"), use_registry=False,
            )
            key = licensing.sign_license(priv, {
                "v": 1, "mid": mid, "plan": "pack5", "buyer": "테스터", "exp": "", "max_runs": 3,
            })
            licensing.activate_license_key(key, key_path=key_path, cur_mid=mid, pub_b64=pub_b64)
            for i in range(1, 4):
                st = licensing.evaluate_license(consume_run=True, key_path=key_path, counter=store, pub_b64=pub_b64, cur_mid=mid)
                self.assertTrue(st["allowed"])
                self.assertEqual(st["remaining"], 3 - i)
            st4 = licensing.evaluate_license(consume_run=True, key_path=key_path, counter=store, pub_b64=pub_b64, cur_mid=mid)
            self.assertFalse(st4["allowed"])
            self.assertEqual(st4["status"], "expired")

    def test_restart_token_validation(self):
        mid = "DP-0001-0002-0003-0004"
        tok = licensing.make_restart_token(now_ts=1_700_000_000, cur_mid=mid)
        self.assertTrue(licensing.verify_restart_token(tok, now_ts=1_700_000_020, cur_mid=mid))
        self.assertFalse(licensing.verify_restart_token(tok, now_ts=1_700_000_200, cur_mid=mid))
        self.assertFalse(licensing.verify_restart_token(tok, now_ts=1_700_000_020, cur_mid="DP-9999-9999-9999-9999"))
        self.assertFalse(licensing.verify_restart_token("forged.token", now_ts=1_700_000_020, cur_mid=mid))

    def test_embedded_public_key_matches_local_private_key(self):
        pem_path = os.path.join(ROOT, "keys", "license_private.pem")
        if not os.path.exists(pem_path):
            self.skipTest("판매자 개인키 파일이 없는 환경")
        with open(pem_path, "rb") as f:
            priv = serialization.load_pem_private_key(f.read(), password=None)
        mid = licensing.machine_id()
        key = licensing.sign_license(priv, {
            "v": 1, "mid": mid, "plan": "pro", "buyer": "자체검증", "exp": "", "max_runs": 0,
        })
        ok, info = licensing.verify_license_key(key, cur_mid=mid)
        self.assertTrue(ok, f"내장 공개키 검증 실패: {info}")
        self.assertEqual(info["buyer"], "자체검증")

    def test_keygen_gui_logic_and_smoke(self):
        tools_dir = os.path.join(ROOT, "tools")
        if tools_dir not in sys.path:
            sys.path.insert(0, tools_dir)
        import keygen_gui

        priv, pub_b64 = _gen_keypair()
        pem = priv.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption(),
        )
        mid = "DP-1A2B-3C4D-5E6F-7890"
        with tempfile.TemporaryDirectory() as td:
            priv_path = os.path.join(td, "license_private.pem")
            with open(priv_path, "wb") as f:
                f.write(pem)
            log_path = os.path.join(td, "issued_log.csv")

            key_str, payload, out_csv = keygen_gui.issue_license(
                priv_path=priv_path, mid=mid, buyer="김테스트", plan="pro",
                exp="2028-12-31", max_runs=0, log_path=log_path,
            )
            self.assertEqual(out_csv, log_path)
            ok, info = licensing.verify_license_key(
                key_str, cur_mid=mid, pub_b64=pub_b64, today=dt.date(2026, 12, 18),
            )
            self.assertTrue(ok)
            self.assertEqual(info["buyer"], "김테스트")

            rows = keygen_gui.load_issued_log(log_path)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["mid"], mid)
            self.assertEqual(rows[0]["key"], key_str)

            msg = keygen_gui.format_buyer_message(key_str, mid, "김테스트", "2028-12-31", 0)
            self.assertIn(key_str, msg)
            self.assertIn("김테스트님", msg)

            # 잘못된 기기 코드 형식 거부
            with self.assertRaises(ValueError):
                keygen_gui.issue_license(priv_path=priv_path, mid="INVALID-MID", log_path=log_path)

        # GUI 위젯 빌드 스모크 테스트
        app = keygen_gui.KeygenApp()
        try:
            app.root.update_idletasks()
            self.assertEqual(app.nb.index("end"), 3)
        finally:
            app.root.destroy()


if __name__ == "__main__":
    unittest.main()
