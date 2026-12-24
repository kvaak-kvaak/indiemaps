# Decisions

Numbered, one paragraph each, append-only. A decision that changes gets a
new entry that names the one it replaces.

**D1 (4 Dec 2026). No crawling or bulk pulls on the user's computer.**
Website crawlers, chain locators, register downloads, OSM and Overture
extracts and address dumps run only on GitHub Actions runners. Local work
is code, tests, and analysis of files already on disk. Reason: the user's
home IP gets flagged for bot behaviour.

**D2 (4 Dec 2026). One new builder in a new folder.** The work starts again
in `~/Documents/indiemaps-builder`. OG (`~/Documents/indiemaps`), Fresh
(`~/Documents/indiemaps-fresh-southend/...`) and the address builder are
kept unchanged, as reference and for checking results. Nothing is deleted
until Phase 5.

**D3 (4 Dec 2026). Matching is measured against an answer key.** OSM's
`fhrs:id` links score the FSA→OSM matcher on every build. The rules in
`research/name-matching/REPORT.md` are the starting spec. Same premises
with a different name is turnover evidence, never a match.

**D4 (4 Dec 2026). The review-site dump is used, reduced.** The user
obtained it where it was listed as public domain. The original licence
can't be verified, so the builder takes only what a research reading
needs:
- two recommendation badges (D5);
- attribute facts that are still likely to hold: cuisines, place kinds,
  diets (vegetarian, vegan, gluten-free, halal, kosher), price level,
  meals, dishes, wheelchair access, outdoor seating, highchairs,
  playground, dog-friendly, live music, alcohol served, reservations,
  parking.

Not kept:
- review counts, percentages, averages, text and rankings;
- awards;
- the dump's own row id; places are identified by GERS and OSM ids;
- fields judged too changeable since the dump was made: takeout,
  delivery, wifi, television, waterfront, beach, drive thru, BYOB,
  private dining, cash only, card payments, gift cards and "quick bites".

Everything from the dump stays in its own namespace and is never written
to OSM. Cut: `research/reviews/cut_v2.py`.

**D5 (4 Dec 2026). Recommendations are two badges, nothing else.** For
each place, take the share of reviews rated excellent or very good, and
its 95% one-sided Wilson lower bound:
- **Highly recommended** when the bound is at least 0.90;
- **Recommended** when the bound is at least 0.80;
- otherwise nothing.

No percentage, review count or "fewer than 5 reviews" line is shown. UK and
Finland: 7,566 highly recommended (4.3% of places) and 25,256 recommended
(14.2%). Replaces OG's `positive-share-display-v1` and Fresh's
`weighted-5step-v1`.

**D6 (5 Dec 2026). The review dump is the least trusted source and only
fills gaps.** Each field is decided on its own: opening hours, cuisines,
each diet key, each amenity key and price level. A field the dump
carries is used only when OSM, ATP and every other current source (the
website crawler, Servicemap, official registers) lack it. It never adds
to, overrides or merges with a value from a better source: if OSM has
`cuisine=indian`, the dump's cuisines are not added. Badges (D7) are the
one thing only the dump provides, until fresher ratings exist.

**D7 (5 Dec 2026), replaces D5. Three badges.** Same input as D5: the 95%
one-sided Wilson lower bound on the share of reviews rated excellent or
very good.

| Badge | Lower bound | UK + FI places |
|---|---|---|
| Highly recommended | ≥ 0.90 | 4.3% |
| Recommended | ≥ 0.80 | 14.2% |
| Okay | ≥ 0.65 | 23.0% |
| No badge | below | 58.5% |

No percentage or count is shown. An Okay badge needs at least 6 reviews if
all are positive, 78% positive at 50 reviews, or 71% at 200. Across all 24
countries the shares are 1.9%, 8.0% and 15.9%.

**D8 (5 Dec 2026). Region order and cadence.** Areas are built in this
order: Southend → Greater London and Essex → South-east England →
Helsinki → rest of Finland and the UK → Europe.
- The build runs weekly from the first publish.
- Unattended running is proved by four green weekly cycles in a row,
  replacing the plan's two monthly cycles.
