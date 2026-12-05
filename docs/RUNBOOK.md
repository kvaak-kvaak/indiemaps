# Runbook

## Where things are

| What | Where |
|---|---|
| Builder code and docs | `kvaak-kvaak/indiemaps`, branch `builder` (D9) |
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
