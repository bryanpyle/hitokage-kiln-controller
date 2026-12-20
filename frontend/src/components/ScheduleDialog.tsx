import { useEffect, useState } from "react";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { createSchedule } from "../api/http";
import { profileLabel } from "../api/profiles";
import type { FiringProfile, ScheduledFiring } from "../types";

interface ScheduleDialogProps {
  open: boolean;
  profile: FiringProfile | null;
  /** Minutes into the profile to start at (from the control panel). */
  startat: number;
  onClose: () => void;
  onScheduled: (schedule: ScheduledFiring) => void;
}

const pad = (n: number) => String(n).padStart(2, "0");

/** Format a Date as the browser-local "YYYY-MM-DDTHH:mm" a datetime-local input expects. */
function toLocalInputValue(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** Default start: at least an hour from now, rounded up to the next quarter hour. */
function defaultStart(): Date {
  const d = new Date(Date.now() + 60 * 60 * 1000);
  d.setSeconds(0, 0);
  d.setMinutes(Math.ceil(d.getMinutes() / 15) * 15);
  return d;
}

export function formatWhen(epochMs: number): string {
  return new Date(epochMs).toLocaleString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function formatCountdown(ms: number): string {
  if (ms < 60_000) return "less than a minute";
  const totalMin = Math.floor(ms / 60_000);
  const d = Math.floor(totalMin / 1440);
  const h = Math.floor((totalMin % 1440) / 60);
  const m = totalMin % 60;
  if (d > 0) return `${d}d ${h}h`;
  if (h > 0) return `${h}h ${m}m`;
  return `${m}m`;
}

export default function ScheduleDialog({
  open,
  profile,
  startat,
  onClose,
  onScheduled,
}: ScheduleDialogProps) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  // Reset to a fresh default each time the dialog opens.
  useEffect(() => {
    if (open) {
      setValue(toLocalInputValue(defaultStart()));
      setError("");
    }
  }, [open]);

  // datetime-local values without an offset are parsed as browser-local time.
  const startMs = value ? new Date(value).getTime() : NaN;
  const valid = !Number.isNaN(startMs) && startMs > Date.now();

  const profileSeconds = profile?.data.length ? profile.data[profile.data.length - 1][0] : 0;
  const remainingSeconds = Math.max(0, profileSeconds - startat * 60);
  const finishMs = startMs + remainingSeconds * 1000;

  async function submit() {
    if (!profile || !valid) return;
    setBusy(true);
    setError("");
    try {
      const { schedule } = await createSchedule({
        profile: profile.name,
        start_at: startMs / 1000,
        startat,
      });
      onScheduled(schedule);
      onClose();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} onClose={busy ? undefined : onClose} maxWidth="xs" fullWidth>
      <DialogTitle>Schedule Firing</DialogTitle>
      <DialogContent>
        <Typography variant="body2" color="text.secondary" gutterBottom>
          Profile: <strong>{profile ? profileLabel(profile) : "—"}</strong>
          {startat > 0 && ` (starting at minute ${startat})`}
        </Typography>

        <TextField
          label="Start time"
          type="datetime-local"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          fullWidth
          size="small"
          sx={{ mt: 2 }}
          slotProps={{
            inputLabel: { shrink: true },
            htmlInput: { min: toLocalInputValue(new Date()) },
          }}
          error={!!value && !valid}
          helperText={value && !valid ? "Start time must be in the future" : " "}
        />

        {valid && (
          <Box mt={1}>
            <Typography variant="body2">
              Starts {formatWhen(startMs)}{" "}
              <Typography component="span" variant="body2" color="text.secondary">
                (in {formatCountdown(startMs - Date.now())})
              </Typography>
            </Typography>
            {remainingSeconds > 0 && (
              <Typography variant="body2" color="text.secondary">
                Est. finish {formatWhen(finishMs)} if the kiln keeps pace
              </Typography>
            )}
          </Box>
        )}

        {error && (
          <Typography color="error" variant="caption" display="block" mt={1}>
            {error}
          </Typography>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={busy}>
          Cancel
        </Button>
        <Button variant="contained" onClick={submit} disabled={!valid || !profile || busy}>
          Schedule
        </Button>
      </DialogActions>
    </Dialog>
  );
}