- Both apps switch to the new manifest once Helsinki is in, so nothing
  shown today is lost.
- Until the Kartat reader for the country-wide files exists, areas ship in
  Fresh's per-area format.

Dates: `ROADMAP.md`.

**D9 (5 Dec 2026). Repo: reuse `kvaak-kvaak/indiemaps` (public).**
- OG's last state is tagged `og-final`. Its releases `pois-2026-Q3` and
  `pois-2026-Q4` stay, because Android Kartat v14 reads them.
- The builder lives on branch `builder`, with its own history. `main`
  still holds OG, so the local OG folder and anything reading OG's `main`
  keep working.
- Scheduled workflows only run from the default branch. When the first
  one is needed (step 1), `builder` becomes `main` and OG moves to
  branch `og`. That swap will be asked for first.
- **Done 9 Dec, with the user's OK:** `main` is the builder; OG is on
  branch `og` and tag `og-final`. Neither app read OG's `main`.
- Code licence: open until the fork-or-own decision in step 1. Forking
  Almanac means AGPL-3.0.

**D10 (5 Dec 2026). Our own builder in Almanac's shape, not a fork.**
- Almanac's design is taken: one row schema per source, prefixed refs
  (`osm:`, `atp:`, `ovt:`), dated evidence per place, and builds that
  record what each source was and when.
- No Almanac code is copied. The builder carries over OG's and Fresh's
  logic instead: matcher v3 from the study, Fresh's app format, OG's
  register handling.
- Why: Almanac covers US sources and US categories. The parts we need
  (the UK register, Finnish sources, the app packaging, the matcher) are
  ours either way, and forking would bind all of it to AGPL-3.0.
- Code licence: still open. MIT or Apache-2.0 both remain possible.
- Data licences are separate and set by the sources: ODbL from OSM, CC0
  from ATP, CDLA/ODbL from Overture by dataset, OGL from the register.

**D11 (6 Dec 2026). Free services only: "free or nothing".**
- No paid API checks whether a place still trades. Claude's web search
  (about $35 for Southend) and Tavily's paid tiers were offered and
  turned down.
- Status comes from free data we already fetch, on Actions:
  - the crawl reads each venue's own site for its address, closure
    notices and parked domains;
  - AllThePlaces' branch lists flag chain listings the chain itself
    doesn't list;
  - OSM surveys and the food hygiene register.
- A place no free check confirms stays search-only. It isn't pinned.
- Free tiers that need no card remain possible later, within their
  limits: Tavily's 1,000 searches a month, and GitHub Models through the
  workflow's own token.
- The 40-place hand sample of website-opened places is withdrawn. Checks
  must not need a person to visit every place.

**D12 (7 Dec 2026). Fresh's Overture contributor policy, carried over.**
- Overture listings are left out entirely when Overture took them from:
  - Foursquare, which gives every place 0.77 and is often stale;
  - AllThePlaces, which we read directly;
  - Microsoft in the UK, stale except Evri ParcelShops, Post Offices and
    DHL points, which are kept.

  Source: Fresh `pipeline/build.py` policy v5. The user confirmed the
  first and third on 7 Dec.
- A Meta listing whose confidence is above 0.99 (Meta's own or Overture's)
  goes on the map by itself (`listed_exceptional`). Source: Fresh
  `expanded_visibility.py`.
- Fresh's rule also took any Overture confidence above 0.99. Overture has
  since added BrightQuery (company records), which also scores above 0.99,
  so the rule now requires Meta among the sources. BrightQuery listings
  stay search-only unless other evidence pins them; awaiting the user's
  call.
- Southend, offline on build 17's inputs:
  - 4,190 listings dropped;
  - places 4,618 → 3,692;
  - pinned 2,408 → 2,391, of which 294 are pinned by the Meta rule;
  - search-only 2,174 → 1,267;
  - answer key and named cases unchanged.

**D13 (7 Dec 2026). OSM alone pins a place only if touched in the last 6 months.**
- This is the user's Fresh rule, `user_keep_osm_touched_under_six_months`,
  confirmed on 7 Dec. "Touched" means the feature's last edit.
- An older OSM edit (up to 2 years) still counts together with any other
  evidence: a register, a chain list, a listing or the venue's own site.
