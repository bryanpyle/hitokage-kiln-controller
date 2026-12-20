import { useCallback, useEffect, useRef, useState } from "react";
import type { BacklogMessage, ChartPoint, FiringProfile, OvenState } from "../types";
import { anchorsFromLog, appendAnchor, startsNewFiring, type TimeAnchor } from "./chartClock";

const MAX_LOG_POINTS = 600; // roughly 20 min at 2-second ticks

function buildWsUrl(zone: number): string {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  const host = window.location.host;
  return `${proto}://${host}/ws/status?zone=${zone}`;
}

export function secToMin(s: number): number {
  return parseFloat((s / 60).toFixed(2));
}

export function profileToSchedulePoints(profile: FiringProfile): ChartPoint[] {
  return profile.data.map(([sec, temp]) => ({
    time: secToMin(sec),
    schedule: temp,
  }));
}

// ── Per-zone data bundle ─────────────────────────────────────────────────────

export interface ZoneWsData {
  state: OvenState | null;
  liveLog: OvenState[];
  activeProfile: FiringProfile | null;
  connected: boolean;
  /** Cumulative seconds the heating element was ON during the current/last run. */
  heatOnSeconds: number;
  /** (runtime, wall-clock) points of the current/last firing, for chart clock times. */
  anchors: TimeAnchor[];
}

/** Compute cumulative heat-on seconds from a log of ordered OvenState entries. */
function computeHeatOnFromLog(log: OvenState[]): number {
  let total = 0;
  for (let i = 1; i < log.length; i++) {
    if (log[i - 1].heat > 0 && log[i - 1].state !== "IDLE") {
      total += Math.max(0, log[i].runtime - log[i - 1].runtime);
    }
  }
  return total;
}

/** A complete zone entry. Zone IDs usually arrive after the first render (config
 * loads async), so entries are created lazily and must always start from this. */
function emptyZone(): ZoneWsData {
  return { state: null, liveLog: [], activeProfile: null, connected: false, heatOnSeconds: 0, anchors: [] };
}

interface HeatTracker {
  accumulated: number;
  prevHeat: number;
  prevRuntime: number;
  prevKilnState: string;
}

// ── Single-zone hook ─────────────────────────────────────────────────────────

export interface UseOvenWsReturn extends ZoneWsData {}

export function useOvenWebSocket(zone: number): UseOvenWsReturn {
  const [state, setState] = useState<OvenState | null>(null);
  const [liveLog, setLiveLog] = useState<OvenState[]>([]);
  const [activeProfile, setActiveProfile] = useState<FiringProfile | null>(null);
  const [connected, setConnected] = useState(false);

  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const connect = useCallback(() => {
    if (wsRef.current) wsRef.current.close();
    const ws = new WebSocket(buildWsUrl(zone));
    wsRef.current = ws;

    ws.onopen = () => {
      setConnected(true);
      if (reconnectTimer.current) clearTimeout(reconnectTimer.current);
    };
    ws.onclose = () => {
      setConnected(false);
      reconnectTimer.current = setTimeout(connect, 3000);
    };
    ws.onerror = () => ws.close();
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data as string);
        if (msg.type === "backlog") {
          const b = msg as BacklogMessage;
          if (b.profile) setActiveProfile(b.profile as FiringProfile);
          setLiveLog(b.log ?? []);
          return;
        }
        const s = msg as OvenState;
        setState(s);
        setLiveLog((prev) => {
          const next = [...prev, s];
          return next.length > MAX_LOG_POINTS
            ? next.slice(next.length - MAX_LOG_POINTS)
            : next;
        });
      } catch { /* ignore */ }
    };
  }, [zone]);

  useEffect(() => {
    connect();
    return () => {
      wsRef.current?.close();
      if (reconnectTimer.current) clearTimeout(reconnectTimer.current);
    };
  }, [connect]);

  return { state, liveLog, activeProfile, connected, heatOnSeconds: 0, anchors: [] };
}

// ── Multi-zone chart helpers ─────────────────────────────────────────────────

/**
 * Merges per-zone live logs into one unified Recharts data array.
 * Each point gets `actual_N` for each zone, plus shared `target`.
 * Time is bucketed to 0.1-minute resolution so all zones align on the x-axis.
 */
export function buildMultiZoneChartData(
  zoneData: Record<number, ZoneWsData>,
  zoneIds: number[]
): { chartData: ChartPoint[]; receivedProfile: FiringProfile | null } {
  const map = new Map<number, ChartPoint>();

  for (const zoneId of zoneIds) {
    const log = zoneData[zoneId]?.liveLog ?? [];
    for (const entry of log) {
      const t = Math.round(entry.runtime / 6) / 10; // 0.1-min buckets
      const existing = map.get(t) ?? { time: t };
      existing[`actual_${zoneId}`] = Math.round(entry.temperature * 10) / 10;
      existing.target = entry.target;
      map.set(t, existing);
    }
  }

  const chartData = Array.from(map.values()).sort((a, b) => a.time - b.time);

  // Schedule from the first zone that has an active profile
  const receivedProfile =
    zoneIds.map((id) => zoneData[id]?.activeProfile).find((p) => !!p) ?? null;

  return { chartData, receivedProfile };
}

