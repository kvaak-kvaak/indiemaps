# Status

8 December 2026. This file is overwritten, never appended.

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
- **Build 25 (7 Dec): all 47 areas published.** The test manifest lists
  all 47.
  - **Places:** 207,303, of which 109,782 are pinned and 96,091 are search
    only.
  - **Answer key:** 91.3% found (target 92%), 1 wrong in 31 (target about
    1 in 140). Southend alone meets its targets.
  - **Wrong links in London:** about half are the key's own errors: OSM's
    register id sits on the venue that replaced the one the register
    lists (Lucky Cat on Maze). The report now gives each wrong link a
    cause: key, duplicate or matcher.
  - **Hackney:** the TA-KO search and Kingsland Road cases pass.
- **Crawl run 5:** all 47 areas in 1 h 51 min. Westminster has 1,292
  sites left for the next run. Build 25 ran alongside it, so it didn't
  use this crawl yet.
- **Matcher fixes since build 25 (8 Dec):**
  - stations, air terminals, malls and markets link only to equal names
    ("Gail's Liverpool Street Station" had become the station);
  - a far equal name no longer beats a near match, unless only a weaker
    rule matched near and the far one has the same postcode.
  - Offline: Westminster 5 fewer wrong and 5 more found, Tower Hamlets 2
    fewer wrong, Basildon and Southend's key unchanged. Southend gains two
    right links: "Scent" at 96 Leigh Road and St Margaret's church.
- **Build 26 (8 Dec), all 47 published, the first with the crawl:**
  - **Places:** 118,071 pinned (+8,289) and 87,976 search only. The new
    pins are mostly websites showing the place's own address.
  - **Answer key:** 91.3% found; 1,411 wrong (1,451 before).
    - By cause: 673 the key's own, 278 duplicates, 460 matcher.
    - Without the key's own errors: 1 wrong in 60.
  - **Geofabrik** refused prepare again; the second runner got the
    extracts in 2 minutes.
- **Build 27 (8 Dec):** among equally strong links, the place named
  exactly as the register entry comes first ("Asda" to the Asda store, not
  Asda Café).
  - All areas: 43,099 found (+72), 1,360 wrong (−51).
  - Duplicates 239, matcher 445, the key's own 676.
  - Without the key's own errors: 1 wrong in 65.
- **TA-KO:** its card is a Hackney named case now: pinned, with hours and
  the menu link from its own website. Hackney's three cases pass.
- **Street and postcode search (D17, agreed 8 Dec):** OS Open Names roads
  and settlements and Code-Point Open postcodes, in a `names` table of
  their own in each area's search database.
  - **Builder:** prepare downloads both files once per OS release (about
    120 MB); each area keeps the names inside its boundary. Named cases:
    Hamlet Court Road, SS0 7LP and Leigh-on-Sea in Southend; Stoke
    Newington High Street and N16 7PL in Hackney.
  - **Apps (uncommitted):** Android and Sailfish search the new table and
    show a hit as a map move, after the venues. Older search files have
    no such table, and the apps carry on without it.
  - **Build 29 (8 Dec):** all 47 areas published with names: 85,331
    streets, 227,815 postcodes and 1,600 towns, villages and suburbs
    (Open Names 2026-10, Code-Point Open 2026-11). All five name cases
    pass. Both apps compile with the change.
- **D16:** OSM's mapping alone pins a station. All 8 Southend stations
  and the central London tube stations were search only.
- **Earlier on 7 Dec:**
  - Westminster's build went from 61 minutes to 4, with byte-identical
    output.
  - Geofabrik extracts are fetched once and shared; a second runner
    retries.
  - Publishing uploads one file at a time.
  - OSM's own duplicate nodes merge (Byron, Gymkhana).

**Open questions for you:**
- **D16:** stations now pin on OSM's mapping alone. Overrule it if you
  disagree.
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
