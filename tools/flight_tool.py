
import os
import re
import json
import airportsdata
import pycountry
import requests

from pathlib import Path
from functools import lru_cache
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("AVIATIONSTACK_API_KEY")
DEFAULT_ORIGIN_IATA = os.getenv("DEFAULT_ORIGIN_IATA", "RUH")

BASE_URL = "https://api.aviationstack.com/v1/flights"

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"


# ==========================================
# 1. Load reference data
# ==========================================

@lru_cache(maxsize=2)
def load_json(filename: str):

    with open(DATA_DIR / filename, "r", encoding="utf-8") as file:
        return json.load(file)


@lru_cache(maxsize=1)
def load_global_airports():
    return airportsdata.load("IATA")


CITY_MAIN_AIRPORT = load_json("airports.json")

COUNTRY_DATA = load_json("countries.json")

COUNTRY_ALIASES = COUNTRY_DATA["country_aliases"]

COUNTRY_MAIN_AIRPORT = COUNTRY_DATA["country_main_airport"]

AIRPORTS = load_global_airports()

VALID_CODES = (
    set(AIRPORTS)
    | set(CITY_MAIN_AIRPORT.values())
    | set(COUNTRY_MAIN_AIRPORT.values())
)


# ==========================================
# 2. Clean input text
# ==========================================

def clean_text(text: str):

    text = text.lower().strip()

    text = re.sub(r"[^\w\s]", " ", text)

    stop_words = {
        "flight", "flights", "ticket", "tickets",
        "trip", "travel", "plan", "complete",
        "days", "day", "hotel", "hotels",
        "sightseeing", "budget", "info",
        "information"
    }

    words = [
        word for word in text.split()
        if word not in stop_words
        and not word.isdigit()
    ]

    return " ".join(words)


# ==========================================
# 3. Country name to ISO code
# ==========================================

@lru_cache(maxsize=512)
def country_name_to_code(location: str):

    location = clean_text(location)

    if location in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[location]

    try:
        return pycountry.countries.lookup(location).alpha_2

    except LookupError:
        return None


# ==========================================
# 4. Resolve airport by country
# ==========================================

@lru_cache(maxsize=256)
def get_best_airport_for_country(country_code: str):

    preferred = COUNTRY_MAIN_AIRPORT.get(country_code)

    if preferred:
        return preferred

    candidates = []

    for iata, airport in AIRPORTS.items():

        country = airport.get("country", "").upper()

        if country != country_code:
            continue

        name = airport.get("name", "").lower()

        if any(word in name for word in [
            "military", "air base", "heliport"
        ]):
            continue

        score = 0

        if "international" in name:
            score += 50

        if "airport" in name:
            score += 10

        candidates.append((score, iata))

    if not candidates:
        return None

    return max(candidates)[1]


# ==========================================
# 5. Resolve location to IATA
# ==========================================

@lru_cache(maxsize=1024)
def resolve_location_to_iata(location: str):

    if not location:
        return None

    raw_location = location.strip()

    location = clean_text(location)

    if not location:
        return None

    # Explicit airport mappings
    if location in CITY_MAIN_AIRPORT:
        return CITY_MAIN_AIRPORT[location]

    # Country aliases such as UAE and KSA
    if location in COUNTRY_ALIASES:

        return get_best_airport_for_country(
            COUNTRY_ALIASES[location]
        )

    # Direct IATA code
    if re.fullmatch(r"[A-Za-z]{3}", raw_location):

        code = raw_location.upper()

        if code in VALID_CODES:
            return code

    # Simplified airport name
    simplified = re.sub(
        r"\b(international|domestic|airport)\b",
        "",
        location
    )

    simplified = " ".join(simplified.split())

    if simplified in CITY_MAIN_AIRPORT:
        return CITY_MAIN_AIRPORT[simplified]

    # Country-level lookup
    country_code = country_name_to_code(location)

    if country_code:
        return get_best_airport_for_country(country_code)

    # Global airport database
    candidates = []

    for iata, airport in AIRPORTS.items():

        city = clean_text(airport.get("city") or "")
        name = clean_text(airport.get("name") or "")

        score = 0

        if city == location:
            score += 100

        elif re.search(
            rf"\b{re.escape(location)}\b", city
        ):
            score += 70

        if name == location:
            score += 100

        elif re.search(
            rf"\b{re.escape(location)}\b", name
        ):
            score += 60

        # Reject unrelated airports
        if score == 0:
            continue

        if any(word in name for word in [
            "military", "air base", "heliport"
        ]):
            continue

        if "international" in name:
            score += 15

        candidates.append((score, iata))

    if not candidates:
        return None

    return max(candidates)[1]


