import { Fragment, useEffect, useState } from "react";
import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import Collapse from "@mui/material/Collapse";
import IconButton from "@mui/material/IconButton";
import Paper from "@mui/material/Paper";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import { fetchHistory, fetchProfiles } from "../api/http";
import { labelForName } from "../api/profiles";
import type { FiringProfile, FiringRecord, FiringZoneRun, ProfilePoint } from "../types";

const POLL_MS = 30_000;

const STATUS: Record<FiringRecord["status"], { label: string; color: "default" | "success" | "info" | "warning" | "error" }> = {
  running: { label: "Running", color: "info" },
  completed: { label: "Completed", color: "success" },
  stopped: { label: "Stopped", color: "default" },
  emergency: { label: "Emergency stop", color: "error" },
  interrupted: { label: "Interrupted", color: "warning" },
};

const TRIGGER: Record<FiringRecord["trigger"], string | null> = {
  manual: null,
  scheduled: "Scheduled",
  restart: "Auto-restart",
};

function formatWhen(epochSeconds: number): string {
  return new Date(epochSeconds * 1000).toLocaleString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function formatDuration(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.round((seconds % 3600) / 60);
  return h > 0 ? `${h}h ${m}m` : `${m}m`;
}

function formatEnergy(wh: number): string {
  return wh < 1000 ? `${Math.round(wh)} Wh` : `${(wh / 1000).toFixed(1)} kWh`;
}

function tempRange(values: number[], unit: string): string {
  if (values.length === 0) return "—";
  const lo = Math.round(Math.min(...values));
  const hi = Math.round(Math.max(...values));
  return lo === hi ? `${hi}${unit}` : `${lo}–${hi}${unit}`;
}

function coneSummary(zones: FiringZoneRun[]): string {
  const cones = zones
    .flatMap((z) => (z.heatwork?.cone ? [{ cone: z.heatwork.cone, rank: z.heatwork.rank ?? 0 }] : []))
    .sort((a, b) => a.rank - b.rank);
  if (cones.length === 0) return "—";
  const lo = cones[0].cone;
  const hi = cones[cones.length - 1].cone;
  const provisional = zones.some((z) => z.heatwork && z.heatwork.phase !== "complete");
  return `${lo === hi ? lo : `${lo} to ${hi}`}${provisional ? " (provisional)" : ""}`;
}

/** Describe each profile segment as a ramp rate or a hold. */
function segments(data: ProfilePoint[]) {
  const pts = [...data].sort((a, b) => a[0] - b[0]);
  return pts.slice(1).map(([t1, temp1], i) => {
    const [t0, temp0] = pts[i];
    const seconds = t1 - t0;
    const rate = seconds > 0 ? ((temp1 - temp0) / seconds) * 3600 : 0;
    return { from: temp0, to: temp1, seconds, rate };
  });
}

function ProfileSegments({ firing }: { firing: FiringRecord }) {
  const unit = `°${firing.temp_scale.toUpperCase()}`;
  return (
    <Box flex="1 1 320px" minWidth={0}>
      <Typography variant="subtitle2" gutterBottom>
        Profile as fired
      </Typography>
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>Segment</TableCell>
            <TableCell>Rate</TableCell>
            <TableCell align="right">Time</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {segments(firing.profile_data).map((s, i) => (
            <TableRow key={i}>
              <TableCell>
                {s.from === s.to
                  ? `Hold at ${Math.round(s.to)}${unit}`
                  : `${Math.round(s.from)} → ${Math.round(s.to)}${unit}`}
              </TableCell>
              <TableCell>{s.from === s.to ? "—" : `${Math.round(s.rate)}${unit}/h`}</TableCell>
              <TableCell align="right">{formatDuration(s.seconds)}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Box>
  );
}

function ZoneDetails({ firing }: { firing: FiringRecord }) {
  const unit = `°${firing.temp_scale.toUpperCase()}`;
  return (
    <Box flex="2 1 480px" minWidth={0}>
      <Typography variant="subtitle2" gutterBottom>
        Zones
      </Typography>
      <Box sx={{ overflowX: "auto" }}>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Zone</TableCell>
              <TableCell>Result</TableCell>
              <TableCell>Peak</TableCell>
              <TableCell>Est. cone</TableCell>
              <TableCell>Catching up</TableCell>
              <TableCell>Profile reached</TableCell>
              <TableCell align="right">Energy</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {firing.zones.map((z) => (
              <TableRow key={z.zone}>
                <TableCell>{z.name}</TableCell>
                <TableCell>
                  {STATUS[z.status].label}
                  {z.detail && (
                    <Typography variant="caption" color="text.secondary" display="block">
                      {z.detail}
                    </Typography>
                  )}
                </TableCell>
                <TableCell>{z.peak_temp == null ? "—" : `${Math.round(z.peak_temp)}${unit}`}</TableCell>
                <TableCell>
                  {z.heatwork?.cone
                    ? `${z.heatwork.cone}${z.heatwork.phase !== "complete" ? " (provisional)" : ""}`
                    : z.heatwork?.outside_chart
                    ? "Outside chart"
                    : "—"}
                </TableCell>
                <TableCell>{formatDuration(z.catch_up_seconds)}</TableCell>
                <TableCell>
                  {formatDuration(z.runtime)}
                  {z.start_minute > 0 && (
                    <Typography variant="caption" color="text.secondary" display="block">
                      started at minute {Math.round(z.start_minute)}
                    </Typography>
                  )}
                </TableCell>
                <TableCell align="right">{formatEnergy(z.wh)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Box>
      {firing.zones.some((z) => z.events.length > 0) && (
        <Box mt={1}>
          {firing.zones.flatMap((z) =>
            z.events.map((e, i) => (
              <Typography key={`${z.zone}-${i}`} variant="caption" color="text.secondary" display="block">
                {formatWhen(e.at)} · {z.name}: {e.event}
              </Typography>
            ))
          )}
        </Box>
      )}
    </Box>
  );
}

export default function HistoryPage() {
  const [firings, setFirings] = useState<FiringRecord[] | null>(null);
  const [profiles, setProfiles] = useState<FiringProfile[]>([]);
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState<string | null>(null);
  const [now, setNow] = useState(Date.now() / 1000);

  // Only for readable names; rows fall back to the profile ID without it.
  useEffect(() => {
    fetchProfiles().then(setProfiles).catch(console.error);
  }, []);

  useEffect(() => {
    const load = () =>
      fetchHistory()
        .then((r) => {
          setFirings(r.firings);
          setError("");
          setNow(Date.now() / 1000);
        })
        .catch((e) => setError(String(e)));
    load();
    const t = setInterval(load, POLL_MS);
    return () => clearInterval(t);
  }, []);

  return (
    <Box>
      <Typography variant="h5" mb={2}>
        Firing History
      </Typography>

      {error && (
        <Typography color="error" variant="body2" mb={2}>
          {error}
        </Typography>
      )}

      {firings && firings.length === 0 && (
        <Typography color="text.secondary">
          No firings recorded yet. Each firing is recorded here from now on.
        </Typography>
      )}

      {firings && firings.length > 0 && (
        <TableContainer component={Paper}>
          <Table>
            <TableHead>
              <TableRow>
                <TableCell padding="checkbox" />
                <TableCell>Started</TableCell>
                <TableCell>Profile</TableCell>
                <TableCell>Result</TableCell>
                <TableCell>Duration</TableCell>
                <TableCell>Peak</TableCell>
                <TableCell>Est. cone</TableCell>
                <TableCell>Catching up</TableCell>
                <TableCell align="right">Energy</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {firings.map((f) => {
                const isExpanded = expanded === f.id;
                const unit = `°${f.temp_scale.toUpperCase()}`;
                const totalWh = f.zones.reduce((sum, z) => sum + z.wh, 0);
                const cost = (totalWh / 1000) * f.kwh_rate;
                const maxCatchUp = Math.max(0, ...f.zones.map((z) => z.catch_up_seconds));
                const trigger = TRIGGER[f.trigger];
                return (
                  <Fragment key={f.id}>
                    <TableRow hover sx={{ "& td": { borderBottom: isExpanded ? 0 : undefined } }}>
                      <TableCell padding="checkbox">
                        <IconButton size="small" onClick={() => setExpanded(isExpanded ? null : f.id)}>
                          <ExpandMoreIcon
                            sx={{
                              transform: isExpanded ? "rotate(180deg)" : "rotate(0deg)",
                              transition: "transform 0.2s",
                            }}
                          />
                        </IconButton>
                      </TableCell>
                      <TableCell>
                        {formatWhen(f.started_at)}
                        {trigger && (
                          <Typography variant="caption" color="text.secondary" display="block">
                            {trigger}
                          </Typography>
                        )}
                      </TableCell>
                      <TableCell>{labelForName(profiles, f.profile)}</TableCell>
                      <TableCell>
                        <Chip size="small" label={STATUS[f.status].label} color={STATUS[f.status].color} />
                      </TableCell>
                      <TableCell>{formatDuration((f.ended_at ?? now) - f.started_at)}</TableCell>
                      <TableCell>
                        {tempRange(
                          f.zones.flatMap((z) => (z.peak_temp == null ? [] : [z.peak_temp])),
                          unit
                        )}
                      </TableCell>
                      <TableCell>{coneSummary(f.zones)}</TableCell>
                      <TableCell>{formatDuration(maxCatchUp)}</TableCell>
                      <TableCell align="right">
                        {formatEnergy(totalWh)}
                        {f.kwh_rate > 0 && (
                          <Typography variant="caption" color="text.secondary" display="block">
                            {f.currency_type}
                            {cost.toFixed(2)}
                          </Typography>
                        )}
                      </TableCell>
                    </TableRow>
                    <TableRow>
                      <TableCell colSpan={9} sx={{ py: 0 }}>
                        <Collapse in={isExpanded} unmountOnExit>
                          <Box display="flex" flexWrap="wrap" gap={3} py={2}>
                            <ProfileSegments firing={f} />
                            <ZoneDetails firing={f} />
                          </Box>
                        </Collapse>
                      </TableCell>
                    </TableRow>
                  </Fragment>
                );
              })}
            </TableBody>
          </Table>
        </TableContainer>
      )}
    </Box>
  );
}
