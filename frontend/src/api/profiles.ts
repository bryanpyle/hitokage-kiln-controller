import type { FiringProfile } from "../types";

export const CATEGORY_LABELS = { bisque: "Bisque", glaze: "Glaze" } as const;

/** Human-readable name. `name` stays the ID used by the API, history and schedules. */
export function profileLabel(profile: FiringProfile): string {
  return profile.display_name?.trim() || profile.name;
}

/** Label for a profile ID; falls back to the ID (e.g. the profile was deleted). */
export function labelForName(profiles: FiringProfile[], name: string): string {
  const profile = profiles.find((p) => p.name === name);
  return profile ? profileLabel(profile) : name;
}

export function formatDuration(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  return h > 0 ? `${h}h ${m}m` : `${m}m`;
}

export function profileSeconds(profile: FiringProfile): number {
  return Math.max(0, ...profile.data.map(([s]) => s));
}

export function maxTemp(profile: FiringProfile): number {
  return Math.max(...profile.data.map(([, t]) => t));
}

export interface ProfileGroup {
  label: string;
  profiles: FiringProfile[];
}

/** Menu groups: favorites first, then the rest by firing type. Each profile appears once. */
export function groupProfiles(profiles: FiringProfile[]): ProfileGroup[] {
  const sorted = [...profiles].sort(
    (a, b) =>
      (a.category ?? "~").localeCompare(b.category ?? "~") ||
      profileLabel(a).localeCompare(profileLabel(b))
  );
  const rest = sorted.filter((p) => !p.favorite);
  return [
    { label: "Favorites", profiles: sorted.filter((p) => p.favorite) },
    { label: "Bisque", profiles: rest.filter((p) => p.category === "bisque") },
    { label: "Glaze", profiles: rest.filter((p) => p.category === "glaze") },
    { label: "Other", profiles: rest.filter((p) => !p.category || !(p.category in CATEGORY_LABELS)) },
  ].filter((g) => g.profiles.length > 0);
}
