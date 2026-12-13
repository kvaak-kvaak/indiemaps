# Runbook

## Where things are

| What | Where |
|---|---|
| Builder code and docs | `kvaak-kvaak/indiemaps`, branch `main` (D9; OG on branch `og`) |
| OG's final state | tag `og-final` on `kvaak-kvaak/indiemaps`; releases `pois-2026-Q3`, `pois-2026-Q4` |
| Rescued work (5 Dec) | branch `rescue/2026-12` in `kvaak-kvaak/indiemaps` (OG drift guard) and in `kvaak-kvaak/indiemaps-alt` (Fresh repo's uncommitted files, `fresh-folder/`, `android-v14/`) |
| Address builder | `indiemaps-addresses/addresstiles` |

## Tests

Locally (code and fixtures only, never fetches):

```sh
python3 -m venv .venv && .venv/bin/pip install pytest
.venv/bin/python -m pytest -q
```

On GitHub, `.github/workflows/test.yml` runs the same on every push and
pull request, after byte-compiling `builder/`, `research/` and `tests/`.

## Building a region

`.github/workflows/build.yml` runs on every push to `main` that touches
`builder/` (not `builder/crawl/`), `regions/`, `decisions/`,
`tests/specimens.yaml` or the workflow; every Monday night; and by hand,
for all areas in `regions/build.yaml` or the ones named.

The `prepare` job downloads once for the whole run:
- AllThePlaces: one download, read once for every country in the run.
- Companies House and OS names and postcodes, when Great Britain is in
  the run.
- OSM: each area's box (with its halo, place tags only), cut from
  Geofabrik's extract, one extract at a time. An extract is downloaded
  only when Geofabrik has newer data than the area's last box. The boxes
  go in the Actions cache (`osm-boxes-*`); area jobs restore only them,
  never a whole country's extract.

Then one job per area:
1. Fetch OSM (from its box), AllThePlaces, Overture, the FSA register
   and Companies House (Great Britain only), Finland's chain lists (the
   release `chains-fi-2026-10-14`, D22), Helsinki's Service Map (Helsinki,
   Espoo, Vantaa, D23), the website crawl and the OS names into
   `out/inputs/`, with `snapshots.json` recording dates,
   versions and failures. Each source gets three tries; then its last
   good copy for the area stands in (D19, up to 35 days old); with no
   usable copy the source has failed and the area is held back.
2. Build places, then the report: answer key, named cases and the
   position sample.
3. Package the app files.

The `publish` job puts every area that passed into one release
`build-<run>` and moves the `test-manifest` release's `manifest.json` to
it. If GitHub refuses to tag the built commit (403 when a newer commit on
`main` changed the workflow files, builds 30 and 34), the tag goes on the
branch and the notes name the built commit.

## Areas

`regions/areas.yaml` lists them; `tools/areas.py` (workflow `areas`, run by
hand) writes `regions/<id>.json` and `regions/areas/<id>.geojson`:
- Great Britain: ONS local authority boundaries, with each area's FSA
  authorities.
- Elsewhere (`osm_groups`): OpenStreetMap administrative boundaries from
  Overpass, by name and admin_level or by Wikidata id. If one isn't found
  the run lists candidate boundaries to choose from.

The result is an artifact to look over and commit. A new area is built by
hand first, then added to `regions/build.yaml` and `regions/crawl.yaml`.
Quote country codes in YAML: a bare `NO` reads as false.

Outside Britain (since 12 Dec: Helsinki, Espoo, Vantaa, Stockholm, Oslo,
Brussels, Paris, Dublin) an area has OSM, AllThePlaces and Overture. The
food register, Companies House and OS names are British only, so those
sources show 0 rows with the note "Great Britain only". Until the crawl has
read an area's websites, fewer of its places are pinned than in Britain:
an OSM edit older than six months with Overture's agreement alone stays in
search (D13). The country sets the address order ("Myllypurontie 1",
"12 High Street") and how the matcher reads street addresses.
Finland adds the chains' own lists (S-Etukortti, Raflaamo, Restel, store
locators; read like AllThePlaces) and, in the capital region, the Service
Map (read like the food register). A new chain-list harvest goes in a new
dated release, with its sha256 in `builder/sources/chain.py`; never
replace the asset of an existing release.

| What | Where |
|---|---|
| Build output (14 days) | the run's artifact `<region>-build`: places, audit, report, inputs |
| App files | release `build-<run>`, every area; the newest four are kept, plus any the manifest still points at |
| Test channel for the phones | `https://github.com/kvaak-kvaak/indiemaps/releases/download/test-manifest/manifest.json` |

Rebuilding from saved inputs, with no fetching:

```sh
gh run download <run id> -R kvaak-kvaak/indiemaps -D /tmp/b
.venv/bin/python -m builder.run --region southend --out /tmp/b/southend-build
```

## Running by itself (D18)

