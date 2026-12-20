import { useEffect, useState } from "react";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import Divider from "@mui/material/Divider";
import FormControl from "@mui/material/FormControl";
import InputLabel from "@mui/material/InputLabel";
import LinearProgress from "@mui/material/LinearProgress";
import ListSubheader from "@mui/material/ListSubheader";
import MenuItem from "@mui/material/MenuItem";
import Paper from "@mui/material/Paper";
import Select from "@mui/material/Select";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import PlayArrowIcon from "@mui/icons-material/PlayArrow";
import PauseIcon from "@mui/icons-material/Pause";
import StopIcon from "@mui/icons-material/Stop";
import ScheduleIcon from "@mui/icons-material/Schedule";
import { cancelSchedule, sendControl } from "../api/http";
import {
  formatDuration,
  groupProfiles,
  labelForName,
  maxTemp,
  profileLabel,
  profileSeconds,
} from "../api/profiles";
import type { Segment } from "../api/segments";
import type { FiringProfile, OvenState, ScheduledFiring } from "../types";
import ProfileTags from "./ProfileTags";
import SegmentStatus from "./SegmentStatus";
import ScheduleDialog, { formatCountdown, formatWhen } from "./ScheduleDialog";

interface ControlPanelProps {
  /** All zone IDs — the same command is broadcast to every zone. */
  zoneIds: number[];
  /** Representative oven state (used to derive button enable/disable + profile info). */
  anyZoneState: OvenState | null;
  /** All zone states — used to compute aggregate run cost. */
  allZoneStates: OvenState[];
  profiles: FiringProfile[];
  tempScale: "c" | "f";
  /** Segments of the schedule on the chart (the running one during a firing). */
  segments: Segment[];
  /** Lifted state: the currently selected profile name. */
  selectedProfile: string;
  /** Callback to update selected profile in parent. */
  onProfileChange: (name: string) => void;
  /** Current scheduled firing (polled by the parent). */
  schedule: ScheduledFiring | null;
  onScheduleChange: (schedule: ScheduledFiring | null) => void;
}

function formatRuntime(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  if (h > 0) return `${h}h ${m}m`;
  if (m > 0) return `${m}m ${s}s`;
  return `${s}s`;
}

