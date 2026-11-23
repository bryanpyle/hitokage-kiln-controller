import Box from "@mui/material/Box";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import type { ZoneHeatwork } from "../types";

interface HeatworkSummaryProps {
  zones: (ZoneHeatwork & { name: string })[];
  zoneCount: number;
}

export default function HeatworkSummary({ zones, zoneCount }: HeatworkSummaryProps) {
  // Use runs that overlapped the latest start, excluding earlier completed firings.
  const latestStart = Math.max(...zones.map((zone) => zone.started_at));
  const firingZones = zones.filter((zone) => zone.ended_at === null || zone.ended_at >= latestStart);
  const estimates = firingZones.flatMap(({ name, estimate }) => estimate ? [{ name, ...estimate }] : []);
  estimates.sort((a, b) => a.rank - b.rank);
  const coolest = estimates[0];
  const hottest = estimates[estimates.length - 1];
  const provisional = firingZones.some((zone) => zone.phase !== "complete");

  let value = "Awaiting a firing";
  if (coolest && hottest) {
    value = coolest.cone === hottest.cone
      ? `≈ Cone ${coolest.cone}`
      : `≈ Cone ${coolest.cone} to ${hottest.cone}`;
  } else if (firingZones.length > 0) {
    value = provisional ? "Awaiting zone estimates" : "No zone estimates available";
  }

  return (
    <Paper sx={{ px: 2, py: 1.5 }}>
      <Typography variant="caption" color="text.secondary">
        Estimated Kiln Heatwork
      </Typography>
      <Box display="flex" alignItems="baseline" gap={1} flexWrap="wrap">
        <Typography variant="subtitle1" fontWeight={600}>{value}</Typography>
        {coolest && (
          <Typography variant="caption" color="text.secondary">
            {provisional ? "Provisional · " : "Last firing · "}
            {estimates.length} of {zoneCount} zones
            {estimates.length > 1 && coolest.rank < estimates[1].rank && ` · Coolest measured zone is ${coolest.name}`}
          </Typography>
        )}
      </Box>
    </Paper>
  );
}
