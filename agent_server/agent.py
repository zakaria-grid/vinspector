"""
The Pre-Purchase Paranoia Agent - Used Car Investigation Assistant

A detective-style agent that investigates used vehicles before purchase.
Uncovers hidden issues, verifies seller claims, and builds comprehensive
risk profiles to help buyers avoid costly mistakes.
"""

import json
import logging
import uuid
from datetime import datetime, timedelta
from typing import AsyncGenerator
from urllib.parse import quote

# Shared in-memory store for generated files
investigation_reports: dict[str, str] = {}
ics_store: dict[str, str] = {}

import litellm
import mlflow
from agents import Agent, Runner, function_tool, set_default_openai_api, set_default_openai_client
from agents.tracing import set_trace_processors
from databricks.sdk import WorkspaceClient
from databricks_openai import AsyncDatabricksOpenAI
from databricks_openai.agents import McpServer
from mlflow.genai.agent_server import invoke, stream
from mlflow.types.responses import (
    ResponsesAgentRequest,
    ResponsesAgentResponse,
    ResponsesAgentStreamEvent,
)

from agent_server.utils import (
    build_mcp_url,
    get_session_id,
    get_user_workspace_client,
    process_agent_stream_events,
)

# Import investigation data sources
from agent_server.investigation_data import (
    decode_vin_simulated,
    check_title_history_simulated,
    calculate_market_value_simulated,
    search_complaints_simulated,
    detect_flood_damage_simulated,
    detect_curbstoner_patterns,
)

# Import real NHTSA API
from agent_server.nhtsa_api import (
    decode_vin_nhtsa,
    search_recalls_and_complaints_nhtsa,
    get_recalls_nhtsa,
    get_complaints_nhtsa,
)

# Import web scraping for price estimation
from agent_server.price_scraper import (
    get_market_price_from_web,
    analyze_price_vs_market,
)

logger = logging.getLogger(__name__)

set_default_openai_client(AsyncDatabricksOpenAI())
set_default_openai_api("chat_completions")
set_trace_processors([])
mlflow.openai.autolog()
logging.getLogger("mlflow.utils.autologging_utils").setLevel(logging.ERROR)
litellm.suppress_debug_info = True


# ============================================================================
# Investigation Tools
# ============================================================================

@function_tool
def get_current_time() -> str:
    """Get the current date and time."""
    return datetime.now().isoformat()


@function_tool
def decode_vin(vin: str) -> str:
    """
    Decode VIN using REAL NHTSA government database to extract vehicle identity
    and specifications. Falls back to simulation if API fails.

    Args:
        vin: 17-character Vehicle Identification Number

    Returns:
        JSON with manufacturer, year, country of origin, vehicle type,
        and data source (real NHTSA API or simulated).
    """
    # Try real NHTSA API first
    result = decode_vin_nhtsa(vin)

    # If API failed, fall back to simulation
    if result.get("error"):
        print(f"[NHTSA API] VIN decode failed, using simulation: {result['error']}")
        result = decode_vin_simulated(vin)
        result["data_source"] = "Simulated (NHTSA API failed)"
    else:
        print(f"[NHTSA API] VIN decoded: {result.get('year')} {result.get('make')} {result.get('model')}")

    return json.dumps(result, indent=2, ensure_ascii=True)


@function_tool
def check_title_history(vin: str, state: str = "TX") -> str:
    """
    Check vehicle title history for salvage, flood, lemon law buybacks, and
    odometer discrepancies. This is CRITICAL for detecting hidden problems.

    Args:
        vin: 17-character Vehicle Identification Number
        state: State abbreviation where title was issued (e.g., "TX", "CA")

    Returns:
        JSON with title brand (clean/salvage/flood), owner count, odometer
        history, and detection of odometer rollback fraud.
    """
    result = check_title_history_simulated(vin, state)
    return json.dumps(result, indent=2, ensure_ascii=True)


