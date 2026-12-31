"""Isolated 05A challenger. Read prepared shots only, never render or move a cue.

The thresholds below are hypotheses fixed on synthetic controls. Scores are
evidence about the brief, not calibrated probabilities or estimates of taste.
All ranges use zero-based output frames and an exclusive end.
"""
from fractions import Fraction
from pathlib import Path

import av
import cv2
import numpy as np


RULE = "05A-2"
SAMPLES = tuple(range(2, 75, 5))
CHECKS = ("subject", "movement", "handoff")
MARGIN = .006  # cosine difference between the two supplied phrases


def _flow(prev, now):
    """Estimate common displacement and relative motion at 216 pixels wide."""
    points = cv2.goodFeaturesToTrack(prev, 160, .015, 5)
    if points is None or len(points) < 12:
        return None
    opts = dict(winSize=(15, 15), maxLevel=2)
    nxt, ok, err = cv2.calcOpticalFlowPyrLK(prev, now, points, None, **opts)
    back, found, _ = cv2.calcOpticalFlowPyrLK(now, prev, nxt, None, **opts)
    valid = ((ok.ravel() == 1) & (found.ravel() == 1) & (err.ravel() < 24)
             & (np.linalg.norm(back[:, 0] - points[:, 0], axis=1) < 1))
    p = points[valid, 0]
    # Tracking a single tight cluster is unreliable for separating camera movement.
    if len(p) < 12 or np.any(np.ptp(p, axis=0) < np.array(prev.shape[::-1]) * .30):
        return None
    displacement = nxt[valid, 0] - p
    camera = np.median(displacement, axis=0)
    residual = np.linalg.norm(displacement - camera, axis=1)
    return float(camera[0]), float(camera[1]), float(np.percentile(residual, 85))


def _motion(flows):
    """One entry for each adjacent pair. Never count a tracking gap as stillness."""
    kept = [f for f in flows if f is not None]
    out = dict(tracked=len(kept), pairs=len(flows), reliable=len(kept) >= .70 * len(flows))
    if not kept:
        return out
    xy = np.array(kept)[:, :2]
    speed = np.linalg.norm(xy, axis=1)
    local = np.array(kept)[:, 2]
    jolts = [np.linalg.norm(np.subtract(b[:2], a[:2]))
             for a, b in zip(flows, flows[1:]) if a is not None and b is not None]
    out.update(camera_xy=np.median(xy, axis=0).round(4).tolist(),
               camera_p75=round(float(np.percentile(speed, 75)), 4),
               local_p75=round(float(np.percentile(local, 75)), 4),
               camera_jolts=sum(int(d > 1.5) for d in jolts),
               active_pairs=int((local >= .30).sum()))
    return out


def _measure(grays):
    """Keep only the previous small pictures. Inspect native detail separately."""
    detail, light, bright, flows, spans = [], [], [], [], []
    prev = anchor = None
    for i, y in enumerate(grays):
        detail.append(cv2.meanStdDev(cv2.Laplacian(y, cv2.CV_32F))[1].item() ** 2)
        light.append(cv2.mean(y)[0])
        bright.append(cv2.countNonZero(cv2.compare(y, 250, cv2.CMP_GE)) / y.size)
        small = cv2.resize(y, (216, round(216 * y.shape[0] / y.shape[1])),
                           interpolation=cv2.INTER_AREA)
        if prev is not None:
            flows.append(_flow(prev, small))
        if i % 3 == 0:
            if anchor is not None:
                spans.append(_flow(anchor, small))
            anchor = small
        prev = small
    if len(detail) != 75:
        raise ValueError("Expected exactly 75 pictures per shot")
    warnings = []
    # A uniform sky is not a focus failure. Flag only a sustained drop within a
    # take. Never reward extra edges, which grain can also produce.
    middle = float(np.median(detail))
    if middle > 0 and np.count_nonzero(np.asarray(detail) < middle * .3) >= 12:
        warnings.append("Inspect loss of detail within the shot")
    if np.count_nonzero(np.asarray(bright) > .08) >= 12:
        warnings.append("Inspect bright areas for clipping")
    movement = _motion(flows)
    # Noise can mimic independent movement on consecutive pictures. A moving
    # feature should usually travel farther over 3 frames than over 1 frame.
    # If tracking fails over the longer span, leave that action unconfirmed.
    movement["confirmed"] = False
    movement["long_span"] = _motion(spans)
    if movement["reliable"] and movement["long_span"]["reliable"]:
        near, far = [float(np.percentile([f[2] for f in group if f is not None], 85))
                     for group in (flows, spans)]
        movement["local_p85_1f"] = round(near, 4)
        movement["local_p85_3f"] = round(far, 4)
        movement["confirmed"] = far >= max(.60, 1.35 * near)
    if movement["reliable"] and movement["camera_jolts"] >= 12:
        warnings.append("Inspect repeated camera jolts")
    return dict(
        native_detail_median=round(middle, 3),
        native_detail_thirds=np.median(np.reshape(detail, (3, 25)), axis=1).round(3).tolist(),
        mean_light_thirds=np.mean(np.reshape(light, (3, 25)), axis=1).round(2).tolist(),
        bright_fraction_p90=round(float(np.percentile(bright, 90)), 4),
        motion=movement, entry=_motion(flows[:14]), exit=_motion(flows[-14:]),
        warnings=warnings,
    )


