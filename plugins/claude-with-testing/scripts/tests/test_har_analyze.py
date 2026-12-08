import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HAR = os.path.join(SCRIPTS, "har_analyze.py")
JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"


def entry(url, status=200, method="GET", time_ms=100, req_headers=None, resp_headers=None,
          body="", size=None, post=None):
    req = {"method": method, "url": url, "headers": req_headers or []}
    if post is not None:
        req["postData"] = {"mimeType": "application/json", "text": post}
    return {
        "startedDateTime": "2026-12-08T10:00:00.000Z",
        "time": time_ms,
        "request": req,
        "response": {
            "status": status,
            "headers": resp_headers or [],
            "content": {"size": size if size is not None else len(body), "text": body,
                        "mimeType": "application/json"},
            "bodySize": size if size is not None else len(body),
        },
    }


def har(entries):
    return {"log": {"version": "1.2", "creator": {"name": "test"}, "entries": entries}}


class HarAnalyzeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def analyze(self, entries, *args):
        path = os.path.join(self.tmp, "x.har")
        with open(path, "w") as fh:
            json.dump(har(entries), fh)
        out = subprocess.run([sys.executable, "-I", HAR, path, *args], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def ids(self, report):
        return [f["id"] for f in report["findings"]]

    def test_summary_counts_hosts(self):
        r = self.analyze([entry("https://api.example.mn/a"), entry("https://cdn.example.mn/b"),
                          entry("https://api.example.mn/c")])
        self.assertEqual(r["summary"]["requests"], 3)
        self.assertEqual(r["summary"]["hosts"]["api.example.mn"], 2)

    def test_cleartext_request_is_high(self):
        r = self.analyze([entry("http://api.example.mn/login", method="POST")])
        f = [x for x in r["findings"] if x["id"] == "cleartext-request"][0]
        self.assertEqual(f["severity"], "high")

    def test_localhost_http_is_ignored(self):
        r = self.analyze([entry("http://127.0.0.1:8081/status")])
        self.assertNotIn("cleartext-request", self.ids(r))

    def test_token_in_url_is_masked(self):
        r = self.analyze([entry("https://api.example.mn/me?access_token=SuperSecretValue123")])
        f = [x for x in r["findings"] if x["id"] == "token-in-url"][0]
        self.assertEqual(f["severity"], "high")
        self.assertNotIn("SuperSecretValue123", json.dumps(r))

    def test_login_token_over_https_is_normal(self):
        r = self.analyze([entry("https://api.example.mn/login", method="POST",
                                body=json.dumps({"token": JWT}))])
        self.assertEqual(self.ids(r), [])

    def test_server_leaks_cloud_key_in_body(self):
        r = self.analyze([entry("https://api.example.mn/config",
                                body=json.dumps({"aws": "AKIAABCDEFGHIJKLMNOP"}))])
        self.assertIn("secret-in-body", self.ids(r))
        self.assertNotIn("AKIAABCDEFGHIJKLMNOP", json.dumps(r))

    def test_credentials_over_cleartext(self):
        r = self.analyze([entry("http://api.example.mn/login", method="POST",
                                post=json.dumps({"password": "hunter22"}),
                                body=json.dumps({"token": JWT}))])
        self.assertIn("secret-over-cleartext", self.ids(r))
        self.assertNotIn(JWT, json.dumps(r))
        self.assertNotIn("hunter22", json.dumps(r))

    def test_authorization_header_is_not_a_finding(self):
        r = self.analyze([entry("https://api.example.mn/me",
                                req_headers=[{"name": "Authorization", "value": "Bearer " + JWT}])])
        self.assertNotIn("secret-in-body", self.ids(r))

    def test_errors_and_slow(self):
        r = self.analyze([entry("https://api.example.mn/x", status=500),
                          entry("https://api.example.mn/y", time_ms=3500)])
        self.assertEqual(r["errors"][0]["status"], 500)
        self.assertEqual(r["slow"][0]["url"], "https://api.example.mn/y")

    def test_duplicate_gets(self):
        r = self.analyze([entry("https://api.example.mn/home")] * 3)
        self.assertEqual(r["duplicates"][0]["count"], 3)

    def test_static_without_cache_headers(self):
        r = self.analyze([entry("https://cdn.example.mn/logo.png"),
                          entry("https://cdn.example.mn/ok.png",
                                resp_headers=[{"name": "Cache-Control", "value": "max-age=3600"}])])
        self.assertEqual([c["url"] for c in r["cache_missing"]], ["https://cdn.example.mn/logo.png"])

    def test_insecure_cookie(self):
        r = self.analyze([entry("https://api.example.mn/login",
                                resp_headers=[{"name": "Set-Cookie", "value": "sid=abc123; Path=/"}])])
        f = [x for x in r["findings"] if x["id"] == "insecure-cookie"][0]
        self.assertEqual(f["severity"], "medium")
        self.assertNotIn("abc123", json.dumps(r))

    def test_big_response(self):
        r = self.analyze([entry("https://api.example.mn/feed", size=2 * 1024 * 1024)])
        self.assertEqual(r["big"][0]["bytes"], 2 * 1024 * 1024)

    def test_invalid_har_exits_2(self):
        path = os.path.join(self.tmp, "bad.har")
        with open(path, "w") as fh:
            fh.write("{not json")
        out = subprocess.run([sys.executable, "-I", HAR, path], capture_output=True, text=True)
        self.assertEqual(out.returncode, 2)


if __name__ == "__main__":
    unittest.main()
