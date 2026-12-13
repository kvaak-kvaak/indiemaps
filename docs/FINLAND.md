# Finland: what Fresh and OG already have

Checked 9 Dec 2026. Fresh's Finland work was very good, so the port reuses it
instead of rebuilding it. Everything below is saved on GitHub unless marked
local-only.

## Code

- **Fresh** (`kvaak-kvaak/indiemaps-alt`, `main` and `rescue/2026-12`):
  - `pipeline/finland.py`: the Finland adapter. Exact supplied names and
    aliases, numbered premises or bounded distance, suffix conflicts kept.
    No FSA or Companies House rules, and no UK street parsing.
  - `pipeline/finland_official.py`: official sources. Registries never
    create positions. Raflaamo and Restel win the venue fields they
    supply; other official sources fill gaps. Uses the user-approved
    matches.
  - `pipeline/finland_chains.py`: chain evidence, match-only.
  - Tools: `fetch_s_etukortti_finland.py` (resumable municipality sweep,
    one request at a time, stops on errors), `probe_finland_chain_locators.py`,
    `map_finland_official.py`, `audit_finland_chains.py`,
    `match_finland_address_only.py`, `acquire_helsinki.py` and the rest of
    `tools/*finland*` and `tools/*helsinki*`.
  - Tests: `tests/test_finland.py`, `test_finland_official.py`,
    `test_finland_chains.py`.
  - Workflows: `helsinki-sources.yml`, `helsinki-osm.yml`,
    `helsinki-preview.yml`.
  - Docs: `docs/helsinki-preview.md`.
- **OG** (`kvaak-kvaak/indiemaps`, branch `og`, `scripts/pack/`):
  - `chains_fi.py`: chain enrichment from Restel, Raflaamo, ABC,
    S-Etukortti, the restaurant chains and the store locators. Match only:
    an aging snapshot never creates a place.
  - Fetchers: `fetch_restel.py` (WordPress API), `fetch_raflaamo.py`
    (sitemap; 404s are closed venues), `fetch_abc.py` (one page holds every
    station), `fetch_noho.py` (parked: no machine-readable list).
  - `prh.py`: the PRH/YTJ trade register, the national database. Free,
    keyless, CC BY 4.0, updated daily. No sole traders, no phones, and
    street addresses on only about 28% of companies. Targeted search and
    a bulk download.
  - `servicemap.py`: Helsinki's Service Map, CC BY 4.0, about 1,700 private
    restaurants, cafés and pubs with addresses, coordinates and websites.
    Plays the food register's role in Helsinki.
  - `ta.py`: rating enrichment.

## Data

- **Fresh releases** in `kvaak-kvaak/indiemaps-alt`, checksums pinned in
  `ci/finland-*.json`:
  - `finland-official-inputs-2026-10-14-v1`: Raflaamo, Restel, S-Etukortti
    Finland (normalised, with dated hours), the store locators (Biltema,
    Puuilo, Motonet, Tokmanni, Rusta, Kappahl, K-Rauta, Budget Sport, XXL),
    the restaurant chains (Espresso House, Friends & Brgrs, Picnic),
    Pancho Villa and Fazer Café, the NoHo address evidence, and
    `approved-matches.json` (the user's reviewed matches).
  - `finland-inputs-2026-10-13-v1`: the Finland rating enrichment.
  - `helsinki-city-inputs-2026-11-16`: Helsinki's OSM, AllThePlaces and
    Overture snapshots. The new builder fetches these itself.
- **Fresh's built Helsinki pack:** `kvaak-kvaak/indiemaps-alt-preview`, tag
  `cities-search-2026-10-15-v1`. Android v14 reads it today. It is the
  baseline the new Helsinki build is compared against.
- **OG** `data/chains_fi/` on branch `og`: the normalised files and their
  metadata, ABC, the municipality list.
- **Raw harvests:** the 980 raw files behind the normalised ones (889
  S-Etukortti municipality sweeps, 67 Helsinki sweeps and the per-chain raw
  files, all from 13-14 Oct). Since 12 Dec they are one archive in a draft
  release of the private `kvaak-kvaak/indiemaps-alt`,
  `finland-raw-harvests-2026-10` (sha256 in its notes). They are still in
  `~/Documents/indiemaps/data/chains_fi` (untracked) too.
  Fresh's `review/` folders (Helsinki candidates and audits) are local-only
  too.

## Known limits Fresh recorded

- Raflaamo answered HTTP 429 on the 14 Oct refresh. The saved snapshot was
  kept, and cuisine, accessibility and menu links stay incomplete.
- S-Etukortti hours are dated ranges, not standing schedules.
- The chain snapshots are from October and were never refreshed on a
  schedule. To run by themselves they become scheduled adapters on
  Actions, each keeping its last good snapshot when a refresh fails.

## Port plan

1. Helsinki region files (Helsinki, Espoo, Vantaa first), and the Finland
   extract from Geofabrik, which the builder already handles.
2. Fresh's Finland rules and official-source integration as builder
   sources, reading the pinned releases above first. Then the fetchers
   run on Actions with retry and last-good fallback.
3. PRH and the Service Map as evidence, like Companies House and the
   food register.
4. Named cases from `tests/specimens.yaml` (helsinki) and a comparison with
   Fresh's built pack before anything is published.

## First builds, 12 Dec

Step 1 is done: Helsinki, Espoo and Vantaa built in build 37 from OSM,
AllThePlaces and Overture alone (Helsinki 20,321 places, 11,783 pinned).

Against Fresh's pack (`cities-search-2026-10-15-v1`, 11,102 places on the
map; its box also covers parts of Espoo and Vantaa, so compared with all
three new areas):
- 10,001 of Fresh's map places are in the new packs.
- 600 of the 1,101 not found are city-bike stations (City Bikes 415,
  Donkey Republic 299 in Fresh), which the builder leaves out as not
  venues. Of the other 501 (corrected 13 Dec), Fresh took 136 from
  AllThePlaces, 158 from Overture, 140 from OSM and only about 55 from its
  chain and official lists. 72 are fuel stations Fresh named by address
  ("Helsinki Lirokuja 1"); the new packs have them under their brands.