export default function ControlPanel({
  zoneIds,
  anyZoneState,
  allZoneStates,
  profiles,
  tempScale,
  segments,
  selectedProfile,
  onProfileChange,
  schedule,
  onScheduleChange,
}: ControlPanelProps) {
  const [startat, setStartat] = useState("0");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [scheduleOpen, setScheduleOpen] = useState(false);
  const [stopOpen, setStopOpen] = useState(false);
  // The parent re-renders on every poll / WebSocket tick, keeping this fresh.
  const now = Date.now();

  const isScheduled = schedule?.status === "pending";
  const startatMin = parseInt(startat, 10) || 0;

  const kilnState = anyZoneState?.state ?? "IDLE";
  const isRunning = kilnState === "RUNNING";
  const isPaused = kilnState === "PAUSED";
  const isIdle = kilnState === "IDLE";

  // Sync the dropdown to the currently running profile (e.g. after a page
  // refresh when the kiln is already mid-run).
  useEffect(() => {
    if (anyZoneState?.profile && anyZoneState.state !== "IDLE") {
      onProfileChange(anyZoneState.profile);
    }
  }, [anyZoneState?.profile, anyZoneState?.state]);

  // Close the stop confirmation if the firing ends while it is open, so it
  // can't linger and reappear on the next run.
  useEffect(() => {
    if (isIdle) setStopOpen(false);
  }, [isIdle]);

  // Progress + timing from the representative zone (same profile across all zones)
  const runtime = anyZoneState?.runtime ?? 0;
  const totaltime = anyZoneState?.totaltime ?? 0;
  const progress = totaltime > 0 ? Math.min(100, (runtime / totaltime) * 100) : 0;
  const profileName = anyZoneState?.profile ?? null;
  const catchingUp = anyZoneState?.catching_up ?? false;

  // Aggregate energy and calculate its cost at the configured per-kWh rate
  const totalWh = allZoneStates.reduce((sum, s) => sum + (s?.wh ?? 0), 0);
  const kwhRate = anyZoneState?.kwh_rate ?? 0;
  const totalCost = (totalWh / 1000) * kwhRate;
  const currencyType = anyZoneState?.currency_type ?? "$";

  function formatEnergy(wh: number): string {
    if (wh < 1000) return `${Math.round(wh)} Wh`;
    return `${(wh / 1000).toFixed(2)} kWh`;
  }

  async function dispatch(cmd: "run" | "stop" | "pause" | "resume") {
    setError("");
    setBusy(true);
    try {
      await Promise.all(
        zoneIds.map((zone) =>
          sendControl({
            cmd,
            zone,
            profile: cmd === "run" ? selectedProfile : undefined,
            startat: cmd === "run" ? startatMin : undefined,
          })
        )
      );
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function clearSchedule() {
    setError("");
    setBusy(true);
    try {
      await cancelSchedule();
      onScheduleChange(null);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Paper sx={{ p: 2 }}>
      {/* ── Top row: controls ── */}
      <Box display="flex" gap={2} flexWrap="wrap" alignItems="center">
        <FormControl size="small" sx={{ minWidth: 240, flex: 1 }}>
          <InputLabel id="profile-label-all">Firing Profile</InputLabel>
          <Select
            labelId="profile-label-all"
            value={selectedProfile}
            label="Firing Profile"
            onChange={(e) => onProfileChange(e.target.value)}
            disabled={!isIdle || busy}
            renderValue={(name) => {
              const p = profiles.find((x) => x.name === name);
              if (!p) return name;
              // Wrap rather than truncate: similar names differ only at the end.
              return (
                <Box display="flex" alignItems="center" gap={1} whiteSpace="normal">
                  <span>{profileLabel(p)}</span>
                  <ProfileTags profile={p} />
                </Box>
              );
            }}
          >
            {groupProfiles(profiles).flatMap((group) => [
              // Select treats every child as an option, so headers must ignore clicks.
              <ListSubheader key={`group-${group.label}`} disableSticky sx={{ pointerEvents: "none" }}>
                {group.label}
              </ListSubheader>,
              ...group.profiles.map((p) => (
                <MenuItem key={p.name} value={p.name} sx={{ whiteSpace: "normal" }}>
                  <Box display="flex" alignItems="center" gap={2} width="100%" minWidth={0}>
                    <Box flex={1} minWidth={0}>
                      <Typography>{profileLabel(p)}</Typography>
                      <Typography variant="caption" color="text.secondary" display="block">
                        Peak {Math.round(maxTemp(p))}°{tempScale.toUpperCase()} ·{" "}
                        {formatDuration(profileSeconds(p))}
                      </Typography>
                    </Box>
                    <ProfileTags profile={p} />
                  </Box>
                </MenuItem>
              )),
            ])}
          </Select>
        </FormControl>

        <TextField
          label="Start at (min)"
          size="small"
          type="number"
          value={startat}
          onChange={(e) => setStartat(e.target.value)}
          disabled={!isIdle || busy}
          inputProps={{ min: 0, step: 1 }}
          sx={{ width: 130 }}
        />

        <Box display="flex" gap={1} flexWrap="wrap">
          <Button
            variant="contained"
            color="success"
            startIcon={<PlayArrowIcon />}
            disabled={!isIdle || !selectedProfile || busy}
            onClick={() => dispatch("run")}
          >
            Run
          </Button>
          <Button
            variant="outlined"
            startIcon={<ScheduleIcon />}
            disabled={!isIdle || !selectedProfile || busy || isScheduled}
            onClick={() => setScheduleOpen(true)}
          >
            Schedule
          </Button>
          <Button
            variant="outlined"
            startIcon={<PauseIcon />}
            disabled={!isRunning || busy}
            onClick={() => dispatch("pause")}
          >
            Pause
          </Button>
          <Button
            variant="outlined"
            color="success"
            startIcon={<PlayArrowIcon />}
            disabled={!isPaused || busy}
            onClick={() => dispatch("resume")}
          >
            Resume
          </Button>
          <Button
            variant="contained"
            color="error"
            startIcon={<StopIcon />}
            disabled={isIdle || busy}
            onClick={() => setStopOpen(true)}
          >
            Stop
          </Button>
        </Box>
      </Box>

      {error && (
        <Typography color="error" variant="caption" sx={{ mt: 0.5, display: "block" }}>
          {error}
        </Typography>
      )}

      {/* ── Scheduled firing banner ── */}
      {schedule && (
        <Alert
          severity={isScheduled ? "info" : "warning"}
          icon={<ScheduleIcon fontSize="inherit" />}
          sx={{ mt: 1.5 }}
          action={
            <Button color="inherit" size="small" disabled={busy} onClick={clearSchedule}>
              {isScheduled ? "Cancel" : "Dismiss"}
            </Button>
          }
        >
          {isScheduled ? (
            <>
              <strong>{labelForName(profiles, schedule.profile)}</strong>
              {schedule.startat > 0 && ` (from minute ${schedule.startat})`} scheduled for{" "}
              <strong>{formatWhen(schedule.start_at * 1000)}</strong>
              {" — "}starts in {formatCountdown(schedule.start_at * 1000 - now)}
            </>
          ) : (
            <>
              Scheduled firing of <strong>{labelForName(profiles, schedule.profile)}</strong> for{" "}
              {formatWhen(schedule.start_at * 1000)} did not start. {schedule.message}
            </>
          )}
        </Alert>
      )}

      <ScheduleDialog
        open={scheduleOpen}
        profile={profiles.find((p) => p.name === selectedProfile) ?? null}
        startat={startatMin}
        onClose={() => setScheduleOpen(false)}
        onScheduled={onScheduleChange}
      />

      {/* ── Stop confirmation ── */}
      <Dialog
        open={stopOpen}
        onClose={() => setStopOpen(false)}
        maxWidth="xs"
        fullWidth
        aria-labelledby="stop-dialog-title"
        aria-describedby="stop-dialog-description"
      >
        <DialogTitle id="stop-dialog-title">Stop this firing?</DialogTitle>
        <DialogContent>
          <DialogContentText id="stop-dialog-description">
            This ends the firing and turns the heat off in every zone. A stopped firing can't be
            resumed.
          </DialogContentText>
        </DialogContent>
        <DialogActions>
          {/* Focused by default so a stray Enter doesn't end the firing */}
          <Button autoFocus onClick={() => setStopOpen(false)}>
            Keep firing
          </Button>
          <Button
            variant="contained"
            color="error"
            startIcon={<StopIcon />}
            disabled={busy}
            onClick={() => {
              setStopOpen(false);
              dispatch("stop");
            }}
          >
            Stop firing
          </Button>
        </DialogActions>
      </Dialog>

      {/* ── Profile run status (hidden when IDLE) ── */}
      {!isIdle && profileName && (
        <>
          <Divider sx={{ my: 1.5 }} />
          <SegmentStatus segments={segments} runtime={runtime} tempScale={tempScale} />
          <Box display="flex" alignItems="center" gap={2} flexWrap="wrap">
            {/* Profile name + progress */}
            <Box flex={1} minWidth={200}>
              <Box display="flex" justifyContent="space-between" mb={0.5}>
                <Typography variant="body2" color="text.secondary">
                  {labelForName(profiles, profileName)}
                  {catchingUp && (
                    <Typography component="span" variant="caption" color="warning.main" sx={{ ml: 1 }}>
                      ⚠ catching up
                    </Typography>
                  )}
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  {progress.toFixed(0)}%
                </Typography>
              </Box>
              <LinearProgress
                variant="determinate"
                value={progress}
                sx={{ height: 8, borderRadius: 4 }}
                color={catchingUp ? "warning" : "success"}
              />
              <Box display="flex" justifyContent="space-between" mt={0.5}>
                <Typography variant="caption" color="text.secondary">
                  {formatRuntime(runtime)} elapsed
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  {formatRuntime(totaltime - runtime)} remaining
                </Typography>
              </Box>
            </Box>

            {/* Aggregate cost + energy */}
            <Box display="flex" gap={3} sx={{ whiteSpace: "nowrap" }}>
              <Box textAlign="right">
                <Typography variant="caption" color="text.secondary" display="block">
                  Total Run Cost
                </Typography>
                <Typography variant="h6" fontWeight={700} color="text.primary">
                  {currencyType}{totalCost.toFixed(3)}
                </Typography>
              </Box>
              <Box textAlign="right">
                <Typography variant="caption" color="text.secondary" display="block">
                  Total Energy
                </Typography>
                <Typography variant="h6" fontWeight={700} color="info.light">
                  {formatEnergy(totalWh)}
                </Typography>
              </Box>
            </Box>
          </Box>
        </>
      )}
    </Paper>
  );
}
