"""
Pre-Purchase Paranoia Agent - Investigation Data Sources

Simulated databases for vehicle investigation. These will be replaced with
real data sources (Unity Catalog, NHTSA API, etc.) in production.
"""

import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import random


# ============================================================================
# VIN Decoding Database (Simulated)
# ============================================================================

VIN_MANUFACTURER_CODES = {
    "1": "United States",
    "2": "Canada",
    "3": "Mexico",
    "J": "Japan",
    "K": "South Korea",
    "W": "Germany",
    "Y": "Sweden",
    "Z": "Italy",
}

FLOOD_PRONE_STATES = {
    "LA": "Louisiana (Hurricane Zone)",
    "FL": "Florida (Hurricane Zone)",
    "TX": "Texas (Hurricane/Flood Zone)",
    "NJ": "New Jersey (Hurricane Sandy)",
    "NY": "New York (Hurricane Sandy)",
    "NC": "North Carolina (Hurricane Zone)",
    "SC": "South Carolina (Hurricane Zone)",
}

FLOOD_EVENTS = {
    "2005": "Hurricane Katrina",
    "2012": "Hurricane Sandy",
    "2017": "Hurricane Harvey",
    "2018": "Hurricane Florence",
    "2021": "Hurricane Ida",
    "2022": "Hurricane Ian",
}


def decode_vin_simulated(vin: str) -> Dict:
    """
    Simulate VIN decoding. Real implementation would use NHTSA API.

    VIN format: 17 characters
    - Positions 1-3: World Manufacturer Identifier (WMI)
    - Position 10: Model year
    - Position 11: Assembly plant
    """
    if len(vin) != 17:
        return {"error": "Invalid VIN length. Must be 17 characters."}

    # Extract components
    country_code = vin[0]
    manufacturer_id = vin[0:3]
    year_code = vin[9]
    plant_code = vin[10]

    # Decode year (simplified)
    year_mapping = {
        'A': 2010, 'B': 2011, 'C': 2012, 'D': 2013, 'E': 2014,
        'F': 2015, 'G': 2016, 'H': 2017, 'J': 2018, 'K': 2019,
        'L': 2020, 'M': 2021, 'N': 2022, 'P': 2023, 'R': 2024,
    }
    year = year_mapping.get(year_code, 2015)

    # Simulate manufacturer detection
    make = "Toyota" if manufacturer_id.startswith("JT") else \
           "Honda" if manufacturer_id.startswith("1HG") else \
           "Ford" if manufacturer_id.startswith("1F") else \
           "Chevrolet" if manufacturer_id.startswith("1G") else \
           "BMW" if manufacturer_id.startswith("WBA") else "Unknown"

    # Check if VIN indicates flood zone origin
    country = VIN_MANUFACTURER_CODES.get(country_code, "Unknown")

    # Simulate flood risk based on VIN pattern
    is_flood_risk = False
    flood_indicators = []

    if country_code in ['1', '2'] and year <= 2017:
        # US/Canada vehicles from hurricane years
        year_str = str(year)
        if year_str in FLOOD_EVENTS:
            is_flood_risk = True
            flood_indicators.append(f"Vehicle year matches {FLOOD_EVENTS[year_str]}")

    return {
        "vin": vin,
        "make": make,
        "year": year,
        "country": country,
        "manufacturer_code": manufacturer_id,
        "plant_code": plant_code,
        "is_flood_risk": is_flood_risk,
        "flood_indicators": flood_indicators,
        "decoded_at": datetime.now().isoformat(),
    }


# ============================================================================
# Title History Database (Simulated)
# ============================================================================

TITLE_BRANDS = [
    "CLEAN",
    "SALVAGE - COLLISION",
    "SALVAGE - FLOOD",
    "REBUILT",
    "LEMON LAW BUYBACK",
    "MANUFACTURER BUYBACK",
    "THEFT RECOVERY",
    "HAIL DAMAGE",
    "FIRE DAMAGE",
]

