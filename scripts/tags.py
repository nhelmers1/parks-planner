"""Score each park 0 to 10 on each interest tag.

Scores come from what the NPS publishes about each park: its activities,
topics, name, description and the places inside it (trailheads, overlooks,
waterfalls and so on). Each rule adds points; the total is capped at 10.
Hand corrections live in data/tag_overrides.json and always win.
"""
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from categories import CATEGORIES as TAGS  # noqa: E402

# Each rule: (kind, pattern-or-names, points)
#   act   - NPS activity names
#   topic - NPS topic names
#   text  - regex over park name + description
#   place - regex over place titles + tags; points scale with how many match
#   desig - regex over the park designation
RULES = {
    "Hiking": [
        ("act", {"Hiking"}, 2), ("act", {"Backcountry Hiking"}, 2), ("act", {"Front-Country Hiking"}, 1),
        ("act", {"Off-Trail Permitted Hiking"}, 1), ("topic", {"Trails"}, 1),
        ("place", r"trailhead|\btrail\b", 3), ("desig", r"Scenic Trail", 3),
        ("text", r"\bhik(e|ing)|\btrails?\b|backcountry", 1),
    ],
    "Waterfalls": [
        ("topic", {"Waterfalls"}, 4), ("place", r"\bfalls\b|waterfall|cascade", 5),
        ("text", r"waterfall|\bfalls\b|cascade", 3),
    ],
    "Wildlife": [
        ("act", {"Wildlife Watching"}, 2), ("act", {"Birdwatching"}, 1), ("topic", {"Animals"}, 1),
        ("topic", {"Birds", "Fish", "Unique Species", "Endangered", "Rare"}, 0.5),
        ("topic", {"Elk", "Bison", "Wolves", "Whales", "Cats (wild)", "Alligators or Crocodiles",
                   "Horses (wild)", "Tortoises and Turtles"}, 1),
        ("place", r"wildlife|\bbears?\b|\belk\b|bison|wolf|wolves|bird|whale|moose", 2),
        ("text", r"wildlife|grizzl|\bbears?\b|\belk\b|bison|moose|wolves|caribou|whales?|alligator|manatee|bighorn", 2),
        ("desig", r"Preserve|Seashore|Lakeshore", 1),
    ],
    "Geology": [
        ("topic", {"Geology"}, 2),
        ("topic", {"Rock Landscapes and Features", "Volcanoes", "Fossils and Paleontology", "Geothermal",
                   "Glaciers", "Canyons and Canyonlands", "Caves, Caverns and Karst", "Arches", "Dunes",
                   "Hot Springs", "Geysers", "Petrified Wood", "Buttes", "Plateaus and Mesas",
                   "Impact Craters", "Ancient Seas", "Dinosaur", "Mineral Deposits"}, 1),
        ("place", r"geyser|hot spring|\bpool\b|arch\b|hoodoo|formation|volcan|crater|lava|fossil|"
                  r"glacier|dune|butte|mesa|canyon|cave|basin|paintpot|terrace", 3),
        ("text", r"geolog|volcan|lava|geyser|hot spring|glacier|canyon|arch(es)?\b|hoodoo|dunes?|fossil|"
                 r"rock formation|cave|cavern|erosion|cliffs?|sandstone|petrified|crater", 2),
    ],
    "Mountains": [
        ("topic", {"Mountains"}, 3), ("topic", {"Glaciers", "Volcanoes", "Coniferous Forests", "Tundra"}, 1),
        ("act", {"Mountain Climbing", "Climbing", "Ice Climbing"}, 1),
        ("place", r"peak|summit|mount|\bmt\.?\b|pass\b|ridge", 3),
        ("text", r"mountain|\bpeaks?\b|summit|alpine|\brange\b|sierra|rockies|appalachian|cascade|volcano", 2),
    ],
    "Desert": [
        ("text", r"desert|sonoran|mojave|chihuahuan|great basin|arid|cactus|saguaro|joshua tree|slickrock|red rock", 4),
        ("topic", {"Dunes", "Plateaus and Mesas", "Buttes", "Canyons and Canyonlands", "Arches"}, 1),
        ("place", r"desert|cactus|dune|wash\b|mesa|butte", 2),
    ],
    "Canyons": [
        ("topic", {"Canyons and Canyonlands"}, 4), ("act", {"Canyoneering"}, 2),
        ("place", r"canyon|gorge|narrows", 3), ("text", r"canyon|gorge|narrows", 3),
    ],
    "Caves": [
        ("topic", {"Caves, Caverns and Karst"}, 5), ("act", {"Caving"}, 3),
        ("place", r"\bcaves?\b|cavern|grotto|sinkhole|lava tube", 3), ("text", r"\bcaves?\b|cavern|karst|lava tube", 3),
    ],
    "Coast and beaches": [
        ("topic", {"Coasts, Islands and Atolls", "Oceans"}, 2), ("topic", {"Lighthouses", "Coral Reefs", "Estuaries and Mangroves"}, 1),
        ("act", {"Saltwater Swimming", "Surfing", "Saltwater Fishing", "Snorkeling"}, 1),
        ("desig", r"Seashore", 4),
        ("place", r"beach|coast|shore|lighthouse|tide ?pool|cove\b|bay\b|island", 2),
        ("text", r"beach|coast|seashore|ocean|island|shoreline|tidepool|reef|\bbay\b|gulf", 2),
    ],
    "Lakes": [
        ("topic", {"Lakes"}, 3), ("act", {"Freshwater Swimming"}, 1), ("desig", r"Lakeshore", 4),
        ("place", r"\blake\b|pond|reservoir", 3), ("text", r"\blakes?\b|reservoir", 2),
    ],
    "Rivers": [
        ("topic", {"River and Riparian"}, 2), ("topic", {"Watersheds", "Headwaters", "Water Trails"}, 1),
        ("act", {"Whitewater Rafting", "Tubing", "River Tubing", "Canoeing"}, 1),
        ("desig", r"River|Riverway", 4),
        ("place", r"\briver\b|creek|rapids|boat launch|put-in", 2), ("text", r"\brivers?\b|creek|rapids", 2),
    ],
    "Forests": [
        ("topic", {"Forests and Woodlands"}, 2), ("topic", {"Coniferous Forests", "Deciduous Forests", "Rainforest"}, 1.5),
        ("place", r"forest|grove|woods|redwood|sequoia", 2),
        ("text", r"forest|woodland|redwood|sequoia|old-growth|rainforest|grove", 3),
    ],
    "Scenic drive": [
        ("act", {"Scenic Driving"}, 4), ("act", {"Self-Guided Tours - Auto"}, 2), ("topic", {"Scenic Views"}, 1),
        ("topic", {"Roads, Routes and Highways"}, 1), ("desig", r"Parkway", 5),
        ("place", r"overlook|viewpoint|scenic|pullout|vista|drive", 2), ("text", r"scenic drive|parkway|\bdrive\b|road", 1),
    ],
    "Stargazing": [
        ("act", {"Stargazing", "Astronomy"}, 3), ("topic", {"Night Sky", "Astronomy"}, 2), ("topic", {"Aurora Borealis"}, 2),
        ("text", r"dark sky|night sky|stargaz|milky way|aurora", 3),
    ],
    "History": [
        ("desig", r"Histor|Memorial|Battlefield|Military|Monument", 3),
        ("act", {"Living History", "Museum Exhibits", "Guided Tours", "Cultural Demonstrations",
                 "Historic Weapons Demonstration", "Reenactments", "First Person Interpretation"}, 0.5),
        ("topic", {"Architecture and Building", "Colonization and Settlement", "Westward Expansion", "Presidents",
                   "Social Movements", "Civil Rights", "Industry", "Immigration", "Explorers and Expeditions",
                   "Women's History", "African American Heritage", "Archeology", "Forts", "Ruins"}, 0.5),
        ("place", r"histor|\bhouse\b|cabin|fort\b|building|homestead|ruin|museum|cemetery|monument|memorial", 2),
        ("text", r"histor|heritage|legacy|centur|\b1[6-9]\d\d\b|preserv(es|ing) the", 2),
    ],
    "Indigenous history and culture": [
        ("topic", {"Native American Heritage"}, 3),
        ("topic", {"Archeology", "Cliff Dwellings", "Ruins", "Heiau", "Indigenous and Native Warrior",
                   "Pacific Islander Heritage", "Tribal Conflicts"}, 1),
        ("place", r"petroglyph|pictograph|pueblo|kiva|cliff dwelling|mound|ruin|heiau|ancestral|rock art", 3),
        ("text", r"native|tribe|tribal|indigenous|american indian|pueblo|ancestral|petroglyph|cliff dwelling|"
                 r"mound|hopi|navajo|cherokee|lakota|apache|hawaiian|alaska native|archeolog", 3),
    ],
    "Military history": [
        ("topic", {"Civil War"}, 3),
        ("topic", {"Wars and Conflicts", "Military", "Battlefields", "American Revolution", "World War II",
                   "Forts", "Coastal Defenses", "War of 1812", "Indian and Frontier Wars", "World War I"}, 1),
        ("desig", r"Battlefield|Military", 5),
        ("place", r"battle|fort\b|cannon|artillery|earthwork|regiment|monument to|trench", 2),
        ("text", r"civil war|battle|revolution|war of 1812|world war|military|\bfort\b|soldier|siege|army|navy", 3),
    ],
    "Camping": [
        ("act", {"Camping"}, 2), ("act", {"Backcountry Camping", "Car or Front Country Camping", "RV Camping",
                                         "Group Camping", "Canoe or Kayak Camping"}, 1),
        ("place", r"campground|campsite|camp\b", 3),
    ],
    "Water sports": [
        ("act", {"Paddling", "Kayaking", "Canoeing", "Boating", "Swimming", "Stand Up Paddleboarding", "Sailing",
                 "Motorized Boating", "Whitewater Rafting", "SCUBA Diving", "Snorkeling", "Surfing",
                 "Jet Skiing", "Water Skiing", "Tubing"}, 0.8),
        ("place", r"boat|launch|marina|swim|beach|paddl|kayak|canoe", 2),
        ("desig", r"Recreation Area|Seashore|Lakeshore|River", 2),
    ],
    "Snow and winter": [
        ("act", {"Skiing", "Snowshoeing", "Cross-Country Skiing", "Snowmobiling", "Snow Play", "Ice Skating",
                 "Dog Sledding", "Downhill Skiing", "Snow Tubing", "Ice Climbing"}, 1),
        ("topic", {"Glaciers", "Arctic", "Tundra", "Aurora Borealis"}, 1),
        ("text", r"snow|glacier|winter|ski|arctic|ice field|icefield", 2),
    ],
}


