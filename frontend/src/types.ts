// ---------------------------------------------------------------------------
// Shared TypeScript types for the Hitokage Kiln Controller
// ---------------------------------------------------------------------------

/** A single [seconds, temperature] data point in a firing profile. */
export type ProfilePoint = [number, number];

/** A firing profile loaded from storage. */
export interface FiringProfile {
  /** Unique ID: file name, API, history and schedules. */
  name: string;
  /** Human-readable name shown in the UI; falls back to `name`. */
  display_name?: string | null;
  category?: "bisque" | "glaze" | null;
  favorite?: boolean;
  /** Custom segment names, one per pair of neighbouring points; blank = automatic. */
  segment_names?: (string | null)[] | null;
  type?: string;
  temp_units?: string;
  data: ProfilePoint[];
}

/** PID statistics from the oven controller. */
export interface PidStats {
  time?: number;
  timeDelta?: number;
  setpoint?: number;
  ispoint?: number;
  err?: number;
  errDelta?: number;
  p?: number;
  i?: number;
  d?: number;
  kp?: number;
  ki?: number;
  kd?: number;
  pid?: number;
  out?: number;
}

/** Read-only estimate for the current or most recent firing in one zone. */
export interface ZoneHeatwork {
  started_at: number;
  ended_at: number | null;
  phase: "firing" | "cooling" | "complete";
  estimate: { cone: string; rank: number } | null;
  outside_chart: boolean;
}

/** Oven state snapshot sent by OvenWatcher every tick. */
export interface OvenState {
  zone: number;
  zone_name: string;
  state: "IDLE" | "RUNNING" | "PAUSED";
  temperature: number;
  target: number;
  heat: number;
  heat_rate: number;
  runtime: number;
  totaltime: number;
  cost: number;
  wh: number;
  kwh_rate: number;
  currency_type: string;
  profile: string | null;
  pidstats: PidStats;
  catching_up: boolean;
  heatwork?: ZoneHeatwork | null;
  /** Controller wall-clock time of this snapshot (Unix epoch seconds). */
  timestamp?: number;
}

/**
 * The first message sent by the WebSocket after a client connects —
 * contains the active profile data and a subset of historical log entries.
 */
export interface BacklogMessage {
  type: "backlog";
  profile: { name: string; data: ProfilePoint[]; type: string } | null;
  log: OvenState[];
}

/** Zone descriptor from /api/config */
export interface ZoneConfig {
  id: number;
  name: string;
}

/** Response from /api/config */
export interface KilnConfig {
  temp_scale: "c" | "f";
  time_scale_slope: string;
  time_scale_profile: string;
  kwh_rate: number;
  currency_type: string;
  zones: ZoneConfig[];
  simulate: boolean;
}

/** A chart data point used by Recharts.
 * `time` is runtime in minutes.
 * `actual_N` holds the measured temperature for zone N.
 * `target` is the shared PID target (same profile for all zones).
 * `schedule` is the look-ahead profile curve.
 */
export interface ChartPoint {
  time: number;
  target?: number;
  schedule?: number;
  /** zone actual temperatures: actual_0, actual_1, actual_2, … */
  [key: string]: number | undefined;
}

/** A delayed-start firing from /api/schedule. Times are Unix epoch seconds. */
export interface ScheduledFiring {
  id: string;
  profile: string;
  start_at: number;
  /** Minutes into the profile to start at. */
  startat: number;
  created_at: number;
  status: "pending" | "missed" | "skipped" | "failed";
  message: string | null;
  finished_at?: number;
}

/** One zone's part of a recorded firing (from /api/history). */
export interface FiringZoneRun {
  zone: number;
  name: string;
  status: "running" | "completed" | "stopped" | "emergency" | "interrupted";
  detail: string | null;
  started_at: number;
  ended_at: number | null;
  start_minute: number;
  /** Seconds into the profile reached. */
  runtime: number;
  peak_temp: number | null;
  catch_up_seconds: number;
  wh: number;
  heatwork: { cone: string | null; rank: number | null; phase: string | null; outside_chart: boolean } | null;
  events: { at: number; event: string }[];
}

/** A recorded firing. Times are Unix epoch seconds. */
export interface FiringRecord {
  id: string;
  profile: string;
  /** The profile's points as they were when the firing ran. */
  profile_data: ProfilePoint[];
  temp_scale: "c" | "f";
  kwh_rate: number;
  currency_type: string;
  trigger: "manual" | "scheduled" | "restart";
  started_at: number;
  ended_at: number | null;
  status: FiringZoneRun["status"];
  zones: FiringZoneRun[];
}
