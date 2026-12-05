# Name matching across sources: Southend and Helsinki

4 December 2026. Offline: frozen files already on disk, no downloads.
Scripts: `study.py` (first pass, v1), `match_v2.py` (rules v3),
`helsinki.py`. Outputs are in `out/`, which is not kept in git.

## Answer

The sources do match far more often than the current builders link them.
The names really are written differently: in pairs known to be the same
place, fewer than half have the same name. An exact-name rule finds 46% of
the known pairs. Rules that weight words by how rare they are find 92%,
with about 1 wrong match in 140.

In Helsinki the problem is the opposite: OG links too much, not too little,
and much of its excess comes from duplicate places in its own pack.

## Inputs

| Source | File | Southend box records |
|---|---|---|
| OSM | Fresh national audit slice, 4 Nov 2026 | 1,511 named venues |
| Overture | same slice | 13,398 |
| ATP | same slice | 596 |
| FSA register | `registers-41666910454` (Southend, Rochford, Castle Point, Basildon), 3 Nov 2026 | 1,169 in scope (mobile caterers, schools, care homes, manufacturers and distributors excluded) |
| Review-site parquet | `indiemaps/data/ta-extract.parquet` | 622 |

Southend box: 0.615–0.825 E, 51.505–51.575 N. FSA records with no map
position were placed at their postcode point from the Southend address
pilot (42 records); records with neither were left out.

**The parquet files are three cuts of one review-site dataset.** The file
has no date column.

| File | Rows | Coverage |
|---|---|---|
| `restaurants.parquet` (repo root, gitignored) | 1,083,397 | All of Europe, 42 columns; the original |
| `data/ta-parts/` | 1,067,607 | 24 countries, 20 columns |
| `data/ta-extract.parquet` | 177,409 | England, Scotland, Wales, Northern Ireland and Finland only |

Fresh's `enrichment_data/` is byte-identical to `ta-parts`.

## The answer key

346 OSM places in the Southend slice carry an `fhrs:id` tag naming their FSA
record. 285 of those pairs fall inside the comparison (FSA record in scope
and placed, OSM record a named venue).

- **Names:** 132 of 285 (46%) are identical apart from case. The rest
  differ: "Boots UK Ltd" / "Boots", "The White Hart Public House" /
  "The White Hart", "Ask" / "ASK Italian", "Co-Op" / "Co-op Food".
- **Distance between the FSA pin and the OSM pin:**

  | Share of pairs | Within |
  |---|---|
  | Half | 28 m |
  | 90% | 100 m |
  | 95% | 158 m |

  11 pairs are more than 300 m apart, all on the seafront and pier, where
  FSA pins are up to 2.1 km off ("RNLI Shop", "Offshore", "The Beach Hut").
- **The key is biased towards easy pairs:** mappers add `fhrs:id` with
  tools that match on name and postcode. Real recall is lower than the
  scores below.
- **15% of the key is stale.** 51 of the 347 `fhrs:id` values in Southend's
  OSM data no longer exist in any current FSA file. The business
  re-registered (new owner or new registration) and OSM kept the old
  number.

## Results on the answer key (FSA → OSM)

| Rule | Matches made | Right, where checkable | Known pairs found |
|---|---|---|---|
| Exact or punctuation-only name, ≤ 100 m | 194 | 98.5% | 46% |
| v1: exact → containment → fuzzy, ≤ 300 m | 457 | 94.0% | 87% |
| v2: words weighted by rarity, distance tiers | 405 | 96.5% | 88% |
| v3: v2 + alternate names, chain formats, rare far names, several FSA records per place | 424 | 95.6% as scored; **99.3%** once stale OSM ids are discounted | **92%** |

Of v3's 12 matches that contradict OSM's tag, 10 point to an OSM id that
is no longer in the register; v3 found the current registration. The 2
real errors are both chain branches: the wrong Greggs, and Tesco matched
to the Tesco Extra instead of a Tesco Express.

v3's remaining misses (22):

- **Different names, same premises (8):** "AM To PM" / "Shothe",
  "Southend Grocery" / "Fruit Box", "Blue Heaven Café" / "Punjab Grill".
  These are turnovers or stale tags. Not matching them is correct; they
  are evidence that a business changed.
- **Supermarket formats beyond 75 m, or with a postcode conflict (6):**
  "Tesco" / "Tesco Express" ×4, "Tesco Metro" / "Tesco Express", "Asda
  Stores Ltd" / "Asda".
- **Seafront pins far off with a common name (4):** "The Beach Hut",
  "The Green", "Lidl" at 307 m, "Pebbles One" / "Pebbles".
- **Weak or reordered names (4):** "Rose Inn" / "The Rose",
  "China Express Chinese Takeaway" / "China Express" at 128 m, "RNLI Shop" /
  "Royal National Lifeboat Institution Shop", "Pavillion Kiosk" /
  "Pavillion Fish & Chips".

## Results across every pair (v3, Southend)

| From → to | Matched | Share | First pass, v1 (looser, more errors) |
|---|---|---|---|
| FSA → Overture | 810 / 1,169 | 69% | 73% |
| FSA → OSM | 424 / 1,169 | 36% | 39% |
| FSA → ATP | 122 / 1,169 | 10% | 12% |
| FSA → any of the three | **886 / 1,169** | 76% | — |
| Review parquet → Overture | 445 / 622 | 72% | 73% |
| Review parquet → FSA | 299 / 622 | 48% | 48% |
| Review parquet → OSM | 226 / 622 | 36% | 37% |
| Review parquet → any source | **471 / 622** | 76% | 76% |
| OSM → Overture | 1,005 / 1,511 | 67% | 72% |
| ATP → Overture | 499 / 596 | 84% | 89% |
| ATP → OSM | 184 / 596 | 31% | 34% |

