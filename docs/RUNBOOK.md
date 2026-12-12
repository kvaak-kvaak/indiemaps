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

`.github/workflows/build.yml` runs on every push to `builder` that touches
`builder/`, `regions/`, `decisions/`, `tests/specimens.yaml` or the
workflow. Manual and weekly runs start once `builder` is the default
branch (D9).

One job per region:
1. Fetch OSM, AllThePlaces, Overture and the FSA register into
   `out/inputs/`, with `snapshots.json` recording dates, versions and
   failures. Each source gets three tries; then its last good copy for
   the area stands in (D19, up to 35 days old); with no usable copy the
   source has failed and the area is held back.
2. Build places, then the report: answer key, named cases and the
   position sample.
3. Package the app files.

The `publish` job runs only when all of that passed, including the named
cases. It creates the release `build-<region>-<run>` and moves the
`test-manifest` release's `manifest.json` to point at it.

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
(seen 5 and 6 Dec). The adapter tries, in order:
1. A cached extract under 20 hours old.
2. Geofabrik.
3. Overpass for the region's box: each feature's centre, tags and
   metadata, from overpass-api.de, then private.coffee, then
   kumi.systems.
4. The last good extract from the Actions cache. The report notes this.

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
