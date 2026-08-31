# Task for delegate

Read the image file at this exact path using your read tool:

C:\Users\abdallah\AppData\Local\Temp\pi-clipboard-36ded231-55d3-4f7b-b8df-2d06769dc562.png

This is a screenshot of a desktop app UI (a "Print Templates" editor page). Do NOT speculate. Describe ONLY what is literally visible.

PART A — Independent literal description (do this first, without any bias):
Walk the screen top-to-bottom, left-to-right. For each region report:
- Exact text strings visible (titles, labels, button labels, banner text, tab names, field values).
- Colors of key elements (buttons, active tab, banner, status chips, nav active item) — name the hue, e.g. "purple/indigo fill", "red fill", "cyan/blue", "green outline".
- Layout structure (rail, header, tabs, card(s), split panes).
- Anything clipped, cut off, overlapping, or overflowing (especially the right edge of any preview/document area — quote the truncated text exactly).
- Scrollbars: how many, where.
- Disabled/grayed controls: which ones, and whether a reason is shown.
- Contrast issues you can see (faint text, ghost-gray icons/arrows).
- Empty/dead space.

PART B — Verify these specific claims against the image. For each, answer CONFIRMED, REFUTED, or UNCLEAR, with one line of evidence:
1. The A4 live preview is horizontally clipped on the right; a reference/text block is cut off mid-word.
2. There is both a page-level scrollbar AND a vertical scrollbar inside the preview pane.
3. Tabs present are "Quote" (active) + "Sales Order" + "Delivery Note" + "Invoice"; active tab shown only by a thin black outline; inactive tabs are faint gray.
4. Left nav is icon-only, roughly 12 icons, no visible labels; active item is a printer icon with a light tint.
5. Action buttons present are exactly: New, Save, Save as new, Duplicate, Activate, Use Factory Default, Reset to original, Delete, plus a green "Active" status chip.
6. "Save", "Save as new", "Duplicate", "Activate" appear grayed/disabled.
7. "Save" is a purple/indigo filled button; "Delete" is a red filled button (similar visual weight).
8. A cyan/blue info banner reads something like "Factory Default is read-only. Choose New to edit a copy."
9. A "Preset" dropdown shows "Factory Default" AND a separate "Preset name" field shows the same value.
10. The item-column rows contain a checkbox, a label, an input field, and up/down reorder arrows that are very faint/low-contrast; the input fields look grayed/disabled.

Return Part A then Part B. Be terse and literal.

## Acceptance Contract
Acceptance level: checked
Completion is not accepted from prose alone. End with a structured acceptance report.

Criteria:
- criterion-1: Implement the requested change without widening scope

Required evidence: changed-files, tests-added, commands-run, residual-risks, no-staged-files

Finish with a fenced JSON block tagged `acceptance-report` in this shape:
Use empty arrays when no items apply; array fields contain strings unless object entries are shown.
`criteriaSatisfied[].status` must be exactly one of: satisfied, not-satisfied, not-applicable.
`commandsRun[].result` must be exactly one of: passed, failed, not-run.
`manualNotes` and `notes` are optional strings; an empty string means no note and does not satisfy `manual-notes` evidence.
```acceptance-report
{
  "criteriaSatisfied": [
    {
      "id": "criterion-1",
      "status": "satisfied",
      "evidence": "specific proof"
    }
  ],
  "changedFiles": [
    "src/file.ts"
  ],
  "testsAddedOrUpdated": [
    "test/file.test.ts"
  ],
  "commandsRun": [
    {
      "command": "command",
      "result": "passed",
      "summary": "short result"
    }
  ],
  "validationOutput": [
    "validation output or concise summary"
  ],
  "residualRisks": [
    "none"
  ],
  "noStagedFiles": true,
  "diffSummary": "short description of the diff",
  "reviewFindings": [
    "blocker: file.ts:12 - issue found, or no blockers"
  ],
  "manualNotes": "anything else the parent should know"
}
```