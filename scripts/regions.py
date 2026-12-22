"""Travel regions, assigned by state (Nick's region map, Dec 2026; South Central folded in Dec 21)."""

REGIONS = {
    "Northeast": ["ME", "NH", "VT", "MA", "RI", "CT"],
    "East": ["NY", "NJ", "PA", "DE", "MD", "DC"],
    "Appalachia": ["VA", "WV", "KY", "TN"],
    "Southeast": ["NC", "SC", "GA", "FL", "AL", "MS", "AR", "LA"],
    "Great Lakes": ["OH", "MI", "IN", "IL", "WI", "MN"],
    "Great Plains": ["ND", "SD", "NE", "KS", "IA", "MO", "OK"],
    "Southwest": ["AZ", "NM", "UT", "NV", "TX"],
    "Rocky Mountain": ["CO", "WY", "MT", "ID"],
    "Pacific Coast": ["WA", "OR", "CA"],
    "Alaska": ["AK"],
    "Pacific": ["HI", "AS", "GU", "MP"],
    "Caribbean": ["PR", "VI"],
}

STATE_TO_REGION = {s: r for r, states in REGIONS.items() for s in states}


def regions_for(states: list) -> list:
    out = []
    for s in states:
        r = STATE_TO_REGION.get(s)
        if r and r not in out:
            out.append(r)
    return out
