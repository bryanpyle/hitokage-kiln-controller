import type { FiringProfile, OvenState, ProfilePoint } from "../types";

// lib/segments.py applies the same rules for Home Assistant: change both, and
// update Test/segment_cases.json.

/** Standard segment names, offered as suggestions in the profile editor. */
export const SEGMENT_TERMS = [
  "Warm-up",
  "Candle",
  "Ramp",
  "Final ramp",
  "Soak",
  "Drop",
  "Hold",
  "Slow cool",
  "Cool down",
];

/** The stretch between two neighbouring profile points. Times are seconds from the start. */
export interface Segment {
  name: string;
  start: number;
  end: number;
  from: number;
  to: number;
  /** Degrees per hour; negative when cooling. */
  rate: number;
}

// Limits in °F and °F/h.
const LOW_TEMP = 300; // at or below: warm-up and candling
const CANDLE_MAX_RATE = 50; // a climb this slow at low temperature is a candle
const DROP_MIN_RATE = 250;
const COOL_DOWN_TEMP = 200;
const FLAT = 2; // degrees of change still treated as a hold

function sortPoints(data: ProfilePoint[]): ProfilePoint[] {
  return [...data].sort((a, b) => a[0] - b[0]);
}

/** Names worked out from each segment's temperature, direction and rate. */
export function autoSegmentNames(data: ProfilePoint[], tempScale: "c" | "f"): string[] {
  const pts = sortPoints(data).map(([s, t]) => [s, tempScale === "c" ? t * 1.8 + 32 : t]);
  const peak = Math.max(...pts.map(([, t]) => t));
  const peakIndex = pts.findIndex(([, t]) => t === peak);
  let ramped = false;

  return pts.slice(1).map(([s1, t1], i) => {
    const [s0, t0] = pts[i];
    const change = t1 - t0;
    const rate = s1 > s0 ? (Math.abs(change) / (s1 - s0)) * 3600 : Infinity;

    if (Math.abs(change) <= FLAT) {
      if (t0 === peak) return "Soak";
      return i < peakIndex && t0 <= LOW_TEMP ? "Candle" : "Hold";
    }
    if (change > 0) {
      if (t1 <= LOW_TEMP) return rate <= CANDLE_MAX_RATE ? "Candle" : "Warm-up";
      if (t1 === peak && ramped) return "Final ramp";
      ramped = true;
      return "Ramp";
    }
    if (i === pts.length - 2 && t1 <= COOL_DOWN_TEMP) return "Cool down";
    return rate >= DROP_MIN_RATE ? "Drop" : "Slow cool";
  });
}

/**
 * A schedule's segments. `customNames` has one entry per segment (blank = automatic)
 * and is ignored if it doesn't match the schedule. Repeated names are numbered.
 */
export function buildSegments(
  data: ProfilePoint[],
  tempScale: "c" | "f",
  customNames?: FiringProfile["segment_names"]
): Segment[] {
  const pts = sortPoints(data);
  const auto = autoSegmentNames(pts, tempScale);
  const custom = customNames?.length === auto.length ? customNames : [];
  const names = auto.map((name, i) => custom[i]?.trim() || name);
  const seen: Record<string, number> = {};

  return names.map((name, i) => {
    const [start, from] = pts[i];
    const [end, to] = pts[i + 1];
    seen[name] = (seen[name] ?? 0) + 1;
    return {
      name: names.filter((n) => n === name).length > 1 ? `${name} ${seen[name]}` : name,
      start,
      end,
      from,
      to,
      rate: end > start ? ((to - from) / (end - start)) * 3600 : 0,
    };
  });
}

/**
 * Segments of a schedule as it was fired. Custom names come from the saved
 * profile, but only while it still has the same points.
 */
export function segmentsAsFired(
  name: string,
  data: ProfilePoint[],
  profiles: FiringProfile[],
  tempScale: "c" | "f"
): Segment[] {
  const saved = profiles.find((p) => p.name === name);
  const same = saved && JSON.stringify(sortPoints(saved.data)) === JSON.stringify(sortPoints(data));
  return buildSegments(data, tempScale, same ? saved.segment_names : null);
}

/** Index of the segment at `seconds` into the schedule (the last one once past the end). */
export function segmentIndexAt(segments: Segment[], seconds: number): number {
  let index = 0;
  segments.forEach((s, i) => {
    if (s.start <= seconds) index = i;
  });
  return index;
}

/**
 * The schedule a running zone is following. The copy received on connecting can
 * be from an earlier firing, and the saved profile may have been edited since the
 * start, so prefer whichever matches the running firing's name and length.
 */
export function runningProfile(
  state: OvenState,
  received: FiringProfile | null,
  profiles: FiringProfile[]
): FiringProfile | null {
  const candidates = [received, profiles.find((p) => p.name === state.profile)].filter(
    (p): p is FiringProfile => !!p && p.name === state.profile
  );
  const fits = (p: FiringProfile) =>
    Math.abs(Math.max(...p.data.map(([s]) => s)) - state.totaltime) < 1;
  return candidates.find(fits) ?? candidates[0] ?? null;
}
