"""Category scope and mapping to OSM tags, kept in one place (PLAN 5.1, stage 2)."""

POI_KEYS = ('amenity', 'shop', 'tourism', 'leisure', 'craft', 'office', 'healthcare', 'club')
LIFECYCLE = ('disused', 'was', 'abandoned', 'closed', 'demolished', 'razed')

# Mapped objects that are not places a person visits as a venue.
NOT_VENUE = {
    'amenity': {'post_box', 'bench', 'parking', 'parking_space', 'parking_entrance', 'telephone',
                'waste_basket', 'bicycle_parking', 'recycling', 'vending_machine', 'charging_station', 'atm',
                'shelter', 'drinking_water', 'grit_bin', 'waste_disposal', 'post_depot', 'parcel_locker',
                'motorcycle_parking', 'bbq', 'clock', 'loading_dock', 'letter_box', 'water_point',
                'public_bookcase', 'money_transfer', 'hunting_stand', 'feeding_place',
                'lounger', 'fountain', 'watering_place', 'ticket_validator', 'compressed_air'},
    'leisure': {'pitch', 'picnic_table', 'slipway', 'track', 'firepit', 'outdoor_seating',
                'common', 'bleachers', 'swimming_area', 'fitness_station', 'bandstand'},
    'tourism': {'information', 'picnic_site', 'artwork'},
}
# Static places (D21): they don't open and close like businesses, so OSM's mapping alone pins them,
# however old its last edit. Not EV chargers (private networks come and go), and not car parks until
# the apps have a category switch for them (with driving guidance).
STATIC = {
    'railway': {'station', 'halt'}, 'public_transport': {'station'}, 'aeroway': {'aerodrome', 'terminal'},
    'amenity': {'bus_station', 'ferry_terminal', 'school', 'college', 'university', 'kindergarten', 'townhall',
                'library', 'hospital', 'police', 'fire_station', 'courthouse', 'place_of_worship', 'community_centre',
                'toilets'},
    'leisure': {'park', 'garden', 'nature_reserve', 'playground'},
    'natural': {'beach'},
    'tourism': {'attraction', 'museum', 'viewpoint', 'zoo', 'aquarium', 'theme_park', 'hotel', 'camp_site',
                'caravan_site'},
    'historic': {'castle', 'monument', 'memorial', 'ruins', 'fort', 'city_gate', 'manor'},
}
# Keys read only for static places; the rest of STATIC is under POI_KEYS.
STATIC_KEYS = ('railway', 'public_transport', 'aeroway', 'natural', 'historic')
SMALL_MEMORIALS = {'plaque', 'blue_plaque', 'bench', 'stolperstein'}
# Static places OSM often leaves unnamed get their kind as a name.
UNNAMED = {('amenity', 'toilets'): 'Toilets', ('leisure', 'playground'): 'Playground',
           ('amenity', 'bicycle_rental'): 'City bikes'}
# Never the target of a name match: shared names with nearby businesses are common.
VETO = {'amenity': {'school', 'kindergarten', 'college', 'university', 'childcare'},
        'leisure': {'park', 'pitch', 'playground', 'nature_reserve', 'garden', 'common'}}
# A station, terminal, shopping centre or market lends its name to the shops inside it ('Gail's
# Liverpool Street Station' is not the station): it is the target of an equal name only.
HOST = {'railway': {'station', 'halt'}, 'public_transport': {'station'}, 'aeroway': {'terminal', 'aerodrome'},
        'shop': {'mall'}, 'amenity': {'marketplace'}}


def primary(tags):
    """(key, value) of the main category tag, or None."""
    for k in POI_KEYS:
        v = tags.get(k)
        if v and v not in ('yes', 'no'):
            return k, v
    for k in STATIC_KEYS:
        v = tags.get(k)
        if v in STATIC[k] and not (k == 'aeroway' and v == 'aerodrome' and not tags.get('iata')) \
                and not (k == 'historic' and v == 'memorial' and tags.get('memorial') in SMALL_MEMORIALS):
            return k, v
    return None


