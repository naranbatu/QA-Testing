import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SCRIPTS)

import secret_rules  # noqa: E402

SCAN = os.path.join(SCRIPTS, "logcat_scan.py")
JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"


def rules(findings):
    return [f["rule"] for f in findings]


class ScanTextTest(unittest.TestCase):
    def test_jwt_is_high_and_masked(self):
        found = secret_rules.scan_text("D/Auth: token=" + JWT)
        self.assertEqual(rules(found), ["jwt"])
        self.assertEqual(found[0]["severity"], "high")
        self.assertEqual(found[0]["masked_sample"], "eyJh****")
        self.assertNotIn(JWT, json.dumps(found))

    def test_bearer_token(self):
        found = secret_rules.scan_text("Authorization: Bearer abcdefghijklmnop123")
        self.assertIn("bearer-token", rules(found))

    def test_card_number_requires_luhn(self):
        self.assertIn("card-number", rules(secret_rules.scan_text("card 4111 1111 1111 1111")))
        self.assertNotIn("card-number", rules(secret_rules.scan_text("card 4111 1111 1111 1112")))

    def test_mongolian_phone_and_email(self):
        found = rules(secret_rules.scan_text("utas: 99112233 mail: bat@example.mn"))
        self.assertIn("mn-phone", found)
        self.assertIn("email", found)

    def test_private_key_is_critical(self):
        found = secret_rules.scan_text("-----BEGIN RSA PRIVATE KEY-----")
        self.assertEqual(found[0]["rule"], "private-key")
        self.assertEqual(found[0]["severity"], "critical")

    def test_line_numbers_are_one_based(self):
        found = secret_rules.scan_text("nothing here\npassword=hunter22")
        self.assertEqual(found[0]["line_no"], 2)
        self.assertEqual(found[0]["rule"], "password")

    def test_kinds_filter_excludes_pii(self):
        found = secret_rules.scan_text("bat@example.mn AKIAABCDEFGHIJKLMNOP", kinds={"secret"})
        self.assertEqual(rules(found), ["aws-access-key"])

    def test_password_flags_are_not_findings(self):
        line = "I/Maestro: AccessibilityNodeInfo; password: false; checkable: false"
        self.assertEqual(secret_rules.scan_text(line), [])
        self.assertEqual(secret_rules.scan_text('{"password": null, "pwd": "true"}'), [])

    def test_clean_text_has_no_findings(self):
        self.assertEqual(secret_rules.scan_text("I/ActivityManager: Start proc 1234:mn.app"), [])


class CliTest(unittest.TestCase):
    def test_cli_reads_file(self):
        with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False) as fh:
            fh.write("I/App: ok\nD/Net: Authorization: Bearer abcdefghijklmnop123\n")
            path = fh.name
        try:
            out = subprocess.run([sys.executable, "-I", SCAN, path], capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            data = json.loads(out.stdout)
            self.assertEqual(data[0]["rule"], "bearer-token")
            self.assertEqual(data[0]["line_no"], 2)
        finally:
            os.unlink(path)

    def test_cli_reads_stdin(self):
        out = subprocess.run([sys.executable, "-I", SCAN], input="mail bat@example.mn\n",
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(rules(json.loads(out.stdout)), ["email"])

    def test_cli_missing_file_exits_2(self):
        out = subprocess.run([sys.executable, "-I", SCAN, "/nonexistent/x.log"],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 2)


if __name__ == "__main__":
    unittest.main()
