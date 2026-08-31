# Task for delegate

Implement the backend "Print Presets" feature for QuoteX, following the full spec at:

  /tmp/quotex-preset-specs/agent1-backend.md

Read that spec file COMPLETELY first — it contains the exact models, schema, validation rules, API endpoints, factory defaults, tests, and handoff checks. It also lists the existing project conventions and the frontend reference files you must read to reproduce the current print layout in the factory defaults.

CRITICAL CONSTRAINTS:
- Work ONLY in the active project (cwd = C:/Users/abdallah/Desktop/projects/QuoteX). The folder `QuoteX_0.2/` is OFF-LIMITS — never read, write, run migrations against, or reference it. The active DB is `db.sqlite3` at the project root.
- Follow the existing code patterns exactly (APIView-based views in backend/views/, per-view urlpatterns included from backend/urls.py, per-user scoping via request.user, tests via APIClient(force_authenticate)). The spec lists the canonical reference files; read them.
- Your new migration MUST be 0036. Apply migrations to the active db only.

Execute the full spec end-to-end: factory defaults module, schema + validation, PrintPreset + PrintPresetSelection models, migration, API endpoints, admin, and the test suite in backend/tests_print_presets.py.

Before finishing, you MUST run and pass the handoff checks in spec section 9 (python manage.py makemigrations backend --check; migrate; test backend.tests_print_presets; test backend/full suite). Fix any failures before reporting.

End your run with the handoff summary described in spec section 10: the exact API contract (URLs, methods, request/response JSON shapes), the config schema, factory-default locations, confirmation that `python manage.py test` passes with test counts, and the list of every file you created/modified. The next agent (frontend) will consume this contract, so be precise.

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