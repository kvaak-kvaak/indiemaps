# IndieMaps roadmap

5 December 2026, revised the same day. Region order set by the user
(decision D8): Southend → Greater London and Essex → South-east England →
Helsinki → rest of Finland and the UK → Europe.

**The dates are tight but realistic.** Fresh built Southend in a few days.
The sources, matching rules, review cut and badges are now known, and the
first regions reuse Fresh's app file format, so today's apps work without
changes.

## At a glance

| Target | Step | Done when |
|---|---|---|
| Mon 7 Dec | **0. Rescue, freeze, new repo** | Unversioned code is in git; OG's and Fresh's schedules are paused; the builder repo is on GitHub with `test.yml` |
| Sun 13 Dec | **1. Southend** | Southend from the new builder loads on both phones from the test manifest; specimens pass; the answer key scores at least the study's 92% found, with about 1 wrong match in 140 |
| Sun 20 Dec | **2. Greater London and Essex** | The 32 London boroughs, the City, Essex's 12 districts and Thurrock, built as one job per area; the TA-KO card opens with its menu link |
| Sun 3 Jan | **3. South-east England** | Kent, Surrey, Sussex, Hampshire (including Portsmouth), Berkshire, Buckinghamshire, Oxfordshire, Isle of Wight. **The full Southsea → TA-KO trip works.** |
| Sun 10 Jan | **4. Helsinki**, then **the apps switch** | Finnish sources are in and OG's 238 duplicate pairs are gone. The new manifest now covers everything today's preview does, so both apps move to it. |
| Sun 31 Jan | **5. Rest of Finland and the UK** | Scotland (FHIS), Wales, Northern Ireland, the rest of England, the other Finnish cities. OG and Fresh are retired. |
| From February | **6. Europe** | One country at a time, each after its address and register licences are checked |

**Running unattended is proved during the build-out, not after it.** The
build runs weekly from the first Southend publish (13 Dec). The gate is
four green weekly cycles in a row with no manual step, plus one source
deliberately broken and correctly held back. Counting from 13 Dec, that
can be met by 10 January, in time for the app switch.

## Status on 5 December

Checked on GitHub as `kvaak-kvaak` (now the active `gh` account, with
repo and workflow access).

**What the apps read** (all built in or picked from a fixed list, so
pointing them at a new manifest needs an app update):
- **Sailfish:** `indiemaps-alt-preview` `main` (Southend rev 3, Helsinki
  rev 2, **last published 14 October**), or the 16 November Southend
  West/East trial branch, chosen in Settings.
- **Android v14:** the 15 October preview tag
  (`cities-search-2026-10-15-v1`), plus OG's release `pois-2026-Q4`
  (separate Helsinki inventory) and `pois-2026-Q3` (pack base).
  Pausing OG doesn't remove those releases.

Nothing built since mid-October has reached the phones, apart from the
Sailfish trial branch.