def _frames(item):
    x, y, w, h = item.get("active", [0, 0, 1080, 1920])
    if (any(type(n) is not int for n in (x, y, w, h)) or min(x, y) < 0
            or min(w, h) < 64 or x + w > 1080 or y + h > 1920):
        raise ValueError("Invalid active picture rectangle")
    with av.open(str(item["file"])) as movie:
        if len(movie.streams.video) != 1:
            raise ValueError("Provide one video stream per shot")
        stream = movie.streams.video[0]
        stream.thread_count = 1
        for i, frame in enumerate(movie.decode(stream)):
            if (i >= 75 or frame.is_corrupt or frame.pts is None or not frame.time_base
                    or frame.pts * frame.time_base != Fraction(i, 30)
                    or (frame.width, frame.height) != (1080, 1920) or frame.rotation):
                raise ValueError(f"Invalid 1080 x 1920 playback at frame {i}")
            full = frame.reformat(format="gray", threads=1).to_ndarray()
            yield full[y:y+h, x:x+w]


def _phrases(item):
    values = np.asarray([item["subject"], item["reveal"]], dtype=float)
    if (values.shape != (2, len(SAMPLES)) or not np.isfinite(values).all()
            or np.abs(values).max() > 1.00001):
        raise ValueError("Supply 15 finite cosine matches per phrase")
    # A positive difference favours the opening phrase over the second scene.
    margin = values[0] - values[1]
    return dict(subject=values[0].tolist(), reveal=values[1].tolist(),
                thirds=np.median(margin.reshape(3, 5), axis=1).round(6).tolist(),
                first_second=int((margin[:6] >= MARGIN).sum()),
                early_reveal=int((margin[:6] <= -MARGIN).sum()),
                entry=float(np.median(margin[:3])), exit=float(np.median(margin[-3:])))


def _subject(phrases):
    good = sum(x >= MARGIN for x in phrases["thirds"])
    bad = sum(x <= -MARGIN for x in phrases["thirds"])
    hits = phrases["first_second"]
    if hits >= 4 and good >= 2:
        return "pass", f"The opening description led on {hits} of 6 samples in the first second and {good} of 3 parts overall."
    if phrases["early_reveal"] >= 4 and bad >= 2:
        return "conflict", "The opening already looked more like the second scene in the first second and most of the shot."
    return "unknown", "The two descriptions were hard to distinguish across the opening."


def _movement(motion, intent):
    if intent == "free":
        return "unknown", "The brief allows any movement."
    if not motion["reliable"]:
        return "unknown", f"Only {motion['tracked']} of 74 movements could be tracked reliably."
    local, camera = motion["local_p75"], motion["camera_p75"]
    busy = motion["active_pairs"]
    still = local <= .20 and camera <= 1 and motion["camera_jolts"] < 6
    moving = busy >= 15 and motion["confirmed"]
    if intent == "quiet":
        if still:
            return "pass", "The camera and scene stayed calm through most of the opening."
        if (local >= .45 and moving) or camera >= 2 or motion["camera_jolts"] >= 12:
            return "conflict", "Frequent movement worked against the requested quiet opening."
    elif moving and motion["camera_jolts"] < 12:
        return "pass", f"Parts of the scene moved independently of the camera on {busy} of 74 frame changes."
    elif busy <= 4 and local <= .15:
        return "conflict", "The requested action was hard to see after allowing for camera movement."
    return "unknown", "The movement was too mixed to classify confidently."


