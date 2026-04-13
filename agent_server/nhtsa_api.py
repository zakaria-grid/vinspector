"""
Real NHTSA API integration for recalls, complaints, and VIN decoding.

Free government API - no authentication required.
Documentation: https://vpic.nhtsa.dot.gov/api/
"""

import requests
from typing import Dict, List, Optional
from datetime import datetime
import time


# NHTSA API endpoints
VPIC_BASE = "https://vpic.nhtsa.dot.gov/api/vehicles"
RECALLS_BASE = "https://api.nhtsa.gov/recalls/recallsByVehicle"
COMPLAINTS_BASE = "https://api.nhtsa.gov/complaints/complaintsByVehicle"


def decode_vin_nhtsa(vin: str) -> Dict:
    """
    Decode VIN using NHTSA vPIC API.

    Returns real vehicle information including make, model, year, plant, etc.
    """
    try:
        url = f"{VPIC_BASE}/DecodeVin/{vin}?format=json"

        response = requests.get(url, timeout=10)
        response.raise_for_status()

        data = response.json()
        results = data.get("Results", [])

        # Parse relevant fields
        def get_value(variable_name: str) -> Optional[str]:
            for item in results:
                if item.get("Variable") == variable_name:
                    return item.get("Value")
            return None

        make = get_value("Make")
        model = get_value("Model")
        year = get_value("Model Year")
        manufacturer = get_value("Manufacturer Name")
        plant_country = get_value("Plant Country")
        vehicle_type = get_value("Vehicle Type")
        body_class = get_value("Body Class")

        return {
            "vin": vin,
            "make": make,
            "model": model,
            "year": year,
            "manufacturer": manufacturer,
            "plant_country": plant_country,
            "vehicle_type": vehicle_type,
            "body_class": body_class,
            "data_source": "NHTSA vPIC API",
            "decoded_at": datetime.now().isoformat(),
        }

    except Exception as e:
        return {
            "error": f"NHTSA VIN decode failed: {str(e)}",
            "vin": vin,
            "data_source": "NHTSA vPIC API (failed)",
        }


def get_recalls_nhtsa(make: str, model: str, year: int) -> Dict:
    """
    Get real recalls from NHTSA database by make/model/year.

    Returns active recall campaigns with details and remedies.
    """
    try:
        # NHTSA API expects specific format
        url = f"{RECALLS_BASE}?make={make}&model={model}&modelYear={year}"

        response = requests.get(url, timeout=15)
        response.raise_for_status()

        data = response.json()
        recalls = data.get("results", [])

        # Parse recalls into structured format
        active_recalls = []
        for recall in recalls:
            active_recalls.append({
                "campaign_number": recall.get("NHTSACampaignNumber"),
                "manufacturer": recall.get("Manufacturer"),
                "component": recall.get("Component"),
                "summary": recall.get("Summary"),
                "consequence": recall.get("Consequence"),
                "remedy": recall.get("Remedy"),
                "report_date": recall.get("ReportReceivedDate"),
                "park_it": recall.get("parkIt", False),  # Critical: should park vehicle
                "park_outside": recall.get("parkOutSide", False),  # Fire risk
                "ota_update": recall.get("overTheAirUpdate", False),  # Can fix via software
            })

        # Categorize by severity
        critical_recalls = [r for r in active_recalls if r["park_it"] or r["park_outside"]]

        return {
            "make": make,
            "model": model,
            "year": year,
            "total_recalls": len(active_recalls),
            "critical_recalls": len(critical_recalls),
            "active_recalls": active_recalls,
            "has_park_it_recall": any(r["park_it"] for r in active_recalls),
            "has_fire_risk": any(r["park_outside"] for r in active_recalls),
            "data_source": "NHTSA Recalls API",
            "searched_at": datetime.now().isoformat(),
        }

    except Exception as e:
        return {
            "error": f"NHTSA recalls lookup failed: {str(e)}",
            "make": make,
            "model": model,
            "year": year,
            "data_source": "NHTSA Recalls API (failed)",
        }


def get_complaints_nhtsa(make: str, model: str, year: int) -> Dict:
    """
    Get real consumer complaints from NHTSA database.

    Returns complaint data with component breakdowns and severity.
    """
    try:
        url = f"{COMPLAINTS_BASE}?make={make}&model={model}&modelYear={year}"

        response = requests.get(url, timeout=15)
        response.raise_for_status()

        data = response.json()
        complaints = data.get("results", [])

        # Analyze complaints by component
        component_counts = {}
        crash_complaints = 0
        fire_complaints = 0
        injury_complaints = 0

        for complaint in complaints:
            component = complaint.get("components", "Unknown")
            component_counts[component] = component_counts.get(component, 0) + 1

            summary = (complaint.get("summary") or "").lower()
            if "crash" in summary or "accident" in summary:
                crash_complaints += 1
            if "fire" in summary or "smoke" in summary:
                fire_complaints += 1
            if "injury" in summary or "injured" in summary:
                injury_complaints += 1

        # Sort components by frequency
        top_components = sorted(component_counts.items(), key=lambda x: x[1], reverse=True)[:10]

        return {
            "make": make,
            "model": model,
            "year": year,
            "total_complaints": len(complaints),
            "crash_related": crash_complaints,
            "fire_related": fire_complaints,
            "injury_related": injury_complaints,
            "top_components": [
                {"component": comp, "count": count}
                for comp, count in top_components
            ],
            "data_source": "NHTSA Complaints API",
            "searched_at": datetime.now().isoformat(),
        }

    except Exception as e:
        return {
            "error": f"NHTSA complaints lookup failed: {str(e)}",
            "make": make,
            "model": model,
            "year": year,
            "data_source": "NHTSA Complaints API (failed)",
        }


def search_recalls_and_complaints_nhtsa(make: str, model: str, year: int) -> Dict:
    """
    Combined search for both recalls and complaints from NHTSA.

    This is the main function to use - gets comprehensive safety data.
    """
    # Get both datasets
    recalls_data = get_recalls_nhtsa(make, model, year)
    complaints_data = get_complaints_nhtsa(make, model, year)

    # Determine overall risk level
    critical_issues = []

    if recalls_data.get("has_park_it_recall"):
        critical_issues.append("DO NOT DRIVE - Park It recall active")

    if recalls_data.get("has_fire_risk"):
        critical_issues.append("FIRE RISK - Park outside recall active")

    total_recalls = recalls_data.get("total_recalls", 0)
    total_complaints = complaints_data.get("total_complaints", 0)

    # Risk assessment
    if critical_issues:
        risk_level = "CRITICAL"
    elif total_recalls >= 5 or complaints_data.get("crash_related", 0) >= 10:
        risk_level = "HIGH"
    elif total_recalls >= 2 or total_complaints >= 50:
        risk_level = "MODERATE"
    else:
        risk_level = "LOW"

    return {
        "make": make,
        "model": model,
        "year": year,
        "risk_level": risk_level,
        "critical_issues": critical_issues,
        "recalls": recalls_data,
        "complaints": complaints_data,
        "data_source": "NHTSA (Real Government Data)",
        "searched_at": datetime.now().isoformat(),
    }
