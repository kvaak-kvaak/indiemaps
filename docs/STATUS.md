# Status

5 December 2026. This file is overwritten, never appended.

**Live:**
- **Phones:** they still read the Fresh preview from mid-October; Android
  also reads OG's `pois-2026-Q4`.
- **New builder:** Southend build 7 is on the test manifest
  (`https://github.com/kvaak-kvaak/indiemaps/releases/download/test-manifest/manifest.json`),
  which only the test settings in both apps read. Those app changes are
  uncommitted.

**Step 1 (Southend, by 13 Dec), build 7:**

*Inputs:*

| Source | Rows | Date | Note |
|---|---|---|---|
| OSM | 1534 | 4 Dec | Geofabrik refused the runner; cached extract used. An Overpass fallback is next |
| AllThePlaces | 574 | run 28 Nov | |
| Overture | 14720 | 2026-11-18.0 | |
| Register | 2650 | 5 Dec | |

*Places:* 3511 in the region.

| Status | Places |
|---|---|
| Open | 1796 |
| Unknown | 1696 |
| Closed | 19 |

- Of those, 1513 are Overture-only places.
- Held back from the places file:
  - Overture rows below the 0.77 gate: 5463;
  - Overture-only rows without a venue category: 5758.

*Checks:*
- Answer key: 271 of 285 register links found (95.1%), 2 wrong. Target:
  92% with about 1 wrong in 140.
- Named cases: all 8 active cases pass.

*Positions:* Overture against OSM has a median of 11.7 m and a 90th
percentile of 60 m; ATP has 13.7 m and 79 m. 364 pairs are over 25 m;
they're in the release's `positions-review.csv`, waiting for your
reading.

**Fixed today:**
- **Publishing:** a build with a failed source no longer publishes. Build
  4 did, with only OSM and the register.
- **Downloads:** the OSM fallback to a cached extract; curl over IPv4.
- **Overture:** the DuckDB lambda syntax.
- **Merging:**
  - duplicates and the venue gate;
  - corroboration by the register;
  - postcode sectors;
  - same brand at the same address;
  - number-range addresses.

**Decided:** D10, our own builder in Almanac's shape, no fork.

**Waiting on you:**
- Where the review dump came from (D4), and where `ta-v2` may live
  privately for Actions.
- About an hour to read the position sample.
- Whether to commit the two app changes (the test-manifest switch, and
  Sailfish's redirect fix).
- The details of the Halfway House trio specimen.
- Later: the swap of `builder` into `main` (D9).

**Not done from step 0:** archiving the 6.7 GB Fresh folder to external
storage.

**Standing rule:** no crawling and no large or multi-source data pulls on
the user's computer. Fetching runs on GitHub Actions.