**Against what the builders recorded:**

- **Review parquet:** OG linked 334 rows to its places; v3 finds a
  counterpart for 471 (+41%). OG could only link to the places it kept,
  so part of the gap is what it filtered out, not how it matched.
- **FSA:** Fresh's pilot pack carries 554 FSA links and OG's Southend data
  850; v3 links 886. The boxes and the places each builder kept differ
  slightly, so treat this as a direction, not an exact gain.
- **Consistency check:** where a review row matched both an FSA record and
  an OSM place, the FSA→OSM link agreed in 171 of 180 cases (95%).
  OSM's own `fhrs:id` agreed in 119 of 123.

Still unmatched: 151 parquet rows and 283 FSA records. In the first pass,
73 parquet rows found only a different business at the same address in
another source. The
review data is old, so many of these are likely closures. That is
existence evidence, not a matching failure. The parquet file must
never create a place on its own.

## Helsinki (review parquet → OG's Helsinki pack)

1,919 review rows, 11,014 pack places. Finnish and Swedish filler words
were added (ravintola, kahvila, baari, oy, ab, restaurang, and district
names), plus tolerance for the genitive ending ("Herttoniemen" /
"Herttoniemi").

| | Count |
|---|---|
| Exact or punctuation-only name ≤ 100 m | 560 |
| v3 matches | 988; 501 of them with names that differ |
| Pack places OG linked to a review row | 1,115 |
| Same places in both | 856 |
| New in v3 | 132 |
| OG links v3 doesn't make | 252 |

Of OG's 252 extra links:

- **101 are duplicates.** The review row went to a second copy of the same
  place in OG's own pack ("Bar Teos" ×2, 7 m apart; "Cafferino Oba" ×2,
  0 m apart).
- **130 have no similarly named review row within 100 m**, so they're
  doubtful.
- **18 were refused by the tighter rules** (distance, chain or a common
  word).

The pack has **238 same-name pairs within 60 m**: duplicates not merged.
That is the Helsinki problem, the counterpart of Southend's 26 duplicate
pairs.

Names that differ and match correctly: "Restaurant Pastis" / "Ravintola
Pastis", "Helsinki Burger Company Oy" / "Burger Company", "Pizza Express
Herttoniemi" / "Herttoniemen Pizza Express", "Kapylan Pizza Kebab Palvelu" /
"Käpylän Pizza & Kebab Palvelu".

Wrong matches to watch: "Burger King Espoo, Sello" matched the Sello mall,
so a container needs a veto. "Café Savoy" and "Ravintola Savoy" are
different places in one building. A café and a restaurant with the same
name need category agreement.

## Rules to carry into the new matcher

1. **Normalize names:**
   - fold case, accents and punctuation; treat `&` as "and";
   - join short hyphenated parts ("co-op", "ta-ko");
   - drop possessive and plural s;
   - drop descriptors (ltd, restaurant, cafe, takeaway, ravintola, oy and
     so on) and the region's place names.
2. **Alternate names:** text in brackets, after "t/a", and either side of
   "/" or "+" are compared as well.
3. **Weight words by rarity in the region** (idf). A shared rare word
   counts ("Papitos", "Belweder"); a shared common one doesn't ("fish",
   "station", "chinese", "west").
4. **Chains:**
   - collapse store formats ("Tesco Express" / "Metro" / "Extra",
     "Co-operative" / "Co-op Food");
   - use the Name Suggestion Index brand match names, built on Actions,
     not a hand list;
   - allow 75 m, not 150 m, because neighbouring branches exist.
5. **Distance:**

   | Names | Normal limit | With same postcode or street and number |
   |---|---|---|
   | Equal | 150 m | 400 m |
   | One contained in the other | 75 m | 250 m |

   Within 30 m, a weaker shared word is enough. A rare identical name
   that is unique within 3 km is accepted at any distance, because FSA
   seafront pins can be 2 km off.
6. **Vetoes:** postcodes that both exist and differ; counterparts that are
   schools, parks, playgrounds, malls or shopping centres; café against
   restaurant where the categories conflict.
7. **Registers attach many-to-one:** several FSA records can belong to one
   place (old and new registration; store and in-store café).
8. **Same premises, different name, is not a match.** It is evidence the
   business may have changed, and goes to existence scoring.
9. **The answer key runs on every build.** OSM `fhrs:id` scores the
   FSA→OSM matcher each time. Stale ids go into a list of fixes for OSM,
   for people to review and apply by hand, never as an automated edit.
10. **Duplicates:** merge same-name places within 60 m inside the build,
    on both sides, before linking enrichment. Otherwise each copy picks
    up the same review or register row.

## Not done yet

- Finland has no answer key like `fhrs:id`. Servicemap ids in OSM, or PRH
  business ids, could serve. Check on the Actions run.
- Overture → OSM and ATP → OSM have no key. A sample of 100 each needs a
  person to read it.
- Chain-branch errors need the brand distance tested on a bigger city
  (London), on Actions.
