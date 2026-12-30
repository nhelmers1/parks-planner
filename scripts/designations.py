"""Plain-English park types for US state areas whose source label is a code ("SL", "3102")
or says next to nothing ("State land"). The area's own name decides when it can."""
import re

# Looked for in the name, first match wins.
NAME_LABELS = [
    (r"state natural reserve", "State Natural Reserve"),
    (r"estuarine research reserve", "Estuarine Research Reserve"),
    (r"ecological reserve", "Ecological Reserve"),
    (r"state vehicular recreation area", "State Vehicular Recreation Area"),
    (r"state recreation site", "State Recreation Site"),
    (r"state reservation", "State Reservation"),
    (r"state reserve", "State Reserve"),
    (r"recreation area", "State Recreation Area"),
    (r"\bzoo\b", "Zoo"),
    (r"museum|heritage center", "Museum"),
    (r"historic site|light station|quincy house|fort sisseton", "State Historic Site"),
    (r"\bwilderness$", "State Wilderness"),
    (r"wild forest$|canoe area$", "Wild Forest"),
    (r"campground$", "State Campground"),
    (r"ski center$", "Ski Center"),
    (r"\btrail$|trail of the", "Trail"),
    (r"parkway$|boulevard$", "Parkway"),
    (r"natural (environment )?area", "Natural Area"),
    (r"nature (center|area)", "Nature Area"),
    (r"conservation (area|corridor)", "Conservation Area"),
    (r"\b(reserve|preserve)\b", "Nature Preserve"),
    (r"\bstate park\b", "State Park"),
]
CODES = {
    "LP": "City Park", "MP": "City Park", "Park": "Park", "SREC": "Recreation Area", "SCA": "Conservation Area",
    "NAT": "Natural Area", "WMA": "State Wildlife Area", "SL": "State Land", "OTH": "State Land", "UK": "State Land",
    "3101": "State Park", "3102": "State Recreation Area", "3104": "State Historic Site", "3106": "Scenic River",
    "3110": "Conservation Area", "3156": "Nature Area", "3301": "State Wildlife Area",
    "FOREST PRESERVE": "Forest Preserve", "State land": "State Land",
}


def plain_designation(name, designation):
    d = (designation or "").strip()
    if d not in CODES and not re.fullmatch(r"\d+|[A-Z]{2,4}", d):
        return d.title() if d.isupper() else d
    if d not in ("LP", "MP", "Park"):
        for pattern, label in NAME_LABELS:
            if re.search(pattern, name, re.I):
                return label
    return CODES.get(d, "State Land")