def check_title_history_simulated(vin: str, state: str = "TX") -> Dict:
    """
    Simulate title history check. Real implementation would use NMVTIS.
    """
    # Create deterministic but realistic data based on VIN hash
    vin_hash = sum(ord(c) for c in vin) % 100

    # 15% chance of problematic title
    has_issue = vin_hash < 15

    if has_issue:
        issue_type = vin_hash % len(TITLE_BRANDS)
        title_brand = TITLE_BRANDS[issue_type]
    else:
        title_brand = "CLEAN"

    # Simulate ownership history
    owner_count = min((vin_hash % 5) + 1, 4)  # 1-4 owners

    # Simulate odometer readings
    current_year = datetime.now().year
    vin_year = decode_vin_simulated(vin).get("year", 2015)
    vehicle_age = current_year - vin_year

    odometer_readings = []
    last_mileage = 0
    for i in range(owner_count):
        years_owned = vehicle_age / owner_count
        mileage_increase = int(years_owned * random.randint(10000, 15000))
        last_mileage += mileage_increase
        odometer_readings.append({
            "date": (datetime.now() - timedelta(days=int(365 * (vehicle_age - (i * years_owned))))).strftime("%Y-%m-%d"),
            "mileage": last_mileage,
            "source": "DMV Record" if i < owner_count - 1 else "Current Listing",
        })

    # Check for odometer rollback (red flag!)
    odometer_rollback = False
    if len(odometer_readings) >= 2:
        if odometer_readings[-1]["mileage"] < odometer_readings[-2]["mileage"] * 0.8:
            odometer_rollback = True

    return {
        "vin": vin,
        "state": state,
        "title_brand": title_brand,
        "is_clean": title_brand == "CLEAN",
        "owner_count": owner_count,
        "odometer_readings": odometer_readings,
        "odometer_rollback_detected": odometer_rollback,
        "last_title_update": (datetime.now() - timedelta(days=random.randint(30, 180))).strftime("%Y-%m-%d"),
        "issues": [] if title_brand == "CLEAN" else [
            f"Title branded as: {title_brand}",
            "Vehicle was declared total loss by insurance" if "SALVAGE" in title_brand else None,
            "Odometer rollback detected!" if odometer_rollback else None,
        ],
    }


# ============================================================================
# Market Price Database (Simulated)
# ============================================================================

BASE_PRICES = {
    "Toyota": 25000,
    "Honda": 24000,
    "Ford": 28000,
    "Chevrolet": 26000,
    "BMW": 42000,
    "Unknown": 20000,
}

def calculate_market_value_simulated(make: str, model: str, year: int, mileage: int, condition: str = "good") -> Dict:
    """
    Simulate market value calculation. Real implementation would use KBB/Edmunds API.
    """
    current_year = datetime.now().year
    vehicle_age = current_year - year

    # Base price
    base_price = BASE_PRICES.get(make, 20000)

    # Depreciation (15% per year for first 5 years, 10% after)
    value = base_price
    for age in range(vehicle_age):
        depreciation_rate = 0.15 if age < 5 else 0.10
        value *= (1 - depreciation_rate)

    # Mileage adjustment
    typical_mileage = vehicle_age * 12000
    mileage_diff = mileage - typical_mileage
    if mileage_diff > 0:
        # High mileage - reduce value
        value *= max(0.7, 1 - (mileage_diff / 200000))
    else:
        # Low mileage - increase value
        value *= min(1.15, 1 + abs(mileage_diff) / 300000)

    # Condition adjustment
    condition_multipliers = {
        "excellent": 1.15,
        "good": 1.0,
        "fair": 0.85,
        "poor": 0.65,
    }
    value *= condition_multipliers.get(condition.lower(), 1.0)

    # Calculate range
    low_value = value * 0.90
    high_value = value * 1.10

    return {
        "make": make,
        "model": model,
        "year": year,
        "mileage": mileage,
        "condition": condition,
        "market_value": round(value, 2),
        "low_value": round(low_value, 2),
        "high_value": round(high_value, 2),
        "typical_mileage": typical_mileage,
        "mileage_variance": mileage - typical_mileage,
        "depreciation_factor": round((1 - (value / base_price)) * 100, 1),
        "calculated_at": datetime.now().isoformat(),
    }


# ============================================================================
# NHTSA Complaints Database (Simulated)
# ============================================================================

COMMON_ISSUES = {
    "Toyota": [
        {"component": "Engine", "summary": "Excessive oil consumption", "severity": "high", "count": 245},
        {"component": "Transmission", "summary": "Hesitation when shifting", "severity": "medium", "count": 187},
        {"component": "Airbags", "summary": "Takata airbag recall", "severity": "critical", "count": 892},
    ],
    "Honda": [
        {"component": "Transmission", "summary": "Transmission failure at 50-80K miles", "severity": "high", "count": 412},
        {"component": "Air Conditioning", "summary": "A/C compressor failure", "severity": "medium", "count": 156},
        {"component": "Paint", "summary": "Premature paint peeling", "severity": "low", "count": 234},
    ],
    "Ford": [
        {"component": "Transmission", "summary": "PowerShift transmission shudder", "severity": "high", "count": 1203},
        {"component": "Engine", "summary": "EcoBoost engine coolant leak", "severity": "medium", "count": 356},
        {"component": "Electrical", "summary": "Sync infotainment system failure", "severity": "low", "count": 678},
    ],
    "Chevrolet": [
        {"component": "Electrical", "summary": "Stabilitrack malfunction", "severity": "medium", "count": 289},
        {"component": "Engine", "summary": "Piston ring failure", "severity": "high", "count": 167},
        {"component": "Brakes", "summary": "Premature brake rotor wear", "severity": "medium", "count": 198},
    ],
}

