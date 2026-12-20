import { useEffect, useState } from "react";
import Box from "@mui/material/Box";
import Grid from "@mui/material/Grid2";
import Skeleton from "@mui/material/Skeleton";
import Typography from "@mui/material/Typography";
import ControlPanel from "../components/ControlPanel";
import FiringChart from "../components/FiringChart";
import HeatworkSummary from "../components/HeatworkSummary";
import PidStatsTable from "../components/PidStatsTable";
import ZoneCard from "../components/ZoneCard";
import { fetchConfig, fetchProfiles, fetchSchedule } from "../api/http";
import { labelForName } from "../api/profiles";
import { runningProfile, segmentsAsFired } from "../api/segments";
import { firingClock, formatClock, scheduledClock, type ChartClock } from "../api/chartClock";
import {
  useAllZonesWebSocket,
  buildMultiZoneChartData,
  profileToSchedulePoints,
} from "../api/useOvenWebSocket";
import type { ChartPoint, FiringProfile, KilnConfig, OvenState, ScheduledFiring } from "../types";

const SCHEDULE_POLL_MS = 5000;

export default function DashboardPage() {
  const [config, setConfig] = useState<KilnConfig | null>(null);
  const [profiles, setProfiles] = useState<FiringProfile[]>([]);
  const [selectedProfile, setSelectedProfile] = useState("");
  const [schedule, setSchedule] = useState<ScheduledFiring | null>(null);

  useEffect(() => {
    fetchConfig().then(setConfig).catch(console.error);
    fetchProfiles().then(setProfiles).catch(console.error);
  }, []);

  // Poll the schedule so every open browser sees it (and sees it clear once
  // the firing starts).
  useEffect(() => {
    const load = () =>
      fetchSchedule()
        .then((r) => setSchedule(r.schedule))
        .catch(console.error);
    load();
    const t = setInterval(load, SCHEDULE_POLL_MS);
    return () => clearInterval(t);
  }, []);

  // Derive zone IDs from config (empty until loaded)
  const zoneIds = config?.zones.map((z) => z.id) ?? [];

  // Single hook manages all zone WebSocket connections
  const zoneData = useAllZonesWebSocket(zoneIds);

  // Representative state for control panel button logic (first non-IDLE zone wins)
  const anyZoneState: OvenState | null =
    zoneIds
      .map((id) => zoneData[id]?.state)
      .find((s): s is OvenState => !!s && s.state !== "IDLE") ??
    zoneData[zoneIds[0]]?.state ??
    null;

  // Sync selectedProfile to running profile when kiln is active
  const runningProfileName = anyZoneState?.profile ?? null;
  useEffect(() => {
    if (runningProfileName && anyZoneState?.state !== "IDLE") {
      setSelectedProfile(runningProfileName);
    }
  }, [runningProfileName, anyZoneState?.state]);

  if (!config) {
    return (
      <Box>
        <Skeleton height={80} sx={{ mb: 2, borderRadius: 2 }} />
        <Skeleton variant="rectangular" height={200} sx={{ mb: 2, borderRadius: 2 }} />
        <Skeleton variant="rectangular" height={400} sx={{ borderRadius: 2 }} />
      </Box>
    );
  }

  // Aggregated chart data across all zones
  const { chartData: liveChartData, receivedProfile } = buildMultiZoneChartData(zoneData, zoneIds);

  const kilnActive = !!anyZoneState && anyZoneState.state !== "IDLE";
  const pending = !kilnActive && schedule?.status === "pending" ? schedule : null;
  const scheduledProfile = pending ? profiles.find((p) => p.name === pending.profile) : undefined;

  let chartData: ChartPoint[] = liveChartData;
  let shownProfile: FiringProfile | null;
  let clock: ChartClock | null = null;
  let clockNote: string;
  if (pending && scheduledProfile) {
    // Idle with a firing scheduled: preview it with its planned clock times.
    chartData = [];
    shownProfile = scheduledProfile;
    clock = scheduledClock(pending.start_at, pending.startat);
    clockNote = `Scheduled: ${labelForName(profiles, pending.profile)}, starting ${formatClock(pending.start_at, true)}. Times assume the kiln keeps pace.`;
  } else {
    // Show the running schedule, else the last firing's, else the selected one (idle preview)
    shownProfile = kilnActive
      ? runningProfile(anyZoneState!, zoneData[anyZoneState!.zone]?.activeProfile ?? null, profiles)
      : receivedProfile ?? profiles.find((p) => p.name === selectedProfile) ?? null;
    // Clock from the zone the control panel follows (else any zone with a recorded firing).
    const clockZone = kilnActive
      ? anyZoneState!.zone
      : zoneIds.find((id) => (zoneData[id]?.anchors.length ?? 0) > 0);
    const anchors = clockZone != null ? zoneData[clockZone]?.anchors ?? [] : [];
    // When idle, readings are only shown over the schedule they were fired with.
    const lastFired = zoneIds
      .map((id) => zoneData[id]?.liveLog ?? [])
      .find((log) => log.length > 0)
      ?.slice(-1)[0].profile;
    const showsFiring = kilnActive || (!!lastFired && shownProfile?.name === lastFired);
    if (!showsFiring) chartData = [];
    if (anchors.length > 0 && showsFiring) {
      clock = firingClock(anchors, kilnActive);
      clockNote = kilnActive
        ? "Times marked ~ are estimates and move later if the kiln falls behind."
        : "Times show when the last firing reached each point.";
    } else {
      clockNote = "Clock times appear when a firing is running or scheduled.";
    }
  }
  const scheduleData = shownProfile ? profileToSchedulePoints(shownProfile) : [];
  const segments = shownProfile
    ? segmentsAsFired(shownProfile.name, shownProfile.data, profiles, config.temp_scale)
    : [];
  const nowMinute = kilnActive ? anyZoneState!.runtime / 60 : null;

  // Per-zone PID stats for the combined table
  const pidZones = config.zones.map((z) => ({
    zoneName: z.name,
    stats: zoneData[z.id]?.state?.pidstats ?? null,
  }));

  // All live zone states for aggregate cost calculation
  const allZoneStates = zoneIds
    .map((id) => zoneData[id]?.state)
    .filter((s): s is OvenState => s !== null && s !== undefined);
  const zoneHeatwork = allZoneStates.flatMap(({ zone, zone_name, heatwork }) => (
    zoneData[zone]?.connected && heatwork ? [{ ...heatwork, name: zone_name }] : []
  ));

  const anyDisconnected = zoneIds.some((id) => !zoneData[id]?.connected);

  return (
    <Box display="flex" flexDirection="column" gap={2}>
      {/* ── Connection warning ── */}
      {anyDisconnected && (
        <Typography variant="caption" color="warning.main">
          ⚠ Reconnecting to one or more zones…
        </Typography>
      )}

      {/* ── 1. Control panel (full width, top) ── */}
      <ControlPanel
        zoneIds={zoneIds}
        anyZoneState={anyZoneState}
        allZoneStates={allZoneStates}
        profiles={profiles}
        tempScale={config.temp_scale}
        segments={segments}
        selectedProfile={selectedProfile}
        onProfileChange={setSelectedProfile}
        schedule={schedule}
        onScheduleChange={setSchedule}
      />

      <HeatworkSummary zones={zoneHeatwork} zoneCount={zoneIds.length} />

      {/* ── 2. Zone status cards (side by side) ── */}
      <Grid container spacing={2}>
        {config.zones.map((zone) => {
          const zd = zoneData[zone.id];
          return (
            <Grid key={zone.id} size={{ xs: 12, sm: 6, lg: 4 }}>
              {zd?.state ? (
                <ZoneCard state={zd.state} tempScale={config.temp_scale} heatOnSeconds={zd.heatOnSeconds} />
              ) : (
                <Skeleton variant="rectangular" height={240} sx={{ borderRadius: 2 }} />
              )}
            </Grid>
          );
        })}
      </Grid>

      {/* ── 3. Unified firing chart (all zones) ── */}
      <FiringChart
        chartData={chartData}
        scheduleData={scheduleData}
        segments={segments}
        zones={config.zones}
        tempScale={config.temp_scale}
        clock={clock}
        clockNote={clockNote}
        nowMinute={nowMinute}
      />

      {/* ── 4. Combined PID stats table ── */}
      <PidStatsTable zones={pidZones} />
    </Box>
  );
}
