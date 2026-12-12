# Status

12 December 2026. This file is overwritten, never appended.

**Live:**
- **Phones:** they still read the Fresh preview from mid-October; Android
  also reads OG's `pois-2026-Q4`.
- **New builder:** build 38 is on the test manifest
  (`https://github.com/kvaak-kvaak/indiemaps/releases/download/test-manifest/manifest.json`):
  55 areas. Only the test settings in both apps read it, and those app
  changes are uncommitted.
- **Fresh** stays up until you have compared it with the new builder on a
  map of Southend.

**Build 38 (12 Dec, commit da66415): all 55 areas published.**

| | Areas | Places | Pinned | Search only | Answer key found / wrong |
|---|---|---|---|---|---|
| Great Britain | 47 | 215,126 | 131,305 | 82,417 | 43,216 / 1,378 |
| Outside Britain | 8 | 206,202 | 113,225 | 91,426 | no key yet |

- **Southend:** answer key 267 found, 2 wrong; the specimens that can be
  checked yet pass (11), 3 wait for later steps.
- **Outside Britain:** Helsinki, Espoo, Vantaa, Stockholm, Oslo, Brussels,
  Paris and Dublin, from OSM boundaries (`tools/areas.py`). They have OSM,
  AllThePlaces and Overture only; the food register, Companies House and
  OS names are British. Paris alone is 89,654 places.
- **Helsinki against Fresh's pack:** 10,001 of Fresh's 11,102 map places
  are in the new packs (with Espoo and Vantaa). 600 of the rest are
  city-bike stations. 2,264 are search-only here; 1,381 of those have a
  website for the crawl. Details in `docs/FINLAND.md`.
- **The crawl of the eight cities** started after build 38 (a third of each
  city's sites, D20).

**What decides a pin:**
- **Fresh's rules, carried over:** your Fresh review decisions; Meta
  listings above 0.99 (D12); OSM touched in the last 6 months (D13); an
  active company registered at the place's own premises (D15).
- **Static places** (stations, schools, parks, sights, toilets, worship
  and the like) pin from OSM alone, however old the edit (D21).
- **Own website:** counts only when a page shows the place's own address.
  A closure notice (English, Finnish, Swedish, Norwegian, French, Dutch) or
  a parked domain keeps the place off the map.
- **Dropped:** Overture rows from Foursquare and AllThePlaces, and
  Microsoft rows in the UK except parcel points and post offices (D12).
  BrightQuery counts for nothing (D14).

**Running by itself (D18-D20):**
- Weekly build on Mondays; a push to `main` that changes the builder also
  builds. A failing source gets three tries, then its last good copy up to
  35 days old (D19).
- Monthly crawl on the 1st: a third of each area's sites, never-reached
  first; a site that refused us is left alone 90 days; four areas at once;
  an area stops when more than 30 of its last 100 sites refuse (D20).
- Problems open a GitHub issue labelled `automation`. None is open.

**Changed on 12 Dec:**
- D19, D20, D21 (above). The publish step no longer fails when GitHub
  refuses a release on the built commit.
- Prepare cuts one OSM box per area and deletes each national extract
  after cutting; AllThePlaces is read once for all countries.
- Outside Britain: addresses read in the country's order ("Myllypurontie
  1"); same-address links need a contained name; local words like
  "ravintola" and "oy" are ignored in names. Britain's results are
  unchanged.
- Finland's raw chain harvests (980 files) are a draft release in the
  private Fresh repo, `finland-raw-harvests-2026-10`.

**Next:**
- The Finland port (`docs/FINLAND.md`): Fresh's chain and official sources
  (S-Etukortti, Raflaamo, store locators), then PRH and the Service Map.
- Swedish and Norwegian chains from Fresh's `ci/europe-chain-probes.json`.
- Street and postcode search outside Britain (OS names cover Britain only).

**Open questions for you:**
- **City bikes:** City Bikes and Donkey Republic stations (714 in Fresh's
  Helsinki) are left out as not venues. Keep them out, or show them as
  static places?
- **Parking and EV chargers:** wait for a category checklist with driving
  guidance (ROADMAP).
- **Positions:** the pairs over 25 m are in each build's `reports.zip`
  (`<area>/positions-review.csv`).
- Whether to commit the app changes (test-manifest switch, Sailfish
  redirect and badge fixes, names search) and delete the remote `builder`
  branch.
- The Halfway House trio specimen's details; where the review dump came
  from (D4); a private home for `ta-v2`.

**Not done from step 0:** archiving the 6.7 GB Fresh folder (waits for
the Southend comparison).

**Standing rules:** no crawling and no large or multi-source data pulls on
the user's computer; fetching runs on GitHub Actions (D1). Free services
only (D11).
