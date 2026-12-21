"""Familiar travel regions, assigned by state."""

REGIONS = {
    "New England": ["ME", "NH", "VT", "MA", "RI", "CT"],
    "Mid-Atlantic": ["NY", "NJ", "PA", "DE", "MD", "DC"],
    "Southeast": ["VA", "WV", "NC", "SC", "GA", "FL"],
    "South": ["KY", "TN", "AL", "MS", "AR", "LA"],
    "Great Lakes": ["OH", "MI", "IN", "IL", "WI", "MN"],
    "Great Plains": ["ND", "SD", "NE", "KS", "IA", "MO", "OK"],
    "Texas": ["TX"],
    "Southwest": ["AZ", "NM", "UT", "NV"],
    "Rocky Mountains": ["CO", "WY", "MT", "ID"],
    "Pacific Northwest": ["WA", "OR"],
    "California": ["CA"],
    "Alaska": ["AK"],
    "Hawaii and Pacific": ["HI", "AS", "GU", "MP"],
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