- Southend, offline on build 18's inputs: pinned 2,407 → 2,210, with 197
  OSM-only places now search-only. Answer key and named cases unchanged;
  presence labels 97 → 96 pinned.

**D14 (7 Dec 2026). BrightQuery counts for nothing.**
- The user checked Southend's BrightQuery-only listings: "some are valid,
  some not, the confidence score doesn't matter, there is no pattern".
- A listing Overture took only from BrightQuery adds no weight, whatever
  its confidence. Such a place is pinned only if other evidence would pin
  it anyway: a register, a chain list, OSM touched in 6 months, or the
  user's confirmation.
- Otherwise it stays searchable, so the valid ones can still be found.
- Southend, offline on build 19's inputs: pinned 2,210 → 2,061.
  - 109 BrightQuery listings backed only by their own website.
  - 40 also backed only by an older OSM edit or an old register entry.

  Answer key, named cases and presence labels are unchanged.

**D15 (7 Dec 2026). Companies House: Fresh's active-company premises rule.**
- Fresh pinned a place when an active company with its name had its
  registered office at the place's own premises
  (`supported_active_company_premises`). The builder now does the same:
  - same postcode, same number and street, a matching name;
  - one company to one place;
  - weight 0.6, enough alone.
- A registered office anywhere else (an accountant's, a director's home)
  says nothing, so it isn't used.
- **Skipped:** a place that rests only on a BrightQuery listing.
  BrightQuery takes its listings from company records, so the register
  would only repeat it (D14).
- **Source:**
  - the free monthly Companies House snapshot (about 470 MB), read on
    Actions one part at a time into one national file of active
    companies, cached per snapshot and shared by every area;
  - each area keeps the companies in its own postcode districts, taken
    from the FSA register's rows in and around it.
- **Measured offline** on build 20's inputs with Fresh's saved September
  extract: 22 places move from search-only to pinned; nothing else
  changes. Answer key, named cases and presence labels are unchanged.

**D16 (8 Dec 2026). OSM's mapping alone pins a station.** Replaced by D21
on 12 Dec.
- **Covers:** railway stations and halts, public transport stations,
  airports and air terminals.
- **Why:** they don't close like businesses, and OSM deletes demolished
  ones. Under D13 they needed an OSM edit in the last 6 months, so most
  were search only, though the app files give them a landmark pin:
  - all 8 of Southend's stations;
  - Westminster, Pimlico and Paddington tube stations.
- **Not covered:** a station's shops and cafés. Their names don't link
  to the station any more either: a station, air terminal, shopping
  centre or market is the target of an equal name only. "Gail's
  Liverpool Street Station" isn't Liverpool Street station.

**D17 (8 Dec 2026). Streets, places and postcodes go in a table of their
own in the search database.** Agreed with the user.
- **What:** OS Open Names roads and settlements (towns, villages,
  suburbs) and Code-Point Open postcode units, in `names` and
  `names_search` beside `places` and `search`. The schema stays
  `indiemaps-search-v1`: the change only adds tables.
- **Why apart:** both apps take every row of `places` for a venue.
  - Android's category buttons match words inside names, so Park Road
    would show under Parks.
  - Sailfish keeps bus-stop icons clear of those rows.
  - Apps built before 8 Dec simply don't see the new table.
- **Who does what:** the builder cuts each area's names and indexes
  them; the apps do the searching and show a name as a map move, not a
  venue card.
- **Free:** Ordnance Survey's open data (OGL), from the OS Downloads
  API on Actions, once per OS release. The attribution is in the
  manifest.
- **Search only:** a name is never a pin, evidence or a match for a
  venue.

**D18 (9 Dec 2026). The builder runs by itself.** Agreed with the user.
- **When:** a full build every Monday night; the website crawl on the 1st
  of each month, for every listed area.
- **Held back:** besides a failed source or named case, an area that got
  clearly worse than its live version (10% fewer pins or venues in search,
  20% fewer streets and postcodes) keeps its live version until someone
  accepts the drop by hand.
- **Alerts:** one GitHub issue per kind (build, crawl), updated by each
  problem run and closed by a clean one.
