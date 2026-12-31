"""Serve one local, method-blind opening trial without access to Director's votes."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import random
import re
import secrets
import tempfile
import threading
import time


CHOICES = ("A", "B", "equal", "neither", "unable")


def _valid_answer(item):
    why = item.get("reason")
    return (item.get("choice") in CHOICES and isinstance(why, str)
            and bool(why.strip()) and len(why) <= 500)


def _assign(trial):
    """Balance first presentation among differing cuts, then shuffle case order."""
    distinct = [c for c in trial["cases"] if c["winner"] != c["baseline"]]
    rng = random.Random(trial["seed"])
    first = [True, False] * (len(distinct) // 2)
    if len(distinct) % 2:
        first.append(rng.choice([True, False]))
    rng.shuffle(first)
    rng.shuffle(distinct)
    return [(case, ("baseline", "winner") if initial else ("winner", "baseline"))
            for case, initial in zip(distinct, first)]


class Review:
    def __init__(self, manifest):
        path = Path(manifest).resolve(strict=True)
        self.path = path.with_suffix(".answers.json")
        raw = path.read_bytes()
        trial = json.loads(raw.decode("utf-8-sig"))
        self.cases = trial["cases"]
        audited = {}
        if "audit" in trial:
            record = path.with_name("audit.json").read_bytes()
            if hashlib.sha256(record).hexdigest() != trial["audit"]:
                raise ValueError("The saved picture and sound checks have changed")
            for group in json.loads(record)["groups"]:
                for item in group["outputs"]:
                    if not item["verification"]["passed"]:
                        raise ValueError("Unverified movie")
                    audited[item["file"]] = item["sha256"]
        if not self.cases or type(trial["seed"]) is not int:
            raise ValueError("Expected trial cases and a frozen integer seed")
        ids = set()
        for case in self.cases:
            if (case["id"] in ids or not case.get("purpose", "").strip()
                    or not all(isinstance(case[k], str) and case[k] for k in ("baseline", "winner"))
                    or not isinstance(case["reasons"], list)
                    or not all(isinstance(r, str) for r in case["reasons"])):
                raise ValueError("Invalid or repeated trial case")
            ids.add(case["id"])
        self.order = _assign(trial)
        self.notes = {}
        # Optional editorial observations belong to the replay, never the ballot.
        notes = path.with_suffix(".notes.json")
        if not self.order and notes.is_file():
            extra = json.loads(notes.read_text(encoding="utf-8-sig"))
            if (extra["manifest"] != hashlib.sha256(raw).hexdigest()
                    or set(extra["scenes"]) != ids
                    or any(not isinstance(v, str) or not v.strip() for v in extra["scenes"].values())):
                raise ValueError("The replay notes do not match this trial")
            self.notes = extra["scenes"]
        self.media = {}
        fingerprint = hashlib.sha256(raw)
        self.agreed = [c for c in self.cases if c["winner"] == c["baseline"]]
        movies = self.order + [(c, ("baseline",)) for c in self.agreed]
        for number, (case, order) in enumerate(movies, 1):
            pair = {}
            for label, method in zip("AB", order):
                relative = Path(case["files"][case[method]])
                video = (path.parent / relative).resolve(strict=True)
                if (relative.is_absolute() or not video.is_relative_to(path.parent)
                        or video.suffix.lower() != ".mp4" or not video.is_file()
                        or not video.stat().st_size):
                    raise ValueError("Expected a nonempty trial MP4 inside the trial directory")
                pair[label] = video
                with video.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").digest()
                if "audit" in trial and audited.get(str(relative)) != digest.hex():
                    raise ValueError("Movie does not match the verified export")
                fingerprint.update(digest)
                if label == "A":
                    previous = digest
                elif digest == previous:
                    raise ValueError("Different choices point to identical movies")
            self.media[number] = pair
        self.stamp = fingerprint.hexdigest()
        self.answers = []
        self.lock = threading.RLock()
        self.started = None
        self.watched = 0
        if self.path.is_file():
            self.answers = self._read()

    def _read(self):
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        items = saved["answers"]
        if (saved["trial"] != self.stamp or len(items) > len(self.order)
                or any(item["case"] != case["id"] or item["order"] != list(order)
                       or not _valid_answer(item)
                       for item, (case, order) in zip(items, self.order))):
            raise ValueError("The ballot does not match this trial. Keep each trial in its own folder.")
        return items

    def state(self):
        with self.lock:
            if len(self.answers) == len(self.order):
                return self._results()
            number = len(self.answers) + 1
            case, _ = self.order[number - 1]
            return dict(done=False, number=number, total=len(self.order), purpose=case["purpose"],
                        films={key: f"/film/{number}/{key}" for key in "AB"})

    def _results(self):
        counts = dict(current=0, new=0, equal=0, neither=0, unable=0, agreement=0)
        results = []
        names = {"baseline": "Current Director", "winner": "New selection"}
        for n, (item, (case, order)) in enumerate(zip(self.answers, self.order), 1):
            pick = item["choice"]
            outcome = pick
            if pick in ("A", "B"):
                outcome = "current" if order["AB".index(pick)] == "baseline" else "new"
            counts[outcome] += 1
            results.append(dict(number=n, id=case["id"], purpose=case["purpose"],
                                choice=pick, reason=item["reason"], outcome=outcome,
                                methods={key: names[m] for key, m in zip("AB", order)},
                                sources={key: case[m] for key, m in zip("AB", order)},
                                reasons=case["reasons"]))
        for case in self.agreed:
            counts["agreement"] += 1
            results.append(dict(id=case["id"], purpose=case["purpose"], outcome="agreement",
                                source=case["winner"], reasons=case["reasons"]))
            if self.notes:
                results[-1]["note"] = self.notes[case["id"]]
        for i, result in enumerate(results, 1):
            result["films"] = {k: f"/film/{i}/{k}" for k in self.media[i]}
        return dict(done=True, total=len(self.order), disagreements=len(self.order),
                    summary=counts, results=results)

    def film(self, url):
        with self.lock:
            pending = len(self.answers) < len(self.order)
            for number, pair in self.media.items():
                if pending and number != len(self.answers) + 1:
                    continue
                for label, path in pair.items():
                    if url == f"/film/{number}/{label}":
                        return path
        return None

    def submit(self, route, data):
        with self.lock:
            number = len(self.answers) + 1
            if (number > len(self.order) or type(data.get("number")) is not int
                    or data["number"] != number):
                raise ValueError("Stale ballot")
            case, order = self.order[number - 1]
            if route == "/view":
                label = data["label"]
                if label not in ("A", "B") or data["event"] not in ("start", "end"):
                    raise ValueError("Invalid view")
                if data["event"] == "start" and label == "A":
                    self.watched = 0
                if self.watched == 2 or label != "AB"[self.watched]:
                    raise ValueError("Out of order")
                if data["event"] == "start":
                    self.started = time.monotonic()
                else:
                    # UI checks continuous audible playback. Also reject instant API votes.
                    if self.started is None or time.monotonic() - self.started < 4.75:
                        raise ValueError("Incomplete viewing")
                    self.watched += 1
                    self.started = None
                return dict(ok=True)
            if route != "/answer" or self.watched != 2 or not _valid_answer(data):
                raise ValueError("Incomplete vote")
            if (self._read() if self.path.exists() else []) != self.answers:
                raise ValueError("Ballot changed on disk")
            item = dict(case=case["id"], order=list(order), choice=data["choice"],
                        reason=data["reason"].strip())
            items = self.answers + [item]
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self.path.parent,
                                             delete=False) as tmp:
                json.dump(dict(trial=self.stamp, answers=items), tmp, ensure_ascii=False, indent=2)
            Path(tmp.name).replace(self.path)
            self.answers = items
            self.watched = 0
            return self.state()


def byte_range(header, size):
    if header is None:
        return 0, size - 1
    match = re.fullmatch(r"bytes=(\d{0,18})-(\d{0,18})", header)
    if not match or not any(match.groups()):
        raise ValueError("Unsupported range")
    start, end = match.groups()
    if start:
        first, last = int(start), min(size - 1, int(end) if end else size - 1)
    else:
        first, last = max(0, size - int(end)), size - 1
    if first > last:
        raise ValueError("Unsatisfiable range")
    return first, last


def make_server(path, port=0):
    review = Review(path)
    token = secrets.token_hex(24)
    page = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    html = page.replace("__REVIEW_TOKEN__", token).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "same-origin")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Content-Security-Policy", "default-src 'none'; "
                             "frame-ancestors 'none'; media-src 'self'; connect-src 'self'; "
                             "style-src 'unsafe-inline'; script-src 'unsafe-inline'")
            super().end_headers()

        def allowed(self):
            origin = "http://" + self.server.host
            # A direct link from chat can arrive as cross-site top-level navigation.
            # Only the empty page shell may load this way. All data stays same-origin.
            if (self.command == "GET" and self.path == "/"
                    and self.headers.get("Sec-Fetch-Mode") == "navigate"
                    and self.headers.get("Sec-Fetch-Dest") == "document"):
                return self.headers.get("Host") == self.server.host
            return (self.headers.get("Host") == self.server.host
                    and self.headers.get("Origin", origin) == origin
                    and self.headers.get("Sec-Fetch-Site", "none") in ("none", "same-origin"))

        def send_data(self, body, kind="application/json"):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_GET(self):
            if not self.allowed():
                return self.send_error(403)
            if self.path == "/":
                return self.send_data(html, "text/html; charset=utf-8")
            if self.path == "/state":
                return self.send_data(review.state())
            movie = review.film(self.path)
            if movie is None:
                return self.send_error(404)
            try:
                size = movie.stat().st_size
                header = self.headers.get("Range")
                try:
                    first, last = byte_range(header, size)
                except ValueError:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                self.send_response(206 if header else 200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Accept-Ranges", "bytes")
                if header:
                    self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
                left = last + 1 - first
                self.send_header("Content-Length", str(left))
                self.end_headers()
                if self.command != "HEAD":
                    with movie.open("rb") as source:
                        source.seek(first)
                        while left:
                            chunk = source.read(min(131072, left))
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            left -= len(chunk)
            except OSError:
                return

        do_HEAD = do_GET

        def do_POST(self):
            if (not self.allowed() or self.path not in ("/view", "/answer")
                    or self.headers.get("Origin") != "http://" + self.server.host
                    or self.headers.get("X-Review") != token):
                return self.send_error(403)
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= 8192:
                    raise ValueError()
                data = json.loads(self.rfile.read(length))
                response = review.submit(self.path, data)
            except (AttributeError, TypeError, ValueError, KeyError):
                return self.send_error(400)
            except OSError:
                return self.send_error(500)
            self.send_data(response)

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.host = f"127.0.0.1:{server.server_port}"
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--port", type=int, default=7895)
    args = parser.parse_args()
    with make_server(args.manifest, args.port) as server:
        print(f"FreeFrame review at http://{server.host}/", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
