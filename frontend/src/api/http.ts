import type { FiringProfile, FiringRecord, KilnConfig, OvenState, PidStats, ScheduledFiring } from "../types";

const BASE = "/api";

async function request<T>(
  path: string,
  options?: RequestInit
): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`${res.status} ${res.statusText}: ${text}`);
  }
  return res.json() as Promise<T>;
}

// Config ----------------------------------------------------------------

export function fetchConfig(): Promise<KilnConfig> {
  return request<KilnConfig>("/config");
}

// Profiles --------------------------------------------------------------

export function fetchProfiles(): Promise<FiringProfile[]> {
  return request<FiringProfile[]>("/profiles");
}

export function saveProfile(profile: FiringProfile): Promise<{ success: boolean }> {
  return request<{ success: boolean }>("/profiles", {
    method: "POST",
    body: JSON.stringify(profile),
  });
}

export function deleteProfile(name: string): Promise<{ success: boolean }> {
  return request<{ success: boolean }>(`/profiles/${encodeURIComponent(name)}`, {
    method: "DELETE",
  });
}

// State & Stats ---------------------------------------------------------

export function fetchState(zone = 0): Promise<OvenState> {
  return request<OvenState>(`/state?zone=${zone}`);
}

export function fetchStats(zone = 0): Promise<PidStats> {
  return request<PidStats>(`/stats?zone=${zone}`);
}

// Control ---------------------------------------------------------------

export interface ControlPayload {
  cmd: "run" | "stop" | "pause" | "resume";
  zone?: number;
  profile?: string;
  startat?: number;
}

export function sendControl(payload: ControlPayload): Promise<{ success: boolean }> {
  return request<{ success: boolean }>("/control", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

// Firing history ----------------------------------------------------------

export function fetchHistory(limit = 50): Promise<{ firings: FiringRecord[] }> {
  return request<{ firings: FiringRecord[] }>(`/history?limit=${limit}`);
}

// Scheduled firing --------------------------------------------------------

export function fetchSchedule(): Promise<{ schedule: ScheduledFiring | null }> {
  return request<{ schedule: ScheduledFiring | null }>("/schedule");
}

export interface SchedulePayload {
  profile: string;
  /** Unix epoch seconds. */
  start_at: number;
  startat?: number;
}

export function createSchedule(payload: SchedulePayload): Promise<{ schedule: ScheduledFiring }> {
  return request<{ schedule: ScheduledFiring }>("/schedule", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function cancelSchedule(): Promise<{ success: boolean }> {
  return request<{ success: boolean }>("/schedule", { method: "DELETE" });
}

// Relay --------------------------------------------------------------------

export interface RelayPayload {
  zone?: number;
  on: boolean;
}

export function sendRelay(payload: RelayPayload): Promise<{ success: boolean }> {
  return request<{ success: boolean }>("/relay", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
