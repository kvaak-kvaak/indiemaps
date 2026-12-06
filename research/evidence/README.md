# Evidence checks

`website-open-sample-2026-12-06.csv`: 40 places, drawn with seed 20261206 from
build 14. Each is on the map ("open") only because Overture lists it and its
own website was live on 6 Dec and named it. That's 961 places in Southend.

The website's weight (0.45 in `builder/evidence.py`) is provisional. Fill
`verdict` with one of:
- `open`
- `closed`
- `not a venue` (an office, a home business, a trade)
- `unsure`

The share of open verdicts decides the weight. If it comes out low, these
places go back to search-only.
