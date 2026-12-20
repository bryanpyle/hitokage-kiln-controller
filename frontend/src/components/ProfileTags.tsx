import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import StarIcon from "@mui/icons-material/Star";
import { CATEGORY_LABELS } from "../api/profiles";
import type { FiringProfile } from "../types";

/** Favorite star and Bisque/Glaze chip for a firing profile. */
export default function ProfileTags({ profile }: { profile: FiringProfile }) {
  const label = profile.category ? CATEGORY_LABELS[profile.category] : undefined;
  return (
    <Box component="span" display="inline-flex" alignItems="center" gap={0.75} flexShrink={0}>
      {profile.favorite && (
        <StarIcon titleAccess="Favorite" sx={{ fontSize: 18, color: "#ffca28" }} />
      )}
      {label && (
        <Chip
          component="span"
          size="small"
          variant="outlined"
          label={label}
          color={profile.category === "bisque" ? "warning" : "info"}
          sx={{ height: 20 }}
        />
      )}
    </Box>
  );
}