| Repo | Schedules | Recent activity | Next scheduled event |
|---|---|---|---|
| `indiemaps` (OG, public) | `build-packs` quarterly (`0 0 1 */3 *`) | Last run 14 Oct, by hand, succeeded. Releases `pois-2026-Q4` (101 assets) and Q3. | **1 Jan 2027, 00:00 UTC.** It rebuilds the packs (without the website spider) and **publishes a public release automatically**, even on a partial build, including review percentages and counts. **Paused 5 Dec.** |
| `indiemaps-alt` (Fresh, private) | Europe build controller, daily · chain discovery, monthly · French inspection evidence, weekly · UK ATP vintage check, quarterly | The daily controller only plans (about 12 s; its build job is skipped, so there's no work queued). French evidence and chain discovery ran on 1 Dec. **"Tours inspection matching review" failed on 1 Dec.** The UK ATP check's last run (by hand, 17 Nov) failed. | None: all four schedules paused 5 Dec |
| `indiemaps-alt-preview` (public) | None | Last commit 14 Oct (Helsinki and Southend search indexes) | — |
| `indiemaps-fresh-packs` (private) | None | Draft release `rc-2026-10-10` | — |
| `addresstiles` (`indiemaps-addresses`, public) | Southend address tiles, monthly (1st, 04:23 UTC) | Succeeded 1 Dec; each release has 202 assets | 1 Jan; keeps running |
| `harbour-kartat` (private) | None. The old Sailfish SDK CI's last runs (August and September) all failed, and it's gone. | `main` and `private/trainiac` (build 60) pushed 5 Dec. The badge change is uncommitted on `private/trainiac`. | — |

Actions use on the private Fresh repo is small: 86 runs in the last
month, and a sample of 40 of them took about 40 minutes in total. Exact billing needs the `user` scope on `gh`,
and it doesn't matter for the plan.

## What happens to the automation

### Step 0: the old schedules are paused (done 5 Dec)

- **OG:** `build-packs` (the 1 January release).
- **Fresh:** the daily Europe controller, French inspection evidence,
  chain discovery and the UK ATP check.
- **Kept running:** the address builder, which stays in its own repo.
- **Nothing is deleted.** Any workflow can still be run by hand.
- **The phones keep the 14 October preview** until step 4.

### Steps 1–4: the new builder runs beside it, publishing to a test manifest

Five workflows in one public repo. All data goes in release assets and the
Actions cache, never in git. Every fetch runs on GitHub's runners (D1).

| Workflow | When | What it does | Output |
|---|---|---|---|
| `test.yml` | Every push and pull request | Unit tests, adapters on fixture files, specimens, the answer-key test | Pass or fail |
| `acquire.yml` | Weekly; sources unchanged upstream are skipped | One job per source: OSM (Geofabrik extracts), Overture by bounding box, ATP, FSA/FHIS registers, Servicemap and PRH (from step 4), Foursquare open places, Name Suggestion Index, Wikidata. **The website crawler visits a quarter of the sites each week**, so every site is checked monthly. | Dated snapshots with hashes. A failed or shrunken source keeps last good snapshot. |
| `build.yml` | Weekly after `acquire`, and by hand. Overture changes monthly; OSM, ATP and registers weekly. | One job per area: normalize → match (D3) → evidence → enrich (review dump only fills gaps, D6; badges, D7) → filter → package | A candidate release and a report |
| `publish.yml` | Automatically after `build` | Gates: schema, IDs, hashes, size, drift guard, specimens, answer key. **Pass:** the manifest moves to the new release in one step. **Fail:** the release is held and the manifest stays put. | Updated manifest, or a held build with a report |
| `research.yml` | By hand only | One `research/` script with a time limit | Expiring results |

**When something breaks:**
- A source fails, or shrinks by more than half: it keeps its last snapshot,
  and the release notes say so.
- An area fails twice: it keeps its previous data, labelled with its date.
- A gate fails: nothing reaches the phones, and GitHub emails you.
- In a normal week you do nothing.

**App files:** for steps 1–4 the builder publishes each area in Fresh's
current format (Vela-style `regions[]`, PMTiles layer `places`, details and
search databases). That way the apps need only a new manifest URL, which is one small
update per app (step 1 for the test manifest). The country-wide search index and details file (PLAN 5.10)
replace these per-area files once the Kartat reader exists, during step 5.

### Step 4: the apps switch

Both apps move to the new manifest once Helsinki is in, so no area is
lost compared with today. Then:
- **Frozen:** OG's releases (still downloadable) and the Fresh preview.
- **Archived:** `indiemaps-alt` and `indiemaps-fresh-packs`, at step 5.

## Step detail

### 0. Rescue, freeze, new repo: done 5 Dec

- **Rescued to `rescue/2026-12` branches:**
  - in `indiemaps-alt` (private): its 40 uncommitted files; 67 code,
    test and doc files from the Fresh folder that the repo lacked (under
    `fresh-folder/`); Android Kartat v14 (under `android-v14/`), first as
    it was on 15 Oct, then the badge change on top;
  - in `indiemaps` (public): OG's drift guard and pack watcher (5 changed
    files, 3 new). Its `package-lock.json` and 670 MB of untracked data
    and build output were left out of git.
- **OG tagged** `og-final` (097b44d).
- **Kartat pushed:** `main` and `private/trainiac`. The Sailfish badge
  change is still uncommitted.
- **Paused** (disabled; re-enable one with `gh workflow enable`): OG's
  `build-packs.yml`; Fresh's `europe-build.yml`,
  `europe-chain-discovery.yml`, `fr-inspection-pilot.yml` and
  `uk-atp-vintage.yml`. The address builder runs on.
- **Builder** on `main` of `kvaak-kvaak/indiemaps` since 9 Dec, with
  `test.yml` (D9).
- **Not done:** archiving the 6.7 GB Fresh folder.

### 1. Southend (by 13 Dec)

- **Adapters:** OSM, Overture, ATP and FSA, ported from what worked in OG
  and Fresh. Matcher v3 from `research/name-matching/`. The evidence
  model.