- **Releases:** the newest four `build-*` releases are kept, plus any the
  manifest still uses; older ones are deleted by the build.
- **Next:** Finland (`FINLAND.md`), then Sweden and Norway.

**D19 (9 Dec 2026). A failing source falls back to its last good copy.**
Agreed with the user; OG and Fresh did the same.
- **Tries:** three for each source, 1 and 3 minutes apart, on top of the
  sources' own retries per request.
- **Fallback:** each area keeps the last copy of every source that answered
  (Actions cache `last-good-v1-<area>-*`). After three failures that copy
  stands in, and the rest of the area is published. The report and the
  `automation` issue say which source and how old.
- **Limit:** a copy older than 35 days (five weekly runs) is not used. The
  source then counts as failed and the area is held back as before.
- **Return:** the next run tries the source fresh. Nothing to reset by hand.

**D20 (12 Dec 2026). The website crawl goes gently.** Agreed with the user.
The 7 Dec crawl reached 101,244 sites in one go, up to 96 at a time, and
6,855 (about 7%) refused it. Southend, crawled most while testing, had the
most refusals (19%).
- **A third a month:** each run crawls about a third of an area's sites,
  never-reached first, then failed, then the oldest. Every site is
  checked about every 90 days, like OG's quarterly crawl.
- **Left alone:** a site that refused us (401, 403, 429, 503) for 90 days;
  a site checked in the last 30 days.
- **Fewer at once:** four areas at a time, 8 sites each.
- **Brake:** an area stops for the month when more than 30 of its last
  100 sites refused us, and the `automation-crawl` issue names it.
- **No crawl on a push:** code changes never start a crawl; only the
  monthly timer or a run by hand does.
- **Kept:** robots.txt and its crawl delay, 0.5 s between hits to a host,
  at most 4 pages a site, an honest user agent with the project's link.

**D21 (12 Dec 2026). Static places pin from OSM alone.** The user's rule;
replaces D16.
- **What:** OSM's mapping alone pins these, however old its last edit,
  unless OSM marks them disused or demolished or they are private:
  - transport: stations, bus and coach stations, ferry terminals, airports
    (with an IATA code);
  - education: schools, colleges, universities, nurseries;
  - parks and outdoors: parks, gardens, nature reserves, playgrounds,
    beaches;
  - sights: attractions, museums, viewpoints, zoos, aquariums, theme
    parks, castles, monuments, memorials (not plaques or benches), ruins,
    forts;
  - civic: town halls, libraries, hospitals, police and fire stations,
    courts, places of worship, community centres, toilets;
  - stays: hotels, campsites, caravan sites (OG's rule of 13-14 Oct).
- **Not static:** banks, post offices and supermarkets (they close); art
  galleries (most sell art; three of Southend's five were shops and one
  "Former"); EV chargers (private networks come and go); shops and cafés
  inside a station or attraction.
- **Car parks:** later, with driving guidance and multimodal routes, once
  the apps have a category checklist with car parks off by default.
- **Unnamed:** toilets and playgrounds OSM leaves unnamed are called
  "Toilets" and "Playground"; other unnamed features stay out.
- **Stations online:** both apps draw stops live from Transitous with
  departures. Sailfish hides our station pin under a matching Transitous
  rail or metro stop and joins the two in search, so our pin matters most
  offline.
- **Southend, offline on build 33's inputs:** pins 1,985 → 2,052. The 67
  gained are places of worship (23), parks and gardens (25), schools,
  universities and libraries (9), and civic places and sights (10). None
  lost; the answer key and named cases are unchanged. Toilets,
  playgrounds, viewpoints, beaches, castles, monuments and the airport
  weren't in the saved inputs: they arrive with the next fetch on
  Actions. (D16 named airports, but they were never fetched.)

**D22 (13 Dec 2026). Chains' own lists outside AllThePlaces count like
AllThePlaces.** Proposed by Claude; the user approved it and publishing
the lists on 13 Dec ("yes keep going"). Fresh's Finnish harvest of October 2026 (S-Etukortti,
Raflaamo, Restel, nine store locators, five restaurant chains) is the
builder's `chain` source.
- A row is a chain's own listing of a branch: the same matcher links it,
  and an unmatched venue becomes a place, as an AllThePlaces branch does.