// ── Multi-zone WebSocket hook ────────────────────────────────────────────────

/**
 * Manages one WebSocket connection per zone internally (no hook-in-loop).
 * Returns a record mapping zone ID → ZoneWsData.
 */
export function useAllZonesWebSocket(
  zoneIds: number[]
): Record<number, ZoneWsData> {
  const [zoneData, setZoneData] = useState<Record<number, ZoneWsData>>(() => {
    const init: Record<number, ZoneWsData> = {};
    for (const id of zoneIds) {
      init[id] = emptyZone();
    }
    return init;
  });

  const wsMap = useRef<Map<number, WebSocket>>(new Map());
  const timerMap = useRef<Map<number, ReturnType<typeof setTimeout>>>(new Map());
  const heatTrackers = useRef<Map<number, HeatTracker>>(new Map());
  // Stable ref so connect callbacks can always see fresh zoneIds
  const zoneIdsRef = useRef(zoneIds);
  zoneIdsRef.current = zoneIds;

  const connect = useCallback((zoneId: number) => {
    const existing = wsMap.current.get(zoneId);
    if (existing) existing.close();

    const ws = new WebSocket(buildWsUrl(zoneId));
    wsMap.current.set(zoneId, ws);

    ws.onopen = () => {
      const t = timerMap.current.get(zoneId);
      if (t) clearTimeout(t);
      setZoneData((prev) => ({
        ...prev,
        [zoneId]: { ...emptyZone(), ...prev[zoneId], connected: true },
      }));
    };

    ws.onclose = () => {
      setZoneData((prev) => ({
        ...prev,
        [zoneId]: { ...emptyZone(), ...prev[zoneId], connected: false },
      }));
      timerMap.current.set(zoneId, setTimeout(() => connect(zoneId), 3000));
    };

    ws.onerror = () => ws.close();

    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data as string);

        if (msg.type === "backlog") {
          const b = msg as BacklogMessage;
          const log = (b.log ?? []) as OvenState[];
          const seeded = computeHeatOnFromLog(log);
          const last = log[log.length - 1];
          heatTrackers.current.set(zoneId, {
            accumulated: seeded,
            prevHeat: last?.heat ?? 0,
            prevRuntime: last?.runtime ?? 0,
            prevKilnState: last?.state ?? "IDLE",
          });
          setZoneData((prev) => ({
            ...prev,
            [zoneId]: {
              ...emptyZone(),
              ...prev[zoneId],
              activeProfile: b.profile ? (b.profile as FiringProfile) : prev[zoneId]?.activeProfile ?? null,
              liveLog: log,
              heatOnSeconds: seeded,
              anchors: anchorsFromLog(log),
            },
          }));
          return;
        }

        const s = msg as OvenState;
        // Accumulate heat-on time
        const tracker = heatTrackers.current.get(zoneId) ?? {
          accumulated: 0, prevHeat: 0, prevRuntime: 0, prevKilnState: "IDLE",
        };
        let newAccumulated = tracker.accumulated;
        if (s.state === "IDLE" && tracker.prevKilnState !== "IDLE") {
          // Run just ended — reset for next firing
          newAccumulated = 0;
        } else if (tracker.prevHeat > 0 && tracker.prevKilnState !== "IDLE") {
          newAccumulated += Math.max(0, s.runtime - tracker.prevRuntime);
        }
        heatTrackers.current.set(zoneId, {
          accumulated: newAccumulated,
          prevHeat: s.heat,
          prevRuntime: s.runtime,
          prevKilnState: s.state,
        });

        setZoneData((prev) => {
          const prevZone: ZoneWsData = prev[zoneId]
            ? { ...emptyZone(), ...prev[zoneId] }
            : { ...emptyZone(), connected: true };
          // Readings belong to one firing: start over on a new one, skip idle ones.
          const log = prevZone.liveLog;
          const isNew = startsNewFiring(log[log.length - 1]?.runtime, prevZone.state, s);
          const next = s.state === "IDLE" ? log : isNew ? [s] : [...log, s];
          return {
            ...prev,
            [zoneId]: {
              ...prevZone,
              state: s,
              // Sent once on connecting, so it doesn't describe a later firing.
              activeProfile: isNew ? null : prevZone.activeProfile,
              liveLog: next.length > MAX_LOG_POINTS ? next.slice(next.length - MAX_LOG_POINTS) : next,
              heatOnSeconds: newAccumulated,
              anchors: appendAnchor(prevZone.anchors, prevZone.state, s),
            },
          };
        });
      } catch { /* ignore */ }
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    for (const id of zoneIds) connect(id);
    return () => {
      for (const ws of wsMap.current.values()) ws.close();
      for (const t of timerMap.current.values()) clearTimeout(t);
      wsMap.current.clear();
      timerMap.current.clear();
    };
  }, [zoneIds.join(",")]); // eslint-disable-line react-hooks/exhaustive-deps

  return zoneData;
}
