"""Interest groups, main categories and sub-categories (agreed Dec 2026).

Order here is the order shown in the app: groups in a set order, main
categories alphabetical within a group, sub-categories alphabetical within
a category. Ids are stable keys used in the data; names are what people see.
"""
import re

GROUPS = [
    ("Landscapes and nature", [
        ("Canyons", ["Big canyon views", "Mountain canyons and valleys", "River gorges", "Slot canyons"]),
        ("Caves", ["Guided cave tours", "Lava tubes", "Wild caving"]),
        ("Coast and beaches", ["Islands", "Lighthouses", "Rocky coast and tide pools", "Sandy beaches", "Sea cliffs"]),
        ("Desert", ["Badlands", "Desert plants", "Red rock country", "Sand dunes"]),
        ("Forests", ["Fall colors", "Giant and old-growth trees", "Rainforest"]),
        ("Geology", ["Fossils", "Hoodoos and spires", "Natural arches and windows", "Volcanic and geothermal features"]),
        ("Lakes", ["Alpine lakes", "Paddling lakes", "Scenic lakes"]),
        ("Mountains", ["Alpine meadows and basins", "Glaciers", "High peaks", "Mountain overlooks",
                       "Rolling forested mountains", "Rugged mountains"]),
        ("Rivers", ["Calm rivers", "River overlooks", "River recreation", "Whitewater"]),
        ("Waterfalls", ["Cascades and multi-tiered falls", "Roadside and easy-access waterfalls", "Tall waterfalls",
                        "Waterfall hikes"]),
        ("Wildlife", ["Birds", "Large mammals", "Marine life", "Rare or unusual species"]),
    ]),
    ("Activities", [
        ("Camping", ["Backcountry camping", "Dispersed camping", "Drive-up campgrounds", "RV-friendly"]),
        ("Hiking", ["Backpacking", "Day hikes", "Easy walks", "Remote hiking", "Strenuous hikes"]),
        ("Scenic drive", ["Backroads and 4x4", "Famous scenic roads", "Mountain passes", "Overlooks and pullouts"]),
        ("Snow and winter", ["Skiing and snowboarding", "Snowshoeing", "Winter hiking", "Winter scenery"]),
        ("Stargazing", ["Astronomy programs", "Dark sky parks", "Milky Way viewing", "Northern lights"]),
        ("Water sports", ["Boating and fishing", "Kayaking and canoeing", "Snorkeling and diving", "Swimming"]),
    ]),
    ("History and culture", [
        ("History", ["Civil rights and social history", "Colonial and Revolutionary era", "Industry and engineering",
                     "Pioneer and Western history", "Presidents and famous people"]),
        ("Indigenous history and culture", ["Cliff dwellings and pueblos", "Living cultures today",
                                            "Mounds and earthworks", "Rock art"]),
        ("Military history", ["Civil War", "Forts", "Revolutionary War", "World wars and later"]),
    ]),
]


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


CATEGORIES = [c for _, cats in GROUPS for c, _ in cats]            # names
SUBS = {c: subs for _, cats in GROUPS for c, subs in cats}         # name -> sub names


def sub_id(category: str, sub: str) -> str:
    return f"{slug(category)}/{slug(sub)}"


def as_json() -> list:
    """The structure the app reads, with ids."""
    return [{
        "name": g,
        "categories": [{
            "id": slug(c), "name": c,
            "subs": [{"id": sub_id(c, s), "name": s} for s in subs],
        } for c, subs in cats],
    } for g, cats in GROUPS]
