# Better sources for recommendations and venue details

5 December 2026. Desk research only: public documentation and news, no
crawling. Recheck the terms before building on any of them.

## Rule of thumb

A source is only usable if its data can be **stored and shipped in static
files**: the packs, search index and offline extracts. Live lookups with
per-user quotas don't fit an app that streams static files and works
offline. Each source below is judged on that first.

## Commercial APIs: not usable

| Source | What it offers | Why not |
|---|---|---|
| Google Places | Ratings, hours, photos | Free usage is capped per request type, then billed. Only the place id may be cached. Content can't be stored, and other Google APIs forbid use beside a non-Google map. |
| Tripadvisor Content API | Ratings, review excerpts | 5,000 free calls a month in total, with a card on file. Only the location id may be cached; "all other attributes may not be cached, stored, or indexed". Tripadvisor branding must be shown. |
| Yelp Places API | Ratings, review excerpts | Paid only, from $229 a month; the 30-day trial is for evaluation only. Weak outside the US. |
| Foursquare Places API | Ratings, tips, photos | Ratings and tips are Premium, paid fields; Pro endpoints are free up to 10,000 calls a month. |
| The Infatuation | Editorial picks and 0–10 ratings | No public API. Apple Maps gets it through a 2025 partnership (with the Michelin Guide and Golf Digest). Scraping would break their terms. |
| Deliveroo, Just Eat, Wolt, Foodora | Listings, menus, delivery | Partner APIs only, for restaurants pushing their own menus and orders. No listing API. |
| OpenTable, ResDiary, SevenRooms, TheFork and similar booking sites | Availability, booking | Partner or affiliate access only. |

## Usable, and better than the dump

**1. The restaurant's own website, read by the crawler on Actions.**
- *What it gives:* **"Book a table" and "Order" buttons** where the
  restaurant's site embeds or links a booking or delivery service.
  That shows the place takes reservations or delivers today; the dump's
  2021 flags couldn't. The same crawl yields the menu link and current
  hours.
- *Rights:* linking to a page is not copying data.
- *Fit:* it is the Phase 2 crawler, with more patterns to look for
  (booking widgets, delivery links).
- *Fields:* `reservation=yes` and `delivery=yes` in OSM terms, plus the
  links themselves.

**2. Distinctions from open data.**
- *Michelin:* stars and Bib Gourmand appear in OSM as `award:michelin`
  and in Wikidata (CC0) as "award received: Michelin star", often with
  dates. Few places, but authoritative, and kept current by editors. A
  card can say "Michelin star".
- *Wikivoyage:* the "Eat" listings (CC BY-SA 4.0) are traveller-curated
  picks with a budget, mid-range or splurge label. Being listed is a
  light recommendation; show it with attribution. Good in big cities,
  thin in small towns.

**3. Your own users' thumbs-up, stored in Mangrove.**
- *What it is:* Mangrove (Open Reviews Association) is an open review
  store keyed to OSM places, with reviews under CC BY 4.0 and a public
  API. Kartat would add a thumbs-up or thumbs-down next to the planned
  "Still here?" button and write it there.
- *How badges work:* the monthly build reads Mangrove and computes the
  same three badges with the same rule. As fresh votes arrive, the
  dump's badges fade out, as OG's decay design already intended.
- *Why it's best long term:* it is current, it can't be taken away, and
  it doesn't depend on anyone's API terms.
- *The catch:* it needs users, so the dump carries the badges until
  then.

**4. Foursquare open places, for existence rather than quality.**
- *What it is:* Foursquare's monthly open dataset (Apache 2.0) has
  `date_closed` and `date_refreshed` per place, plus categories and
  social links.
- *Use:* existence evidence; Vela Almanac already uses it. A large
  download, so Actions only.

## Recommended order

1. Crawler links (booking, delivery, menu): Phase 2, already planned.
2. Michelin from OSM and Wikidata: a small adapter; Wikivoyage after it.
3. Thumbs-up in Kartat, stored in Mangrove: app work alongside "Still here?".
4. Foursquare open places: with Almanac's base layer in Phase 1.

## Sources

- [Tripadvisor Content API FAQ](https://tripadvisor-content-api.readme.io/reference/faq)
- [Tripadvisor caching policy](https://tripadvisor-content-api.readme.io/reference/caching-policy)
- [Google Maps Platform service terms](https://cloud.google.com/maps-platform/terms/maps-service-terms)
- [Yelp Places API plans](https://scriptagc.wasmer.app/https_business_yelp_com/data/products/fusion)
- [TechCrunch on Yelp API charges, 2024](https://techcrunch.com/2024/08/02/yelps-lack-of-transparency-around-api-charges-angers-developers)
- [Foursquare pricing](https://location.foursquare.com/pricing/)
- [Foursquare Pay As You Go FAQs](https://docs.foursquare.com/developer/docs/pay-as-you-go-faqs)
- [FSQ OS Places schema](https://docs.foursquare.com/data-products/docs/places-os-data-schema)
- [Apple newsroom: expert sources in Apple Maps, May 2025](https://www.apple.com/newsroom/2025/05/apple-brings-insights-ratings-and-reviews-from-expert-sources-to-apple-maps/)
- [Wolt partner integrations](https://developer.wolt.com/docs/partner-integrations)
- [Deliveroo API docs](https://api-docs.deliveroo.com/v1.0/docs/introduction)
- [OSM wiki: award:michelin](https://wiki.openstreetmap.org/Key:award:michelin)
- [Wikidata: Michelin star](https://wikidp.org/Q20824563)
- [OSM wiki: Open Reviews Association](https://wiki.openstreetmap.org/wiki/Open_Reviews_Association)
