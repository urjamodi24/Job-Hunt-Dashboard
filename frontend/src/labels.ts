import type { Status } from "./api";

// Human-readable names for each status, shared by the pill, filters and buttons.
export const STATUS_LABEL: Record<Status, string> = {
  saved: "Saved",
  applied: "Applied",
  screening: "Screening",
  interview: "Interview",
  offer: "Offer",
  rejected: "Rejected",
  withdrawn: "Withdrawn",
  not_applied: "Not applied",
};

// Which colour set from design-tokens.css a status uses.
// not_applied and withdrawn share the grey "closed" colours.
export const statusTone = (s: Status) =>
  s === "not_applied" || s === "withdrawn" ? "closed" : s;
