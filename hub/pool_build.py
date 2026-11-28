"""hub pool_build [--out pool.json] [--per-industry 8]: the deterministic client-cell pool for batch 2+ (reviewer ruling 26 Nov).

Rule: a cell = (industry, country set, client profile); cells are unique; each industry is used at most 8 times corpus-wide (batch 1 and
every hub assignment count). Industries are plain business sectors; held-out industries are removed later by `hub assign` against the
hub's plain list (whole words), never here. Deterministic: same inputs -> the same pool, in the same order."""
from __future__ import annotations

import argparse
import hashlib
import json
import os

INDUSTRIES = """aerospace components machining | agricultural machinery dealership | air ambulance and medical transport | airport ground handling |
animal feed milling | apparel retail chain | aquaculture and seafood processing | architectural ironmongery distribution | art supplies wholesale |
asset finance and leasing | auction house | audio-visual installation | auto glass repair network | bakery café chain | bathroom and kitchen fit-out |
battery recycling | beverage bottling | bicycle manufacturing and retail | biotech contract research | boat building | book publishing |
botanical garden and visitor centre | brewery and pub estate | bridge and tunnel maintenance | building products manufacturing | bus and coach operator |
cable and wire manufacturing | call-centre outsourcing | car rental | carpet and flooring manufacturing | catering equipment supply | cement and aggregates |
ceramics and tableware | charity shop network | chemical distribution | childcare nurseries group | cinema chain | civil engineering contractor |
cleaning and facilities services | clinical laboratory network | cloud hosting provider | coastal ferry operator | cold-chain logistics | commercial printing |
community housing association | concrete precast manufacturing | conference and events venue | construction equipment hire | contact lens manufacturing |
cosmetics manufacturing | courier and parcel delivery | credit union | cruise ship services | cybersecurity consultancy | dairy cooperative |
data-centre construction | dental practice group | department store | diagnostic imaging centres | distillery | domestic appliance repair |
drone survey services | e-commerce fulfilment | electrical contracting | electric vehicle charging operator | electronics contract manufacturing |
elevator installation and maintenance | energy retail | environmental consultancy | equestrian centre | eyewear retail | fashion design house |
fertiliser production | film and TV production | fire protection services | fitness club chain | flight training school | floristry wholesale |
food service distribution | football academy | forestry and sawmilling | foundry and metal casting | franchise restaurant group | fruit and vegetable packing |
funeral services | furniture manufacturing | games studio | garden centre chain | gas distribution network | glass container manufacturing |
golf resort | grain storage and trading | greenhouse growing | hair and beauty salons | hearing care clinics | heat pump installation |
heavy haulage | home builder | hospice care | hotel group | HVAC services | ice cream manufacturing | industrial cleaning chemicals |
industrial valves manufacturing | infrastructure asset management | interior design studio | jewellery retail | language school group |
laundry and linen services | law firm | leisure centre trust | library services | lighting design and manufacture | livestock auction market |
locksmith and security hardware | luxury watch retail | machine tool distribution | management consultancy | marina operator | market research agency |
meat processing | medical device distribution | mental health services provider | metal recycling | microbrewery group | mobile network retailer |
modular building manufacturer | motorsport team | music festival promoter | nursing agency | office furniture supply | offshore wind services |
optical lens laboratory | orchestra and concert hall | organic farm cooperative | packaging design agency | paint and coatings manufacturing |
parking operator | pest control services | pet food manufacturing | pet store chain | pharmacy chain | photography studio group |
physiotherapy clinics | pipeline inspection | plant nursery | plastics injection moulding | plumbing merchants | port operator |
precision optics | private bank | private hospital | property management | public relations agency | pulp and tissue mill |
quarry operator | radio station network | rail freight operator | rail maintenance contractor | real estate agency | recruitment agency |
recycling and waste management | refrigeration engineering | rehabilitation clinic | renewable heat supplier | research charity | rope access services |
roofing contractor | rubber products manufacturing | salt production | satellite services | school uniform supplier | scrap metal trading |
security guarding services | seed breeding | semiconductor equipment servicing | serviced apartments | sheet metal fabrication | shoe manufacturing |
shopping centre management | signage manufacturing | ski resort | social care provider | solar panel installation | spa and wellness resort |
specialist steel stockholding | sporting goods wholesale | stationery manufacturing | steel construction | student accommodation provider |
sugar refining | supermarket chain | surveying practice | swimming pool construction | tea estate and packing | telecom tower services |
textile dyeing and finishing | theatre company | theme park | tile manufacturing | timber merchants | toy manufacturing | trade association |
translation services | travel agency group | tree surgery and arboriculture | tyre distribution | underwater engineering | uniform rental |
university press | used car marketplace | utility metering services | vaccine manufacturing | vending services | veterinary practice group |
video streaming service | vineyard and winery | vocational training provider | warehouse automation integrator | watch repair workshop |
water treatment chemicals | water utility | wedding venue group | wheelchair and mobility aids | wind turbine maintenance | wine importer |
window and door manufacturing | wool processing | yacht charter | youth hostel network | zoo and wildlife park"""

