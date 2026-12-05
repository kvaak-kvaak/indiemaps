"""Category scope and mapping to OSM tags, kept in one place (PLAN 5.1, stage 2)."""

POI_KEYS = ('amenity', 'shop', 'tourism', 'leisure', 'craft', 'office', 'healthcare', 'club')
LIFECYCLE = ('disused', 'was', 'abandoned', 'closed', 'demolished', 'razed')

# Mapped objects that are not places a person visits as a venue.
NOT_VENUE = {
    'amenity': {'post_box', 'bench', 'parking', 'parking_space', 'parking_entrance', 'toilets', 'telephone',
                'waste_basket', 'bicycle_parking', 'recycling', 'vending_machine', 'charging_station', 'atm',
                'shelter', 'drinking_water', 'grit_bin', 'waste_disposal', 'post_depot', 'parcel_locker',
                'motorcycle_parking', 'bbq', 'clock', 'loading_dock', 'letter_box', 'water_point',
                'bicycle_rental', 'public_bookcase', 'money_transfer', 'hunting_stand', 'feeding_place',
                'lounger', 'fountain', 'watering_place', 'ticket_validator', 'compressed_air'},
    'leisure': {'pitch', 'playground', 'picnic_table', 'slipway', 'track', 'firepit', 'outdoor_seating',
                'common', 'bleachers', 'swimming_area', 'fitness_station', 'bandstand'},
    'tourism': {'information', 'viewpoint', 'picnic_site', 'artwork'},
}
# Never the target of a name match: shared names with nearby businesses are common.
VETO = {'amenity': {'school', 'kindergarten', 'college', 'university', 'childcare'},
        'leisure': {'park', 'pitch', 'playground', 'nature_reserve', 'garden', 'common'}}
STATION = {('railway', 'station'), ('railway', 'halt')}


def primary(tags):
    """(key, value) of the main category tag, or None."""
    for k in POI_KEYS:
        v = tags.get(k)
        if v and v not in ('yes', 'no'):
            return k, v
    for k, v in STATION:
        if tags.get(k) == v:
            return k, v
    return None


def is_venue(tags):
    p = primary(tags)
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


def from_overture(category):
    tags = dict(OVERTURE.get(category or '', {}))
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
