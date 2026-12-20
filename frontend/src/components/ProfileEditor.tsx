import { useEffect, useState } from "react";
import Autocomplete from "@mui/material/Autocomplete";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import FormControlLabel from "@mui/material/FormControlLabel";
import IconButton from "@mui/material/IconButton";
import MenuItem from "@mui/material/MenuItem";
import Paper from "@mui/material/Paper";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import AddIcon from "@mui/icons-material/Add";
import DeleteIcon from "@mui/icons-material/Delete";
import { CATEGORY_LABELS, profileLabel } from "../api/profiles";
import { SEGMENT_TERMS, autoSegmentNames } from "../api/segments";
import type { FiringProfile, ProfilePoint } from "../types";

/** An editable point, with the custom name of the segment leading up to it. */
interface PointRow {
  point: ProfilePoint;
  segmentName: string;
}

const byTime = (a: PointRow, b: PointRow) => a.point[0] - b.point[0];

interface ProfileEditorProps {
  open: boolean;
  initial?: FiringProfile | null;
  tempScale: "c" | "f";
  onSave: (profile: FiringProfile) => void;
  onClose: () => void;
}

const BLANK_PROFILE: FiringProfile = {
  name: "",
  type: "profile",
  data: [
    [0, 65],
    [3600, 500],
  ],
};

