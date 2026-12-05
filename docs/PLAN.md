# IndieMaps: plan for one structured builder

4 December 2026. Proposal for approval. Producing it changed, committed and
dispatched nothing in the existing projects. It lives in the new working
folder `~/Documents/indiemaps-builder`. The old folders and repos stay as
they are, as the record of past work for checks.

**Standing rule: no crawling and no large or multi-source data pulls on the
user's computer.** Home IPs get flagged for bot behaviour. Every fetch of
OSM, Overture, ATP, registers, address data or websites runs on GitHub
Actions runners. Local work is code, tests, and analysis of files already
on disk.

## Summary

- Stop extending the three builders. Build one new pipeline, using Vela
  Almanac's structure as the template, and carry over what OG and Fresh
  learned as tests and data, not as code paths.
- Layer 1 is places with dated evidence (Almanac's model). Layer 2 is our
  enrichment. Layer 3 is our map filters and the app files. Layers 2 and 3
  are what we have that Almanac doesn't.
- Every place is stored with OpenStreetMap tags and published under ODbL.
  The apps get a Vela-style `regions[]` manifest and PMTiles as today. Search
  and place details become country-wide static files that the app reads in
  small pieces, so a place 100 km away can be found and opened without a
  search server and without Photon (section 5.10).
- Five workflows at most, on a public repo. All data goes in release assets,
  none in git.
- First, make sure nothing is lost (Phase 0). Then build Southend end to end
  on Almanac's structure and compare it with Fresh and OG before committing
  to forking Almanac or writing our own.
- Addresses are a separate product in `indiemaps-addresses`, built country
  by country. The POI builder reads them as an input: for offline search,
  and to check pin positions. In Southend they reach too few venues to
  anchor pins, so duplicates and drift are fixed in the venue matcher
  (section 5.9).

## 1. Where things stand

### What exists

| Project | Local folder | GitHub repo | Last change |
|---|---|---|---|
| OG POI builder | `~/Documents/indiemaps` | `kvaak-kvaak/indiemaps` (public) | 28 Nov |
| ↳ old clone | `~/Documents/mapsmaps` | same | 14 Sep |
| ↳ worktree, branch `exp/position-logic` | `~/Documents/indiemaps-exp` | same | 22 Sep |
| ↳ stale copy of Fresh | `~/Documents/indiemaps/indiemaps-fresh-southend/` | none | 4 Oct |
| Fresh working folder | `~/Documents/indiemaps-fresh-southend/indiemaps-v2.1-startup-fix` | none: not in git | 15 Oct |
| ↳ Fresh builder | `…/release-repository-alt` | `kvaak-kvaak/indiemaps-alt` (private) | 17 Nov |
| ↳ older Fresh releases | `…/release-repository` | `kvaak-kvaak/indiemaps-fresh-packs` (private) | 9 Oct |
| ↳ phone test files | none | `kvaak-kvaak/indiemaps-alt-preview` (public) | 17 Nov |
| ↳ newest Android Kartat (v14) | `…/MapApp-v0.11.1` | none: not in git | 15 Oct |
| Address builder | `…/addresstiles-local` | `indiemaps-addresses/addresstiles` (public) | 1 Dec |
| Sailfish Kartat | `~/jollabuilds/harbour-kartat` | `kvaak-kvaak/harbour-kartat` (private; 7 commits not pushed) | 3 Dec |

`gh`'s active account is `kvaak-kvaak` (since 5 Dec), with repo and
workflow access. Git pushes go over SSH as `kvaak-kvaak`.

### What works

- **Fresh Southend phone stream** (17 Nov): renders in both Kartat apps.
- **OG Q4 release** (64 areas, about 270,000 POIs): the widest coverage, but
  no app shows it (next section).
- **Address builder**: the monthly Southend build published on 30 Nov and on
  1 Dec. Of the 15 European audit runs, GitHub shows 8 succeeded and 7
  failed. The handoff says 9 and 6.
- **Tests**: both builders have test suites, and OG's run green today.

### Why OG pins don't show in Kartat

All three of these block it, and any one would be enough:

1. Kartat reads only Vela-style manifests (`regions[]`), and only two URLs:
   Fresh's and Vela's (`src/settings.cpp`). OG never published a manifest in
   that format.
2. OG's tile manifest has `url: null` for its PMTiles file.
3. OG's tiles use layer `poi`. Kartat assumes `places` unless the manifest
   names a `source_layer`.

OG's data is not the problem. It was never published in the app's format.

### Why it got out of control

- **Three builders, two opposite rules.** OG lets registry rows create pins
  at approximate positions; Fresh never does. There are three output
  formats.
- **Nine places to look.** Six GitHub repos, two accounts, and several local
  copies.
- **Code outside git:**
  - Android Kartat v14 (31 Kotlin files) exists only in the Fresh folder.
  - The Fresh folder's own `pipeline/` and `tests/` differ from its repo.
  - `indiemaps-alt` has 29 uncommitted files.
  - OG's source-drift guard is uncommitted.
- **Every experiment became a workflow.** `indiemaps-alt` has 41 workflow
  files, four of them scheduled (one runs daily).
- **National scale before one region worked unattended.** The UK fetch
  reached 2.7M OSM, 4.5M Overture and 1.4M ATP rows. ATP failed its
  completeness check, and no national pack exists.
- **Southend quality depends on hand review.** 14 approval files hold
  decisions that can't carry to other places.
- **Handoffs are long logs.** OG's is 937 lines, and Fresh's README is 47 KB
  of "latest build" entries. Each session has to rebuild the current state
  from them.
- **Flaky sources became special cases.** Overpass 504 storms, ATP spiders
  suspended upstream, a 403 on ATP's history catalog, and s-kaupat 429s.

## 2. The goals, made concrete

1. **OSM-compatible.** Every place carries OSM tags: `amenity`/`shop`/…,
   `name`, `brand:wikidata`, `opening_hours`, `phone`, `website`, `addr:*`,
   `cuisine`, `diet:*`, `wheelchair`. The published database is ODbL with
   attribution for every source. Nothing is pushed back into OSM.
2. **"Poor man's Apple Maps".** The pin is on the right building, the place
   still exists, and the card has hours, phone, website, socials,
   cuisine/diet and Commons photos (loaded in the app). Search works
   offline. Measure this by field coverage and labelled samples, not record
   totals.
3. **Structured and automated.** Monthly cycles run without anyone stepping
   in, and bad builds are held back automatically.
4. **Inside GitHub's limits** (section 5.6).
5. **One manifest URL** serves Sailfish Kartat and Android Kartat.

## 3. What to take from Vela Almanac

`PimpinPumpkin/vela-almanac` builds an open table of US places with dated
evidence of whether each is still open. It comes from the same maintainer as
Vela, whose manifest format Kartat already reads. It builds 51 regions every
month on a public repo with four workflows. Its UK plan is food hygiene
ratings, then Companies House. Its website-hours crawler is on hold, and how
to show unvouched listings is undecided. Those last two are exactly our
enrichment and filters.

Take:

- **Structure.** One fetch job for national files, then one job per region,
  then a publish job. A source that fails or shrinks by more than half keeps
  last month's file, and the release notes say so. OG's uncommitted drift
  guard uses the same 50% rule. A region that fails twice is left out and
  named in the notes.
- **Stable IDs.** Prefixed by the anchoring source: `ovt:` (Overture's GERS
  IDs), `atp:<spider>/<ref>`, `osm:n123`. Add what Almanac lists as a known
  gap: carry the old ID forward when a place's anchor changes. Kartat saves
  places, so IDs have to survive rebuilds.
- **Evidence model.** Each place has open/closed/unknown, the date and source
  that decided it, an `open_score` from 0 to 1, and every evidence record.
  This replaces OG's trust tiers and Fresh's kept/held split with one
  explainable model.
- **Publishing.** GeoParquet per region, a manifest with hashes and credit,
  and a changes file against the last release.
- **Discipline.** A SPEC with measured rules and a table of rejected rules.
  A `review.sh` that prints a fixed sample of matches for a person to read.
  One adapter file per source.

Almanac's measurements also back Fresh's rule that registries only add
evidence. Food inspection lists named kitchens, campus dining halls and
kiosks, not storefronts, so Almanac uses them as evidence only. FHRS is the
same kind of list.

Differences to handle:

- **Positions.** Almanac anchors positions on Overture so it can keep an
  OSM-free core layer. We publish ODbL anyway, so we can prefer the source
  with the most accurate position (5.3).
- **Categories.** Almanac uses Overture's taxonomy. We need OSM tags on
  every row, so we add a mapping table from Overture categories to OSM tags.
- **Code licence.** Almanac's code is AGPL-3.0 and its data ODbL. Forking it
  makes our builder AGPL too. That's fine for a public builder and doesn't
  affect the apps that read the data.
- **US-specific parts we'd drop:** state outlines, county address layers,
  ZIP areas, and about 100 US register adapters.

The maintainer may welcome GB and Finland contributions, since the UK is
already on their roadmap. Whether to ask is your call, and nothing has been
sent.

## 4. Sources: keep, change or drop

| Source | Role | Licence | Verdict |
|---|---|---|---|
| OSM (Geofabrik PBF) | Positions, tags, survey/lifecycle dates | ODbL | **Keep.** PBF only. No Overpass in builds. |
| Overture Places | Places OSM lacks; website, phone, socials | CDLA-Permissive-2.0 | **Keep**, with Fresh's contributor and confidence gates. |
| AllThePlaces | Chain branches with hours and contacts | CC0 | **Keep.** Per-spider ledger, fallback up to 45 days old, gaps disclosed. Never block a release on 100% ATP. |
| FSA FHRS/FHIS | Food places: existence evidence, ratings | OGL | **Keep, evidence only.** |
| NHS pharmacy list (England) | Existence and hours | OGL (check) | **Keep, evidence and hours.** Postcode positions never become pins. |
| Companies House | Weak evidence | Unverified | **Defer.** 469 MB per run, little gain, and its absence proves nothing. |
| postcodes.io | Postcode validation | OGL | **Utility only.** Never a position. |
| Helsinki Servicemap | Municipal places and hours, with coordinates | CC BY 4.0 | **Keep.** Port from OG; Fresh never had it. |
| PRH/YTJ | Company evidence | CC BY 4.0 | **Keep**, low priority. |
| FI chain locators (S-Etukortti, ABC, Raflaamo, Restel, Tokmanni…) | Hours and contacts, match only | Site terms; EU database right | **Keep existing snapshots, write no new scrapers.** Prefer adding these chains as ATP spiders upstream, so ATP maintains them. |
| OG website spider | Hours for independents (Helsinki 1,007) | First-party facts | **Keep**, runs in CI only. Almanac has none: this is our main enrichment. |
| Restaurant review dump (`ta-extract`, `enrichment_data/`; original in `docs/restaurants.parquet`) | Review %, hours, diets, amenities for search | Listed as public domain where it was obtained; original licence unverifiable | **Keep, reduced, lowest trust** (D4, D6, D7): three badges, plus gap-fill only for hours, cuisines, diets and stable amenities; no counts, percentages or dump id. Better sources: `research/reviews/SOURCES.md`. |
| Wikidata / Name Suggestion Index | Brand names, logos, closure dates | CC0 | **Add.** |
| Foursquare closing dates, OSM lifecycle tags | Closure evidence | Apache-2.0 / ODbL | **Add**, as Almanac does (joined by ID only; Almanac measured name-and-position joins as wrong). |
| Wikimedia Commons | Photos | Per file | **Keep** as an app feature. |
| Mangrove | Open reviews | CC BY | **Later.** A possible legitimate review layer, but small. |
| DPD / Relay locators | In-store services | — | **Park** until the core works. |
| Tavily address search | Detecting new occupants | Paid key | **Park.** |
| European registries | Country evidence | Various | **After** the UK and Finland work. |
| OS Code-Point Open | Postcode points (address product) | OGL | **Unchanged.** |

## 5. Target design

### 5.1 Three layers, six stages

```
acquire → normalize → match → evidence/status   (layer 1: places)
        → enrich                                  (layer 2: ours)
        → filter → package → publish              (layer 3: ours)
```

1. **Acquire.** Each source on its own cadence. Each fetch writes an
   immutable snapshot: partitioned Parquet plus `snapshot.json`, which
   records the upstream version, fetch time, sha256, counts, completeness,
   licence, and for ATP the per-spider ledger. A partial fetch never
   replaces the last good snapshot.
2. **Normalize.** One adapter per source, tested on fixture files. Each row
   becomes a source reference, a geometry with a precision class (survey
   point, building centre, address geocode, postcode), OSM tags and a
   source date. The category mapping tables live here, once.
3. **Match.** One matcher: Almanac's measured rules, plus OG's brand
   guards (generic-word exclusion, category veto, exact passes on
   `fhrs:id`, Wikidata and website, same-house-number turnover guard),
   plus Fresh's service and facility rules. Regions build with a halo, and
   each place belongs to exactly one region.
4. **Evidence and status.** Open/closed/unknown, `open_score`, every
   evidence record with its date.
5. **Enrich.** Fill gaps only, with dates: website-spider hours, chain
   snapshots, Servicemap, Wikidata.
6. **Filter and package.**
   - Our map filters as a separate layer computed from status and
     category: shown, search-only, hidden-with-reason, service attached to
     a host, parking off by default.
   - From one canonical GeoParquet per region, build:
     - PMTiles, layer `places`, with Vela's fields
     - details database (`indiemaps-place-details-v1`)
     - search database (`indiemaps-search-v1`)
     - an OSM-format export for OsmAnd and JOSM
7. **Publish.** One immutable release per cycle, then one atomic update of
   the app manifest. A failed region keeps its previous vintage, labelled
   as such.

Gates between stages: schema; IDs consistent across all files; zero
registry-only pins; size budgets; the drift guard; and the specimen suite
(5.4).

### 5.2 Hand decisions as data

The Southend approvals become a `decisions/` dataset. Each decision cites
the source refs it depends on, the evidence, and a reviewer. A decision is
applied only while those refs still exist unchanged; otherwise it is
flagged, never applied blindly. The same set doubles as the evaluation set.

### 5.3 Pin positions: decided by measurement

Fresh uses ATP, then OSM, then Overture. My expectation is that OSM should
come first, because the basemap is OSM and an OSM survey point sits on the
building the user sees. Measure before deciding:

1. Take every Southend place where two sources match and compute the
   distance between them.
2. Read a sample of the pairs more than 25 m apart against imagery and
   your local knowledge.
3. Set the order from that.

Registry and postcode coordinates never place a pin. Registry rows that
match no place stay in an audit file, not in the app.

### 5.4 Knowledge kept as tests, not logs

- **`tests/specimens.yaml`**: named cases from both handoffs with their
  expected outcomes, run on every build:
  - TA-KO alias
  - Nagawa→Gogi turnover
  - Pallavas and Kwik Fit sharing a site
  - Fireaway as a single 376–378 record
  - Beach Hut position
  - Pugzie's merge
  - Pier Railway segments that aren't duplicates
  - Marski and Sokos Torni hotel pins, and Citybox
  - Halfway House trio
  - Photo-Me booths kept separate
  - the Costa/Nisa concession
  - 392 vs 418 Kingsland Road
  - Parmar Dental 5.3 km apart
- **Evaluation sets.** Fresh's 104 Southend presence labels and its 96-case
  quality sample, reported on every build.
- **Matcher tests.** OG's 24-case battery and `rules_uk` tests; Fresh's
  identity and service tests; Almanac's matcher threshold tests.
- **Answer key on every build.** OSM's `fhrs:id` tags score the FSA→OSM
  matcher (Southend: 285 pairs). A drop in recall or accuracy fails the
  gate. Stale ids (15% in Southend) become a fix list for OSM, for people
  to review and apply by hand.

### 5.5 App contract

- **Map (unchanged for the apps):** a Vela-style manifest with `regions[]`
  (`id`, `name`, `url`, `sizeMb`, `bbox` in S,W,N,E order, integer `rev`),
  plus `build_id`, `sha256` and `source_layer: "places"`. Map properties:
  `id`, `name`, `category`/`class`/`icon`. Both Kartat apps already read
  this.
- **Search and details (new, section 5.10):** the manifest gains a
  country-wide `search` index and a country-wide `details` file in place
  of Fresh's per-region search and details databases. Both Kartat apps
  need a reader for these.

### 5.6 GitHub limits

| Limit | Value | How the design stays inside it |
|---|---|---|
| File in git | 100 MB hard cap | No data in git; all data in release assets. The preview repo's habit of committing PMTiles to branches stops. |
| Release asset | under 2 GiB each | Snapshots split by cell. Region packs are 1–5 MB (Southend: PMTiles 0.7 MB, details 0.5 MB). |
| Job length | 6 hours | One job per source fetch and per region, using a matrix. Nothing national runs in a single job. |
| Runner disk | about 14 GB guaranteed | Overture read by bounding box with DuckDB; the GB PBF is 1.9 GB. |
| Actions minutes | Free for standard runners on public repos; 2,000/month on private Free plans | Public repo. |
| Actions cache | 10 GB per repo, evicted after 7 days unused | Date-keyed keys (OG once filled 8.7 GB with per-run duplicates); a weekly job keeps caches warm, as Almanac does. |
| Artifacts | Count toward storage | 3-day retention for intermediate files; releases are the durable store. |

The apps stream PMTiles from release assets by range requests. Kartat
already does this with Vela's 1.1 GB England file.

### 5.7 Five workflows, no more

1. `test.yml`: on push and PR. Unit tests, fixtures, specimens run on
   fixtures.
2. `acquire.yml`: weekly. One job per source; a source skips when its
   upstream hasn't changed.
3. `build.yml`: monthly, on a new snapshot, or by hand. Fetch job, one job
   per region, then a candidate release with a report.
4. `publish.yml`: runs the gates. Updates the app manifest if they pass,
   holds the build if not. A manual override exists.
5. `research.yml`: manual only. Runs any script under `research/` with a
   time cap; its outputs expire. Experiments never get their own workflow.

### 5.8 Three docs, kept current

- `STATUS.md`: overwritten, at most one page. What's live, what's broken,
  the next step.
- `DECISIONS.md`: numbered, one paragraph each, append-only.
- `RUNBOOK.md`: how to run, recover and promote.

Session history goes in commit messages, not in handoff logs.

### 5.9 Addresses: search layer and position check

Measured on 4 Dec 2026, from the Fresh national pilot (run 41902953179) and
the Southend address pilot, offline:

- **OSM coverage.** OSM has 2,797 numbered Southend addresses that have a
  street. 1,589 of them are bounding-box centres of buildings or ways, and
  1,208 are nodes.
- **Venues with an address point.** Of 1,758 kept venues, 1,191 have a
  numbered address, but only 144 (12%) match an OSM address point other
  than the venue's own OSM record.
- **Drift.** Where the match is unambiguous, the median pin-to-point
  distance is 9 m, and 15% of pins are more than 50 m away. Several apparent
  drifts of 3–10 km are the same street name in another town ("High
  Street"), because 38% of OSM addresses carry no postcode.
- **Duplicates.** 26 likely duplicate pairs share a street and number with
  near-identical names: Boots ATP/OSM 85 m apart, Iceland ATP/Overture
  111 m, Udom / Udom Thai Restaurant, Il Pescatore / Il Pescatore
  Restaurant, and so on. Fresh's rule needs an exact distinctive name, so it
  missed these. The venues' own addresses are enough to find them; the
  address database isn't needed.
- **Empty names.** 14 kept places have no name.

What follows from this:

1. **Duplicates.** The matcher gains a same-address rule: same street and
   number, with postcode or town agreeing where known; the name's leading
   words contained in the other name; within 150 m. Services stay attached
   to their host and are never merged.
2. **Drift.** Address points flag pins that sit far from their own address.
   A pin moves to the address point only when the pin came from ATP or
   Overture, the point is a node or a small building, and street and town
   both match. Otherwise the pin keeps its position and gets a flag.
3. **Coverage differs by country.** Finland and much of the EU have official
   open address registers. Under the EU High-Value Datasets rules, address
   data has had to be free since June 2024; check each country's actual
   publication and licence. Great Britain has no open address register.
   There, offline search can reach street and postcode precision with OS
   Open Names and Code-Point Open, and house-number precision only where
   OSM has the number.
4. **Online fallback.** Keep it only for gaps: GB house numbers, non-EU
   Balkans, Moldova. Kartat's existing Stadia client is a keyed alternative
   to the public Photon demo.
5. **Changes in the address builder:**
   - Publish a per-region address-point Parquet file alongside the app
     chunks, so the POI builder can read it.
   - Use a point inside the building instead of the bounding-box centre.
   - Attach the town from area boundaries.
   - Add OS Open Names for GB streets.
   - Change how search chunks are packaged. The Southend pilot uses 195
     files for about 7,000 rows, which won't scale to a country as
     release assets. Pack each region's chunks into one file read by
     range requests, for example PMTiles used as a container.
6. **Where to build.** On Actions only, one country per job: no address or
   OSM pulls on the user's computer (standing rule). Country extracts fit a
   standard runner, and Actions minutes are free on the public address
   repo. Large countries are split by region.

### 5.10 Serving: search, details and offline without a server

The acceptance test is the trip from Southsea, Portsmouth, to TA-KO on
Stoke Newington High Street. Without downloading London first, the user
must be able to:

- find TA-KO by typing "tako", "ta-ko" or "ta ko n16";
- open its card and its menu;
- plan the trip.

**Files per country**, all static, all release assets, all read by range
requests:

| File | Contents | What the app fetches |
|---|---|---|
| Place tiles (PMTiles) | Pins: `id`, `name`, `class`, `rank` | Tiles in view |
| Details | Full cards grouped by zoom-14 map square, packed in one range-readable container | One square per tapped card (a few KB to tens of KB) |
| Search index | Normalized tokens for place names and aliases, streets (OSM + OS Open Names), localities, postcodes (Code-Point Open) and house numbers where known. Split by first three letters; very common prefixes split further. Each row carries name, town, coordinates and rank, enough for the result list | One chunk per query, cached |
| Offline extracts | The same files cut to a city or region | Downloaded whole on request |

**Search** normalizes case, accents, punctuation and spacing in both
directions: "ta-ko", "ta ko" and "tako" are one token. Ranking combines
match quality, rank and distance from the view. A typed town or postcode
district boosts places inside it. Typo tolerance is edit distance within
the fetched chunk, so a typo in the first three letters is not found.
Postcodes come from the bulk files behind postcodes.io (Code-Point Open;
Northern Ireland excluded under its licence), never from the live API.
Search terms never leave the phone; the host only sees which chunk was
fetched.

**Cards** show evidence with dates ("Open: FSA inspection Aug 2026,
website checked Nov 2026"). They carry:

- a menu link: the menu property in the website's structured data, a
  "menu" link or PDF, or OSM `website:menu`. The link only, never the
  menu's content;
- the live website, after a monthly liveness check drops dead domains;
- the FSA hygiene rating;
- Commons photos, and street-level photos where Mapillary or Panoramax
  cover the place.

**Routing** stays with Transitous, plus traini.ac for GB rail boards, as
Kartat does today. It isn't ours to host, and there's no free static
alternative.

**Offline**: a city or region extract plus the whole country's search
index. Places outside the downloaded area can still be found to the
result-list level. Estimated whole-UK download: around 1 GB.

**App work (Kartat, both platforms):**

- a reader for the static search index and details container;
- a "Still here?" button that adds an OSM note or `check_date`. This
  feeds existence evidence back through OSM at no cost.

**Hosting:** GitHub Releases first, since Kartat already streams from them.
Measure first-tile, first-search and first-card times from the phone. If
traffic or GitHub's limits on serving from Releases become a problem,
mirror the same files to a free-tier CDN; the design doesn't change.

### 5.11 Matching names across sources (measured)

Full study: `research/name-matching/REPORT.md` (4 Dec 2026, offline,
Southend and Helsinki).

- **Names differ more often than not.** Of 285 Southend pairs that OSM
  links to FSA records, only 46% have identical names. An exact-name rule
  finds 46% of them. Rules that weight words by rarity find 92%, with
  about 1 wrong match in 140.
- **More matches than the builders made.** Review rows matched rise from
  334 (OG) to 471 of 622, and FSA records linked from 554 (Fresh) or 850
  (OG) to 886 of 1,169.
- **In Helsinki the failure is duplicates, not missed matches.** OG's pack
  has 238 same-name pairs within 60 m, and 101 of its review links land on
  a second copy of a place.
- **The rules** (normalization, alternate names, rarity weights, chain
  formats via the Name Suggestion Index, distance tiers, vetoes, many FSA
  records to one place, turnover as evidence) are in the report and become
  the matcher's spec and tests in Phase 1.

## 6. Phases and gates

**Revised 5 Dec (D8).** Order, dates and automation are now in
`ROADMAP.md`:
- region order: Southend → Greater London and Essex → South-east
  England → Helsinki → rest of Finland and the UK → Europe;
- weekly cycles;
- the unattended gate is four green weekly cycles;
- the apps switch once Helsinki is in.

The phase text below remains the content checklist; its order and Phase
4's two-month wait are replaced.

**Phase 0: make sure nothing is lost and freeze (each change needs your
OK).**
- Commit everything that isn't in git to `rescue/2026-12` branches:
  Android Kartat v14; the pipeline and test files that exist only in the
  Fresh folder; `indiemaps-alt`'s 29 uncommitted files; OG's drift guard.
  Push Kartat's 7 commits if you want them pushed.
- Pause the scheduled workflows that would change outputs mid-rebuild:
  - OG's quarterly build, which fires on 1 Jan 2027
  - Fresh's daily Europe build
  - Fresh's weekly French pilot
  - Fresh's monthly chain discovery
  - Fresh's quarterly ATP check

  Leave the address builder's monthly build running.
- After the rescue, archive the 6.7 GB Fresh folder to external storage.
- **Done 5 Dec, except the archive:** see ROADMAP step 0.
- Done 4 Dec: new working folder `~/Documents/indiemaps-builder`, with git
  initialised, no remote yet (the repo choice is decision 1). STATUS and
  DECISIONS are seeded; RUNBOOK follows with the first workflow.

**Phase 1: Southend on Almanac's structure (spike).**
- Run Almanac's global base layer (Overture, OSM, ATP, Foursquare closing
  dates, Wikidata) on the Southend box, then on a Helsinki box. Its first
  run fetches about 5 GB from several sources, so it runs on Actions, not
  on the user's computer.
- Compare it with Fresh's 17 Nov pack and OG's Q4 Southend on the
  specimens and evaluation labels.
- **Gate, which also decides between forking Almanac and writing our own
  builder in its shape:** report how many specimens pass, how many matches
  are wrong, and where positions disagree.

**Phase 2: Southend complete.**
- Add FHRS and NHS evidence, the map filter layer, packaging (section
  5.10) and `decisions/`.
- Add the website crawler, as an Actions job only: hours, menu links,
  socials and the monthly liveness check.
- Publish to a test manifest that both phones read.
- Build the search-index and details reader in Kartat.
- **Gate:**
  - the Portsmouth → TA-KO trip works on both phones;
  - pins, cards and offline search work;
  - IDs and hashes verify;
  - no specimen regresses;
  - you've reviewed a sample of the disagreements.

**Phase 3: Helsinki.**
- Servicemap, PRH, the FI chain snapshots, FI ATP spiders, Finnish and
  Swedish names and day names.
- **Gate:** the same as Phase 2, using the Helsinki specimens.

**Phase 4: running unattended.**
- Schedules on, drift guard live.
- **Gate:** two monthly cycles in a row with no manual step, and one
  deliberately broken source correctly held back.

**Phase 5: switch the apps and retire the old tracks.**
- Point both apps at the new manifest, and ship the "Still here?" button.
- Freeze OG's releases (they stay downloadable) and the preview stream.
- Archive `indiemaps-alt` and `indiemaps-fresh-packs`.

**Phase 6: scale.**
- Essex and London, the other Finnish cities, UK national cells, then
  Europe one country adapter at a time.
- The address builder grows country by country in `indiemaps-addresses`
  (section 5.9). Its address points also become the only way a registry
  row could ever get a pin, the way Almanac does it, decided per register
  after measurement.

## 7. Risks to settle now

- **Review dump licence.** Both builders publish review-derived fields
  (recommend %, review counts, diets) from the restaurant dump:
  - OG's Q4 packs (37,683 enriched places) and the committed
    `data/ta-extract.parquet`
  - Fresh's public preview details databases

  OG's own handoff says the dump's public-domain claim was never verified.
  **Settled 4 Dec (DECISIONS D4, D5):** the new builder uses it, reduced:
  - only three badges from the reviews (D7), with no counts or percentages;
  - every other field fills a gap only (D6);
  - attribute facts that still hold (diets, cuisines, accessibility and
    a few amenities) for search;
  - no dump id.

  Still open: what to do about the copies already public (OG's
  committed extract, Q4 packs, Fresh preview details), which carry counts
  and percentages.
- **Scraped chain locators** (Finland): site terms and EU database right.
  Keep them match-only, never redistribute the raw scrapes, and prefer
  ATP spiders upstream.
- **ODbL obligations:** attribution in the apps and in the manifest, and
  share-alike for the published database.
- **Upstream instability:** design for partial ATP runs and Overpass
  outages from the start, using the ledger, fallbacks and disclosure.

## 8. Decisions for you

1. **Repo.** Reuse `kvaak-kvaak/indiemaps` (public; its name and
   description fit; OG tagged `og-final`; the Q3 and Q4 releases stay),
   with Almanac as an upstream remote if we fork. Or start a new public
   repo. Recommendation: reuse.
2. **Phase 0.** Approve the rescue commits, the schedule pauses and the
   archive.
3. **Review dump.** Use decided (D4, D5). Still open: the copies already
   public with counts and percentages. Recommendation: they stop with
   the old tracks in Phase 5, and OG's committed extract is removed from
   the branch then.
4. **Fork or own build.** Agree that the Phase 1 spike decides it. Forking
   makes the builder code AGPL.
5. **Addresses.** Keep them in `indiemaps-addresses` as their own product
   and make the section 5.9 changes there. Start with GB and Finland on
   Actions, then the missing EU countries one at a time, each after its
   licence is checked.
