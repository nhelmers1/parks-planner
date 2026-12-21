"""Score each park 0 to 10 on each interest tag.

Scores come from what the NPS publishes about each park: its activities,
topics, name, description and the places inside it (trailheads, overlooks,
waterfalls and so on). Each rule adds points; the total is capped at 10.
Hand corrections live in data/tag_overrides.json and always win.
"""
import math
import re

TAGS = [
    "Hiking", "Waterfalls", "Wildlife", "Geology", "Mountains", "Desert",
    "Canyons", "Caves", "Coast and beaches", "Lakes", "Rivers", "Forests",
    "Scenic drive", "Stargazing", "History", "Native American sites",
    "Civil War and military", "Camping", "Water sports", "Snow and winter",
]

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
    "Native American sites": [
        ("topic", {"Native American Heritage"}, 3),
        ("topic", {"Archeology", "Cliff Dwellings", "Ruins", "Heiau", "Indigenous and Native Warrior",
                   "Pacific Islander Heritage", "Tribal Conflicts"}, 1),
        ("place", r"petroglyph|pictograph|pueblo|kiva|cliff dwelling|mound|ruin|heiau|ancestral|rock art", 3),
        ("text", r"native|tribe|tribal|indigenous|american indian|pueblo|ancestral|petroglyph|cliff dwelling|"
                 r"mound|hopi|navajo|cherokee|lakota|apache|hawaiian|alaska native|archeolog", 3),
    ],
    "Civil War and military": [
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
    "Civil War and military": r"battlefield|military|\bfort\b|\bwar\b",
    "Native American sites": r"pueblo|mounds?|ruins|cliff dwelling|petroglyph|indian|native|chaco|aztec|hohokam",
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
