# Task for delegate

Implement a UI fix plan for the QuoteX "Print Templates" page. You are the SOLE writer for `frontend/`. Work only in the active project (`frontend/`, `backend/`, `main/`, `manage.py`).

HARD CONSTRAINT — DO NOT modify, move, rename, or delete anything under `QuoteX_0.2/` (the old deployed app; see `AGENT.md`). All edits stay in `frontend/`.

STACK: React + TS + Vite, Tailwind v4 + DaisyUI v5 (CSS-based theme; no tailwind.config.js). Theme tokens live in `frontend/src/index.css`:
  --color-primary:#852221, --color-primary-light:#a63b3a, --color-primary-soft:#c94b4a,
  --color-quotex-bg:#f4f1ee, --color-quotex-surface:#ffffff, --color-quotex-border:#dcdcdc,
  --color-quotex-text:#1a1a1a, --color-quotex-text-muted:#666666, --color-quotex-accent:#e3b97c,
  --color-quotex-error:#d64545.
Use these via `text-quotex-*` / `bg-primary` etc. Do NOT introduce hardcoded colors that drift from the theme.

EXISTING PRIMITIVES — REUSE, do not reinvent:
- `frontend/src/components/ui/ConfirmDialog.tsx` props: { open, title, children, confirmLabel?, cancelLabel?, busy?, error?, onConfirm, onCancel }. Use for Delete confirmation.
- `frontend/src/components/ui/PageHeader.tsx` accepts `children` (a slot portaled into the navbar). Use it to host the "Active" status chip (fix P3#12).
- `frontend/src/components/ui/classes.ts`: btnPrimary, btnSecondary, btnDanger, inputClass, selectClass.
- DaisyUI v5 components: tabs tabs-boxed, dropdown/menu, tooltip, badge, checkbox, btn. Prefer these over custom CSS.

FILES IN SCOPE:
- `frontend/src/pages/PrintTemplatesPage.tsx` (539 lines) — main page: action wall (8 buttons), preset selector, layout editor (item columns), preview wrapper. Most edits land here.
- `frontend/src/features/print/print.css` — .qp-root, .qp-page (min-height:100vh; max-width:210mm -> forces the huge/clip behavior).
- `frontend/src/features/print/components/PrintDocument.tsx` (546 lines) — the A4 doc renderer (consume/wrap it; do not rewrite its layout).
- `frontend/src/components/layout/AppLayout.tsx` (228 lines) — nav rail (drawer). Rail already shows labels when expanded on lg+ and every NavLink has data-tip+aria-label; active = "active bg-primary/10 text-primary". Scope fix P3#11 here ONLY; do NOT change global layout behavior for other routes.
- `frontend/src/index.css` — theme tokens; add small CSS only if needed.

THE 12 FIXES (by priority; each P is independently shippable):

P0 — make the core task possible
1. PREVIEW SCALES TO PANE (no horizontal clip, ever). Current clipper markup in PrintTemplatesPage:
     <div data-testid="print-preview" className="max-h-[calc(100vh-10rem)] overflow-auto rounded-xl border border-quotex-border bg-quotex-bg p-3 shadow-inner">
     wrapping <div className="qp-root min-w-[210mm]"><PrintDocument .../></div>.
   The min-w-[210mm] forces horizontal overflow. Replace with a SCALED preview: add zoom state (default = Fit page), controls [-] [NN%] [+] | Fit page* | Fit width, render the A4 sheet with CSS transform: scale() (origin top-center) so the WHOLE sheet is visible at once and never clips horizontally. Default = Fit page (whole sheet), NOT Fit width (fit-width shrinks portrait A4 too much). "Fit page" = scale to fit BOTH width and height of the pane; "Fit width" = scale to pane width only. Keep data-testid="print-preview". Note .qp-page has min-height:100vh in print.css — for the on-screen preview, relax that so the sheet has a real A4 aspect (210x297mm) instead of forcing 100vh; do it preview-scoped (e.g., a .qp-preview wrapper) so @media print output is unaffected.
2. EDITOR PANE SCROLLS INTERNALLY. The item-column list (<ol className="space-y-2"> inside the Layout editor section) is in normal flow and later rows get clipped. Give the list its own overflow-auto with a bounded max-height so it scrolls independently (do NOT scroll the whole page for it).
3. KILL NESTED PAGE SCROLL — viewport-height flex shell. Restructure PrintTemplatesPage's root into a flex column that fills the main area: PageHeader (already portaled into navbar) -> fixed tabs row -> fixed preset bar -> flex-1 min-h-0 two-pane body (editor | preview) where EACH pane scrolls internally. Use h-[calc(100dvh-7rem)] (navbar ~4rem + page py-6 ~3rem) — VERIFY the actual navbar height and adjust the number. Scope this shell to THIS page only; do NOT change AppLayout's global wrapper behavior (other routes must keep normal scroll). Fallback: below ~700px viewport height, let the page scroll normally instead of crushing the panes (Tailwind v4 arbitrary variant like [@media(max-height:700px)]:h-auto [@media(max-height:700px)]:overflow-visible, or a small CSS block).

P1 — collapse the action wall & de-emphasize destructive
4. MAX 2 VISIBLE PRIMARIES, context-driven:
   - Read-only mode (Factory Default / read-only preset): primary = "Make a copy" (filled btnPrimary). Keep Save VISIBLE but DISABLED with a tooltip "Preset is read-only — use Make a copy." (Disabled-with-reason, NOT hidden.)
   - Editing mode (existing editable preset, or New): primary = "Save" (filled btnPrimary); secondary = "New" (btnSecondary).
5. OVERFLOW "More" menu (DaisyUI dropdown + menu) holds: Save as copy, Activate, Use Factory Default, Reset to original. (Delete handled in #7.)
6. MERGE SEMANTIC DUPLICATES: collapse "Save as new" + "Duplicate" -> ONE "Save as copy" (creates a new preset from the current draft — the existing onSaveAsNew behavior; the read-only "Make a copy" primary is the SAME operation wired to the same handler). The two restore actions are NOT identical — verify in code: onUseFactoryDefault calls server activateFactoryDefault(documentType) (switches active preset server-side); onResetToOriginal only resets the local draft setDraft(cloneConfig(savedConfig)). KEEP BOTH, but give each a one-line subtitle: "Use Factory Default" -> "switch active preset to factory"; "Reset to original" -> "discard unsaved edits on current preset". (If you find them truly identical after reading code, FLAG it in residual-risks instead of guessing — but they are not.)
7. DELETE -> bottom of the "More" menu, red (btnDanger-styled menu item), behind ConfirmDialog (reuse the existing primitive; do not build a new dialog).

P2 — repair affordances & states
8. READ-ONLY MODE MADE OBVIOUS: keep the colored info banner but DE-TUNE its saturation so it stops competing with Save; add a lock glyph (svg) on the preset bar; add per-control disabled tooltips (title/data-tip) explaining "read-only — make a copy to edit". Single clear CTA = "Make a copy".
9. COLUMN ROWS affordances: high-contrast reorder arrows (up/down currently btn-ghost — MEASURE the actual contrast and pick a style that passes WCAG AA >=4.5:1; do NOT assert a pass without computing the ratio against the surface bg #ffffff); add a drag-handle glyph (3 horizontal lines) as a visual affordance (reordering can stay button-based — the handle is an affordance, not necessarily DnD); use a real checked-checkbox style (ensure the checked state reads as checked, not grayed-out); rename inputs must look ENABLED when editable and clearly LOCKED (disabled) when read-only.
10. TABS: active = filled brand bg (bg-primary) + white text; inactive = a dark gray. MEASURE the inactive gray against WCAG AA and pick one that passes — do NOT claim a failure without the ratio (current inactive uses DaisyUI tabs-boxed default). Replace the tabs tabs-boxed styling to achieve the filled-active/dark-inactive differential.

P3 — low-cost polish
11. NAV RAIL: every NavLink already has aria-label + data-tip — verify ALL items including Logout. Active item: add a SOLID LEFT BAR + tint (currently bg-primary/10 text-primary — add a left accent bar). The rail already expands on lg+ showing labels; keep that. Do NOT remove the icon-rail concept (accepted pattern). Do not change AppLayout global behavior.
12. STATUS CHIP -> HEADER: move the "Active" badge out of the action row into PageHeader's children slot (it's information, not an action).

EXPLICITLY OUT OF SCOPE — LEAVE ALONE (these were retracted "problems", not defects):
- The colored info banner's existence (convention; only de-tune saturation per #8).
- The "Preset name" field — it is a rename target; showing the current value is correct. Do not change its value-binding behavior.
- "Dead space" (aesthetic) — leave it.
- The icon-rail concept itself (accepted pattern — only add labels/active-bar per #11).

ACCEPTANCE — you MUST self-validate before finishing (evidence required: changed-files, commands-run, validation-output, residual-risks):
- cd frontend && npx tsc --noEmit (typecheck) — fix any errors you introduce.
- cd frontend && npm run build (or npx vite build) — must succeed.
- Run existing print tests: frontend/src/features/print/PrintLayer.test.tsx via the project's test script (npm test -- --run or whatever package.json defines) — keep them green.
- Report in your final answer: changed-files, commands-run (with exit status), validation-output (typecheck/build/test summaries), and residual-risks (any either/or decision you couldn't make, any magic numbers like the 7rem/700px, anything not measured/verified). If you hit a genuine either/or the user must decide, list it explicitly rather than guessing.

Read the files fresh, implement all 12 fixes, self-validate, then report.

## Acceptance Contract
Acceptance level: checked
Completion is not accepted from prose alone. End with a structured acceptance report.

Criteria:
- criterion-1: Return concrete findings with file paths and severity when applicable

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