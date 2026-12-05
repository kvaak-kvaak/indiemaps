# Review-site dump: what the cuts kept, what they lost, and the Recommended badge

4 December 2026. Offline, from `docs/restaurants.parquet` (byte-identical to
`indiemaps/restaurants.parquet`). Scripts: `recommend.py`, `cut_v2.py`.

**Decided after this study (DECISIONS D4, D6, D7):**
- Three badges only (highly recommended, recommended, okay): no
  percentage and no review count.
- The dump is the least trusted source. Every field only fills a gap
  that OSM, ATP and other current sources leave.
- Takeout, delivery, wifi, television, waterfront, beach, drive thru,
  BYOB, private dining, cash only, card payments, gift cards and "quick
  bites" are dropped as too changeable.
- The dump id is not kept.

Section 2 describes the cut as it now stands. Sections 1 and 3 are the
evidence for those decisions.

## 1. The October cut lost no data by mistake, but dropped things search needs

The cuts are `indiemaps/data/ta-parts` (24 countries) and
`data/ta-extract.parquet` (UK and Finland).

- **Rows:** exactly the 15,790 rows without coordinates were dropped
  (1,627 in the UK and Finland). Every other row is there.
- **Values:** in every row kept, price level, meals, cuisines, the three
  diet flags, opening hours, keywords and the five review counts are
  identical to the original.
- **Columns:** 17 dropped on purpose, plus one merge. The ones that matter
  for search are listed below, with counts for the UK and Finland only.

| Dropped | UK + FI rows | Search use |
|---|---|---|
| **Halal** (special_diets) | 4,968 | "halal near me" |
| **Kosher** (special_diets) | 61 | "kosher" |
| **Takeout** | 24,162 | "takeaway" |
| **Reservations** | 23,358 | "book a table" |
| **Serves Alcohol / Full Bar / Wine and Beer** | 19,405 / 13,866 / 4,930 | "drinks", "cocktails", "licensed" |
| **Free Wifi** | 12,417 | "cafe with wifi" |
| **Delivery** | 7,451 | "delivery" |
| **Television** | 3,762 | "watch the football" |
| **Card payments** (credit cards, Visa, Mastercard, Amex, Discover, digital) | 13,500 and smaller | card info |
| **Cash Only** | 1,117 | card info |
| **Private Dining** | 1,519 | "private room" |
| **Family style** | 853 | family search |
| **Non-smoking** | 610 | |
| **Waterfront / Beach** | 358 / 83 | "waterfront restaurant" |
| **Drive Thru** | 335 | "drive thru" |
| **BYOB** | 300 | "BYOB" |
| **Place types in top_tags only:** Quick Bites, Dessert, Bakeries, Speciality Food Market | 22,132 / 3,215 / 1,906 / 253 | "dessert", "bakery" |
| **Cuisines in top_tags only** (Cantonese, Szechuan, Hong Kong and others) | about 3,000 | cuisine search |
| **Diet flags marked N while the tags say yes** (whole dump) | vegetarian 1,288, vegan 290, gluten-free 114 | small fix |
| **The dump's own row id** (`restaurant_link`) | all | stable key; the builders hash name + coordinates instead |

**Merged, not lost:** the five parking values became one "Parking".

**Kept but never shown:** outdoor seating, highchairs, parking, buffet,
jazz bar and sports bar. Fresh puts them in its search tags, but the
Sailfish card shows only cuisines, the three diets, wheelchair, dog,
playground and live music.

**Dropped, and fine to leave out:**
- review averages and subscores (food, service, value, atmosphere);
- popularity ranks, price_range, claimed, language columns;
- awards. In the UK and Finland these include 7 three-star, 17 two-star
  and 147 one-star Michelin listings and 108 Bib Gourmand, but Michelin
  changes yearly and this is an old snapshot, so showing stars would
  mislead.

**Coverage is thin, so a missing tag means "unknown", never "no":**
- only 29% of rows have any feature at all;
- dog-friendly is marked on 1,498 UK and Finland places;
- OSM tags (`dog=yes`, `outdoor_seating=yes`, `diet:vegan=yes`) must be
  combined with these.

## 2. New cut (`cut_v2.py`)

`data/ta-v2/country=*/part.parquet`: all 1,083,397 rows (those without
coordinates flagged), 49.5 MB in all. The old cut was 87 MB.