- **Build:** every Monday 02:17 UTC, all areas in `regions/build.yaml`.
- **Website crawl:** the 1st of each month, 18:07 UTC, a third of the
  sites in each area of `regions/crawl.yaml` (D20). The next Monday's
  build reads it.
- **When something needs a look:** an open GitHub issue labelled
  `automation` (builds) or `automation-crawl` (crawls). GitHub emails it.
  A clean run closes it.
- **Held back:** an area whose source or named case failed, or that lost
  10% of its pins or venues in search or 20% of its streets and postcodes
  against its live version. Its live version stays. After a look, run the
  build by hand with the area in *accept* to publish it anyway.
- **Older copy used:** a source that failed three times but had a copy
  under 35 days old. The area was published with it; the issue lists it.
  Nothing to do unless it keeps happening.
- **Keeping the timers on:** each scheduled build commits `status/build.md`.
  GitHub switches timers off after 60 days without a commit.

## OSM when Geofabrik refuses

Geofabrik and overpass-api.de refuse some GitHub runners at the connection
(seen 5 and 6 Dec). In order:
1. The `prepare` job downloads the extract and cuts the boxes.
2. If Geofabrik refused it, the `extracts` job tries again from another
   runner, three rounds two minutes apart, and cuts those boxes.
3. Otherwise the area keeps its last good box from the Actions cache. Its
   snapshot shows the older OSM date.
4. An area with no box at all asks Overpass for its box: each feature's
   centre, tags and metadata, from overpass-api.de, then private.coffee,
   then kumi.systems.
5. Then its last good OSM copy (D19). The report notes it.

A commit message containing `[overpass]` forces step 3, to test it.

## Website crawl

`.github/workflows/crawl.yml` crawls venues' own websites for hours, menu
links, social profiles and liveness. It runs on Actions only, never on a
personal computer.

The job:
1. Reads places from the last good build's artifact.
2. Picks in-region independents with a website: no AllThePlaces member,
   and a host shared by fewer than 3 places.
3. Crawls about a third of them each month (D20): never-reached first,
   then failed, then the oldest. So every site is checked about every
   90 days. Not crawled: a site that refused us in the last 90 days, or
   one checked in the last 30. Every other site keeps its last result.
4. Obeys robots.txt and its crawl delay, waits at least 0.5 s between
   hits to one host, and reads at most 4 pages a site. Four areas run at
   once, 8 sites each.
5. Stops an area for the month when more than 30 of its last 100 sites
   refused us.
   What it crawled is published; the `automation-crawl` issue names it.
6. Uploads `site.jsonl.gz`, `summary.json` and `dead.json` to the
   release `crawl-<region>`.

The next build reads that release as its `site` source:
- Rows never pin a place.
- Hours rank after OSM and ATP, before Overture.
- A live site that names the venue counts as evidence (weight 0.45). A
  dead domain is recorded with weight 0.

Nothing from a page is kept beyond hours strings and links: no page copy,
no images. Runs on the 1st of each month and by hand, never on a push.

## Phones

- **Sailfish Kartat:** Settings → Place pack catalogue → "New builder
  test". This needs the redirect fix in `src/freshpacks.cpp`, which is
  uncommitted as of 5 Dec.
- **Android Kartat:** Settings → "New builder test data", then restart.
  Uncommitted as of 5 Dec.

## Hand decisions

`decisions/<region>.yaml` records hand decisions, each with a reason and
a source. A decision is applied only while its refs exist; otherwise the
report counts it under `decisions.not_applied`. Three kinds:

- `link: [place ref, register ref]`: the same business.
- `exists: ref`: the user confirmed the venue is there. It counts as strong
  evidence (`confirmed`, like a survey). Newer closed evidence still wins.
- `hide: ref`: the pin is left out, for example a chain duplicate far from
  the branch the brand lists. It is not a closure.

`decisions/<region>-fresh.yaml` holds the user's Fresh review approvals
(Sept-Oct 2026): 452 exists, 256 links and 31 hides for Southend. It is
generated, so don't edit it:

```sh
.venv/bin/python tools/import_fresh_decisions.py \
  ~/Documents/indiemaps-fresh-southend/indiemaps-v2.1-startup-fix/review > decisions/southend-fresh.yaml
```

Fresh's 104 presence labels are left out of it. They stay the yardstick
for the rules.

## Paused old workflows

Paused on 5 Dec by disabling them. A disabled workflow can't be started
at all, by schedule or by hand, until it is enabled again:

```sh
gh workflow enable build-packs.yml -R kvaak-kvaak/indiemaps
gh workflow enable europe-build.yml -R kvaak-kvaak/indiemaps-alt
#   also: europe-chain-discovery.yml, fr-inspection-pilot.yml, uk-atp-vintage.yml
```

OG's `build-packs.yml` publishes a public release when run on a schedule
or with `spider=true`. Disable it again after a manual run.

## Rules

- No crawling and no large or multi-source fetches on a personal
  computer (D1). Fetch jobs run on Actions only.
- Data goes in release assets or the Actions cache, never in git.
- Commits use the GitHub noreply address.