RECALLS_DATABASE = {
    ("Toyota", 2015): [
        {
            "recall_number": "15V-456",
            "component": "Airbags",
            "description": "Takata airbag inflator may rupture",
            "remedy": "Replace airbag inflator - FREE",
            "severity": "CRITICAL",
        }
    ],
    ("Honda", 2018): [
        {
            "recall_number": "18V-234",
            "component": "Fuel Pump",
            "description": "Fuel pump may fail causing engine stall",
            "remedy": "Replace fuel pump - FREE",
            "severity": "HIGH",
        }
    ],
    ("Ford", 2016): [
        {
            "recall_number": "16V-789",
            "component": "Door Latches",
            "description": "Door may unlatch while driving",
            "remedy": "Replace door latch - FREE",
            "severity": "HIGH",
        }
    ],
}

def search_complaints_simulated(make: str, model: str, year: int) -> Dict:
    """
    Simulate NHTSA complaints search. Real implementation would use NHTSA API + Vector Search.
    """
    complaints = COMMON_ISSUES.get(make, [])
    recalls = RECALLS_DATABASE.get((make, year), [])

    total_complaints = sum(c["count"] for c in complaints)

    # Categorize by severity
    critical_issues = [c for c in complaints if c["severity"] == "critical"]
    high_issues = [c for c in complaints if c["severity"] == "high"]
    medium_issues = [c for c in complaints if c["severity"] == "medium"]

    return {
        "make": make,
        "model": model,
        "year": year,
        "total_complaints": total_complaints,
        "complaints_by_severity": {
            "critical": len(critical_issues),
            "high": len(high_issues),
            "medium": len(medium_issues),
        },
        "top_issues": complaints[:5],
        "active_recalls": recalls,
        "recall_count": len(recalls),
        "searched_at": datetime.now().isoformat(),
    }


# ============================================================================
# Flood Damage Detection Patterns
# ============================================================================

FLOOD_DAMAGE_INDICATORS = [
    "Musty or moldy smell in interior",
    "Water stains on carpeting or upholstery",
    "Rust on screws under dashboard",
    "Foggy headlights or taillights",
    "Mud or silt in trunk, glove box, or under seats",
    "Brittle wires in engine compartment",
    "Waterlines visible on interior panels",
    "Recent replacement of multiple electrical components",
]

def detect_flood_damage_simulated(vin: str, service_history: str = "") -> Dict:
    """
    Analyze multiple factors for flood damage risk.
    """
    vin_data = decode_vin_simulated(vin)
    title_data = check_title_history_simulated(vin)

    risk_score = 0
    red_flags = []

    # Check title brand
    if "FLOOD" in title_data.get("title_brand", ""):
        risk_score += 50
        red_flags.append("Title branded as FLOOD DAMAGE")

    # Check VIN flood risk
    if vin_data.get("is_flood_risk"):
        risk_score += 20
        red_flags.extend(vin_data.get("flood_indicators", []))

    # Check service history for suspicious patterns
    if "electrical" in service_history.lower() and "replaced" in service_history.lower():
        risk_score += 15
        red_flags.append("Multiple electrical components replaced (flood cleanup indicator)")

    # Determine risk level
    if risk_score >= 50:
        risk_level = "CRITICAL - LIKELY FLOOD DAMAGE"
    elif risk_score >= 30:
        risk_level = "HIGH - Multiple flood indicators"
    elif risk_score >= 15:
        risk_level = "MODERATE - Some flood indicators"
    else:
        risk_level = "LOW - No significant flood indicators"

    return {
        "vin": vin,
        "flood_risk_score": risk_score,
        "risk_level": risk_level,
        "red_flags": red_flags,
        "inspection_checklist": FLOOD_DAMAGE_INDICATORS,
        "recommendation": "WALK AWAY" if risk_score >= 50 else
                         "Professional inspection required" if risk_score >= 30 else
                         "Standard pre-purchase inspection recommended",
    }


# ============================================================================
# Curbstoner Detection (Unlicensed Dealers)
# ============================================================================

def detect_curbstoner_patterns(seller_name: str, listing_history: List[str] = None) -> Dict:
    """
    Detect patterns indicating unlicensed dealer (curbstoner).
    """
    red_flags = []
    suspicion_score = 0

    # Check for generic seller names
    generic_names = ["auto sales", "car guy", "deals", "motors"]
    if any(term in seller_name.lower() for term in generic_names):
        suspicion_score += 25
        red_flags.append(f"Generic seller name: '{seller_name}' (common curbstoner tactic)")

    # Check listing volume
    if listing_history and len(listing_history) > 3:
        suspicion_score += 30
        red_flags.append(f"Seller has {len(listing_history)} active listings (private sellers rarely sell multiple cars)")

    # Determine verdict
    if suspicion_score >= 40:
        verdict = "LIKELY CURBSTONER - Unlicensed dealer posing as private seller"
    elif suspicion_score >= 20:
        verdict = "SUSPICIOUS - Ask seller directly if they are a dealer"
    else:
        verdict = "Appears to be legitimate private seller"

    return {
        "seller_name": seller_name,
        "suspicion_score": suspicion_score,
        "verdict": verdict,
        "red_flags": red_flags,
        "why_it_matters": "Curbstoners avoid dealer regulations, sell unsafe vehicles, and offer no recourse for buyers.",
    }
