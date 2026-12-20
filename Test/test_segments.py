import json
import os

import pytest

from lib.segments import build_segments, segment_index_at

with open(os.path.join(os.path.dirname(__file__), "segment_cases.json"), encoding="utf-8") as f:
    CASES = json.load(f)  # made with frontend/src/api/segments.ts


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["label"])
def test_names_match_the_web_ui(case):
    segments = build_segments(case["data"], case["temp_scale"], case["segment_names"])
    assert [s["name"] for s in segments] == case["names"]


def test_segment_index():
    segments = build_segments([[0, 70], [100, 500], [200, 500]], "f")
    assert [segment_index_at(segments, t) for t in (0, 99, 100, 200, 999)] == [0, 0, 1, 1, 1]


def test_no_points():
    assert build_segments([], "f") == []