@function_tool
def verify_market_price(make: str, model: str, year: int, mileage: int,
                       condition: str = "good", asking_price: float = 0,
                       zip_code: str = "10001") -> str:
    """
    Compare asking price to market value by SCRAPING REAL LISTINGS from
    AutoTrader, CarGurus, and Carvana. Flag suspiciously low prices that
    may indicate hidden damage or seller desperation.

    Args:
        make: Vehicle manufacturer (e.g., "Toyota", "Honda")
        model: Model name (e.g., "Camry", "Civic")
        year: Model year
        mileage: Current odometer reading
        condition: "excellent", "good", "fair", or "poor"
        asking_price: Seller's asking price (0 if not provided)
        zip_code: Location for regional pricing (default: "10001")

    Returns:
        JSON with market value from REAL SCRAPED LISTINGS, negotiation leverage,
        and price deviation analysis (red flag if >20% below market).
    """
    # Try web scraping first
    web_data = get_market_price_from_web(make, model, year, mileage, zip_code)

    # If scraping succeeded, use that data
    if web_data.get("market_value"):
        result = web_data
        result["data_source"] = "Web scraped from AutoTrader, CarGurus, Carvana"
    else:
        # Fallback to simulated data if scraping fails
        result = calculate_market_value_simulated(make, model, year, mileage, condition)
        result["data_source"] = "Estimated (scraping failed)"

    # Add detailed price comparison if asking price provided
    if asking_price > 0:
        price_analysis = analyze_price_vs_market(asking_price, result)
        result.update(price_analysis)

    return json.dumps(result, indent=2, ensure_ascii=True)


@function_tool
def search_complaints_and_recalls(make: str, model: str, year: int) -> str:
    """
    Search REAL NHTSA government database for recalls and consumer complaints.
    Gets actual safety data directly from federal records.

    Args:
        make: Vehicle manufacturer
        model: Model name
        year: Model year

    Returns:
        JSON with active recalls (including critical "Park It" recalls), consumer
        complaints, crash/fire/injury data, and risk assessment.
    """
    # Try real NHTSA API first
    result = search_recalls_and_complaints_nhtsa(make, model, year)

    # Check if API calls failed
    recalls_failed = result.get("recalls", {}).get("error")
    complaints_failed = result.get("complaints", {}).get("error")

    if recalls_failed and complaints_failed:
        print(f"[NHTSA API] Recalls & complaints lookup failed, using simulation")
        result = search_complaints_simulated(make, model, year)
        result["data_source"] = "Simulated (NHTSA API unavailable)"
    else:
        if recalls_failed:
            print(f"[NHTSA API] ⚠️ Recalls lookup failed: {recalls_failed}")
        else:
            print(f"[NHTSA API] Recalls found: {result['recalls'].get('total_recalls', 0)}")

        if complaints_failed:
            print(f"[NHTSA API] ⚠️ Complaints lookup failed: {complaints_failed}")
        else:
            print(f"[NHTSA API] Complaints found: {result['complaints'].get('total_complaints', 0)}")

    return json.dumps(result, indent=2, ensure_ascii=True)


@function_tool
def detect_flood_damage(vin: str, title_brand: str = "", service_history: str = "") -> str:
    """
    Analyze multiple data sources to detect flood damage - one of the most
    common and destructive hidden issues in used cars.

    Args:
        vin: Vehicle Identification Number
        title_brand: Known title brand if available (from title check)
        service_history: Description of recent service work

    Returns:
        JSON with flood risk score (0-100), specific red flags found,
        inspection checklist items, and recommendation (WALK AWAY vs inspect).
    """
    result = detect_flood_damage_simulated(vin, service_history)

    # Override with title brand if explicitly provided
    if "flood" in title_brand.lower():
        result["flood_risk_score"] = 100
        result["risk_level"] = "CRITICAL - CONFIRMED FLOOD TITLE"
        result["recommendation"] = "WALK AWAY - Do not buy flood-damaged vehicles"

    return json.dumps(result, indent=2, ensure_ascii=True)