- Weight by age: 0.9 up to 60 days, 0.6 to 180 days (pins alone), 0.45
  after (needs other evidence). Nothing refreshes the lists yet, so the
  October harvest stops pinning places alone in April 2027 unless the
  fetchers run on Actions by then.
- Fresh's review holds stay: S-Etukortti records without a sure category
  only add to places they match. Exceptions: a record Raflaamo lists too
  is a restaurant, bar or café, and an ABC station selling fuel grades is
  a fuel station.
- Not places: services inside a host (in-store banking, charging points,
  breakfast rooms), meeting and party rooms, terraces, private-booking
  restaurants.
- S-Etukortti hours stay out: they are dated weeks, not standing hours
  (Fresh's decision). Restel's and the restaurant chains' weekly hours are
  used.
- Helsinki, offline on build 37's inputs: 541 rows; 435 link to existing
  places, 75 new places (17 inside the area), 12 held. Pinned 11,750 →
  11,802. Southend is unchanged.

**D23 (13 Dec 2026). Helsinki's Service Map plays the food register's
role.** Claude, following `docs/FINLAND.md` step 3, under the user's
"yes keep going". The City of Helsinki's Service Map (api.hel.fi, CC BY
4.0, keyless) lists the capital region's restaurants, cafés and bars;
the private ones come from MyHelsinki, re-imported daily.
- Evidence only, like the food register: a unit confirms the place it
  matches (weight 0.6, as a recent inspection) and never makes a place,
  except that it confirms a low-confidence Overture listing of the same
  venue on the spot, as the register does.
- Its dates say nothing (every unit is touched daily), so being listed is
  the evidence.
- Hours are Finnish free text, read with OG's parser; dated exceptions
  and booking-only notes are skipped.
- Fetched on Actions for Helsinki, Espoo and Vantaa (four services, a few
  paged requests each, half a second apart). Credit: "City of Helsinki
  Service Map (CC BY 4.0)" in the manifest, which now joins every area's
  credits.

**D24 (13 Dec 2026). France's Alim'confiance inspections play the food
register's role.** Claude, under the user's "yes keep going". The
national dataset (dgal.opendatasoft.com, `export_alimconfiance`, Licence
Ouverte, keyless) holds about 70,000 official food-safety inspections of
the last year, extracted daily, each with name, address and a position
geocoded from the address.
- Evidence only, linked like Helsinki's Service Map (D23): an inspection
  confirms the place it matches (0.6 up to three years, as the British
  register) and a low-confidence Overture listing on the spot.
- Out: canteens (restauration collective), slaughterhouses and approved
  processing plants (an `agrement` number), and establishments with a
  closure date.
- Each French area downloads only the inspections in its box (the
  export's `in_bbox` filter).
- French street abbreviations (France and Brussels): "ST" is saint, "BD"
  boulevard, "AV" avenue. Brussels offline on build 38's inputs: 37 more
  brand-at-address links, 35 fewer brand-on-spot links; Southend unchanged.
- Looked at and parked: Norway's Smilefjes (unpublished from
  data.norge.no, no coordinates) and Belgium's AFSCA open data (its page
  did not load).

**D25 (14 Dec 2026). Ireland's company register plays Companies House's
role.** Claude, under the user's "yes keep going". The Companies
Registration Office's open register (opendata.cro.ie, CC BY 4.0, keyless,
updated daily, about 830,000 companies) supports a place the way D15 does
in Britain: an active company ("Normal" status) with the place's name,
registered at the place's own Eircode. An Eircode is one address, so the
same Eircode is the same premises; companies without one (mostly old or
dissolved) are not used. 8,374 of Dublin's 14,945 places carry an Eircode
(build 39). Evidence only (0.6), never a position. Irish legal forms
(DAC, CLG, Teoranta) are dropped from names before comparing, as Ltd is.
Belgium's KBO needs an account, so it waits for the user.

