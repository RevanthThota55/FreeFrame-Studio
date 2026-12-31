"""Use isolated trial packets. No production films or taste data."""
from http.client import HTTPConnection
import hashlib
import json
from pathlib import Path
import re
import tempfile
import threading
import unittest
from unittest.mock import patch

import opener_review as review


def manifest(folder, different=4, same=2):
    cases = []
    for n in range(different + same):
        a = f"secret-current-{n}"
        b = f"secret-other-{n}" if n < different else a
        files = {}
        for name in (a, b):
            files[name] = name + ".mp4"
            (folder / files[name]).write_bytes(b"tiny test movie " + name.encode())
        cases.append(dict(id=f"private-{n}", purpose=f"Purpose {n}", files=files,
                          baseline=a, winner=b, reasons=["private explanation"]))
    path = folder / "trial.json"
    path.write_text(json.dumps(dict(seed=1701, cases=cases)), encoding="utf-8")
    return path


def watch(submit, n=1):
    for key in "AB":
        with patch("opener_review.time.monotonic", side_effect=[1, 6]):
            for action in ("start", "end"):
                submit("/view", dict(number=n, label=key, event=action))


class Ballot(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = manifest(self.root)

    def test_balanced_reproducible_order(self):
        for n in range(1, 7):
            path = manifest(self.root, n, 1)
            a = review.Review(path)
            b = review.Review(path)
            self.assertEqual(a.order, b.order)
            first = sum(order[0] == "winner" for _, order in a.order)
            self.assertLessEqual(abs(first * 2 - n), 1)
            self.assertEqual(len(set(c["id"] for c, _ in a.order)), n)

    def test_skip_unanimous(self):
        r = review.Review(manifest(self.root, 0, 6))
        state = r.state()
        self.assertTrue(state["done"])
        self.assertEqual(state["disagreements"], 0)
        self.assertEqual(state["summary"]["agreement"], 6)
        self.assertEqual(len(state["results"]), 6)
        for case in state["results"]:
            self.assertTrue(r.film(case["films"]["A"]).is_file())
        self.assertFalse(r.path.exists())

    def test_require_complete_ordered_viewing_and_reason(self):
        r = review.Review(self.path)
        a = dict(number=1, label="A", event="start")
        bad = [dict(a, label="B"), dict(a, event="end"), dict(a, label="C"),
               dict(a, number=2), dict(a, number=True)]
        for request in bad:
            with self.assertRaises(ValueError):
                r.submit("/view", request)
        r.submit("/view", a)
        with self.assertRaises(ValueError):
            r.submit("/view", dict(a, event="end"))
        with self.assertRaises(ValueError):
            r.submit("/answer", dict(number=1, choice="A", reason="Too early"))
        watch(r.submit)
        for choice, reason in (("A", "  "), ("B", "z" * 501), ("Z", "Great")):
            with self.assertRaises(ValueError):
                r.submit("/answer", dict(number=1, choice=choice, reason=reason))
        self.assertFalse(r.path.exists())

    def test_lock_resume_nonwins_and_no_leak(self):
        r = review.Review(manifest(self.root, 5, 1))
        for n, vote in enumerate(("A", "B", "equal", "neither", "unable"), 1):
            state = r.state()
            self.assertFalse(state["done"])
            self.assertEqual(state["number"], n)
            self.assertEqual(set(state), {"number", "total", "done", "purpose", "films"})
            self.assertNotRegex(json.dumps(state), "private|secret|winner|baseline|my reason")
            self.assertIsNone(r.film("/film/6/A"))
            self.assertIsNone(r.film("/film/0/B"))
            watch(r.submit, n)
            ballot = dict(number=n, choice=vote, reason="my reason")
            after = r.submit("/answer", ballot)
            with self.assertRaises(ValueError):
                r.submit("/answer", ballot)
            r = review.Review(self.path)
            self.assertEqual(after, r.state())
        self.assertTrue(after["done"])
        result = after["summary"]
        self.assertEqual(result["current"] + result["new"], 2)
        self.assertEqual(sum(result.values()), 6)
        for key in ("equal", "neither", "unable", "agreement"):
            self.assertEqual(result[key], 1)
        for case in after["results"][:5]:
            self.assertEqual(case["reason"], "my reason")
            self.assertEqual(case["reasons"], ["private explanation"])
            for label, url in case["films"].items():
                self.assertEqual(r.film(url).stem, case["sources"][label])
        self.assertEqual([p.name for p in self.root.glob("*.answers.json")], ["trial.answers.json"])

    def test_replay_notes_only_for_a_matching_all_agreement_trial(self):
        notes = self.path.with_suffix(".notes.json")
        notes.write_text("irrelevant during voting", encoding="utf-8")
        self.assertNotIn("note", review.Review(self.path).state())
        path = manifest(self.root, 0, 2)
        item = dict(manifest=hashlib.sha256(path.read_bytes()).hexdigest(),
                    scenes={"private-0":"First", "private-1":"Second"})
        notes.write_text(json.dumps(item), encoding="utf-8")
        result = review.Review(path).state()
        self.assertEqual([r["note"] for r in result["results"]], ["First", "Second"])
        self.assertEqual(result["summary"]["agreement"], 2)
        self.assertFalse(path.with_suffix(".answers.json").exists())
        for changed in (dict(item, manifest="stale"), dict(item, scenes={"private-1":"First"})):
            notes.write_text(json.dumps(changed), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "replay notes"):
                review.Review(path)

    def test_changed_inputs_rejected_on_resume(self):
        r = review.Review(self.path)
        watch(r.submit)
        r.submit("/answer", dict(number=1, choice="B", reason="More atmosphere"))
        (self.root / "secret-current-0.mp4").write_bytes(b"edited file")
        with self.assertRaises(ValueError):
            review.Review(self.path)

    def test_identical_media_and_escaping_paths_rejected(self):
        inner = self.root / "inner"
        inner.mkdir()
        path = manifest(inner, 1, 0)
        data = json.loads(path.read_text(encoding="utf-8"))
        case = data["cases"][0]
        for bad in ("../secret-other-0.mp4", "secret-current-0.mp4"):
            case["files"][case["winner"]] = bad
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaises(ValueError):
                review.Review(path)

    def test_http_private_state_ranges_and_request_checks(self):
        with review.make_server(self.path) as server:
            worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
            worker.start()

            def request(route, method="GET", headers=None, body=None):
                conn = HTTPConnection(server.host, timeout=3)
                try:
                    conn.request(method, route, body=body, headers=headers or {})
                    r = conn.getresponse()
                    return r.status, r.headers, r.read()
                finally:
                    conn.close()

            try:
                status, headers, page = request("/")
                self.assertEqual(status, 200)
                self.assertEqual(headers["Cache-Control"], "no-store")
                self.assertNotRegex(page, b"private explanation|secret-current|secret-other|private-0")
                token = re.search(b"const token='([a-f0-9]+)'", page)[1].decode()
                _, _, data = request("/state")
                self.assertNotRegex(data, b"secret|private|winner|baseline")
                url = json.loads(data)["films"]["A"]
                status, headers, movie = request(url)
                self.assertEqual(status, 200)
                self.assertEqual(headers["Content-Type"], "video/mp4")
                self.assertNotIn("secret", str(headers))
                self.assertEqual(request(url, "HEAD")[2], b"")
                for span, expected in (("0-3", movie[:4]), ("6-", movie[6:]), ("-5", movie[-5:])):
                    status, headers, data = request(url, headers={"Range": "bytes=" + span})
                    self.assertEqual(status, 206)
                    self.assertEqual(data, expected)
                    self.assertEqual(int(headers["Content-Length"]), len(expected))
                for span in ("-0", "5-3", "999-", "-", "1-3,5-6"):
                    self.assertEqual(request(url, headers={"Range": "bytes=" + span})[0], 416)
                for path in ("/trial.json", "/trial.answers.json", "/film/2/B", "/secret-current-0.mp4"):
                    self.assertEqual(request(path)[0], 404)
                self.assertEqual(request("/", headers={"Host": "localhost.invalid"})[0], 403)
                link = {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate",
                        "Sec-Fetch-Dest": "document"}
                self.assertEqual(request("/", headers=link)[0], 200)
                self.assertEqual(request("/state", headers=link)[0], 403)
                self.assertEqual(request(url, headers={"Origin": "https://outside.invalid"})[0], 403)
                headers = {"Origin": "http://" + server.host, "X-Review": token}
                body = json.dumps(dict(label="A", event="start", number=1))
                self.assertEqual(request("/view", "POST", {}, body)[0], 403)
                self.assertEqual(request("/view", "POST", headers, body)[0], 200)
                self.assertEqual(request("/answer", "POST", headers, body)[0], 400)
            finally:
                server.shutdown()
                worker.join(2)


if __name__ == "__main__":
    unittest.main()
