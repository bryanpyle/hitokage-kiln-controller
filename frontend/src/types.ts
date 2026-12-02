// ---------------------------------------------------------------------------
// Shared TypeScript types for the Hitokage Kiln Controller
// ---------------------------------------------------------------------------

/** A single [seconds, temperature] data point in a firing profile. */
export type ProfilePoint = [number, number];

/** A firing profile loaded from storage. */
export interface FiringProfile {
  name: string;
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
