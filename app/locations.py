"""Locations for the UI pick list and for matching event locations.

Picking a STATE matches the state name and every city listed under it.
Picking a REGION (e.g. Delhi NCR) matches all of its cities.
Picking a CITY matches the city and its other spellings (Bangalore/Bengaluru...).
Add cities freely; matching is case-insensitive whole-word.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

# Other spellings / nearby areas that should count as the same city.
CITY_ALIASES: Dict[str, List[str]] = {
    "Bengaluru": ["bengaluru", "bangalore", "blr", "electronic city", "whitefield", "koramangala"],
    "Delhi": ["delhi", "new delhi"],
    "Gurugram": ["gurugram", "gurgaon"],
    "Mumbai": ["mumbai", "bombay", "powai", "andheri", "bandra"],
    "Navi Mumbai": ["navi mumbai"],
    "Chennai": ["chennai", "madras"],
    "Kolkata": ["kolkata", "calcutta"],
    "Kochi": ["kochi", "cochin", "ernakulam"],
    "Thiruvananthapuram": ["thiruvananthapuram", "trivandrum", "technopark"],
    "Puducherry": ["puducherry", "pondicherry"],
    "Vadodara": ["vadodara", "baroda"],
    "Prayagraj": ["prayagraj", "allahabad"],
    "Mysuru": ["mysuru", "mysore"],
    "Mangaluru": ["mangaluru", "mangalore"],
    "Visakhapatnam": ["visakhapatnam", "vizag"],
    "Varanasi": ["varanasi", "banaras", "benares"],
    "Hubballi": ["hubballi", "hubli"],
    "Belagavi": ["belagavi", "belgaum"],
    "Kozhikode": ["kozhikode", "calicut"],
    "Thrissur": ["thrissur", "trichur"],
    "Tiruchirappalli": ["tiruchirappalli", "trichy"],
    "Gandhinagar": ["gandhinagar", "gift city"],
    "Bhubaneswar": ["bhubaneswar", "bhubaneshwar"],
    "Greater Noida": ["greater noida"],
    "Pimpri-Chinchwad": ["pimpri", "chinchwad", "hinjewadi"],
    "Hyderabad": ["hyderabad", "secunderabad", "hitec city", "hitech city", "gachibowli"],
    "Guwahati": ["guwahati", "gauhati"],
    "Kanpur": ["kanpur", "cawnpore"],
    "Vellore": ["vellore", "katpadi"],
}

STATES: Dict[str, List[str]] = {
    "Andhra Pradesh": ["Visakhapatnam", "Vijayawada", "Guntur", "Tirupati", "Nellore", "Kakinada", "Amaravati"],
    "Arunachal Pradesh": ["Itanagar"],
    "Assam": ["Guwahati", "Silchar", "Dibrugarh", "Jorhat", "Tezpur"],
    "Bihar": ["Patna", "Gaya", "Bhagalpur", "Muzaffarpur"],
    "Chhattisgarh": ["Raipur", "Bhilai", "Bilaspur"],
    "Goa": ["Panaji", "Margao", "Vasco da Gama"],
    "Gujarat": ["Ahmedabad", "Gandhinagar", "Surat", "Vadodara", "Rajkot", "Anand", "Bhavnagar"],
    "Haryana": ["Gurugram", "Faridabad", "Panipat", "Ambala", "Sonipat", "Kurukshetra", "Hisar"],
    "Himachal Pradesh": ["Shimla", "Mandi", "Dharamshala", "Solan", "Hamirpur"],
    "Jharkhand": ["Ranchi", "Jamshedpur", "Dhanbad", "Bokaro"],
    "Karnataka": ["Bengaluru", "Mysuru", "Mangaluru", "Hubballi", "Belagavi", "Manipal", "Udupi", "Davangere"],
    "Kerala": ["Kochi", "Thiruvananthapuram", "Kozhikode", "Thrissur", "Kollam", "Kottayam", "Palakkad"],
    "Madhya Pradesh": ["Indore", "Bhopal", "Jabalpur", "Gwalior", "Ujjain"],
    "Maharashtra": ["Mumbai", "Navi Mumbai", "Thane", "Pune", "Pimpri-Chinchwad", "Nagpur", "Nashik",
                    "Aurangabad", "Kolhapur", "Solapur", "Lonavala"],
    "Manipur": ["Imphal"],
    "Meghalaya": ["Shillong"],
    "Mizoram": ["Aizawl"],
    "Nagaland": ["Kohima", "Dimapur"],
    "Odisha": ["Bhubaneswar", "Cuttack", "Rourkela", "Sambalpur", "Puri"],
    "Punjab": ["Mohali", "Ludhiana", "Amritsar", "Jalandhar", "Patiala", "Phagwara"],
    "Rajasthan": ["Jaipur", "Jodhpur", "Udaipur", "Kota", "Ajmer", "Bikaner", "Pilani"],
    "Sikkim": ["Gangtok"],
    "Tamil Nadu": ["Chennai", "Coimbatore", "Madurai", "Tiruchirappalli", "Vellore", "Salem", "Tirunelveli"],
    "Telangana": ["Hyderabad", "Warangal", "Karimnagar"],
    "Tripura": ["Agartala"],
    "Uttar Pradesh": ["Noida", "Greater Noida", "Ghaziabad", "Lucknow", "Kanpur", "Varanasi", "Prayagraj",
                      "Agra", "Meerut", "Aligarh", "Gorakhpur"],
    "Uttarakhand": ["Dehradun", "Haridwar", "Roorkee", "Haldwani"],
    "West Bengal": ["Kolkata", "Durgapur", "Siliguri", "Kharagpur", "Howrah", "Asansol"],
    # Union territories
    "Andaman and Nicobar Islands": ["Port Blair"],
    "Chandigarh": ["Chandigarh"],
    "Dadra and Nagar Haveli and Daman and Diu": ["Daman", "Silvassa"],
    "Delhi (NCT)": ["Delhi"],
    "Jammu and Kashmir": ["Srinagar", "Jammu"],
    "Ladakh": ["Leh"],
    "Lakshadweep": ["Kavaratti"],
    "Puducherry (UT)": ["Puducherry"],
}
STATE_ALIASES: Dict[str, List[str]] = {
    "Odisha": ["odisha", "orissa"],
    "Delhi (NCT)": ["delhi", "new delhi", "nct"],
    "Puducherry (UT)": ["puducherry", "pondicherry"],
    "Jammu and Kashmir": ["jammu and kashmir", "jammu & kashmir", "j&k"],
    "Tamil Nadu": ["tamil nadu", "tamilnadu"],
    "Uttar Pradesh": ["uttar pradesh", "u.p."],
}

REGIONS: Dict[str, List[str]] = {
    "Delhi NCR": ["Delhi", "Noida", "Greater Noida", "Gurugram", "Ghaziabad", "Faridabad", "Sonipat"],
    "Mumbai Metropolitan Region": ["Mumbai", "Navi Mumbai", "Thane"],
    "Pune Metro": ["Pune", "Pimpri-Chinchwad"],
    "Tricity (Chandigarh)": ["Chandigarh", "Mohali", "Panchkula"],
}

INTERNATIONAL: Dict[str, List[str]] = {
    "San Francisco Bay Area": ["san francisco", "sf", "bay area", "palo alto", "mountain view", "san jose",
                               "menlo park", "berkeley", "oakland", "sunnyvale"],
    "New York": ["new york", "nyc", "brooklyn", "manhattan"],
    "Boston": ["boston", "cambridge, ma"],
    "Seattle": ["seattle", "bellevue", "redmond"],
    "Los Angeles": ["los angeles", "santa monica"],
    "Austin": ["austin"],
    "Toronto": ["toronto"],
    "London": ["london"],
    "Paris": ["paris"],
    "Berlin": ["berlin"],
    "Amsterdam": ["amsterdam"],
    "Singapore": ["singapore"],
    "Dubai": ["dubai"],
    "Bangkok": ["bangkok"],
    "Tokyo": ["tokyo"],
    "Sydney": ["sydney"],
}

# Coordinates used for Luma's map-based feed.
COORDS: Dict[str, Tuple[float, float]] = {
    "Bengaluru": (12.9716, 77.5946), "Delhi": (28.6139, 77.2090), "Noida": (28.5355, 77.3910),
    "Gurugram": (28.4595, 77.0266), "Mumbai": (19.0760, 72.8777), "Pune": (18.5204, 73.8567),
    "Hyderabad": (17.3850, 78.4867), "Chennai": (13.0827, 80.2707), "Kolkata": (22.5726, 88.3639),
    "Ahmedabad": (23.0225, 72.5714), "Jaipur": (26.9124, 75.7873), "Kochi": (9.9312, 76.2673),
    "Chandigarh": (30.7333, 76.7794), "Indore": (22.7196, 75.8577), "Lucknow": (26.8467, 80.9462),
    "Bhubaneswar": (20.2961, 85.8245), "Coimbatore": (11.0168, 76.9558),
    "Thiruvananthapuram": (8.5241, 76.9366), "Goa": (15.4909, 73.8278),
    "San Francisco Bay Area": (37.7749, -122.4194), "New York": (40.7128, -74.0060),
    "London": (51.5074, -0.1278), "Singapore": (1.3521, 103.8198), "Dubai": (25.2048, 55.2708),
}


def _city_terms(city: str) -> List[str]:
    return CITY_ALIASES.get(city, [city.lower()])


def all_cities() -> List[str]:
    seen = []
    for cities in STATES.values():
        for c in cities:
            if c not in seen:
                seen.append(c)
    return sorted(seen)


def options() -> List[Dict]:
    """Grouped pick list for the UI."""
    return [
        {"group": "Regions", "items": sorted(REGIONS)},
        {"group": "Cities", "items": all_cities()},
        {"group": "States & Union Territories", "items": sorted(STATES)},
        {"group": "International", "items": sorted(INTERNATIONAL)},
    ]


def expand(selection: List[str]) -> List[str]:
    """Selected names -> list of cities (for Luma coordinates)."""
    out: List[str] = []
    for name in selection:
        if name in REGIONS:
            out += REGIONS[name]
        elif name in STATES:
            out += STATES[name]
        else:
            out.append(name)
    return list(dict.fromkeys(out))


def terms_for(selection: List[str]) -> List[str]:
    """Selected names -> lower-case words to look for in an event's location."""
    terms: List[str] = []
    for name in selection:
        if name in STATES:
            terms += STATE_ALIASES.get(name, [name.lower()])
            for c in STATES[name]:
                terms += _city_terms(c)
        elif name in REGIONS:
            for c in REGIONS[name]:
                terms += _city_terms(c)
            terms.append(name.lower())
        elif name in INTERNATIONAL:
            terms += INTERNATIONAL[name]
        else:
            terms += _city_terms(name)
    return list(dict.fromkeys(t for t in terms if t))


def location_regex(selection: List[str]) -> Optional["re.Pattern"]:
    terms = terms_for(selection)
    if not terms:
        return None
    return re.compile(r"(?<![a-z])(?:" + "|".join(re.escape(t) for t in terms) + r")(?![a-z])", re.I)


def coords_for(selection: List[str]) -> List[Tuple[str, float, float]]:
    out = []
    for c in expand(selection):
        key = "Goa" if c in STATES.get("Goa", []) else c
        if key in COORDS and key not in [o[0] for o in out]:
            out.append((key, *COORDS[key]))
    return out