def _handoff(first, second, intent):
    end, start = first["exit"], second["entry"]
    before, after = first["phrases"], second["phrases"]
    shift = before["exit"] - after["entry"]
    # Compare the last and first half-seconds. Ignore camera direction when
    # either shot has insufficient drift or tracking confidence.
    dot = None
    if end["reliable"] and start["reliable"]:
        a, b = (np.asarray(d["camera_xy"]) for d in (end, start))
        na, nb = np.linalg.norm(a), np.linalg.norm(b)
        if min(na, nb) >= .35:
            dot = round(float(np.dot(a, b) / (na * nb)), 4)
    first["cut"] = dict(camera_cosine=dot, reveal_shift=round(shift, 6))
    if intent == "continue":
        if dot is not None and dot >= .65:
            return "pass", "The camera drift carries through the cut in a similar direction."
        if dot is not None and dot <= -.65:
            return "conflict", "The camera drift reverses across the cut, despite the request for continuity."
        return "unknown", "The camera direction across the cut was inconclusive."
    if intent == "contrast" and dot is not None and dot <= -.65:
        return "pass", "The camera direction changes sharply at the requested contrast."
    if shift >= 2 * MARGIN and after["entry"] <= -MARGIN:
        return "pass", "The next scene became clearer in the half-second after the cut."
    if shift <= -2 * MARGIN and before["exit"] <= -MARGIN:
        return "conflict", "The next scene matched the last half-second of the opener more than the shot meant to introduce it."
    return "unknown", "The pictures gave no clear evidence of a new reveal at the cut."


def decide(reviews):
    """Compare audited statuses, preserving Director order without mutating inputs."""
    reference = reviews[0]
    results = []
    for review in reviews:
        states = review["checks"]
        if set(states) != set(CHECKS) or set(states.values()) - {"pass", "conflict", "unknown"}:
            raise ValueError("Every check needs a valid outcome")
        base = reference["checks"]
        repaired = [k for k in CHECKS if base[k] == "conflict" and states[k] == "pass"]
        lost = [k for k in CHECKS if base[k] == "pass" and states[k] != "pass"]
        new = [k for k in CHECKS if base[k] != "conflict" and states[k] == "conflict"]
        warnings = sorted(set(review["warnings"]) - set(reference["warnings"]))
        results.append(dict(id=review["id"], resolved=repaired, lost=lost,
                            new_conflicts=new, new_warnings=warnings,
                            eligible=bool(repaired and not (lost or new or warnings))))
    best = next((r for r in results if r["eligible"]), results[0])
    return best["id"], results


def evaluate(ordered, second, brief):
    """Compare prepared moments in constrained Director order, with no taste writes."""
    if not 3 <= len(ordered) <= 5:
        raise ValueError("Provide three to five eligible openers in Director order")
    if (brief["movement"] not in ("quiet", "action", "free")
            or brief["handoff"] not in ("continue", "contrast", "free")):
        raise ValueError("Unknown movement or handoff instruction")
    items = [*ordered, second]
    if (any(not isinstance(r["id"], str) or not r["id"] for r in items)
            or len({r["id"] for r in items}) != len(items)
            or len({Path(r["file"]).resolve() for r in items}) != len(items)):
        raise ValueError("Use distinct recordings and prepared files")
    phrases = [_phrases(r) for r in items]
    threads = cv2.getNumThreads()
    try:
        cv2.setNumThreads(1)
        measured = [dict(id=r["id"], phrases=ph, **_measure(_frames(r)))
                    for r, ph in zip(items, phrases)]
    finally:
        cv2.setNumThreads(threads)
    shots, tail = measured[:-1], measured[-1]
    for shot in shots:
        answers = [_subject(shot["phrases"]), _movement(shot["motion"], brief["movement"]),
                   _handoff(shot, tail, brief["handoff"])]
        shot["checks"] = dict(zip(CHECKS, [s for s, _ in answers]))
        shot["observations"] = dict(zip(CHECKS, [t for _, t in answers]))
    winner, comparisons = decide(shots)
    chosen = next(s for s in shots if s["id"] == winner)
    for shot, comparison in zip(shots, comparisons):
        shot["comparison"] = comparison
    reasons = []
    if chosen is shots[0]:
        reasons.append("No alternative clearly fixed a problem while keeping the strengths of the first choice.")
        reasons.extend(chosen["observations"][k] for k in CHECKS if chosen["checks"][k] == "pass")
    else:
        for k in chosen["comparison"]["resolved"]:
            reasons.extend(["In Director's pick, " + _lower(shots[0]["observations"][k]),
                            "In the new pick, " + _lower(chosen["observations"][k])])
    return dict(rule=RULE, winner=winner, baseline=shots[0]["id"], reasons=reasons,
                candidates=shots, second=tail, sample_frames=list(SAMPLES))


def _lower(text):
    return text[:1].lower() + text[1:]
