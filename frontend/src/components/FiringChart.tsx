import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import Box from "@mui/material/Box";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import { formatClock, sameDay, type ChartClock } from "../api/chartClock";
import type { ChartPoint, ZoneConfig } from "../types";

interface FiringChartProps {
  chartData: ChartPoint[];
  scheduleData: ChartPoint[];
  zones: ZoneConfig[];
  tempScale: "c" | "f";
  /** Maps chart minutes to local clock times; null shows hours only. */
  clock?: ChartClock | null;
  /** One-line explanation of the clock times shown. */
  clockNote?: string;
  /** Current position of a running firing (minutes), drawn as a "Now" line. */
  nowMinute?: number | null;
}

/** "3h" or "3h 25m" from minutes. */
function formatHours(minutes: number): string {
  const h = Math.floor(minutes / 60);
  const m = Math.round(minutes % 60);
  return m === 0 ? `${h}h` : `${h}h ${m}m`;
}

/** Merge live data (with actual_N keys) and schedule curve by time key. */
function mergeData(live: ChartPoint[], schedule: ChartPoint[]): ChartPoint[] {
  const map = new Map<number, ChartPoint>();
  for (const pt of schedule) {
    map.set(pt.time, { ...pt });
  }
  for (const pt of live) {
    const existing = map.get(pt.time) ?? { time: pt.time };
    map.set(pt.time, { ...existing, ...pt });
  }
  return Array.from(map.values()).sort((a, b) => a.time - b.time);
}

/** Distinct colors for each zone's actual temperature line. */
const ZONE_COLORS = ["#ef5350", "#66bb6a", "#26c6da", "#ce93d8", "#ffb74d"];

const SCHEDULE_COLOR = "#90caf9"; // light blue dashed
const TARGET_COLOR = "#ffa726";   // orange

export default function FiringChart({
  chartData,
  scheduleData,
  zones,
  tempScale,
  clock = null,
  clockNote,
  nowMinute = null,
}: FiringChartProps) {
  const merged = mergeData(chartData, scheduleData);
  const unit = tempScale === "f" ? "°F" : "°C";

  const formatTemp = (v: number) => `${Math.round(v)}${unit}`;

  // Hour-mark ticks from 0 to the hour after the end (every 2h past a day).
  const lastMinute = Math.max(0, ...merged.map((p) => p.time));
  const totalHours = Math.max(1, Math.ceil(lastMinute / 60));
  const stepHours = totalHours > 24 ? 2 : 1;
  const ticks: number[] = [];
  for (let h = 0; h <= totalHours; h += stepHours) ticks.push(h * 60);
  const domainMax = ticks[ticks.length - 1];

  const todayEpoch = Date.now() / 1000;
  const renderTick = ({ x, y, payload }: { x: number; y: number; payload: { value: number } }) => {
    const minute = payload.value;
    const t = clock?.at(minute) ?? null;
    let label = "";
    if (t) {
      // Name the day where it changes, or on the first time shown if it isn't today.
      const prev = clock?.at(minute - stepHours * 60) ?? null;
      const withDay = prev ? !sameDay(prev.epoch, t.epoch) : !sameDay(t.epoch, todayEpoch);
      label = `${t.projected ? "~" : ""}${formatClock(t.epoch, withDay)}`;
    }
    return (
      <g transform={`translate(${x},${y})`}>
        <text dy={14} textAnchor="middle" fill="#aaa" fontSize={12}>
          {minute / 60}h
        </text>
        {label && (
          <text
            dy={30}
            textAnchor="middle"
            fontSize={11}
            fill={t?.projected ? "#888" : "#ddd"}
            fontStyle={t?.projected ? "italic" : "normal"}
          >
            {label}
          </text>
        )}
      </g>
    );
  };

  const tooltipLabel = (minute: number) => {
    const t = clock?.at(minute);
    return t
      ? `${formatHours(minute)} · ${t.projected ? "~" : ""}${formatClock(t.epoch, !sameDay(t.epoch, todayEpoch))}`
      : formatHours(minute);
  };

  return (
    <Paper sx={{ p: 2 }}>
      <Typography variant="h6">Firing Chart</Typography>
      {clockNote && merged.length > 0 && (
        <Typography variant="caption" color="text.secondary" display="block" mb={1}>
          {clockNote}
        </Typography>
      )}

      {merged.length === 0 ? (
        <Box display="flex" height={340} alignItems="center" justifyContent="center">
          <Typography color="text.secondary">
            Select a firing profile to see the schedule
          </Typography>
        </Box>
      ) : (
        <ResponsiveContainer width="100%" height={380}>
          <LineChart data={merged} margin={{ top: 20, right: 32, left: 0, bottom: 8 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#333" />
            <XAxis
              dataKey="time"
              type="number"
              domain={[0, domainMax]}
              ticks={ticks}
              interval="preserveStartEnd"
              minTickGap={8}
              tick={renderTick}
              // Only used by recharts to measure labels when thinning ticks on narrow screens.
              tickFormatter={(m: number) => {
                const t = clock?.at(m);
                return t ? `~${formatClock(t.epoch)}` : `${m / 60}h`;
              }}
              height={44}
              stroke="#777"
            />
            <YAxis
              tickFormatter={formatTemp}
              stroke="#777"
              tick={{ fill: "#aaa" }}
              width={64}
            />
            <Tooltip
              formatter={(value: number, name: string) => [formatTemp(value), name]}
              labelFormatter={tooltipLabel}
              contentStyle={{ backgroundColor: "#1e1e1e", border: "1px solid #444" }}
            />
            <Legend wrapperStyle={{ color: "#ccc" }} />

            {nowMinute != null && (
              <ReferenceLine
                x={nowMinute}
                stroke="#bbb"
                strokeDasharray="2 4"
                label={{ value: "Now", position: "top", fill: "#bbb", fontSize: 11 }}
              />
            )}

            {/* Profile schedule curve (dashed, shared across all zones) */}
            <Line
              type="monotone"
              dataKey="schedule"
              name="Schedule"
              stroke={SCHEDULE_COLOR}
              strokeWidth={2}
              strokeDasharray="6 3"
              dot={false}
              isAnimationActive={false}
              connectNulls
            />

            {/* Shared PID target */}
            <Line
              type="monotone"
              dataKey="target"
              name="Target"
              stroke={TARGET_COLOR}
              strokeWidth={2}
              dot={false}
              isAnimationActive={false}
              connectNulls
            />

            {/* One actual-temp line per zone */}
            {zones.map((zone, i) => (
              <Line
                key={zone.id}
                type="monotone"
                dataKey={`actual_${zone.id}`}
                name={zone.name}
                stroke={ZONE_COLORS[i % ZONE_COLORS.length]}
                strokeWidth={2.5}
                dot={false}
                isAnimationActive={false}
                connectNulls
              />
            ))}
          </LineChart>
        </ResponsiveContainer>
      )}
    </Paper>
  );
}