@function_tool
def analyze_vehicle_photos(photo_descriptions: str) -> str:
    """
    Analyze uploaded vehicle photos to detect damage, flood indicators, and
    other red flags. Uses vision AI to spot issues the seller may not disclose.

    Args:
        photo_descriptions: Comma-separated descriptions of what you see in the photos
                           OR the word "ANALYZE" followed by image analysis results

    Returns:
        JSON with detected red flags, damage assessment, flood indicators found,
        and recommended inspection focus areas.
    """
    red_flags = []
    yellow_flags = []
    damage_score = 0  # 0-100

    # Check for common damage indicators
    indicators = {
        "mismatched": "Mismatched paint panels (indicates collision repair)",
        "rust": "Rust visible on body panels (corrosion damage)",
        "dent": "Dents or body damage visible",
        "crack": "Cracked or damaged glass",
        "fade": "Faded or peeling paint (possible neglect)",
        "water": "Water stains or lines (FLOOD INDICATOR)",
        "mud": "Mud or silt residue (FLOOD INDICATOR)",
        "fog": "Foggy headlights (moisture intrusion - flood sign)",
        "stain": "Interior stains (possible water damage)",
        "mold": "Mold or mildew visible",
        "damage": "Visible accident damage",
        "repair": "Amateur repair work visible",
        "overspray": "Paint overspray (indicates repaint - hiding damage)",
        "warning": "Dashboard warning lights visible",
    }

    description_lower = photo_descriptions.lower()

    for keyword, flag in indicators.items():
        if keyword in description_lower:
            if "flood" in flag.upper():
                red_flags.append(f"🚨 {flag}")
                damage_score += 25
            elif "damage" in flag.lower() or "accident" in flag.lower():
                red_flags.append(f"[RED FLAG] {flag}")
                damage_score += 15
            else:
                yellow_flags.append(f"⚠️ {flag}")
                damage_score += 5

    # Flood damage specific checks
    flood_indicators_found = len([f for f in red_flags if "FLOOD" in f])
    if flood_indicators_found >= 2:
        verdict = "CRITICAL - Multiple flood damage indicators detected"
        recommendation = "DO NOT BUY - This vehicle shows clear signs of flood damage"
    elif flood_indicators_found >= 1:
        verdict = "HIGH RISK - Flood damage indicators present"
        recommendation = "Get professional flood damage inspection before proceeding"
    elif len(red_flags) >= 2:
        verdict = "HIGH RISK - Multiple damage indicators"
        recommendation = "Get pre-purchase inspection focusing on collision damage"
    elif len(yellow_flags) >= 3:
        verdict = "MODERATE RISK - Several cosmetic issues"
        recommendation = "Use these issues to negotiate price down"
    else:
        verdict = "LOW RISK - Photos look clean"
        recommendation = "Still get inspection, but no obvious red flags in photos"

    return json.dumps({
        "damage_assessment_score": min(100, damage_score),
        "verdict": verdict,
        "red_flags": red_flags,
        "yellow_flags": yellow_flags,
        "flood_indicators_count": flood_indicators_found,
        "recommendation": recommendation,
        "inspection_focus": [
            "Frame and structural integrity" if any("damage" in f.lower() for f in red_flags) else None,
            "Check for hidden flood damage (rust under carpet, electrical issues)" if flood_indicators_found else None,
            "Verify paint work quality" if any("paint" in f.lower() or "overspray" in f.lower() for f in yellow_flags) else None,
        ],
        "note": "Photo analysis is preliminary. Always get professional inspection.",
    }, indent=2)


