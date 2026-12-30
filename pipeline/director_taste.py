"""Explicit local decisions. Rescans, previews and editorial picks never cast votes."""
from contextlib import closing
import datetime as dt
import math
import re
import sqlite3

from director_vision import HOME

STYLES = ('memory', 'journey', 'pulse')
DB = HOME/'preferences.sqlite3'


def connect(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS feedback(
        id INTEGER PRIMARY KEY, at TEXT NOT NULL, scope TEXT NOT NULL,
        action TEXT NOT NULL, subject TEXT NOT NULL, other TEXT, reason TEXT,
        undone INTEGER NOT NULL DEFAULT 0)""")
    return db


def record(action, subject, other=None, reason='', *, scope='travel', path=DB):
    if action == 'style':
        if subject not in STYLES or other is not None:
            raise ValueError('Unknown direction')
    else:
        if action not in ('keep', 'avoid', 'replace') or (action == 'replace') != (other is not None):
            raise ValueError('Invalid decision')
        if not isinstance(subject,str) or other == subject or any(not re.fullmatch('[0-9a-f]{64}', a)
                                   for a in [subject, other] if a is not None):
            raise ValueError('Use distinct catalogue hashes')
    if len(reason) > 500:
        raise ValueError('Reason too long')
    with closing(connect(path)) as db, db:
        return db.execute('INSERT INTO feedback(at,scope,action,subject,other,reason) VALUES(?,?,?,?,?,?)',
                          (dt.datetime.now(dt.timezone.utc).isoformat(), scope, action,
                           subject, other, reason.strip())).lastrowid


def undo(identifier, *, scope='travel', path=DB):
    with closing(connect(path)) as db, db:
        if not db.execute('UPDATE feedback SET undone=1 WHERE id=? AND scope=? AND undone=0',
                          (identifier, scope)).rowcount:
            raise ValueError('No active decision with this ID')


def history(*, scope='travel', path=DB):
    if not path.exists():
        return []
    with closing(connect(path)) as db:
        return [dict(r) for r in db.execute(
            'SELECT * FROM feedback WHERE scope=? AND undone=0 ORDER BY id', (scope,))]


class Taste:
    """Latest direct choice wins. Related clips get a small, bounded evidence boost."""
    def __init__(self, events, candidates):
        self.votes = {}
        self.style = None
        self.events = events
        for e in events:
            if e['action'] == 'style':
                self.style = e['subject']
                continue
            self.votes[e['subject']] = 1 if e['action'] == 'keep' else -1
            if e['action'] == 'replace':
                self.votes[e['other']] = 1
        assets = {c['asset']: c for c in candidates}
        self.examples = [(assets[k], v) for k, v in self.votes.items() if k in assets]
        # Count distinct recordings, never the number of moments or repeated clicks.
        self.traits = {}
        for example, vote in self.examples:
            for key in self.features(example):
                counts = self.traits.setdefault(key, [0, 0])
                counts[int(vote > 0)] += 1

    @staticmethod
    def features(c):
        if c.get('composition'):
            yield 'framing/' + c['composition']
        if c.get('fps'):
            yield 'capture/' + ('high rate' if c['fps'] >= 55 else 'standard')
        face = c.get('signal', {}).get('face')
        if face is not None:
            yield 'face/' + ('small' if face < .18 else 'prominent')

    def explain(self, c):
        evidence = {}
        for key in self.features(c):
            negative, positive = self.traits.get(key, (0, 0))
            n = negative + positive
            if n >= 2 and positive != negative:
                evidence[key] = dict(keep=positive, avoid=negative,
                                     weight=round((positive-negative)/(n+3), 3))
        return evidence

    def score(self, c):
        # Learn across recordings only when subject/context overlaps. A vote on one
        # recording must not silently ban an entire category, e.g. all portraits.
        if c['asset'] in self.votes:
            return 4.0 if self.votes[c['asset']] > 0 else -math.inf
        total = weight = 0.
        for example, vote in self.examples:
            a, b = c['terms'], example['terms']
            overlap = len(a & b) / max(1, len(a | b))
            similarity = (.32 if example['role'] == c['role'] else 0) + .68*overlap
            if similarity < .2:
                continue
            total += similarity * vote
            weight += similarity
        learned = sum(r['weight'] for r in self.explain(c).values())
        bonus = max(-.6, min(.6, .4*learned))
        return round(max(-1.5, min(1.5, 1.5 * total/(1+weight) + bonus)), 3)
