"""Names and looks up the segments of a firing schedule.

Python copy of frontend/src/api/segments.ts, which the profile editor needs in
the browser for unsaved schedules. Keep the two in step: Test/segment_cases.json
holds the browser's results, and Test/test_segments.py checks them here.
"""

from collections import Counter

# Limits in °F and °F/h.
LOW_TEMP = 300  # at or below: warm-up and candling
CANDLE_MAX_RATE = 50  # a climb this slow at low temperature is a candle
DROP_MIN_RATE = 250
COOL_DOWN_TEMP = 200
FLAT = 2  # degrees of change still treated as a hold


def _sorted(data):
    return sorted(data, key=lambda point: point[0])


def auto_segment_names(data, temp_scale):
    """Names worked out from each segment's temperature, direction and rate."""
    celsius = temp_scale.lower() == "c"
    pts = [(s, t * 1.8 + 32 if celsius else t) for s, t in _sorted(data)]
    if not pts:
        return []
    peak = max(t for _, t in pts)
    peak_index = next(i for i, (_, t) in enumerate(pts) if t == peak)
    ramped = False
    names = []
    for i, ((s0, t0), (s1, t1)) in enumerate(zip(pts, pts[1:])):
        change = t1 - t0
        rate = abs(change) / (s1 - s0) * 3600 if s1 > s0 else float("inf")
        if abs(change) <= FLAT:
            if t0 == peak:
                name = "Soak"
            else:
                name = "Candle" if i < peak_index and t0 <= LOW_TEMP else "Hold"
        elif change > 0:
            if t1 <= LOW_TEMP:
                name = "Candle" if rate <= CANDLE_MAX_RATE else "Warm-up"
            elif t1 == peak and ramped:
                name = "Final ramp"
            else:
                ramped = True
                name = "Ramp"
        elif i == len(pts) - 2 and t1 <= COOL_DOWN_TEMP:
            name = "Cool down"
        else:
            name = "Drop" if rate >= DROP_MIN_RATE else "Slow cool"
        names.append(name)
    return names


def build_segments(data, temp_scale, custom_names=None):
    """A schedule's segments; times are seconds from the start. `custom_names`
    has one entry per segment (blank = automatic) and is ignored if it doesn't
    match the schedule. Repeated names are numbered."""
    pts = _sorted(data)
    auto = auto_segment_names(pts, temp_scale)
    custom = custom_names if custom_names and len(custom_names) == len(auto) else [None] * len(auto)
    names = [(c or "").strip() or a for c, a in zip(custom, auto)]
    totals = Counter(names)
    seen = Counter()
    segments = []
    for name, (start, t_from), (end, t_to) in zip(names, pts, pts[1:]):
        seen[name] += 1
        segments.append({
            "name": f"{name} {seen[name]}" if totals[name] > 1 else name,
            "start": start,
            "end": end,
            "from": t_from,
            "to": t_to,
        })
    return segments


def segment_index_at(segments, seconds):
    """Index of the segment at `seconds` into the schedule (the last one once past the end)."""
    index = 0
    for i, segment in enumerate(segments):
        if segment["start"] <= seconds:
            index = i
    return index