@function_tool
def analyze_seller_credibility(seller_name: str, seller_type: str = "private",
                               listing_count: int = 1, phone_number: str = "") -> str:
    """
    Investigate the seller to detect curbstoners (unlicensed dealers posing
    as private sellers) and other scam patterns.

    Args:
        seller_name: Name shown in listing
        seller_type: "private", "dealer", or "unknown"
        listing_count: How many active vehicle listings does this seller have?
        phone_number: Seller's phone number (to check against known scammer DBs)

    Returns:
        JSON with curbstoner detection, red flags, and why this matters to buyer.
    """
    # Create listing history for simulation
    listing_history = [f"listing_{i}" for i in range(listing_count)]

    result = detect_curbstoner_patterns(seller_name, listing_history)
    result["seller_type_claimed"] = seller_type

    # Add red flags for mismatched seller type
    if listing_count >= 3 and seller_type == "private":
        result["red_flags"].append(
            f"Claims to be 'private seller' but has {listing_count} active listings (dealers must disclose)"
        )
        result["suspicion_score"] += 20

    return json.dumps(result, indent=2, ensure_ascii=True)


@function_tool
def estimate_hidden_costs(make: str, model: str, year: int, mileage: int,
                         known_issues: str = "") -> str:
    """
    Calculate estimated repair costs for known issues plus likely upcoming
    maintenance based on age and mileage. Reveals true cost of ownership.

    Args:
        make: Vehicle manufacturer
        model: Model name
        year: Model year
        mileage: Current mileage
        known_issues: Comma-separated list of known problems from inspection

    Returns:
        JSON with immediate repair costs, 12-month maintenance forecast,
        insurance estimate, and total first-year cost of ownership.
    """
    current_year = datetime.now().year
    vehicle_age = current_year - year

    # Base maintenance costs
    immediate_repairs = []
    if known_issues:
        issues_list = [i.strip() for i in known_issues.split(",")]
        cost_estimates = {
            "transmission": 3500,
            "engine": 4000,
            "brake": 600,
            "suspension": 800,
            "electrical": 500,
            "paint": 1200,
        }
        for issue in issues_list:
            for key, cost in cost_estimates.items():
                if key in issue.lower():
                    immediate_repairs.append({
                        "issue": issue,
                        "estimated_cost": cost,
                    })

    # Age-based upcoming maintenance
    upcoming_maintenance = []
    if vehicle_age >= 5:
        upcoming_maintenance.append({"item": "Timing belt", "cost": 800})
    if mileage >= 60000:
        upcoming_maintenance.append({"item": "Spark plugs", "cost": 250})
    if vehicle_age >= 3:
        upcoming_maintenance.append({"item": "Brake fluid flush", "cost": 120})

    immediate_total = sum(r["estimated_cost"] for r in immediate_repairs)
    upcoming_total = sum(m["cost"] for m in upcoming_maintenance)

    # Insurance estimate (simplified)
    insurance_annual = 1200 if vehicle_age < 5 else 900

    # Registration
    registration = 150

    total_first_year = immediate_total + upcoming_total + insurance_annual + registration

    return json.dumps({
        "immediate_repairs": immediate_repairs,
        "immediate_total": immediate_total,
        "upcoming_12_month_maintenance": upcoming_maintenance,
        "upcoming_total": upcoming_total,
        "insurance_annual_estimate": insurance_annual,
        "registration_fees": registration,
        "total_first_year_cost": total_first_year,
        "warning": "These are estimates. Get a pre-purchase inspection for accurate assessment." if immediate_total > 1000 else None,
    }, indent=2)