# Words in a park's own name are a strong signal (Grand Canyon, Wind Cave).
NAME_HINTS = {
    "Waterfalls": r"falls", "Canyons": r"canyon|gorge", "Caves": r"\bcaves?\b|cavern",
    "Coast and beaches": r"seashore|island|beach|coast|\bbay\b|reef", "Lakes": r"\blakes?\b|lakeshore",
    "Rivers": r"river|riverway", "Forests": r"forest|redwood|sequoia|woods",
    "Mountains": r"mountain|\bmount\b|peak|glacier|rocky|alps", "Desert": r"desert|dunes|joshua|saguaro|sands|death valley",
    "Geology": r"volcan|crater|cave|canyon|arches|fossil|petrified|dune|hot springs|badlands|lava|geolog",
    "Scenic drive": r"parkway|scenic|drive", "History": r"histor|memorial|battlefield|heritage",
    "Military history": r"battlefield|military|\bfort\b|\bwar\b",
    "Indigenous history and culture": r"pueblo|mounds?|ruins|cliff dwelling|petroglyph|indian|native|chaco|aztec|hohokam",
}
NAME_POINTS = 5


def desert_points(lat, lon, states) -> int:
    """Rough desert geography: the Southwest, the California deserts, west Texas."""
    if lat is None or lon is None or not states:
        return 0
    if set(states) <= {"AZ", "NM", "NV", "UT"}:
        return 4
    if states == ["CA"] and lat < 37.5 and lon > -118.6:
        return 5
    if "TX" in states and lon < -101:
        return 4
    if set(states) & {"CO", "WY", "ID", "OR", "WA"} and lon < -104 and lat < 44.5:
        return 1
    return 0


