// Keep the exercise deterministic. Every output line belongs to exactly one input.
export const sources = [
  {
    id: "calendar",
    provider: "Calendar",
    scope: "Today’s events",
    title: "Orbit launch review",
    excerpt: "10:30–11:00 · Studio 2. Bring the accessibility checklist for the final walkthrough.",
    finding: "Bring the accessibility checklist to the 10:30 launch review in Studio 2.",
    draft: "We’ll review the accessibility checklist at 10:30 in Studio 2.",
  },
  {
    id: "github",
    provider: "GitHub",
    scope: "orbit / web",
    title: "Pull request #42 · Keyboard navigation",
    excerpt: "The date picker now works with arrow keys. Checks passed. One more review required before merge.",
    finding: "The date picker fix passed its checks and needs one more reviewer.",
    draft: "Could someone give the keyboard navigation fix in PR #42 a final review?",
  },
  {
    id: "notes",
    provider: "Local notes",
    scope: "Launch checklist",
    title: "Launch checklist · Line 8",
    excerpt: "Mira will update the help page screenshots by 14:00. Hold the release announcement until then.",
    finding: "Wait for Mira’s new screenshots at 14:00 before announcing the release.",
    draft: "Please hold the announcement until Mira updates the screenshots at 14:00.",
  },
] as const;

export type Source = typeof sources[number];
export type SourceId = Source["id"];

export function collect(selected: SourceId[], outage: boolean) {
  const missing = outage && selected.includes("github");
  const records = sources.filter(source => selected.includes(source.id) && !(missing && source.id === "github"));
  return { records, missing };
}
