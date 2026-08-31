# Task for delegate

Implement the frontend "Template Settings Page + Cleanup + Final Validation" for QuoteX, following the full spec at:

  /tmp/quotex-preset-specs/agent3-frontend-settings.md

Read that spec COMPLETELY first. It contains: the verified backend API contract + config schema (Agent 1, consume only), the verified frontend print-layer exports you MUST reuse (Agent 2: PrintDocument({config,model}), usePrintConfig, useCompany, PrintPortal, PrintButton, the thin converters, print.css), the new route+nav, the full PrintTemplatesPage (document-type tabs, preset selector, all operations, layout-editor controls, live A4 preview reusing PrintDocument), the vitest setup (NO test runner exists yet — you add it), the 12 required test behaviors, and the destructive cleanup (remove the 4 /print/ routes + delete the 4 *PrintPage.tsx + remove the "Print Preview" links from detail pages).

CRITICAL CONSTRAINTS:
- Work ONLY in the active project (cwd = C:/Users/abdallah/Desktop/projects/QuoteX). `QuoteX_0.2/` is OFF-LIMITS. Do NOT modify any backend file (python manage.py test must still pass — you only confirm no regression). 
- Reuse Agent 2's verified print-layer signatures; do not rewrite them. The settings-page live preview reuses `<PrintDocument config={draft} model={sampleModel} />`.
- TS is strict (noUnusedLocals/Parameters, verbatimModuleSyntax, erasableSyntaxOnly). Tailwind 4 + daisyui 5 for styling.

Execute end-to-end: add /settings/print-templates/ route + "Print Templates" nav entry; build PrintTemplatesPage (tabs, selector, operations incl. New/Save/Save-as-new/Duplicate/Activate/Use-Factory-Default/reset-to-original(client draft revert)/Delete with Factory Default non-editable, layout-editor controls for sections/fields/item-columns/custom-blocks/labels/title/number_label, live preview with per-type sample data in src/features/print/samples.ts); add vitest+jsdom+Testing Library + scripts; write tests covering the 12 required behaviors (mock APIs with vi.mock, mock window.print, assert PrintDocument output per doc type incl. delivery_note 4-col/no-totals/signature and invoice payment status); then destructive cleanup (remove the 4 /print/ routes + imports from App.tsx, delete the 4 *PrintPage.tsx files, remove the "Print Preview" links from the 4 detail pages, grep to prove no dangling references).

Before finishing, run and PASS all handoff checks (spec §7): `python manage.py test` (backend still green), `npm run lint`, `npm run build`, and `npm test` (vitest run) — all zero errors. Fix everything before reporting.

End with the handoff summary (spec §8): route+nav, operations+controls, vitest setup, passing test list, confirmation that ALL of python manage.py test / npm run lint / npm run build / npm test pass (paste final lines), full file list, explicit confirmation the 4 /print/ routes + 4 *PrintPage.tsx are gone + "Print Preview" links removed with a grep proof, and any deviations. This is the final agent — the whole 3-agent plan must end green.

## Acceptance Contract
Acceptance level: checked
Completion is not accepted from prose alone. End with a structured acceptance report.

Criteria:
- criterion-1: Implement the requested change without widening scope
- criterion-2: Return evidence sufficient for an independent acceptance review

Required evidence: changed-files, tests-added, commands-run, residual-risks, no-staged-files

Review gate: required by reviewer.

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
    },
    {
      "id": "criterion-2",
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