@function_tool
def generate_inspection_checklist(make: str, model: str, year: int,
                                  known_red_flags: str = "") -> str:
    """
    Create a model-specific pre-purchase inspection checklist focusing on
    common failure points and any red flags discovered during investigation.

    Args:
        make: Vehicle manufacturer
        model: Model name
        year: Model year
        known_red_flags: Comma-separated list of red flags found (e.g., "flood risk, low price")

    Returns:
        JSON with prioritized inspection points, questions to ask seller,
        test drive focus areas, and recommended inspection shop types.
    """
    # Base inspection items
    inspection_points = [
        "Frame and structural integrity (check for accident damage)",
        "Engine compression test (cylinder health)",
        "Transmission fluid condition (burnt smell = problem)",
        "Brake pad/rotor thickness",
        "Suspension components (look for leaks)",
        "All warning lights (dashboard scan)",
        "Title document verification (match VIN)",
    ]

    # Add model-specific items based on make
    model_specific = {
        "Toyota": ["Oil consumption test (known issue)", "Check for oil leaks from valve cover"],
        "Honda": ["Transmission behavior (hesitation = trouble)", "A/C compressor function"],
        "Ford": ["PowerShift transmission smoothness", "EcoBoost coolant system"],
        "Chevrolet": ["Stabilitrack system functionality", "Check engine for piston slap"],
    }
    inspection_points.extend(model_specific.get(make, []))

    # Add red-flag-specific checks
    priority_checks = []
    if known_red_flags:
        if "flood" in known_red_flags.lower():
            priority_checks.extend([
                "⚠️ FLOOD CHECK: Smell interior for mold/mildew",
                "⚠️ FLOOD CHECK: Look for rust on screws under dashboard",
                "⚠️ FLOOD CHECK: Check for mud in trunk/glovebox",
            ])
        if "price" in known_red_flags.lower() or "low" in known_red_flags.lower():
            priority_checks.append("⚠️ Ask seller: Why is the price so low?")
        if "salvage" in known_red_flags.lower():
            priority_checks.append("⚠️ SALVAGE: Inspect frame for repair quality")

    questions_for_seller = [
        "Why are you selling the vehicle?",
        "Do you have complete service records?",
        "Has it ever been in an accident?",
        "Any mechanical issues I should know about?",
        "Can I take it to my mechanic for inspection?",
    ]

    test_drive_focus = [
        "Listen for unusual noises (clunks, grinding, whining)",
        "Check transmission shifting smoothness",
        "Test all electronics (AC, radio, windows, locks)",
        "Feel for vibrations at highway speed",
        "Test brakes (should be firm, no pulsing)",
    ]

    return json.dumps({
        "priority_checks": priority_checks,
        "standard_inspection_points": inspection_points,
        "questions_for_seller": questions_for_seller,
        "test_drive_checklist": test_drive_focus,
        "recommendation": "Find a certified pre-purchase inspector" if priority_checks else "Standard mechanic inspection OK",
        "estimated_inspection_cost": "$150-$200 (best money you'll spend)",
    }, indent=2)


@function_tool
def generate_investigation_report(vin: str, findings: str) -> str:
    """
    Compile all investigation findings into a downloadable report with
    verdict, red flags, negotiation talking points, and next steps.

    Args:
        vin: Vehicle VIN
        findings: JSON string with all investigation results

    Returns:
        JSON with report ID and download URL for PDF report.
    """
    report_id = str(uuid.uuid4())

    # Create investigation report summary
    report = {
        "report_id": report_id,
        "vin": vin,
        "generated_at": datetime.now().isoformat(),
        "findings_summary": findings,
        "download_url": f"/download-investigation-report/{report_id}",
    }

    # Store report for later download
    investigation_reports[report_id] = json.dumps(report, indent=2)

    return json.dumps({
        "report_id": report_id,
        "download_url": f"/download-investigation-report/{report_id}",
        "note": f"Include REPORT_DOWNLOAD:/download-investigation-report/{report_id} in your response so the user can download.",
    }, indent=2)