export default function ProfileEditor({
  open,
  initial,
  tempScale,
  onSave,
  onClose,
}: ProfileEditorProps) {
  const [name, setName] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [category, setCategory] = useState<FiringProfile["category"]>(null);
  const [favorite, setFavorite] = useState(false);
  const [points, setPoints] = useState<PointRow[]>([]);

  useEffect(() => {
    if (open) {
      const src = initial ?? BLANK_PROFILE;
      setName(src.name);
      setDisplayName(src.display_name ?? "");
      setCategory(src.category ?? null);
      setFavorite(src.favorite ?? false);
      const sorted = [...src.data].sort((a, b) => a[0] - b[0]);
      const names = src.segment_names?.length === sorted.length - 1 ? src.segment_names : [];
      setPoints(
        sorted.map(([s, t], i) => ({
          point: [s, t],
          segmentName: (i > 0 && names[i - 1]) || "",
        }))
      );
    }
  }, [open, initial]);

  const tempLabel = `Temp (°${tempScale.toUpperCase()})`;

  function updateSec(i: number, val: string) {
    setPoints((prev) => {
      const next = [...prev];
      next[i] = { ...next[i], point: [Number(val), next[i].point[1]] };
      return next;
    });
  }

  function updateTemp(i: number, val: string) {
    setPoints((prev) => {
      const next = [...prev];
      next[i] = { ...next[i], point: [next[i].point[0], Number(val)] };
      return next;
    });
  }

  function updateSegmentName(i: number, segmentName: string) {
    setPoints((prev) => prev.map((row, idx) => (idx === i ? { ...row, segmentName } : row)));
  }

  function addPoint() {
    setPoints((prev) => {
      const lastSec = prev.length ? prev[prev.length - 1].point[0] + 3600 : 0;
      const lastTemp = prev.length ? prev[prev.length - 1].point[1] : 100;
      return [...prev, { point: [lastSec, lastTemp], segmentName: "" }];
    });
  }

  function removePoint(i: number) {
    setPoints((prev) => prev.filter((_, idx) => idx !== i));
  }

  function handleSave() {
    const sorted = [...points].sort(byTime);
    const names = sorted.slice(1).map((row) => row.segmentName.trim() || null);
    onSave({
      name: name.trim(),
      display_name: displayName.trim() || null,
      category,
      favorite,
      type: "profile",
      data: sorted.map((row) => row.point),
      segment_names: names.some(Boolean) ? names : null,
    });
  }

  // Automatic name per row, following time order even while rows are being edited.
  const ordered = [...points].sort(byTime);
  const autoNames = autoSegmentNames(ordered.map((row) => row.point), tempScale);

  const valid = name.trim().length > 0 && points.length >= 2;

  return (
    <Dialog open={open} onClose={onClose} maxWidth="sm" fullWidth>
      <DialogTitle>{initial ? `Edit: ${profileLabel(initial)}` : "New Profile"}</DialogTitle>
      <DialogContent>
        <TextField
          fullWidth
          label="Display name"
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
          helperText="Shown in menus. Leave blank to show the profile ID."
          sx={{ mt: 1, mb: 2 }}
          size="small"
        />
        <TextField
          fullWidth
          required
          label="Profile ID"
          value={name}
          onChange={(e) => setName(e.target.value)}
          helperText={
            initial
              ? "Changing the ID saves a separate copy."
              : "Unique ID, e.g. cone-6-slow-glaze."
          }
          sx={{ mb: 2 }}
          size="small"
        />
        <Box display="flex" alignItems="center" gap={2} mb={2}>
          <TextField
            select
            label="Firing type"
            value={category ?? ""}
            onChange={(e) => setCategory((e.target.value || null) as FiringProfile["category"])}
            size="small"
            sx={{ minWidth: 160 }}
          >
            <MenuItem value="">Other</MenuItem>
            {Object.entries(CATEGORY_LABELS).map(([value, label]) => (
              <MenuItem key={value} value={value}>
                {label}
              </MenuItem>
            ))}
          </TextField>
          <FormControlLabel
            control={
              <Checkbox checked={favorite} onChange={(e) => setFavorite(e.target.checked)} />
            }
            label="Favorite"
          />
        </Box>

        <Typography variant="body2" color="text.secondary" gutterBottom>
          Time is in seconds from start. Points will be auto-sorted by time.
          Segment is the stretch leading up to each point; leave it blank for the automatic name.
        </Typography>

        <TableContainer component={Paper} variant="outlined" sx={{ mb: 1 }}>
          <Table size="small">
            <TableHead>
              <TableRow>
                <TableCell>Time (s)</TableCell>
                <TableCell>{tempLabel}</TableCell>
                <TableCell>Segment</TableCell>
                <TableCell padding="checkbox" />
              </TableRow>
            </TableHead>
            <TableBody>
              {points.map(({ point: pt, segmentName }, i) => (
                <TableRow key={i}>
                  <TableCell>
                    <TextField
                      type="number"
                      value={pt[0]}
                      onChange={(e) => updateSec(i, e.target.value)}
                      size="small"
                      inputProps={{ min: 0, step: 60 }}
                      sx={{ width: 110 }}
                    />
                  </TableCell>
                  <TableCell>
                    <TextField
                      type="number"
                      value={pt[1]}
                      onChange={(e) => updateTemp(i, e.target.value)}
                      size="small"
                      inputProps={{ step: 1 }}
                      sx={{ width: 110 }}
                    />
                  </TableCell>
                  <TableCell>
                    {ordered[0] === points[i] ? (
                      <Typography variant="body2" color="text.secondary">
                        Start
                      </Typography>
                    ) : (
                      <Autocomplete
                        freeSolo
                        disableClearable
                        size="small"
                        options={SEGMENT_TERMS}
                        inputValue={segmentName}
                        onInputChange={(_, value) => updateSegmentName(i, value)}
                        sx={{ minWidth: 150 }}
                        renderInput={(params) => (
                          <TextField
                            {...params}
                            placeholder={autoNames[ordered.indexOf(points[i]) - 1]}
                            inputProps={{
                              ...params.inputProps,
                              maxLength: 24,
                              "aria-label": "Segment name",
                            }}
                          />
                        )}
                      />
                    )}
                  </TableCell>
                  <TableCell padding="checkbox">
                    <IconButton
                      size="small"
                      color="error"
                      onClick={() => removePoint(i)}
                      disabled={points.length <= 2}
                    >
                      <DeleteIcon fontSize="small" />
                    </IconButton>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </TableContainer>

        <Box display="flex" justifyContent="flex-end">
          <Button size="small" startIcon={<AddIcon />} onClick={addPoint}>
            Add Point
          </Button>
        </Box>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" onClick={handleSave} disabled={!valid}>
          Save
        </Button>
      </DialogActions>
    </Dialog>
  );
}