- **Enrichment:** the review cut (`ta-v2`) as gap-fill, plus badges; the
  website crawler, first pass.
- **Pin order:** the position measurement (PLAN 5.3), with your reading of
  the pairs more than 25 m apart. About an hour.
- **Fork or own:** decided here, from how much Almanac's base layer saves.

**Progress on 5 Dec** (build 7, `build-southend-7`, on the test manifest):

| Done-when | State |
|---|---|
| Loads on both phones from the test manifest | Published; manifest and files check out. Not yet tried on a phone; both app changes are uncommitted |
| Specimens pass | All 8 active cases pass; 3 pending (step 2 or details needed) |
| Answer key ≥ 92% found, about 1 wrong in 140 | 271 of 285 found (95.1%), 2 wrong (about 1 in 137) |

- Done: the four adapters, matcher v3 with fixes, the evidence model, hand
  decisions, packaging, the publish gate, D10 (own builder).
- Open: review gap-fill and badges (`ta-v2` needs a private home), your
  position reading (364 pairs in the build's `positions-review.csv`) and
  the 40-place website sample.

**6 Dec** (build 14):
- Answer key: 271 of 285, 2 wrong. Presence labels: 93 of 104 open.
- The crawler's first pass ran on Actions (2,598 sites, 22% with hours).
  The `site` source and the OSM fallback order are in.
- 4,616 places: 2,820 open, 933 with hours.

### 2. Greater London and Essex (by 20 Dec)

- One build job per borough or district. The halo rule gives each place
  exactly one area.
- **FSA:** 33 London authorities, Essex's 12 districts and Thurrock, and the answer key per
  area.
- **Search:** OS Open Names streets and Code-Point postcodes go into the
  per-area search database, in a table of their own (D17), plus towns
  and suburbs.
- **TA-KO specimen:** the alias, the card and the menu link from the
  crawler.

### 3. South-east England (by 3 Jan)

- Same machinery, more areas. Portsmouth makes the Southsea → TA-KO test
  complete: search, card, menu, Transitous route.
- **Watch:** release asset counts per release (split releases by county
  if needed) and Actions cache size.

### 4. Helsinki and the switch (by 10 Jan)

- **Sources:** Servicemap, PRH, the existing FI chain snapshots and FI ATP
  spiders.
- **Language:** Finnish and Swedish names and day names; the Finnish
  matching word lists.
- **Duplicates:** the 60 m same-name rule.
- **Gates:**
  - Helsinki specimens;
  - 4 green weekly cycles in a row;
  - one broken source held back.

  Then both apps point at the new manifest.

### 5. Rest of Finland and the UK (by 31 Jan)

- **UK:** Scotland (FHIS ratings and its own schema), Wales, Northern
  Ireland, the rest of England.
- **Finland:** the other cities.
- **Kartat:** the country-wide search-index and details reader, then the
  switch to those files.
- **Retire:** OG and Fresh.

### 6. Europe (from February)

- One country adapter at a time: OSM, Overture and ATP come free; national
  registers and address data only after their licences are checked.
- The address builder grows alongside.

## Parallel tracks

| Track | Next |
|---|---|
| **Kartat** | Badges done (uncommitted). Next: manifest URL switch (step 4), country-wide search and details reader (step 5), "Still here?" and thumbs-up via Mangrove (step 5 onward) |
| **Addresses** | Beyond Southend: London, Essex and the South East next, in the same order (PLAN 5.9) |
| **Driving and multimodal** (later) | A category checklist in both apps, car parks off by default. Then car parks (named, not single spaces) go into the packs as static places (D21). EV chargers stay on the normal evidence rules: private networks come and go |
| **Sources** | Michelin from OSM and Wikidata, Wikivoyage, Foursquare open places, Name Suggestion Index brand aliases (`research/reviews/SOURCES.md`) |

## What I need from you

1. **Where the review dump came from:** the listing and its public-domain
   statement, for D4.
2. **About an hour in step 1** to read the position sample.

## Risks to the dates

- **London's size:** about 10 times Southend. Mitigated by one job per
  borough; GitHub's limits are not the constraint.
- **The holidays** fall inside step 3.
- **ATP spiders break upstream:** handled by fallback snapshots. Never
  block on 100% ATP.
- **Sites block GitHub's runners:** that site keeps its last data. No
  retries from other IPs.
- **Kartat's country-wide reader slips:** the per-area format keeps
  working meanwhile, so it doesn't hold up the switch.