- 2,264 are in the new packs but search-only: OSM-only or OSM+Overture
  places whose OSM edit is older than six months (D13). 1,381 of them have
  a website, which the crawl reads (the cities are in the monthly crawl);
  PRH (step 3) is the register that corroborates the rest.
- Fuel: the new packs have 262 stations named by brand; Fresh's 107 were
  named by address.

What the first builds showed and changed (12 Dec):
- Addresses were joined British-style ("1 Myllypurontie") and the matcher
  read only number-first addresses, so address agreement almost never
  fired. Fixed.
- A block or a mall shares one street address, and one shared word was
  enough for a same-address link: "St1 Lauttasaari" took "CAP-Autokoulu
  Lauttasaari". Outside Britain the name must now be contained.
- "Ravintola", "kahvila", "oy", "ab", "ry" and the like are ignored in
  names in Finland, as "restaurant", "cafe" and "ltd" are in Britain
  (`LOCAL_GENERIC` in `builder/match.py`, also for SE, NO, FR, BE).
- Helsinki offline after the three: AllThePlaces links 714 -> 799,
  Overture 8,277 -> 8,665; 20,321 places -> 20,086. Southend's report is
  unchanged.
- Tried and dropped: district names from OSM as locality words. Espoo got
  2,235 (every neighbourhood and hamlet), and some are business words
  ("argos" in Dublin, "albert" in Brussels). A short hand list per city,
  as Southend has, is the better way if needed.

## The chain lists, 13 Dec (step 2)

Fresh's official inputs are the builder's `chain` source
(`builder/sources/chain.py`, D22), read from a release of this
repository (`chains-fi-2026-10-14`: Fresh's archive without its review
folder). Per area: Helsinki 541 rows, Espoo 420, Vantaa 239.

- Raflaamo and S-Etukortti overlap: almost every Raflaamo venue is an
  S-Etukortti record too, and is kept once, with S-Etukortti's address.
- Addresses come in several forms (Tokmanni's carry HTML and hours,
  K-Rauta's are schema.org objects, Picnic's use double spaces); all are
  read into street, postcode and town.
- Street words are joined in address keys where the street comes first:
  "Antti Korpin tie 3" (OSM) and "Antti Korpintie 3" (S-Etukortti) are one
  address. Small effect (two more Overture links in Helsinki), but it let
  Alepa Koskela join its place.
- Helsinki offline (build 37's inputs): 435 rows link to existing places
  (brand at the address 235, contained name 93, equal name 88), 75 are new
  places (17 inside the area: Silmäasema, Oral, HOK-Elanto's legal
  offices, Fazer Café, Picnic, Friends & Brgrs, K-Rauta Herttoniemi...),
  12 are held for want of a category. Pinned 11,750 → 11,802.
- Not yet: Fresh's `approved-matches.json` (your reviewed merges between
  existing places; the builder has no "same place" decision yet), the
  NoHo address evidence, and the fetchers on Actions. Until they run,
  the October lists pin alone only until April 2027 (D22).

## The Service Map, 13 Dec (step 3, first half)

`builder/sources/servicemap.py` (D23), from OG's `servicemap.py`: the
restaurant, café, bar and pub services of Helsinki, Espoo and Vantaa,
fetched on Actions. The private venues come from MyHelsinki (918
restaurants in Helsinki on 13 Dec). Evidence only, like the food register:
it confirms the places it matches and a low-confidence Overture listing on
the same spot. OG also added unmatched units as places; here they stay in
the audit (`servicemap_unmatched`) until a build shows how many there are
and what they are.

Next for Finland: PRH (the trade register: no positions, street addresses
on about 28% of companies), the chain fetchers on Actions, and Fresh's
reviewed matches.