COUNTRY_SETS = [["United Kingdom"], ["Ireland"], ["United States"], ["Canada"], ["Australia"], ["New Zealand"], ["India"], ["Singapore"],
                ["South Africa"], ["United Arab Emirates"], ["Kenya"], ["Malaysia"], ["United Kingdom", "Ireland"], ["United States", "Canada"],
                ["Australia", "New Zealand"], ["Singapore", "Malaysia"], ["India", "United Arab Emirates"], ["South Africa", "Botswana"],
                ["Kenya", "Uganda", "Tanzania"], ["Netherlands", "Belgium"], ["United Kingdom", "Netherlands"], ["Philippines"], ["Hong Kong"],
                ["Nigeria", "Ghana"], ["Saudi Arabia"], ["Mexico", "United States"]]
SIZES = ["~120 staff", "~350 staff", "~800 staff", "~1,800 staff", "~4,500 staff", "~12,000 staff"]
SHAPES = ["one employing company", "two employing companies", "a holding company and three operating subsidiaries",
          "one employing company per country", "a parent company with a separate services company", "a group of four employing companies"]


def industries():
    return [x.strip() for x in INDUSTRIES.replace("\n", " ").split("|") if x.strip()]


def _h(*a):
    return int(hashlib.sha256("\x1f".join(a).encode()).hexdigest(), 16)


def plausible(industry, countries, table=None):
    """config/plausibility.json (reviewer ruling 27 Nov): geography/climate-bound industries only; every other industry is free."""
    if table is None:
        table = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "plausibility.json")))
    r = table.get(industry)
    if not r:
        return True
    if "any_of" in r and not set(countries) & set(r["any_of"]):
        return False
    if "none_of" in r and set(countries) & set(r["none_of"]):
        return False
    return True


def build(per_industry=8):
    out = []
    for ind in industries():
        used = set()
        for k in range(per_industry):
            i = _h(ind, str(k), "c") % len(COUNTRY_SETS)
            while tuple(COUNTRY_SETS[i]) in used:                  # a different country set per cell of one industry
                i = (i + 1) % len(COUNTRY_SETS)
            tries = 0
            while not plausible(ind, COUNTRY_SETS[i]) and tries < len(COUNTRY_SETS):
                i = (i + 1) % len(COUNTRY_SETS); tries += 1
                while tuple(COUNTRY_SETS[i]) in used and tries < len(COUNTRY_SETS):
                    i = (i + 1) % len(COUNTRY_SETS); tries += 1
            if tries >= len(COUNTRY_SETS) or tuple(COUNTRY_SETS[i]) in used:
                break                                          # fewer than 8 plausible country sets for this industry
            used.add(tuple(COUNTRY_SETS[i]))
            cs = COUNTRY_SETS[i]
            shape = SHAPES[_h(ind, str(k), "s") % len(SHAPES)]
            if len(cs) > 1 and shape == "one employing company":
                shape = "one employing company per country"
            prof = f"{ind}, {SIZES[_h(ind, str(k), 'z') % len(SIZES)]}, {shape}"
            out.append({"industry": ind, "countries": cs, "client_profile": prof})
    # interleave so consecutive cells differ in industry (assign takes cells in order of least-used industry, then pool order)
    out.sort(key=lambda c: (_h(c["industry"], ",".join(c["countries"]), "o") % 10_000))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="hub pool_build")
    ap.add_argument("--out", default="pool.json"); ap.add_argument("--per-industry", type=int, default=8)
    a = ap.parse_args()
    p = build(a.per_industry)
    json.dump(p, open(os.path.expanduser(a.out), "w"), indent=1, ensure_ascii=False)
    print(len(p), "cells,", len(industries()), "industries")