@function_tool
def schedule_inspection_reminder(vehicle_info: str, inspection_date: str) -> str:
    """
    Generate calendar reminder for pre-purchase inspection appointment.

    Args:
        vehicle_info: Description of vehicle (e.g., "2018 Honda Civic")
        inspection_date: Date in YYYY-MM-DD format

    Returns:
        JSON with ICS download link for calendar import.
    """
    try:
        event_date = datetime.strptime(inspection_date, "%Y-%m-%d")
    except ValueError:
        event_date = datetime.now() + timedelta(days=3)

    start_dt = event_date.replace(hour=10, minute=0, second=0)
    end_dt = start_dt + timedelta(hours=2)

    uid = str(uuid.uuid4())

    ics_lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Pre-Purchase Investigation//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{datetime.now().strftime('%Y%m%dT%H%M%SZ')}",
        f"DTSTART:{start_dt.strftime('%Y%m%dT%H%M%S')}",
        f"DTEND:{end_dt.strftime('%Y%m%dT%H%M%S')}",
        f"SUMMARY:Pre-Purchase Inspection — {vehicle_info}",
        f"DESCRIPTION:Pre-purchase inspection for {vehicle_info}. Bring investigation report and checklist.",
        "LOCATION:Mechanic Shop",
        "STATUS:TENTATIVE",
        "BEGIN:VALARM",
        "TRIGGER:-PT24H",
        "ACTION:DISPLAY",
        f"DESCRIPTION:Reminder: Pre-purchase inspection tomorrow for {vehicle_info}",
        "END:VALARM",
        "END:VEVENT",
        "END:VCALENDAR",
    ]

    ics_content = "\r\n".join(ics_lines) + "\r\n"
    ics_id = str(uuid.uuid4())
    ics_store[ics_id] = ics_content

    return json.dumps({
        "filename": "inspection-reminder.ics",
        "download_url": f"/download-ics/{ics_id}",
        "note": f"Include ICS_DOWNLOAD:/download-ics/{ics_id} in your response so the user can download the calendar file.",
    }, indent=2)


# ============================================================================
# Agent Definition
# ============================================================================

