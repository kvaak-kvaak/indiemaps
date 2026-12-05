# Status

5 December 2026. This file is overwritten, never appended.

**Live:** nothing from the builder yet. The phones read the Fresh
preview from mid-October, and Android also reads OG's `pois-2026-Q4`
release.

**Done:**
- Plan (`docs/PLAN.md`) and roadmap (`docs/ROADMAP.md`). Region order
  and weekly cycles are decided (D8).
- **Step 0 (5 Dec):**
  - rescue branches pushed;
  - OG tagged `og-final`;
  - Kartat branches pushed;
  - OG's and Fresh's schedules paused;
  - builder pushed to `kvaak-kvaak/indiemaps` branch `builder`, with
    `test.yml` (D9).

  Details in ROADMAP step 0; how to undo a pause in `docs/RUNBOOK.md`.
- Name-matching study (`research/name-matching/REPORT.md`): 92% of
  known pairs found at about 99% accuracy. OG's Helsinki pack has 238
  duplicate pairs.
- Review dump (`research/reviews/`, D4, D6, D7):
  - reduced cut at `data/ta-v2` (not in git);
  - gap-fill only;
  - three badges: 4.3 / 14.2 / 23.0% in UK + FI;
  - the badge rule is in `builder/badges.py`, with tests shared with
    Android Kartat.
- Kartat badges (D7):
  - Android is committed on `indiemaps-alt` `rescue/2026-12`;
  - Sailfish is uncommitted (`src/carddetails.cpp`,
    `qml/pages/PlaceCardView.qml`), and its phone RPM built.

**Not done from step 0:** archiving the 6.7 GB Fresh folder to external
storage.

**Waiting on you:**
- Where the review dump came from, for D4.
- About an hour in step 1 to read the position sample.

**Next:** step 1, Southend on the new builder by 13 Dec: adapters,
matcher v3, evidence model, gap-fill and badges, the first crawler pass,
a test manifest.

**Standing rule:** no crawling and no large or multi-source data pulls on
the user's computer. Fetching runs on GitHub Actions.