def _count_places(pattern: re.Pattern, places: list) -> int:
    n = 0
    for p in places:
        hay = " ".join([p.get("title") or ""] + list(p.get("tags") or []))
        if pattern.search(hay):
            n += 1
    return n


def score_park(park: dict, places: list) -> dict:
    """park: the raw NPS park record. places: raw places in this park."""
    acts = {a["name"] for a in park.get("activities", [])}
    topics = {t["name"] for t in park.get("topics", [])}
    text = f"{park.get('fullName', '')} {park.get('description', '')}"
    desig = park.get("designation") or ""
    name = park.get("fullName", "")
    try:
        lat, lon = float(park.get("latitude")), float(park.get("longitude"))
    except (TypeError, ValueError):
        lat = lon = None
    states = [x for x in (park.get("states") or "").split(",") if x]

    scores = {}
    for tag, rules in RULES.items():
        total = 0.0
        for kind, what, pts in rules:
            if kind == "act":
                total += pts * len(acts & what)
            elif kind == "topic":
                total += pts * len(topics & what)
            elif kind == "desig":
                if re.search(what, desig, re.I):
                    total += pts
            elif kind == "text":
                if re.search(what, text, re.I):
                    total += pts
            elif kind == "place":
                n = _count_places(re.compile(what, re.I), places)
                if n:
                    # 1 match = 40% of the points, 10+ matches = full points
                    total += pts * min(1.0, 0.4 + 0.6 * math.log10(n))
        if tag in NAME_HINTS and re.search(NAME_HINTS[tag], name, re.I):
            total += NAME_POINTS
        if tag == "Desert":
            total += desert_points(lat, lon, states)
        scores[tag] = int(min(10, round(total)))
    return scores