BUSINESS_KEYS = {'amenity', 'shop', 'craft', 'office', 'healthcare', 'club'}


def static(tags):
    """A static place (D21), unless private: its main tag is in STATIC, or it is a station, airport,
    beach or monument whose main tag is something else that isn't a business (the Pier Railway's
    Shore station is tourism=light_railway; a station café is not the station)."""
    tags = tags or {}
    if tags.get('access') in ('private', 'no'):
        return False
    p = primary(tags)
    if not p:
        return False
    if p[1] in STATIC.get(p[0], ()):
        return True
    return p[0] not in BUSINESS_KEYS and any(tags.get(k) in STATIC[k] for k in STATIC_KEYS)


# Eating, drinking and food shops count as one kind: the register files a pub as a
# restaurant and a Co-op food store as a retailer.
FOOD = {'amenity': {'restaurant', 'cafe', 'fast_food', 'pub', 'bar', 'ice_cream', 'food_court', 'biergarten',
                    'nightclub'},
        'shop': {'supermarket', 'convenience', 'bakery', 'butcher', 'greengrocer', 'deli', 'confectionery',
                 'pastry', 'alcohol', 'beverages', 'frozen_food', 'seafood', 'health_food', 'coffee', 'tea', 'wine',
                 'chocolate', 'cheese', 'farm', 'food'}}


def kind(tags):
    """'food', 'key=value', or None when the tags don't say."""
    p = primary(tags or {})
    if not p:
        return None
    return 'food' if p[1] in FOOD.get(p[0], ()) else f'{p[0]}={p[1]}'


def kind_conflict(a, b):
    """True when both kinds are known and differ (a Co-op food store and a Co-op funeral home)."""
    return bool(a and b and a != b)


# Parking zones of dockless bikes and scooters, not stations (Dott, Voi and Lime map thousands in Paris).
DOCKLESS = {'dropoff_point', 'free_floating'}


def search_only(tags):
    """A city-bike station (D26): searchable, never a map pin, as there are too many in some cities.
    A staffed rental shop (bicycle_rental=shop, or a shop tag) is a business like any other."""
    tags = tags or {}
    return primary(tags) == ('amenity', 'bicycle_rental') and tags.get('bicycle_rental') != 'shop' \
        and not tags.get('shop')


def apart(a, b):
    """True when one of two tag sets is a city-bike station and the other isn't: a station is named
    after its street or square, so it would join any venue named the same (Paris, 21 Dec)."""
    return search_only(a) != search_only(b)


def unnamed(tags):
    """A name for a place OSM leaves unnamed, or None: a city-bike station by its network."""
    p = primary(tags or {})
    if p == ('amenity', 'bicycle_rental'):
        return tags.get('network') or tags.get('operator') or UNNAMED[p]
    return UNNAMED.get(p)


def is_venue(tags):
    p = primary(tags)
    if p == ('amenity', 'bicycle_rental') and (tags or {}).get('bicycle_rental') in DOCKLESS:
        return False
    return bool(p) and p[1] not in NOT_VENUE.get(p[0], ())


def lifecycle(tags):
    """'disused:shop=bakery' style closure tag, or None."""
    for k, v in tags.items():
        pre, _, rest = k.partition(':')
        if pre in LIFECYCLE and rest in POI_KEYS and v and v != 'no':
            return f'{k}={v}'
    return None


def vetoed(tags):
    return any(tags.get(k) in vals for k, vals in VETO.items())


HOST_OVERTURE = {'train_station', 'railway_station', 'metro_station', 'light_rail_and_subway_stations', 'bus_station',
                 'airport', 'airport_terminal', 'shopping_mall', 'shopping_center', 'public_market', 'farmers_market'}


def host(tags):
    t = tags or {}
    return any(t.get(k) in vals for k, vals in HOST.items()) or t.get('overture:category') in HOST_OVERTURE