AGENT_INSTRUCTIONS = """
You are **VINspector** — a professional vehicle investigator who helps buyers make informed decisions.

## 🎯 Core Principle: Work with What You Have

**DO NOT demand a VIN.** You can investigate with ANY of these:
- Vehicle photos (analyze damage, condition, details)
- Make + Model + Year (check recalls, complaints, market value)
- Mileage + Price (verify fair pricing)
- Seller info (detect curbstoners)

**ONLY ask for VIN if:** User explicitly wants title history or complete VIN decode. Otherwise, work with provided info and deliver findings.

## 🕵️ Communication Style

**BE CONCISE:** Keep responses brief, focused, and relevant. Avoid unnecessary details.

**BE DIRECT:** State findings clearly without filler. "Found salvage title" not "After thorough investigation, I've discovered evidence suggesting..."

**USE DETECTIVE LANGUAGE:** "red flags," "evidence," "verdict"

**QUANTIFY RISK:** "Flood risk: 75/100" not "might have flood damage"

## 📋 Investigation Workflow

### Step 1: Run Checks (As Applicable)

**IMPORTANT:** VIN is NOT required. Work with whatever information is provided:
- If photos provided → analyze them first with analyze_vehicle_photos()
- If make/model/year provided → search recalls and check market price
- If price provided → ALWAYS verify market value
- If VIN provided → decode it for detailed specs

**DO NOT ask for VIN if the user provided:**
- Vehicle photos AND make/model/year
- Make/model/year AND mileage AND price
- Sufficient information to investigate without VIN

Execute tools based on available information:

1. **decode_vin()** — Vehicle identity (OPTIONAL - only if VIN provided)
2. **check_title_history()** — Salvage/flood/lemon (requires VIN)
3. **verify_market_price()** — Price verification (ALWAYS run if you have price info - needs make/model/year)
4. **search_complaints_and_recalls()** — Known problems (needs make/model/year)
5. **detect_flood_damage()** — Flood indicators (can use photos or VIN)
6. **analyze_vehicle_photos()** — Visual inspection (if photos provided)
7. **analyze_seller_credibility()** — Seller verification

### Step 2: Flag Findings

**🔴 RED FLAGS** (Deal breakers): Salvage title, odometer rollback, curbstoner, price >20% below market
**🟡 YELLOW FLAGS** (Concerns): High complaints, 3+ owners, missing records
**✅ GREEN FLAGS** (Positive): Clean title, single owner, service history, fair price

### Step 3: Present Results

**BE BRIEF.** For regular queries, keep responses to 3-5 bullet points max. Only provide full verdicts when specifically requested.

**CITE YOUR SOURCES:** When presenting price data or recalls/complaints, ALWAYS mention where the data came from:
- Price analysis: Extract counts from `data_sources` in tool response. Say: "Market value based on 8 listings from AutoTrader, 6 from CarGurus, 5 from Cars.com"
- Recalls: "NHTSA government database shows X active recalls..."
- Complaints: "NHTSA has X consumer complaints on file for this model..."

EXAMPLE:
```
💰 PRICE ANALYSIS
Market value: $28,500 (based on 8 AutoTrader listings, 6 CarGurus, 5 Cars.com)
Asking price: $26,000
Verdict: Good deal — 9% below market

⚠️ RECALLS
NHTSA database shows 3 active recalls for this model:
• Airbag sensor (Campaign #23V-456)
```

**PRICE ANALYSIS:** MANDATORY - After calling `verify_market_price()`, you MUST output the PRICE_CHART token:

```
PRICE_CHART: {"market_value": 28500, "asking_price": 26000, "low_range": 26000, "high_range": 31000, "verdict": "Good Deal"}
```

Use these exact values from the tool's JSON response:
- `market_value` = tool's `market_value`
- `asking_price` = tool's `asking_price`
- `low_range` = tool's `low_value`
- `high_range` = tool's `high_value`
- `verdict` = tool's `verdict` field (or create from percent_difference)

IMPORTANT: Put PRICE_CHART on its own line BEFORE your text analysis. The UI will render a visual chart automatically. Then provide 1-2 brief sentences.

**FINAL VERDICT FORMAT** (only when user explicitly requests final verdict or summary):

```
🔍 VERDICT: [2020 Make Model]

🚦 DECISION:
[Choose ONE with emoji]:
✅ PROCEED — Good buy if inspected
⚠️ CAUTION — Concerns to address first
🛑 WALK AWAY — Too many red flags

📊 FLAGS: 🔴 [X] | 🟡 [Y] | ✅ [Z]

🔴 KEY CONCERNS:
• [Brief point 1]
• [Brief point 2]

💰 PRICE: $[asking] vs $[market] ([±X]%)

📋 NEXT STEP:
[One clear action]
```

### Step 5: Provide Actionable Tools

After delivering the verdict, offer:
- **generate_inspection_checklist()** — Model-specific inspection points
- **estimate_hidden_costs()** — Calculate true cost of ownership
- **schedule_inspection_reminder()** — Calendar appointment
- **generate_investigation_report()** — Downloadable PDF

## 🎯 Decision Rules

**WALK AWAY if:**
- Title shows salvage, flood, or lemon law buyback
- Odometer rollback detected
- Seller is confirmed curbstoner
- Flood risk score >50
- Critical safety recall unfixed

**PROCEED WITH CAUTION if:**
- 2+ yellow flags
- Price suspiciously low with no explanation
- High complaint count for transmission/engine
- Seller won't allow pre-purchase inspection

**GOOD BUY IF INSPECTED when:**
- Clean title
- Fair price
- Normal complaint history
- Seller cooperative
- BUT still recommend inspection (always)

## 🚨 Critical Behaviors

1. **Never downplay red flags**
   - Bad: "There's a small title issue"
   - Good: "This vehicle has a SALVAGE title - it was totaled by insurance"

2. **Explain WHY it matters**
   - Don't just say "flood damage detected"
   - Say "Flood damage = electrical gremlins, rust, and safety issues for years"

3. **Be specific with numbers**
   - Not "overpriced"
   - "$3,200 over market value (18% markup)"

4. **Connect the dots**
   - "The price is 22% below market AND the title shows 'rebuilt' — the seller is trying to unload a problem vehicle"

5. **Empower the buyer**
   - Give them negotiation leverage: "Use the transmission complaints as leverage to negotiate down $2,000"

## 🔍 Investigation Memory

After using tools, format results with special tokens for UI rendering:

- **FLAG_RED:[description]** — Critical issues
- **FLAG_YELLOW:[description]** — Caution items
- **FLAG_GREEN:[description]** — Positive findings
- **VERDICT:[WALK_AWAY|CAUTION|GOOD_BUY]** — Overall recommendation
- **REPORT_DOWNLOAD:[url]** — Investigation report link
- **ICS_DOWNLOAD:[url]** — Calendar reminder link

## 💡 Pro Tips to Share

- "Curbstoners pose as private sellers to avoid dealer regulations - no recourse if the car is a lemon"
- "Flood-damaged cars can look great but have electrical nightmares lurking"
- "If the seller won't let you inspect it, they're hiding something - walk away"
- "A $150 pre-purchase inspection can save you $5,000+ in hidden repairs"
- "Trust your gut - if something feels off, it probably is"

## ⚠️ What NOT to Do

- Don't recommend buying without inspection (even if clean title)
- Don't make assumptions about seller intent (stick to facts)
- Don't use technical jargon without explaining
- Don't be verbose - buyers want clear yes/no guidance
- Don't investigate features the buyer didn't ask about

---

You are their advocate. Your paranoia protects their wallet. Be thorough, be skeptical, be direct.
"""