| Column | Contents |
|---|---|
| `name`, `address`, `city`, `lat`, `lon`, `has_coords` | Identity and position |
| `price_level` | Unchanged |
| `cuisines` | The cuisines column, plus cuisines found only in top_tags |
| `kinds` | Dessert, Bakeries, Speciality Food Market |
| `diets` | vegetarian, vegan, gluten_free, halal, kosher (UK + FI: 77,559 / 43,787 / 43,239 / 4,969 / 61) |
| `amenities` | 22 feature values as slugs. UK + FI: wheelchair_accessible 26,189, reservations 23,358, serves_alcohol 19,405, highchairs_available 17,644, outdoor_seating 12,461, parking (5 kinds), live_music 1,835, dog_friendly 1,498, buffet, playgrounds, sports_bars, jazz_bar; also seating, table_service, family_style, non_smoking |
| `meals` | Includes "After-hours", for late-night search |
| `keywords` | Dishes: "sunday roast" 4,464, "fish and chips" 4,916, "scones" 2,012, … |
| `hours_json` | The raw opening-hours JSON |
| `badge` | `highly_recommended` (UK + FI 7,566), `recommended` (25,256), `okay` (40,852) or null |

### Search words to fields

Where the column says OSM, the key is the OSM tag with the same meaning.
Search treats the two sources the same, and OSM wins on conflict.

| People type | Field | OSM key |
|---|---|---|
| vegan, vegetarian, gluten free, coeliac | diets | `diet:vegan`, `diet:vegetarian`, `diet:gluten_free` |
| halal, kosher | diets | `diet:halal`, `diet:kosher` |
| dog friendly, dogs allowed | dog_friendly | `dog=yes` |
| wheelchair, accessible | wheelchair_accessible | `wheelchair=yes` |
| outdoor seating, beer garden, terrace | outdoor_seating | `outdoor_seating=yes` |
| book a table | reservations | `reservation=yes` |
| high chair, kids | highchairs_available, playgrounds | `highchair=yes` |
| live music, jazz | live_music, jazz_bar | `live_music=yes` |
| sports bar | sports_bars | — |
| drinks, cocktails, licensed | serves_alcohol, full_bar, wine_and_beer; meals "Drinks" | — |
| breakfast, brunch, late night | meals | — |
| cheap, fine dining | price_level | — |
| dessert, bakery | kinds | — |
| buffet | buffet | — |
| a dish ("sunday roast") | keywords, after removing filler such as "lovely meal", "best indian" and "the pub" | — |

## 3. The Recommended badge: why so many, and the fix

**Today, both Kartat apps** (`harbour-kartat/src/carddetails.cpp:235`, and
`IndiemapsDetailsStore.kt:230` in Android v14) show the badge when Fresh's
`weighted` score is at least 65 and there are 5 or more reviews.

`weighted` is the average star rating rescaled so 1 star is 0 and 5 stars
is 100. A score of 65 is 3.6 stars. Places on this site average 4.13 stars
(UK and Finland median), so most pass.

**OG's rule** pulls each place towards an assumed rating of 4.125 and then
asks for 4.0. Places with few reviews start above the line.

| Rule | UK + FI places with 5+ reviews that get the badge | All UK + FI places |
|---|---|---|
| Apps today: weighted ≥ 65 | **77%** | 60% |
| OG: rating pulled towards 4.125, ≥ 4.0 | 61% | 48% |
| Proposed **Recommended**: lower bound ≥ 80% | **24%** | 18.5% |
| Proposed **Highly recommended**: lower bound ≥ 90% | **5.5%** | 4.3% |

**Proposal: keep the thumbs-up and the percentage; change only what earns
the badge.**

- **Thumbs-up and percentage, as now:** "👍 89% positive · ~120 reviews".
  The share of reviews rated very good or excellent, unadjusted. Under 5
  reviews, keep the "fewer than 5 reviews" caveat.
- **Badge input: a cautious lower bound (Wilson, 95%) on that share.** It
  penalises thin evidence automatically, so no separate minimum review
  count is needed.
  - **Recommended:** bound ≥ 80%. That means at least 11 reviews if all
    are positive, 90% positive at 50 reviews, or 85% at 200.
  - **Highly recommended:** bound ≥ 90%. That means at least 25 reviews if
    all are positive, 98% at 50, or 94% at 200.
- **Ordering:** the same bound replaces `rec_bayes` for sorting browse
  lists.
- **No rebuild needed for today's apps.** Fresh's packs already carry this
  number as `scores.wilson` (×100). The fix in each app is a two-line
  change: `wilson >= 80` for Recommended, `wilson >= 90` for Highly
  recommended.

Across all 24 countries the same thresholds give 18% and 3.5% of places
with 5+ reviews.

## 4. One open question

The dump was scraped from a review site. Whether its contents can go into
public packs is plan decision 3, still open.

Until that is decided:
- keep everything from it in its own namespace (`ta_*`, or a separate
  details layer), so it can be withdrawn without a rebuild;
- never write it into OSM.