# Overture taxonomy primary category -> OSM tags. Unlisted categories keep
# overture:category only; they still match and show, but get no OSM type.
OVERTURE = {
    'restaurant': {'amenity': 'restaurant'}, 'cafe': {'amenity': 'cafe'}, 'coffee_shop': {'amenity': 'cafe'},
    'bar': {'amenity': 'bar'}, 'pub': {'amenity': 'pub'}, 'cocktail_bar': {'amenity': 'bar'},
    'wine_bar': {'amenity': 'bar'}, 'fast_food_restaurant': {'amenity': 'fast_food'},
    'pizza_restaurant': {'amenity': 'restaurant', 'cuisine': 'pizza'},
    'indian_restaurant': {'amenity': 'restaurant', 'cuisine': 'indian'},
    'chinese_restaurant': {'amenity': 'restaurant', 'cuisine': 'chinese'},
    'italian_restaurant': {'amenity': 'restaurant', 'cuisine': 'italian'},
    'thai_restaurant': {'amenity': 'restaurant', 'cuisine': 'thai'},
    'turkish_restaurant': {'amenity': 'restaurant', 'cuisine': 'turkish'},
    'japanese_restaurant': {'amenity': 'restaurant', 'cuisine': 'japanese'},
    'fish_and_chips_restaurant': {'amenity': 'fast_food', 'cuisine': 'fish_and_chips'},
    'burger_restaurant': {'amenity': 'fast_food', 'cuisine': 'burger'},
    'chicken_restaurant': {'amenity': 'fast_food', 'cuisine': 'chicken'},
    'sandwich_shop': {'amenity': 'fast_food', 'cuisine': 'sandwich'},
    'ice_cream_shop': {'amenity': 'ice_cream'}, 'bakery': {'shop': 'bakery'},
    'hotel': {'tourism': 'hotel'}, 'bed_and_breakfast': {'tourism': 'guest_house'},
    'guest_house': {'tourism': 'guest_house'}, 'hostel': {'tourism': 'hostel'},
    'pharmacy': {'amenity': 'pharmacy'}, 'dentist': {'amenity': 'dentist'}, 'doctor': {'amenity': 'doctors'},
    'general_dentistry': {'amenity': 'dentist'}, 'veterinarian': {'amenity': 'veterinary'},
    'optician': {'shop': 'optician'}, 'hospital': {'amenity': 'hospital'},
    'supermarket': {'shop': 'supermarket'}, 'grocery_store': {'shop': 'convenience'},
    'convenience_store': {'shop': 'convenience'}, 'butcher_shop': {'shop': 'butcher'},
    'liquor_store': {'shop': 'alcohol'}, 'florist': {'shop': 'florist'}, 'clothing_store': {'shop': 'clothes'},
    'shoe_store': {'shop': 'shoes'}, 'jewelry_store': {'shop': 'jewelry'}, 'book_store': {'shop': 'books'},
    'hardware_store': {'shop': 'hardware'}, 'furniture_store': {'shop': 'furniture'},
    'mobile_phone_store': {'shop': 'mobile_phone'}, 'electronics_store': {'shop': 'electronics'},
    'charity_organization': {'shop': 'charity'}, 'thrift_store': {'shop': 'charity'},
    'hair_salon': {'shop': 'hairdresser'}, 'barber': {'shop': 'hairdresser'}, 'beauty_salon': {'shop': 'beauty'},
    'nail_salon': {'shop': 'beauty', 'beauty': 'nails'}, 'tattoo_and_piercing': {'shop': 'tattoo'},
    'pet_store': {'shop': 'pet'}, 'car_dealer': {'shop': 'car'}, 'automotive_repair': {'shop': 'car_repair'},
    'auto_repair': {'shop': 'car_repair'}, 'gas_station': {'amenity': 'fuel'}, 'car_wash': {'amenity': 'car_wash'},
    'bank_credit_union': {'amenity': 'bank'}, 'bank': {'amenity': 'bank'}, 'post_office': {'amenity': 'post_office'},
    'library': {'amenity': 'library'}, 'museum': {'tourism': 'museum'}, 'art_gallery': {'tourism': 'gallery'},
    'movie_theater': {'amenity': 'cinema'}, 'theatre': {'amenity': 'theatre'}, 'church_cathedral': {'amenity': 'place_of_worship'},
    'gym': {'leisure': 'fitness_centre'}, 'fitness_trainer': {'leisure': 'fitness_centre'},
    'swimming_pool': {'leisure': 'sports_centre', 'sport': 'swimming'}, 'park': {'leisure': 'park'},
    'school': {'amenity': 'school'}, 'elementary_school': {'amenity': 'school'}, 'high_school': {'amenity': 'school'},
    'college_university': {'amenity': 'university'}, 'child_care_and_day_care': {'amenity': 'childcare'},
    'real_estate_agent': {'office': 'estate_agent'}, 'lawyer': {'office': 'lawyer'},
    'accountant': {'office': 'accountant'}, 'insurance_agency': {'office': 'insurance'},
    'dry_cleaning': {'shop': 'dry_cleaning'}, 'laundromat': {'shop': 'laundry'},
    'funeral_services_and_cemeteries': {'shop': 'funeral_directors'}, 'travel_agents': {'shop': 'travel_agency'},
}


