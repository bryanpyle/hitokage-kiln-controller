// ---------------------------------------------------------------------------
// Maps firing-chart x positions (profile runtime, in minutes) to local
// wall-clock times. Runtime and wall time drift apart whenever the kiln
// pauses the schedule to catch up, so past positions come from recorded
// (runtime, timestamp) anchors; future positions are projected from the
// latest reading and assume the kiln keeps pace.
// ---------------------------------------------------------------------------

import type { OvenState } from "../types";

/** A recorded point of the running firing: runtime (s) reached at timestamp (epoch s). */
export interface TimeAnchor {
  runtime: number;
  timestamp: number;
}

export interface ClockTime {
  /** Unix epoch seconds. */
  epoch: number;
  /** True for an estimate rather than a recorded time. */
  projected: boolean;
}

export interface ChartClock {
  at(minute: number): ClockTime | null;
}

/** Keep about one anchor per minute of runtime; the last one always tracks the latest reading. */
const ANCHOR_SPACING_S = 60;

function toAnchor(s: OvenState): TimeAnchor | null {
  if (s.state === "IDLE" || s.timestamp == null) return null;
  return { runtime: s.runtime, timestamp: s.timestamp };
}

/** Anchors from a WebSocket backlog (the whole current/last firing, sparsely sampled). */
export function anchorsFromLog(log: OvenState[]): TimeAnchor[] {
  return log.map(toAnchor).filter((a): a is TimeAnchor => a !== null);
}

/** True when `s` is the first reading of a new firing: the kiln was idle, or runtime jumped back. */
export function startsNewFiring(
  lastRuntime: number | undefined,
  prevState: OvenState | null,
  s: OvenState
): boolean {
  if (s.state === "IDLE") return false;
  return (
    prevState?.state === "IDLE" ||
    (lastRuntime !== undefined && s.runtime < lastRuntime - ANCHOR_SPACING_S)
  );
}

/** Fold one live reading into the anchor list. */
export function appendAnchor(
  anchors: TimeAnchor[],
  prevState: OvenState | null,
  s: OvenState
): TimeAnchor[] {
  const a = toAnchor(s);
  if (!a) return anchors;
  const last = anchors[anchors.length - 1];
  if (!last || startsNewFiring(last.runtime, prevState, s)) {
    return [a];
  }
  const beforeLast = anchors[anchors.length - 2];
  if (beforeLast && a.runtime - beforeLast.runtime < ANCHOR_SPACING_S) {
    return [...anchors.slice(0, -1), a];
  }
  return [...anchors, a];
}

/**
 * Clock for a running or finished firing. While `active`, positions past the
 * latest reading are projected from it; once the firing has ended they have
 * no time (the firing never reached them).
 */
export function firingClock(anchors: TimeAnchor[], active: boolean): ChartClock | null {
  if (anchors.length === 0) return null;
  const first = anchors[0];
  const last = anchors[anchors.length - 1];
  return {
    at(minute) {
      const r = minute * 60;
      if (r < first.runtime) {
        // The first reading lands a tick or two after a fresh start; extend back to
        // the start. A firing started later in the profile never passed earlier points.
        return first.runtime <= 120
          ? { epoch: first.timestamp - (first.runtime - r), projected: false }
          : null;
      }
      if (r > last.runtime) {
        return active ? { epoch: last.timestamp + (r - last.runtime), projected: true } : null;
      }
      for (let i = 1; i < anchors.length; i++) {
        const a = anchors[i - 1];
        const b = anchors[i];
        if (r <= b.runtime) {
          const span = b.runtime - a.runtime;
          const f = span > 0 ? (r - a.runtime) / span : 0;
          return { epoch: a.timestamp + f * (b.timestamp - a.timestamp), projected: false };
        }
      }
      return { epoch: first.timestamp, projected: false }; // single anchor, r === first.runtime
    },
  };
}

/** Clock for a scheduled firing that starts at `startAt` from `startatMinutes` into the profile. */
export function scheduledClock(startAt: number, startatMinutes: number): ChartClock {
  return {
    at(minute) {
      if (minute < startatMinutes) return null;
      return { epoch: startAt + (minute - startatMinutes) * 60, projected: true };
    },
  };
}

export function formatClock(epoch: number, withDay = false): string {
  return new Date(epoch * 1000).toLocaleString(undefined, {
    ...(withDay ? { weekday: "short" } : {}),
    hour: "numeric",
    minute: "2-digit",
  });
}

export function sameDay(a: number, b: number): boolean {
  return new Date(a * 1000).toDateString() === new Date(b * 1000).toDateString();
}