# ----- Sub-categories -------------------------------------------------------
# Same rule kinds as above, plus:
#   name  - regex over the park's own name
#   state - set of state codes
A, T, X, P, D, N, S = "act", "topic", "text", "place", "desig", "name", "state"

SUB_RULES = {
    "Canyons": {
        "Big canyon views": [(N, r"canyon", 6), (P, r"\brim\b|canyon (overlook|view)|point\b", 4),
                             (T, {"Canyons and Canyonlands"}, 3)],
        "Mountain canyons and valleys": [(X, r"glacial valley|glacier[- ]carved|u-shaped|valley floor|deep valleys?", 5),
                                         (P, r"valley (view|overlook)", 3)],
        "River gorges": [(N, r"gorge", 6), (X, r"gorge|river canyon|carved by", 5), (P, r"gorge", 3)],
        "Slot canyons": [(X, r"slot canyon|narrows", 6), (P, r"slot|narrows", 5), (A, {"Canyoneering"}, 4)],
    },
    "Caves": {
        "Guided cave tours": [(N, r"cave|cavern", 6), (X, r"cave tours?|cavern", 4), (P, r"cave tour|cavern", 4)],
        "Lava tubes": [(X, r"lava tube", 8), (P, r"lava tube", 8)],
        "Wild caving": [(A, {"Caving"}, 6), (X, r"wild cave|spelunk", 4)],
    },
    "Coast and beaches": {
        "Islands": [(N, r"island", 6), (X, r"island", 4), (P, r"island", 3)],
        "Lighthouses": [(T, {"Lighthouses"}, 6), (P, r"lighthouse|light station", 6)],
        "Rocky coast and tide pools": [(P, r"tide ?pool", 6), (X, r"rocky (coast|shore)|tide ?pool", 5)],
        "Sandy beaches": [(P, r"beach", 5), (D, r"Seashore", 4), (A, {"Saltwater Swimming"}, 3)],
        "Sea cliffs": [(X, r"sea cliff|bluffs|cliffs", 4), (P, r"cliff|bluff", 3)],
    },
    "Desert": {
        "Badlands": [(N, r"badlands", 8), (X, r"badlands", 6), (P, r"badland", 4)],
        "Desert plants": [(X, r"cactus|cacti|saguaro|joshua|yucca|ocotillo|desert (plant|bloom|wildflower)", 6),
                          (P, r"cactus|cacti|garden|joshua", 3)],
        "Red rock country": [(X, r"red rock|sandstone|slickrock|red cliffs|colorado plateau", 6),
                             (S, {"UT", "AZ"}, 3), (P, r"rock", 1)],
        "Sand dunes": [(T, {"Dunes"}, 6), (X, r"dune", 6), (P, r"dune", 5)],
    },
    "Forests": {
        "Fall colors": [(T, {"Deciduous Forests"}, 6), (X, r"fall colou?r|autumn|hardwood", 5),
                        (S, {"ME", "NH", "VT", "MA", "CT", "RI", "NY", "PA", "VA", "WV", "NC", "TN", "KY",
                             "MI", "WI", "MN", "OH"}, 3)],
        "Giant and old-growth trees": [(X, r"redwood|sequoia|old-growth|giant trees|ancient trees", 8),
                                       (P, r"grove|big tree|giant", 4)],
        "Rainforest": [(T, {"Rainforest"}, 8), (X, r"rain ?forest", 8)],
    },
    "Geology": {
        "Fossils": [(T, {"Fossils and Paleontology"}, 7), (T, {"Dinosaur", "Petrified Wood"}, 3),
                    (X, r"fossil|dinosaur|petrified", 6), (P, r"fossil", 4)],
        "Hoodoos and spires": [(X, r"hoodoo|spire|pinnacle|tower", 6), (P, r"hoodoo|spire|pinnacle", 5)],
        "Natural arches and windows": [(T, {"Arches"}, 7), (X, r"\barch(es)?\b|natural bridge", 6),
                                       (P, r"\barch\b|natural bridge|window", 5)],
        "Volcanic and geothermal features": [(T, {"Volcanoes", "Geothermal", "Geysers"}, 5), (T, {"Hot Springs"}, 3),
                                             (X, r"volcan|lava|geyser|hot spring|crater|cinder", 6),
                                             (P, r"geyser|lava|crater|hot spring|fumarole|cinder", 5)],
    },
    "Lakes": {
        "Alpine lakes": [(X, r"alpine|glacial lake|mountain lake|subalpine", 3), (P, r"\blake\b", 3),
                         (T, {"Mountains", "Glaciers"}, 2)],
        "Paddling lakes": [(A, {"Kayaking", "Canoeing", "Paddling"}, 2), (P, r"\blake\b", 3)],
        "Scenic lakes": [(T, {"Lakes"}, 4), (P, r"\blake\b", 4), (N, r"lake", 5)],
    },
    "Mountains": {
        "Alpine meadows and basins": [(T, {"Meadows", "Tundra"}, 4), (X, r"alpine|meadow|basin", 4), (P, r"meadow", 4)],
        "Glaciers": [(T, {"Glaciers"}, 8), (X, r"glacier", 6), (P, r"glacier", 5)],
        "High peaks": [(P, r"peak|summit|mount|\bmt\.?\b", 5), (X, r"highest|peak|summit|\b1[0-9],\d{3}\b", 4)],
        "Mountain overlooks": [(P, r"overlook|viewpoint|vista", 3), (T, {"Mountains"}, 3), (T, {"Scenic Views"}, 2)],
        "Rolling forested mountains": [(X, r"blue ridge|appalachian|smoky|smokies|forested (ridges|mountains|slopes)|rolling (hills|mountains)|ozark|ouachita", 5)],
        "Rugged mountains": [(T, {"Mountains"}, 4), (T, {"Wilderness"}, 2), (X, r"rugged|jagged|range", 4)],
    },
    "Rivers": {
        "Calm rivers": [(A, {"Canoeing", "Kayaking", "Tubing", "River Tubing", "Paddling"}, 2), (D, r"River", 4),
                        (T, {"Water Trails"}, 3)],
        "River overlooks": [(P, r"river.*(overlook|view)|overlook", 3), (X, r"river", 3)],
        "River recreation": [(A, {"Fishing", "Freshwater Fishing", "Paddling", "Boating", "Fly Fishing"}, 1.5),
                             (P, r"boat launch|river access|put-in|landing", 4)],
        "Whitewater": [(A, {"Whitewater Rafting"}, 8), (X, r"whitewater|white water|rapids", 6), (P, r"rapids", 4)],
    },
    "Waterfalls": {
        "Cascades and multi-tiered falls": [(X, r"cascade|tier", 6), (P, r"cascade", 5), (P, r"\bfalls\b", 2)],
        "Roadside and easy-access waterfalls": [(P, r"falls (overlook|viewpoint|view)", 5), (P, r"\bfalls\b", 3),
                                                (A, {"Scenic Driving"}, 1)],
        "Tall waterfalls": [(X, r"tallest|highest (waterfall|falls)|plunge", 6), (P, r"\bfalls\b", 3)],
        "Waterfall hikes": [(P, r"falls.*trail|trail.*falls", 7), (P, r"\bfalls\b", 3)],
    },
    "Wildlife": {
        "Birds": [(A, {"Birdwatching"}, 5), (T, {"Birds"}, 4), (X, r"\bbird", 3)],
        "Large mammals": [(T, {"Elk", "Bison", "Wolves", "Cats (wild)", "Horses (wild)"}, 3),
                          (X, r"\bbears?\b|grizzl|\belk\b|bison|moose|caribou|bighorn|wolves|deer|pronghorn", 5)],
        "Marine life": [(T, {"Whales", "Coral Reefs"}, 3), (A, {"Snorkeling", "SCUBA Diving"}, 3),
                        (X, r"whale|\bseals?\b|sea lion|manatee|coral|marine|sea turtle|dolphin", 6)],
        "Rare or unusual species": [(T, {"Endangered", "Rare", "Unique Species"}, 3),
                                    (X, r"endangered|rare|endemic|only place", 4)],
    },
    "Camping": {
        "Backcountry camping": [(A, {"Backcountry Camping"}, 7), (A, {"Canoe or Kayak Camping"}, 3),
                                (P, r"backcountry", 2)],
        "Dispersed camping": [(X, r"dispersed", 6), (D, r"Preserve|Recreation Area", 2),
                              (A, {"Backcountry Camping"}, 2)],
        "Drive-up campgrounds": [(A, {"Car or Front Country Camping"}, 7), (P, r"campground", 5)],
        "RV-friendly": [(A, {"RV Camping"}, 8)],
    },
    "Hiking": {
        "Backpacking": [(A, {"Backcountry Hiking"}, 5), (A, {"Backcountry Camping"}, 3), (P, r"backcountry", 2)],
        "Day hikes": [(A, {"Hiking"}, 4), (P, r"trailhead", 4)],
        "Easy walks": [(A, {"Front-Country Hiking", "Self-Guided Tours - Walking"}, 3),
                       (P, r"nature trail|loop|boardwalk|\bwalk\b", 4)],
        "Remote hiking": [(T, {"Wilderness"}, 4), (A, {"Off-Trail Permitted Hiking"}, 4), (S, {"AK"}, 4)],
        "Strenuous hikes": [(P, r"summit|peak|steep|strenuous", 4), (T, {"Mountains"}, 3),
                            (X, r"strenuous|summit", 3)],
    },
    "Scenic drive": {
        "Backroads and 4x4": [(A, {"Auto Off-Roading", "ATV Off-Roading"}, 6),
                              (X, r"4x4|high.clearance|four-wheel|unpaved|dirt road", 6)],
        "Famous scenic roads": [(A, {"Scenic Driving"}, 4), (D, r"Parkway", 7),
                                (X, r"scenic drive|road|highway|parkway", 3)],
        "Mountain passes": [(P, r"\bpass\b", 6), (X, r"\bpass\b", 3), (T, {"Mountains"}, 2)],
        "Overlooks and pullouts": [(P, r"overlook|viewpoint|vista|pullout", 6)],
    },
    "Snow and winter": {
        "Skiing and snowboarding": [(A, {"Skiing", "Cross-Country Skiing", "Downhill Skiing"}, 3), (X, r"\bski", 3)],
        "Snowshoeing": [(A, {"Snowshoeing"}, 7)],
        "Winter hiking": [(A, {"Snowshoeing", "Cross-Country Skiing"}, 2), (X, r"winter", 3)],
        "Winter scenery": [(X, r"snow|winter|glacier", 4), (T, {"Glaciers"}, 2)],
    },
    "Stargazing": {
        "Astronomy programs": [(A, {"Astronomy"}, 6), (X, r"astronomy program|night sky program|star party", 4)],
        "Dark sky parks": [(X, r"dark sky|international dark", 7), (T, {"Night Sky"}, 4)],
        "Milky Way viewing": [(A, {"Stargazing"}, 4), (T, {"Night Sky"}, 3)],
        "Northern lights": [(T, {"Aurora Borealis"}, 9), (S, {"AK"}, 4), (X, r"aurora", 6)],
    },
    "Water sports": {
        "Boating and fishing": [(A, {"Boating", "Motorized Boating", "Fishing", "Freshwater Fishing",
                                     "Saltwater Fishing", "Fly Fishing"}, 1.5)],
        "Kayaking and canoeing": [(A, {"Kayaking", "Canoeing", "Paddling", "Stand Up Paddleboarding"}, 2)],
        "Snorkeling and diving": [(A, {"Snorkeling", "SCUBA Diving"}, 5)],
        "Swimming": [(A, {"Swimming", "Freshwater Swimming", "Saltwater Swimming"}, 3), (P, r"beach|swim", 3)],
    },
    "History": {
        "Civil rights and social history": [(T, {"Civil Rights", "Social Movements", "Voting Rights and Suffrage",
                                                 "Abolition Movement", "Women's History", "Enslavement"}, 2),
                                            (X, r"civil rights|segregation|suffrage|slavery|enslave", 5)],
        "Colonial and Revolutionary era": [(T, {"American Revolution", "Colonization and Settlement",
                                                "Colonial/European Contact Conflicts"}, 3),
                                           (X, r"colonial|revolution|\b1[67]\d\d\b", 4)],
        "Industry and engineering": [(T, {"Industry", "Engineering", "Trains and Railroads", "Mining", "Canals",
                                          "Dams", "Factories", "Science, Technology and Innovation", "Mills"}, 2),
                                     (X, r"industr|\bmills?\b|railroad|canal|mining|engineer|invent", 4)],
        "Pioneer and Western history": [(T, {"Westward Expansion", "Homesteading", "Ranches", "The Gold Rush",
                                             "Explorers and Expeditions"}, 2.5),
                                        (X, r"pioneer|frontier|homestead|ranch|gold rush|cowboy|westward", 4)],
        "Presidents and famous people": [(T, {"Presidents"}, 6), (T, {"Birthplace"}, 3),
                                         (X, r"president|home of|birthplace|life of|boyhood", 4)],
    },
    "Indigenous history and culture": {
        "Cliff dwellings and pueblos": [(T, {"Cliff Dwellings"}, 8), (X, r"cliff dwelling|pueblo|kiva", 7),
                                        (P, r"pueblo|kiva|cliff dwelling|ruin", 5)],
        "Living cultures today": [(X, r"tribe|tribal|living|contemporary|hawaiian|alaska native|today", 4),
                                  (T, {"Native American Heritage", "Pacific Islander Heritage"}, 3)],
        "Mounds and earthworks": [(X, r"mound|earthwork", 8), (P, r"mound", 5)],
        "Rock art": [(X, r"petroglyph|pictograph|rock art", 8), (P, r"petroglyph|pictograph|rock art|panel", 6)],
    },
    "Military history": {
        "Civil War": [(T, {"Civil War"}, 7), (X, r"civil war|confedera|union army", 6)],
        "Forts": [(T, {"Forts"}, 5), (T, {"Coastal Defenses"}, 3), (N, r"\bfort\b", 6), (P, r"\bfort\b", 4)],
        "Revolutionary War": [(T, {"American Revolutionary War"}, 6), (T, {"American Revolution"}, 3),
                              (X, r"revolutionary war|continental army", 6)],
        "World wars and later": [(T, {"World War II", "World War I", "Cold War", "Korean War", "Vietnam War"}, 4),
                                 (X, r"world war|pearl harbor|cold war|vietnam|korean war", 6)],
    },
}


