# Status

7 December 2026. This file is overwritten, never appended.

**Live:**
- **Phones:** they still read the Fresh preview from mid-October; Android
  also reads OG's `pois-2026-Q4`.
- **New builder:** the latest build is on the test manifest
  (`https://github.com/kvaak-kvaak/indiemaps/releases/download/test-manifest/manifest.json`),
  which only the test settings in both apps read. Those app changes are
  uncommitted. The Sailfish badge fix of 5 Dec is in the RPM.

**Step 1 (Southend, by 13 Dec), build 21:**

| Check | Result | Target |
|---|---|---|
| Answer key | 271 of 285 found (95.1%), 2 wrong | 92%, about 1 wrong in 140 |
| Named cases | all 8 active cases pass | all pass |
| Presence labels (104 venues you confirmed) | 96 pinned, 1 search only, 7 missing | — |

*Places:* 3,689 in the box (build 21). From build 23 Southend uses its
council boundary, and 187 of them move to Rochford and Castle Point.

| Status | Places |
|---|---|
| Pinned | 2,085 |
| Search only | 1,570 |
| Closed | 17 |
| Hidden (your Fresh decisions) | 17 |

**What decides a pin (7 Dec):**
- **Fresh's rules, carried over:**
  - your Fresh review decisions: 452 confirmed, 256 register links,
    31 hidden;
  - Meta listings above 0.99 (D12);
  - OSM touched in the last 6 months (D13);
  - an active company registered at the place's own premises (D15).
- **Dropped:** Overture rows from Foursquare and AllThePlaces, and
  Microsoft rows in the UK except parcel points and post offices (D12).
- **BrightQuery:** counts for nothing (D14). You found no pattern in its
  listings.
- **Own website:** counts only when a page shows the place's own address.
  A closure notice or a parked domain keeps the place off the map.
- **Chain websites:** a chain's own list that leaves the branch out keeps
  it at search only, unless OSM maps it.

**Step 2 (Greater London and Essex, by 20 Dec), started 7 Dec:**
- 47 areas from ONS council boundaries: 33 London, Southend, Thurrock and
  Essex's 12 districts (`regions/`, written by `tools/areas.py` on
  Actions).
- **Each place belongs to one area:** the one whose boundary holds its
  pin.
- **The build runs one job per area:**
  - a shared job downloads AllThePlaces, Companies House and the Geofabrik
    extracts once;
  - one release carries every area that passed;
  - a held-back area keeps its last good manifest entry.
- **The website crawl** also runs one job per area (`regions/crawl.yaml`).
- **Build 23** (5 areas): Southend, Rochford, Castle Point and Westminster
  published.
  - Hackney failed: Geofabrik refused two runners and Overpass was down.
    - A second runner now retries any extract prepare could not get.
    - Area jobs never download extracts themselves.
  - Westminster took 61 minutes.
    - The matcher now looks beyond 150 m only for the same postcode or
      address, which are the only links its rules allow there.
    - Output is byte-identical; Westminster takes 4 minutes offline.
- **Build 24:** all 47 areas built (Camden the slowest at 7 minutes).
  Publishing failed: about 330 file uploads at once met GitHub's rate
  limit. The reports now go in one `reports.zip`, and the files upload one
  at a time.
- **OSM's own duplicates:** two OSM nodes with one name within 15 m now
  merge, unless a house number, phone, website, register id or floor tells
  them apart, or they were added together. 28 such pairs in Westminster
  (Byron, Gymkhana); none in Southend.
- **The crawl** now covers all 47 areas, 60 minutes per area per run.
- **London named cases:** the TA-KO search and the Kingsland Road pair are
  now real checks in Hackney.

**Open questions for you:**
- **Positions:** about an hour on the pairs over 25 m, in each build's
  `reports.zip` (`<area>/positions-review.csv`).
- **Answer-key entries:** the wrong links left (Pebbles One, Pavillion
  Kiosk) have OSM's register id on a far or differently named feature.
  They may be the answer key's errors.
- Where the review dump came from (D4), and a private home for `ta-v2`.
- Whether to commit the app changes: the test-manifest switch in both
  apps, Sailfish's redirect and badge fixes.
- The Halfway House trio specimen's details.
- Later: the swap of `builder` into `main` (D9), which turns on schedules.

**Not done from step 0:** archiving the 6.7 GB Fresh folder to external
storage.

**Standing rules:** no crawling and no large or multi-source data pulls on
the user's computer; fetching runs on GitHub Actions (D1). Free services
only (D11).
