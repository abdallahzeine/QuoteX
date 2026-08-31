Implemented all 12 Print Templates UI fixes within `frontend/`.

Highlights:
- Added responsive scaled A4 preview with Fit page, Fit width, zoom controls, and preview-scoped A4 sizing.
- Added independent editor/list and pane scrolling with viewport-height shell and short-viewport fallback.
- Reworked actions into context-aware Save / Make a copy plus DaisyUI More menu.
- Added ConfirmDialog-backed deletion.
- Added read-only lock indicators, tooltips, disabled states, reorder affordances, drag handles, and accessible checkbox styling.
- Updated tab contrast and active navigation rail styling.
- Moved Active status chip into `PageHeader`.