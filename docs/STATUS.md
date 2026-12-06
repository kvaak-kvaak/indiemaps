# Status

6 December 2026. This file is overwritten, never appended.

**Live:**
- **Phones:** they still read the Fresh preview from mid-October; Android
  also reads OG's `pois-2026-Q4`.
- **New builder:** the latest Southend build is on the test manifest
  (`https://github.com/kvaak-kvaak/indiemaps/releases/download/test-manifest/manifest.json`),
  which only the test settings in both apps read. Those app changes are
  uncommitted. The Sailfish badge fix of 5 Dec is in the RPM.

**Step 1 (Southend, by 13 Dec), build 15:**

| Check | Result | Target |
|---|---|---|
| Answer key | 271 of 285 found (95.1%), 2 wrong | 92%, about 1 wrong in 140 |
| Named cases | all 8 active cases pass | all pass |
| Presence labels (104 venues you confirmed) | 93 open, 4 unknown, 7 missing | — |

*Places:* 4,616 in the region.

| Status | Places |
|---|---|
| Open | 2,820 |
| Unknown (search only) | 1,777 |
| Closed | 19 |

933 places have opening hours.

*Sources:*

| Source | Rows | Date | Note |
|---|---|---|---|
| OSM | 1534 | 5 Dec | Geofabrik answered this time |
| AllThePlaces | 574 | run 28 Nov | |
| Overture | 14720 | 2026-11-18.0 | |
| Register | 2650 | 5 Dec | |
| Website crawl | 2598 sites | 6 Dec | |

**Done since 5 Dec:**
- **Overture categories:** pattern rules. About 1,100 places that had
  been held as "not a venue" are back; the eleven confirmed venues among
  them include British, African and seafood restaurants and a brewery.
  Tags are now derived at build time.
- **Merging:**
  - a second Overture listing of the same venue attaches instead of
    becoming a place;
  - the same brand on the same spot links, but only for the same kind of
    business (no more Co-op food joined to Co-op Funeralcare).
- **Website crawler, first pass:** OG's site-hours spider, run on
  Actions only.
  - It visits 2,598 sites; 63% fetch, 20% are dead domains, 22% give
    hours.
  - It also finds menu links (540) and social profiles (965).
  - Results live in the release `crawl-southend`, and the build reads
    them as the `site` source.
- **OSM fallback order:** Geofabrik, then Overpass (each feature's centre
  and tags), then the newer of the last Overpass answer and the last
  extract. Build 13 got 6 Dec data from Overpass. Build 14 fell back,
  because two Overpass servers had a database outage and overpass-api.de
  refuses the runners. Build 15 got through to Geofabrik.

**Open questions for you:**
- **Website weight:** 961 places are on the map only because Overture
  lists them and their own site is live and names them (weight 0.45,
  provisional). `research/evidence/website-open-sample-2026-12-06.csv`
  has 40 of them with a `verdict` column, about 15 minutes. The share
  that are really open decides the weight.
- **Positions:** about an hour on the 364 pairs over 25 m, in the build
  release's `positions-review.csv`.
- **Answer-key entries:** the wrong links left (Pebbles One, Pavillion
  Kiosk, and in some builds the RNLI Shop) all have OSM's register id on
  a far or differently named feature. They may be the answer key's
  errors.
- Where the review dump came from (D4), and a private home for `ta-v2`.
- Whether to commit the app changes: the test-manifest switch in both
  apps, Sailfish's redirect and badge fixes.
- The Halfway House trio specimen's details.
- Later: the swap of `builder` into `main` (D9), which turns on schedules.

**Not done from step 0:** archiving the 6.7 GB Fresh folder to external
storage.

**Standing rule:** no crawling and no large or multi-source data pulls on
the user's computer. Fetching runs on GitHub Actions.