# ==========================================
# 6. Build known location index
# ==========================================

@lru_cache(maxsize=1)
def get_known_locations():

    locations = set(CITY_MAIN_AIRPORT)

    locations.update(COUNTRY_ALIASES)

    for country in pycountry.countries:
        locations.add(country.name.lower())

    for airport in AIRPORTS.values():

        city = clean_text(airport.get("city") or "")

        name = clean_text(airport.get("name") or "")

        if len(city) >= 3:
            locations.add(city)

        if len(name) >= 4:
            locations.add(name)

    return locations


# ==========================================
# 7. Extract locations from query
# ==========================================

def find_location_mentions(query: str):

    query = query.lower()

    matches = []

    for location in get_known_locations():

        match = re.search(
            rf"\b{re.escape(location)}\b",
            query
        )

        if match:

            matches.append((
                match.start(),
                match.end(),
                location
            ))

    matches.sort(
        key=lambda x: (x[0], -(x[1] - x[0]))
    )

    mentions = []

    last_end = -1

    for start, end, location in matches:

        if start < last_end:
            continue

        if location not in mentions:
            mentions.append(location)

        last_end = end

    return mentions


# ==========================================
# 8. Identify global search
# ==========================================

def is_global_query(query: str):

    query = query.lower().strip()

    keywords = [
        "all country",
        "all countries",
        "global flight",
        "worldwide flight"
    ]

    return (
        any(word in query for word in keywords)
        or query == "all flights"
    )


# ==========================================
# 9. Parse flight route
# ==========================================

def parse_route(query: str):

    q = query.lower().strip()

    if is_global_query(q):
        return None, None

    patterns = [
        (
            r"\bfrom\s+(.+?)\s+to\s+(.+?)"
            r"(?=\s+(?:on|for|under|including|with|in|at)\b|[.!?]|$)",
            False
        ),
        (
            r"\bto\s+(.+?)\s+from\s+(.+?)"
            r"(?=\s+(?:on|for|under|including|with|in|at)\b|[.!?]|$)",
            True
        ),
        (
            r"^(.+?)\s+to\s+(.+?)"
            r"(?=\s+(?:on|for|under|including|with|in|at)\b|[.!?]|$)",
            False
        )
    ]

    # Complete route
    for pattern, reverse in patterns:

        match = re.search(pattern, q)

        if match:

            first, second = match.groups()

            origin = second if reverse else first

            destination = first if reverse else second

            return (
                resolve_location_to_iata(origin),
                resolve_location_to_iata(destination)
            )

    # Departure-only query
    match = re.search(
        r"\bfrom\s+(.+?)(?:[.!?]|$)",
        q
    )

    if match:
        return resolve_location_to_iata(match.group(1)), None

    # Arrival-only query
    match = re.search(
        r"\bto\s+(.+?)(?:[.!?]|$)",
        q
    )

    if match:
        return None, resolve_location_to_iata(match.group(1))

    # Single location
    code = resolve_location_to_iata(q)

    if code:
        return DEFAULT_ORIGIN_IATA, code

    # Natural language fallback
    mentions = find_location_mentions(q)

    if len(mentions) >= 2:

        return (
            resolve_location_to_iata(mentions[0]),
            resolve_location_to_iata(mentions[1])
        )

    if len(mentions) == 1:

        return (
            DEFAULT_ORIGIN_IATA,
            resolve_location_to_iata(mentions[0])
        )

    return None, None


# ==========================================
# 10. Format flight results
# ==========================================