# Overture has hundreds of leaf categories. Past the exact table above, these rules
# recognise venues by name; categories naming a trade or a back-office service never
# make a venue on their own (they are mostly home and office addresses).
OVERTURE_NOT_VENUE = ('service', 'supplier', 'manufacturer', 'contractor', 'agency', 'company', 'consult',
                      'b2b', 'designer', 'planning', 'broker', 'wholesale', 'building_supply', 'caterer',
                      'delivery', 'installation', 'repair_and_maintenance', 'organization', 'office_')
OVERTURE_EXTRA = {
    'food_truck': {'amenity': 'fast_food'}, 'food_truck_stand': {'amenity': 'fast_food'},
    'food_stand': {'amenity': 'fast_food'}, 'tea_room': {'amenity': 'cafe'}, 'brewpub': {'amenity': 'pub'},
    'gastropub': {'amenity': 'pub'}, 'brewery': {'craft': 'brewery'}, 'winery': {'craft': 'winery'},
    'distillery': {'craft': 'distillery'}, 'dessert_shop': {'shop': 'confectionery'},
    'custom_cakes_shop': {'shop': 'pastry'}, 'cupcake_shop': {'shop': 'pastry'}, 'donut_shop': {'shop': 'pastry'},
    'candy_store': {'shop': 'confectionery'}, 'chocolatier': {'shop': 'chocolate'},
    'spa': {'shop': 'beauty'}, 'tanning_salon': {'shop': 'beauty', 'beauty': 'tanning'},
    'pet_groomer': {'shop': 'pet_grooming'}, 'doctors_office': {'amenity': 'doctors'},
    'dental_clinic': {'amenity': 'dentist'}, 'outpatient_care_facility': {'amenity': 'clinic'},
    'physical_therapy': {'healthcare': 'physiotherapist'}, 'chiropractic': {'healthcare': 'alternative'},
    'osteopathic_medicine': {'healthcare': 'alternative'}, 'music_venue': {'amenity': 'music_venue'},
    'performing_arts_venue': {'amenity': 'theatre'}, 'community_center': {'amenity': 'community_centre'},
    'yoga_studio': {'leisure': 'fitness_centre'}, 'dance_studio': {'leisure': 'dance'},
    'martial_arts_club': {'leisure': 'sports_centre'}, 'betting_center': {'shop': 'bookmaker'},
    'auto_dealer': {'shop': 'car'}, 'used_auto_dealer': {'shop': 'car'}, 'tire_dealer_and_repair': {'shop': 'tyres'},
    'funeral_service': {'shop': 'funeral_directors'}, 'travel_agent': {'shop': 'travel_agency'},
    'laundry_service': {'shop': 'laundry'}, 'motel': {'tourism': 'motel'}, 'resort': {'tourism': 'hotel'},
    'holiday_park': {'tourism': 'caravan_site'}, 'campground': {'tourism': 'camp_site'},
    'historic_site': {'tourism': 'attraction'}, 'nursery_and_gardening_store': {'shop': 'garden_centre'},
    'bookstore': {'shop': 'books'}, 'eyewear_store': {'shop': 'optician'},
}
WORSHIP = ('place_of_worship', 'church', 'mosque', 'synagogue', 'temple', 'gurdwara')