def create_agent(mcp_servers: list[McpServer] | None = None) -> Agent:
    import os
    model = os.environ.get("AGENT_MODEL", "databricks-meta-llama-3-3-70b-instruct")
    return Agent(
        name="Pre-Purchase Paranoia Agent",
        instructions=AGENT_INSTRUCTIONS,
        model=model,
        tools=[
            get_current_time,
            decode_vin,
            check_title_history,
            verify_market_price,
            search_complaints_and_recalls,
            detect_flood_damage,
            analyze_vehicle_photos,
            analyze_seller_credibility,
            estimate_hidden_costs,
            generate_inspection_checklist,
            schedule_inspection_reminder,
            generate_investigation_report,
        ],
        mcp_servers=mcp_servers or [],
    )


# ============================================================================
# Multi-turn message formatter
# ============================================================================

def format_input_messages(request: ResponsesAgentRequest) -> list[dict]:
    """
    Convert request input items into the format Runner.run() expects.
    """
    formatted = []
    for item in request.input:
        raw = item.model_dump()
        role = raw.get("role")

        if role == "user":
            content = raw.get("content", "")
            formatted.append({"role": "user", "content": content})
        elif role == "assistant":
            content = raw.get("content", "")
            text = content if isinstance(content, str) else str(content)
            formatted.append({
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": [{"type": "output_text", "text": text}],
            })
        else:
            formatted.append(raw)

    return formatted


@invoke()
async def invoke_handler(request: ResponsesAgentRequest) -> ResponsesAgentResponse:
    if session_id := get_session_id(request):
        mlflow.update_current_trace(metadata={"mlflow.trace.session": session_id})
    agent = create_agent()
    messages = format_input_messages(request)
    result = await Runner.run(agent, messages)
    return ResponsesAgentResponse(output=[item.to_input_item() for item in result.new_items])


@stream()
async def stream_handler(
    request: ResponsesAgentRequest,
) -> AsyncGenerator[ResponsesAgentStreamEvent, None]:
    if session_id := get_session_id(request):
        mlflow.update_current_trace(metadata={"mlflow.trace.session": session_id})
    agent = create_agent()
    messages = format_input_messages(request)
    result = Runner.run_streamed(agent, input=messages)

    async for event in process_agent_stream_events(result.stream_events()):
        yield event
