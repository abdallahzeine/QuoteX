# Task for delegate

Implement the frontend "Direct Printing on Detail Pages" layer for QuoteX, following the full spec at:

  /tmp/quotex-preset-specs/agent2-frontend-print.md

Read that spec COMPLETELY first. It contains the VERIFIED backend API contract (Agent 1 finished & tested the backend — you only consume it, never modify backend), the config schema, the existing frontend file map, the normalized PrintViewModel, the config-driven PrintDocument refactor, the PrintPortal/PrintButton/print.css technique (hiding the app shell during @media print while the portal is off-screen but not display:none), the four thin converters, the four detail-page integrations, and the QuoteFormPage navigation change.

CRITICAL CONSTRAINTS:
- Work ONLY in the active project (cwd = C:/Users/abdallah/Desktop/projects/QuoteX). `QuoteX_0.2/` is OFF-LIMITS. Do NOT modify any backend file. Do NOT add a frontend test runner (Agent 3 will). Do NOT remove the old /print/ routes or the four *PrintPage.tsx (Agent 3's job) — but keep them building (update them to use the new hooks/converters + new print.css import).
- Follow existing patterns: axios client from src/api/client.ts; hooks use useState+useEffect+queueMicrotask with a cancelled flag; TS is strict (noUnusedLocals/Parameters, verbatimModuleSyntax) so no unused vars and type-only imports use `import type`.

Execute the full spec: printPresets.ts API client, useCompany + usePrintConfig hooks, PrintPortal + PrintButton, move+expand quote-print.css → features/print/print.css, refactor PrintDocument.tsx to config-driven, thin the four converters (keep old print pages building), integrate PrintButton+PrintPortal into all four detail pages, and change QuoteFormPage post-create navigation to the new quote's detail page.

Before finishing, run and pass the handoff checks (spec §7): `npm run lint` and `npm run build` must both pass with zero errors. Fix everything before reporting.

End with the handoff summary (spec §8): public exports (paths+symbols), confirmation lint+build pass, full file list, explicit note that old print routes/pages + "Print Preview" links still exist (Agent 3 removes them), and any deviations. Agent 3 will build the settings page on top of your print layer.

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