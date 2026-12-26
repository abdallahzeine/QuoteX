# QuoteX code documentation

Index for the code documentation. The documents describe the working tree as of 2026-11-10.
The source code is the final authority. If a document and the code disagree, trust the code
and fix the document.

## Documents

### [architecture.md](architecture.md)

Project-level reference. It covers the system overview and diagrams, the repository layout, the
settings reference (`main/settings.py`), development setup, launcher behavior (`launcher.py`),
the PyInstaller build and packaging, the dependency list (`req.txt`), and notes and gotchas. It
explains how the pieces start, how they are configured, and how the exe is built. Read it first.

### [backend-data-layer.md](backend-data-layer.md)

The Django data layer. It covers the models and how they relate, including the document chain
from quote to sales order, delivery note, and invoice, plus the numbering counters, the saved AI
settings, and the print preset model. It also covers the migration history, forms, the services
(the QuoteX 0.2 data transfer), the AI key encryption and image-extraction helpers, the management
commands, and the admin registrations. It also states the business rules and invariants, and lists
known gotchas. Read it to learn what is stored, how it is validated, and how it is transformed.

### [backend-api.md](backend-api.md)

The HTTP API under `/api/`. It covers how routes are wired in `backend/urls.py`, the DRF view
modules in `backend/views/`, request and response shapes, status codes, and authentication
endpoints. It also covers the error and pagination conventions, how Django serves the SPA, the
print-preset API and format, the backend test suite, and known issues. Read it to find which
endpoint serves a feature and what it accepts and returns.

### [frontend-core.md](frontend-core.md)

The React and TypeScript app foundation. It covers the entry point (`src/main.tsx`, `src/App.tsx`),
routing and layout, the route table, one entry per page under `src/pages/` (section 10), the API
client (`src/api/`), session handling (`src/auth/`), shared utilities and UI components, and the test
and build setup. Read it before the feature document, because every
screen depends on it.

### [frontend-features.md](frontend-features.md)

The feature modules in the SPA. It covers the feature folders under `src/features/` (companies,
customers, products, quotes, sales orders, delivery notes, invoices, taxes, dashboard, print): their
components, hooks, client-side logic, and the cross-feature document flow. The route pages under
`src/pages/` (including the AI settings and print template screens) are documented in
frontend-core.md, section 10, not here. Read it when you work on a specific screen or flow.

## Suggested reading order

1. [architecture.md](architecture.md): how the app runs, builds, and packages.
2. [backend-data-layer.md](backend-data-layer.md): the data model and business rules.
3. [backend-api.md](backend-api.md): the API surface that exposes that data.
4. [frontend-core.md](frontend-core.md): how the SPA is wired to the API and the router.
5. [frontend-features.md](frontend-features.md): the individual screens and flows.

Shortcuts by task:

- **Settings, launcher, packaging, or deployment:** `architecture.md` only.
- **New or changed API endpoint:** `backend-data-layer.md`, then `backend-api.md`.
- **New page, route, or navigation item:** `frontend-core.md`, then `frontend-features.md`.
- **A document flow end to end (quote to invoice):** `backend-data-layer.md`, `backend-api.md`,
  then `frontend-features.md`.

## Other project docs

These live outside `docs/code/`:

- `docs/packaging.md`: how the exe is built, shipped, and updated. Some details are stale. See
  section 9.8 of `architecture.md`.
- `docs/USER_MANUAL.md`: end-user manual for `QuoteX.exe`.
- `docs/plans/`: feature plans 01 to 04 (sales order, delivery note, invoice, exe packaging).
- `AGENT.md`: rules for agents working in this repo. Never modify `QuoteX_0.2/`.