def _rule_points(rules: list, park: dict, places: list) -> float:
    acts = {a["name"] for a in park.get("activities", [])}
    topics = {t["name"] for t in park.get("topics", [])}
    name = park.get("fullName", "")
    text = f"{name} {park.get('description', '')}"
    desig = park.get("designation") or ""
    states = {x for x in (park.get("states") or "").split(",") if x}
    total = 0.0
    for kind, what, pts in rules:
        if kind == A:
            total += pts * len(acts & what)
        elif kind == T:
            total += pts * len(topics & what)
        elif kind == D:
            total += pts if re.search(what, desig, re.I) else 0
        elif kind == X:
            total += pts if re.search(what, text, re.I) else 0
        elif kind == N:
            total += pts if re.search(what, name, re.I) else 0
        elif kind == S:
            total += pts if states & what else 0
        elif kind == P:
            n = _count_places(re.compile(what, re.I), places)
            if n:
                total += pts * min(1.0, 0.4 + 0.6 * math.log10(n))
    return total


SUB_MIN_EVIDENCE = 3  # automatic sub-scores below this are treated as no evidence


def score_subs(park: dict, places: list, main: dict, main_is_fixed: bool) -> tuple:
    """Return (sub_scores keyed by "Category/Sub", adjusted main scores).

    Automatic sub-scores need real evidence (a score of 3 or more from the
    rules); anything weaker is set to 0 rather than guessed. A sub-category
    never scores above its main category when the main score was set by hand.
    For automatic scores, a strong sub-category lifts the main score, so the
    main score is never below its best sub-category.
    """
    main = dict(main)
    subs = {}
    for cat, rules_by_sub in SUB_RULES.items():
        raw = {s: _rule_points(r, park, places) for s, r in rules_by_sub.items()}
        raw = {s: (v if v >= SUB_MIN_EVIDENCE else 0) for s, v in raw.items()}
        best = max(raw.values()) if raw else 0
        if not main_is_fixed:
            main[cat] = int(max(main[cat], min(10, round(best))))
        cap = main[cat]
        for s, v in raw.items():
            subs[f"{cat}/{s}"] = int(min(cap, round(v)))
    return subs, main