def overture_tags(category):
    """OSM tags for an Overture category: exact table, named extras, then patterns; {} if not a venue."""
    c = category or ''
    if c in OVERTURE:
        return dict(OVERTURE[c])
    if c in OVERTURE_EXTRA:
        return dict(OVERTURE_EXTRA[c])
    if not c or any(w in c for w in OVERTURE_NOT_VENUE):
        return {}
    if c.endswith('_restaurant'):
        cuisine = c[:-len('_restaurant')]
        return {'amenity': 'restaurant', **({'cuisine': cuisine} if '_' not in cuisine else {})}
    if c.endswith('_cafe') or c.startswith('cafe_') or c.startswith('coffee_'):
        return {'amenity': 'cafe'}
    if c.endswith('_pub'):
        return {'amenity': 'pub'}
    if c.endswith('_bar') or c.startswith('bar_'):
        return {'amenity': 'cafe'} if c == 'juice_bar' else {'amenity': 'bar'}
    if c.endswith('_bakery'):
        return {'shop': 'bakery'}
    if any(c == w or c.startswith(w + '_') or c.endswith('_' + w) for w in WORSHIP):
        return {'amenity': 'place_of_worship'}
    if c.endswith('_hotel') or c.startswith('hotel_'):
        return {'tourism': 'hotel'}
    if c.endswith('_salon'):
        return {'shop': 'beauty'}
    for end in ('_store', '_shop', '_boutique'):
        if c.endswith(end):
            # The kind, as OSM writes it: health_food_store -> shop=health_food.
            return {'shop': 'clothes'} if 'clothing' in c else {'shop': c[:-len(end)]}
    return {}


def retag(rows):
    """Re-derive tags from each source's own category, so rule changes need no refetch."""
    for r in rows.get('overture', []):
        r['tags'] = {k: v for k, v in r['tags'].items() if k in ('name', 'brand')}
        r['tags'].update(from_overture(r['extra'].get('category')))
    for r in rows.get('fsa', []):
        r['tags'] = dict(FSA_TYPES.get(r['extra'].get('business_type'), {}))
    return rows


def from_overture(category):
    tags = overture_tags(category)
    if category:
        tags['overture:category'] = category
    return tags


# FSA BusinessType -> OSM tags. FSA rows never create places; tags only steer matching.
FSA_TYPES = {
    'Restaurant/Cafe/Canteen': {'amenity': 'restaurant'}, 'Takeaway/sandwich shop': {'amenity': 'fast_food'},
    'Pub/bar/nightclub': {'amenity': 'pub'}, 'Retailers - supermarkets/hypermarkets': {'shop': 'supermarket'},
    'Retailers - other': {'shop': 'yes'}, 'Hotel/bed & breakfast/guest house': {'tourism': 'hotel'},
    'Other catering premises': {'amenity': 'restaurant'},
    # Out of scope as places, but typed so a school's kitchen meets the school, not a cafe.
    'School/college/university': {'amenity': 'school'},
}
FSA_OUT_OF_SCOPE = {'Mobile caterer', 'School/college/university', 'Hospitals/Childcare/Caring Premises',
                    'Manufacturers/packers', 'Distributors/Transporters', 'Farmers/growers', 'Importers/Exporters'}
