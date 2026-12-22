# Status

13 December 2026. This file is overwritten, never appended.

**Live:**
- **Phones:** they still read the Fresh preview from mid-October; Android
  also reads OG's `pois-2026-Q4`.
- **New builder:** builds 38 (all 55 areas) and 39 (the eight cities
  again, with their first crawl) are on the test manifest
  (`https://github.com/kvaak-kvaak/indiemaps/releases/download/test-manifest/manifest.json`).
  Only the test settings in both apps read it, and those app changes are
  uncommitted.
- **Fresh** stays up until you have compared it with the new builder on a
  map of Southend.

**Builds 38 and 39 (12-13 Dec): all published.**

| | Areas | Places | Pinned | Search only | Answer key found / wrong |
|---|---|---|---|---|---|
| Great Britain (build 38) | 47 | 215,126 | 131,305 | 82,417 | 43,216 / 1,378 |
| Outside Britain (build 39) | 8 | 206,201 | 114,877 | 89,775 | no key yet |

- **Southend:** answer key 267 found, 2 wrong; the specimens that can be
  checked yet pass (11), 3 wait for later steps.
- **Outside Britain:** Helsinki, Espoo, Vantaa, Stockholm, Oslo, Brussels,
  Paris and Dublin, from OSM boundaries (`tools/areas.py`), with OSM,
  AllThePlaces and Overture. The food register, Companies House and OS
  names are British.
- **First crawl of the eight cities (13 Dec):** a third of each city's
  sites (Paris ran out of time at 10,830 of 12,600), refusals 2-5%, the
  brake never needed. Pinned 113,225 → 114,877: Paris +748, Helsinki +344,
  Stockholm +196, Dublin +187, Vantaa +96, Espoo +89. Oslo (-3) and
  Brussels (-5) gained nothing because the address check missed their
  pages (fixed, 995024a; it takes effect at their next crawl).
- **Helsinki against Fresh's pack:** 9,962 of Fresh's 11,102 map places
  are in the new packs (with Espoo and Vantaa); 600 of the rest are
  city-bike stations. Fresh-pinned places that are search-only here:
  2,264 → 1,891 after the first crawl. Details in `docs/FINLAND.md`.

**What decides a pin:**
- **Fresh's rules, carried over:** your Fresh review decisions; Meta
  listings above 0.99 (D12); OSM touched in the last 6 months (D13); an
  active company registered at the place's own premises (D15).
- **Static places** (stations, schools, parks, sights, toilets, worship
  and the like) pin from OSM alone, however old the edit (D21).
- **Own website:** counts only when a page shows the place's own address.
  A closure notice (English, Finnish, Swedish, Norwegian, French, Dutch), a
  dead site or a parked domain keeps the place off the map.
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

**Changed on 13 Dec:**
- The crawl reads the street from one-line addresses and accepts 4-digit
  postcodes (Norway, Belgium) next to one of the area's place names
  (995024a).
- Finland's chain lists (S-Etukortti, Raflaamo, Restel, nine store
  locators, five restaurant chains) are the builder's `chain` source (D22),
  read from the public release `chains-fi-2026-10-14` (Fresh's archive
  without its review folder). Helsinki offline: 435 rows link to existing
  places, 75 new places, pinned 11,750 → 11,802; Southend unchanged.
- Address keys join street words where the street comes first ("Antti
  Korpin tie" = "Antti Korpintie").
- Helsinki's Service Map (D23) and France's Alim'confiance inspections
  (D24) are evidence sources in the food register's role; Paris gets
  French street abbreviations. First runs on Actions (14 Dec, build
  49173351310): the Service Map gave Helsinki 1,546 venues, 1,338 linked
  to places, pinned 12,153 -> 12,396 (Espoo +11, Vantaa +2: the map
  lists few venues there). Alim'confiance gave Paris 5,220 inspected
  premises, 3,268 linked, 205 Overture listings confirmed, pinned
  51,918 -> 52,408. The chain lists' first Actions run (49172391256):
  Helsinki +58, Espoo +24, Vantaa +17 pinned.
- Ireland's company register (D25) first ran in the build of 21 Dec.
- The weekly build of 14 Dec published nothing: the map downloads ran
  past prepare's 2 hours (Belgium 55 minutes) and no alert was opened.
  Since 22 Dec three extracts download at once, the rest go to a second
  runner, and a timed-out job opens the alert.
- The build of 21 Dec took in AllThePlaces' bike-share feeds as city-bike
  stations (D26): 18,186 in Paris, mostly scooter parking zones, and
  about 10,000 swallowed venues named after the same street. Fixed 22 Dec
  (stations from OSM only, linked only with stations); a full rebuild
  was queued the same day. Areas whose search records fall more than 10%
  (Paris 15%, Brussels likely more) are held back by the guard until the
  user accepts them.
- The crawl gets 90 minutes a run (was 60), so Paris finishes its third.

**Next:**
- Finland: the Service Map (Helsinki's register of private restaurants,
  cafés and pubs, CC BY 4.0), then PRH; the chain fetchers on Actions.
- Swedish and Norwegian chains from Fresh's `ci/europe-chain-probes.json`.
- Street and postcode search outside Britain (OS names cover Britain only).
- Ireland: the CRO register (CC BY 4.0, daily CSV, 831,517 companies,
  Eircodes on recent ones) for D15's rule. Belgium's KBO needs a free
  account; Norway's Smilefjes is unpublished; AFSCA's page didn't load.
- Finland: PRH, the chain fetchers on Actions, Fresh's reviewed matches.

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