**D26 (14 Dec 2026). City-bike stations are searchable, never map pins.**
The user: "city bikes should be searchable, but don't know how to display
on the map. There are too many in some cities so they crowd the map".
- **What:** OSM's (and AllThePlaces') bike-share stations
  (`amenity=bicycle_rental`) come in as places with search-only status,
  whatever their evidence, so they're in the search database and on place
  cards but get no pin. Until 14 Dec they were left out as not a venue.
- **Not covered:** staffed rental shops (`bicycle_rental=shop`, or a
  `shop` tag) are businesses and pin like any other.
- **Names:** an unnamed station takes its network's name ("Helsinki City
  Bikes"), else "City bikes".
- **Merging:** a station links only with another station, so a
  "Kamppi" station stays apart from Kamppi shopping centre. (Until 22 Dec
  the rule only kept apart places whose kinds were both known, and in
  Paris about 10,000 stations took in venues named after the same street,
  "Hôtel Charles V" among them, which then lost their pins.)
- **From OSM only:** AllThePlaces' bike-share feeds (GBFS) list every
  dockless parking zone of Dott, Voi and Lime as a station, 17,000 in
  Paris, so they're left out; so are OSM's dockless zones
  (`bicycle_rental=dropoff_point` or `free_floating`). Paris keeps about
  1,100 stations, nearly all Vélib'.
- **Crawl:** stations are never crawled.
- **Later:** a map layer off by default, with car parks (D21), once the
  apps have a category checklist.

**D27 (22 Dec 2026). The review cut goes into the builds, encrypted.**
The user asked why the app showed no review information. The cut
(`data/ta-v2`, D4) had waited since 5 Dec for a home Actions could read
without the public repo publishing it. The user chose an encrypted
release asset.
- **Where:** release `review-cut-v2`, `review-cut-v2.tar.enc` (AES-256,
  openssl with PBKDF2). The key is the Actions secret `REVIEW_CUT_KEY`;
  the user's copy is `~/.config/indiemaps/review-cut.key`. The area job
  decrypts it in memory and keeps only its own country's rows in its box:
  nothing readable goes into `inputs/`, the caches or the artifacts, and
  builds without the key (offline rebuilds, forks) have no enrichment.
- **Linking:** each row links to one food place by the register rules; a
  place that two different rows want gets neither. Rows never become
  members, so nothing from the cut decides a pin, a name or an address.
- **What a place gets** (only where better sources lack it, D6):
  cuisines, diets, amenities (wheelchair, dogs, playground, live music,
  outdoor seating, highchairs, reservations, alcohol, parking), price
  level, meals, dishes and keywords, and the dump's opening hours when no
  other source has hours. Written in Fresh's `enrichment` shape, which
  both apps already read.
- **Badges (D7):** the apps read a score and apply 90, 80 and 65, so a
  place gets exactly 90, 80 or 65: the badge's threshold, never a share
  of reviews.
- **Southend** (build 44's inputs): 625 rows in the box, 367 places
  enriched, 185 with a badge; pins and answer key unchanged.

**D28 (24 Dec 2026). Pins show by importance, and more of them sooner.**
The user found the map sparse next to Vela's. The places were there: of
2,803 pins in Soho and Mayfair, 39 showed at zoom 15 and 141 at zoom 16.
Each cell of about 400 m let in 3 and 12, and since nearly every place had
the same prominence, its id decided which.
- **Importance:** the kind of place (landmarks, then food and culture,
  shops and hotels, the rest; offices, luggage stores, toilets and the
  like last), plus hours, website, phone, Wikidata and the badge (D7).
  It is written as `prominence`.
- **Mix:** each further place of one group in a cell counts a little less,
  so food doesn't crowd out everything else.
- **Limits:** 8 per cell of about 400 m at zoom 15; 24, or 2 per 100 m, at
  zoom 16; 8 per 1.6 km at zoom 14. Zoom 17 has every pin, as before.
- **Order:** tiles keep the most important first (`-pi` instead of `-P`),
  so the app keeps that one when two pins overlap.
- **Result** on build 48's places: Soho and Mayfair 84 at zoom 15 and 414
  at zoom 16 (Vela 86 and 253); Southend centre 97 and 259 (Vela 86 and
  230). Westminster's tiles grow from 1.7 to 2.1 MB. Which places are
  pinned does not change.