def format_flight(flight: dict):

    airline = flight.get("airline") or {}
    flight_info = flight.get("flight") or {}
    dep = flight.get("departure") or {}
    arr = flight.get("arrival") or {}

    format_delay = lambda x: (
        f"{x} minutes" if x is not None else "N/A"
    )

    return (
        f"Airline: {airline.get('name') or 'Unknown'}\n"
        f"Flight: {flight_info.get('iata') or 'Unknown'}\n"
        f"Status: {flight.get('flight_status') or 'Unknown'}\n\n"

        f"Departure:\n"
        f"- Airport: {dep.get('airport') or 'Unknown'}\n"
        f"- IATA: {dep.get('iata') or 'Unknown'}\n"
        f"- Terminal: {dep.get('terminal') or 'N/A'}\n"
        f"- Gate: {dep.get('gate') or 'N/A'}\n"
        f"- Scheduled: {dep.get('scheduled') or 'N/A'}\n"
        f"- Delay: {format_delay(dep.get('delay'))}\n\n"

        f"Arrival:\n"
        f"- Airport: {arr.get('airport') or 'Unknown'}\n"
        f"- IATA: {arr.get('iata') or 'Unknown'}\n"
        f"- Terminal: {arr.get('terminal') or 'N/A'}\n"
        f"- Gate: {arr.get('gate') or 'N/A'}\n"
        f"- Scheduled: {arr.get('scheduled') or 'N/A'}\n"
        f"- Delay: {format_delay(arr.get('delay'))}"
    )


# ==========================================
# 11. Main flight search function
# ==========================================

def search_flights(query: str, limit: int = 10):

    if not API_KEY:
        return "AVIATIONSTACK_API_KEY is missing."

    dep_iata, arr_iata = parse_route(query)

    global_search = is_global_query(query)

    if not dep_iata and not arr_iata and not global_search:

        return "Unable to identify the requested airports."

    # Prevent incomplete route searches
    if (
        re.search(r"\S+\s+to\s+\S+", query.lower())
        and not global_search
        and (not dep_iata or not arr_iata)
        and not query.lower().strip().startswith(
            ("flights to ", "flight to ")
        )
    ):
        return (
            "Unable to resolve complete route.\n"
            f"Departure: {dep_iata}\n"
            f"Arrival: {arr_iata}"
        )

    limit = max(1, min(limit, 100))

    params = {
        "access_key": API_KEY,
        "limit": limit
    }

    if dep_iata:
        params["dep_iata"] = dep_iata

    if arr_iata:
        params["arr_iata"] = arr_iata

    try:

        response = requests.get(
            BASE_URL,
            params=params,
            timeout=30
        )

        data = response.json()

    except requests.exceptions.SSLError:

        return "Flight API SSL connection failed."

    except requests.exceptions.Timeout:

        return "Flight API request timed out."

    except requests.exceptions.ConnectionError:

        return "Unable to connect to Flight API."

    except ValueError:

        return "Flight API returned invalid JSON."

    except requests.exceptions.RequestException:

        return "Flight API request failed."

    if "error" in data:

        error = data["error"]

        return (
            f"API Error: {error.get('code', 'Unknown')}\n"
            f"Message: {error.get('message', 'Unknown')}"
        )

    if not response.ok:
        return f"HTTP Error: {response.status_code}"

    flights = data.get("data") or []

    if dep_iata and arr_iata:

        route = f"{dep_iata} to {arr_iata}"

    elif dep_iata:

        route = f"Flights from {dep_iata}"

    elif arr_iata:

        route = f"Flights to {arr_iata}"

    else:

        route = "Global flights"

    if not flights:

        return (
            f"No flight data found for {route}.\n"
            "Airport recognition does not guarantee flight availability."
        )

    formatted_flights = [
        format_flight(flight)
        for flight in flights[:limit]
    ]

    return (
        f"Route: {route}\n"
        f"Flights found: {len(formatted_flights)}\n\n"
        + ("\n\n" + "-" * 50 + "\n\n").join(
            formatted_flights
        )
    )


# ==========================================
# 12. Testing
# ==========================================

if __name__ == "__main__":

    query = "Plan a 7 days trip from Riyadh to Dubai"

    print(parse_route(query))

    print(search_flights(query))
