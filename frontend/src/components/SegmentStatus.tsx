import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { formatDuration } from "../api/profiles";
import { segmentIndexAt, type Segment } from "../api/segments";

interface SegmentStatusProps {
  segments: Segment[];
  /** Seconds into the schedule. */
  runtime: number;
  tempScale: "c" | "f";
}

/** The running firing's current segment and what comes next. */
export default function SegmentStatus({ segments, runtime, tempScale }: SegmentStatusProps) {
  if (segments.length === 0) return null;
  const index = segmentIndexAt(segments, runtime);
  const current = segments[index];
  const next = segments[index + 1];
  const unit = `°${tempScale.toUpperCase()}`;
  const from = Math.round(current.from);
  const to = Math.round(current.to);
  const left = Math.max(0, current.end - runtime);

  return (
    <Box mb={1}>
      <Box display="flex" alignItems="baseline" columnGap={1.5} flexWrap="wrap">
        <Typography variant="h6" component="span" fontWeight={700}>
          {current.name}
        </Typography>
        <Typography variant="body2" component="span" color="text.secondary">
          Step {index + 1} of {segments.length} · {from === to ? `${to}${unit}` : `${from} → ${to}${unit}`}{" "}
          · {left < 60 ? "under 1m" : `about ${formatDuration(left)}`} left
        </Typography>
      </Box>
      <Typography variant="caption" color="text.secondary">
        {next ? `Next: ${next.name}, ${formatDuration(next.end - next.start)}` : "Last step"}
      </Typography>
    </Box>
  );
}
