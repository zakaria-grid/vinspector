# 🔧 AutoCare Advisor Pro — New Tools Reference

## Tool Inventory

Your agent now has **10 specialized tools**:

---

## 1️⃣ `get_current_time()`
**Purpose:** Get current date and time  
**Returns:** ISO format timestamp  
**Usage:** Automatic reminder notifications, time-dependent logic

**Example:**
```
Agent uses this to:
- Calculate days until maintenance due
- Set reminder schedules  
- Timestamp reports
```

---

## 2️⃣ `parse_carfax_report(report_text: str)`
**Purpose:** Extract and analyze Carfax reports  
**Input:** Full text from PDF/document  
**Returns:** JSON with vehicle info, service history, maintenance analysis

**Extracts:**
- Vehicle: year, make, model, VIN
- Service history: dates, mileage, descriptions
- Maintenance due: overdue and upcoming items
- Accident history (if present)
- Registration expiration

**Example:**
```python
Input: "2018 Toyota Camry VIN: 4T1BF1K part BF1234567..."
Output: {
  "vehicle": {
    "year": 2018,
    "make": "Toyota",
    "model": "Camry",
    "mileage": 82500
  },
  "last_services": [...],
  "due_items": [
    {"item": "Oil Change", "urgency": "OVERDUE"},
    {"item": "Transmission Fluid", "urgency": "DUE SOON"}
  ]
}
```

**User Commands:**
```
"Analyze my Carfax report"
"Upload this service report"
"What does it say about my maintenance?"
```

---

## 3️⃣ `generate_maintenance_plan(brand, year, mileage, oil_type)`
**Purpose:** Create comprehensive maintenance schedule  
**Input:** Vehicle details (required)  
**Returns:** JSON with maintenance intervals and urgency levels

**Parameters:**
- `brand` (str): "Toyota", "Honda", "BMW"
- `year` (int): Vehicle model year (1980-2026)
- `mileage` (int): Current odometer reading
- `oil_type` (str): "synthetic" or "conventional"

**Example:**
```python
generate_maintenance_plan("Toyota", 2018, 82000, "synthetic")
→ {
  "vehicle": {"brand": "Toyota", "year": 2018, "mileage": 82000},
  "maintenance_plan": [
    {
      "item": "Oil Change",
      "urgency": "OVERDUE",
      "next_due_miles": 90000,
      "miles_until_due": -2000,
      "interval_miles": 10000
    },
    ...
  ]
}
```

**User Commands:**
```
"I have a 2018 Toyota with 82,000 miles"
"Generate maintenance plan for my vehicle"
"Create a schedule for my 2020 Honda"
```

---

## 4️⃣ `generate_vehicle_report(brand, year, mileage)`
**Purpose:** Create comprehensive health dashboard  
**Input:** Basic vehicle info (required)  
**Returns:** Health metrics, value, costs, recommendations

**Returns:**
```json
{
  "health_metrics": {
    "overall_health_score": 72,
    "estimated_value": "$16,200",
    "remaining_service_life": "10 years"
  },
  "upcoming_12_month_costs": {...},
  "estimated_annual_maintenance": "$1,200",
  "recommendations": [...]
}
```

**Calculates:**
- Vehicle depreciation (15% per year)
- Mileage adjustment (5% reduction if high)
- Maintenance costs (next 12 months)
- Remaining vehicle life
- Health score (0-100)

**User Commands:**
```
"Show me my vehicle health report"
"What's my car worth?"
"Estimate my maintenance costs"
"How much longer will this car last?"
```

---

## 5️⃣ `check_vehicle_recalls(brand, year)`
**Purpose:** Check for open recalls and safety bulletins  
**Input:** Vehicle make and year (required)  
**Returns:** JSON with recalls, severity, and repair info

**Returns:**
```json
{
  "vehicle": "2018 Toyota Camry",
  "total_recalls": 2,
  "recalls": [
    {
      "id": "NHTSA2019-0042",
      "title": "Power Window Regulator",
      "severity": "Medium",
      "affected_units": "65,000+",
      "description": "Window may not latch properly..."
    }
  ]
}
```

**Tracks:**
- Recall ID (NHTSA reference)
- Severity level (Critical/Medium/Low)  
- Number of affected vehicles
- Detailed description
- FREE repair availability

**User Commands:**
```
"Check for recalls"
"Are there any safety issues?"
"Any recalls on a 2018 Toyota?"
"Safety bulletin check"
```

---

## 6️⃣ `schedule_maintenance_calendar(events: str)`
**Purpose:** Create Google Calendar links for maintenance  
**Input:** JSON array of events  
**Returns:** JSON with clickable Google Calendar URLs

**Event Object:**
```json
{
  "title": "Oil Change — 2018 Honda Accord",
  "date": "2024-02-15",
  "description": "Change oil and oil filter",
  "duration_hours": 1
}
```

**Returns:**
```json
{
  "calendar_events": [
    {
      "title": "Oil Change",
      "date": "2024-02-15",
      "google_calendar_link": "https://calendar.google.com/..."
    }
  ]
}
```

**Google Calendar Features:**
- Automatic event scheduling
- Duration pre-filled
- Click-to-add functionality
- Works cross-device
- Add reminders in calendar app

**User Commands:**
```
"Add these to my calendar"
"Schedule maintenance reminders"
"Create calendar events"
"Set up Google Calendar"
```

---

## 7️⃣ `find_nearby_auto_shops(location: str, service_type: str)`
**Purpose:** Generate Google Maps search links for shops  
**Input:** Location (city/ZIP) and service type  
**Returns:** JSON with shop types and Google Maps links

**Parameters:**
- `location` (str): "Houston, TX" or "77001"
- `service_type` (str): "oil change", "brake repair", "auto repair"

**Returns:**
```json
{
  "shop_links": {
    "primary": {
      "search": "oil change near Houston, TX",
      "google_maps_link": "https://www.google.com/maps/search/..."
    },
    "oil_change": {...},
    "brake_shop": {...},
    "tire_shop": {...},
    "dealer": {...}
  }
}
```

**Service Types Included:**
- General auto repair
- Oil change specialists
- Brake shops
- Tire shops
- Dealership service centers

**User Commands:**
```
"Find shops near me"
"Where can I get an oil change in Houston?"
"Find nearby brake repair shops"
"Dealership service centers in 77001"
```

---

## 8️⃣ `generate_ics_calendar_file(events: str)`
**Purpose:** Generate ICS file for universal calendar import  
**Input:** JSON array of events  
**Returns:** Complete ICS file content (can be downloaded)

**File Format:**
- iCalendar format (.ics)
- Universal standard
- Works with ALL calendar apps:
  - Google Calendar ✅
  - Outlook ✅
  - Apple Calendar ✅
  - Thunderbird ✅
  - Any .ics-compatible app

**ICS Content:**
```
BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//AutoCare Advisor Pro//EN
X-WR-CALNAME:Vehicle Maintenance

BEGIN:VEVENT
UID:autocare-0-1704067200
DTSTART:20240215T090000
DTEND:20240215T100000
SUMMARY:Oil Change — Toyota Camry
DESCRIPTION:Change oil and oil filter
STATUS:TENTATIVE
END:VEVENT

END:VCALENDAR
```

**Benefits:**
- Single file with all events
- Import to multiple devices
- Sync across all calendars
- Works offline
- Automatic reminders

**User Commands:**
```
"Generate ICS file"
"Export to calendar format"
"Download calendar file"
"Create .ics export"
```

---

## 9️⃣ `estimate_maintenance_costs(maintenance_items: str)`
**Purpose:** Estimate service costs (professional vs DIY)  
**Input:** JSON array of maintenance items  
**Returns:** Cost breakdown with DIY analysis

**Cost Estimates Include:**
```json
{
  "breakdown": {
    "oil_change": {
      "parts_cost": 30,
      "labor_cost": 40,
      "total": 70,
      "diy_possible": true,
      "diy_cost": 30
    }
  },
  "total_if_professional": "$1,420",
  "total_if_diy": "$600",
  "savings_with_diy": "$820"
}
```

**Services Tracked:**
- Oil changes (conventional/synthetic)
- Tire rotation
- Air filters
- Brake pads
- Battery replacement
- Transmission fluid
- Cabin air filter
- And more...

**User Commands:**
```
"Estimate costs"
"How much will maintenance cost?"
"Professional vs DIY pricing"
"What's the cheapest way?"
"Can I DIY this?"
```

---

## 🔟 `track_registration_insurance(year: int, state: str)`
**Purpose:** Track registration and insurance renewal dates  
**Input:** Vehicle year and state  
**Returns:** Renewal dates and reminders

**State Support:**
- Texas (TX) - Every 24 months
- California (CA) - Every 12 months
- New York (NY) - Every 24 months
- And more...

**Returns:**
```json
{
  "registration": {
    "frequency": "Every 24 months",
    "next_due": "June 2024",
    "days_until": 47,
    "reminder": "Renew by June 1"
  },
  "insurance": {
    "frequency": "Typically every 12 months",
    "typical_due_date": "Anniversary of policy",
    "reminder": "Check policy documents"
  }
}
```

**Features:**
- State-specific schedules
- Automatic date calculation
- Reminder logic
- Action items
- Renewal tips

**User Commands:**
```
"When is registration due?"
"Insurance renewal dates"
"Check registration deadline"
"Show compliance dates"
```

---

## 🎯 How Tools Work Together

### Typical Flow:

```
User uploads Carfax report
    ↓
parse_carfax_report()
    ↓
generate_vehicle_report()
check_vehicle_recalls()
estimate_maintenance_costs()
track_registration_insurance()
    ↓
Comprehensive Analysis
    ↓
User asks to schedule
    ↓
schedule_maintenance_calendar()
generate_ics_calendar_file()
    ↓
Export files to user
    ↓
User asks for shops
    ↓
find_nearby_auto_shops()
    ↓
Google Maps links
```

---

## 📝 Tool Invocation Examples

### Example 1: Full Analysis
```
Agent calls:
1. parse_carfax_report(report_text)
2. generate_vehicle_report(brand, year, mileage)
3. check_vehicle_recalls(brand, year)
4. estimate_maintenance_costs(items)
5. track_registration_insurance(year, state)

Result: Complete vehicle health dashboard
```

### Example 2: Calendar Export
```
Agent calls:
1. schedule_maintenance_calendar(events)
   → User gets Google Calendar links

2. generate_ics_calendar_file(events)
   → User gets .ics file download

Result: Maintenance in user's calendar
```

### Example 3: Shop Finding
```
Agent calls:
1. find_nearby_auto_shops("Houston, TX", "oil change")

Result: Google Maps links with ratings
```

---

## 🔄 Agent Decision Logic

Agent automatically determines when to use each tool:

```
IF user provides Carfax report
  → parse_carfax_report()
  → generate_vehicle_report()
  
IF user mentions recalls
  → check_vehicle_recalls()
  
IF user asks about costs
  → estimate_maintenance_costs()
  
IF user wants calendar
  → schedule_maintenance_calendar()
  → generate_ics_calendar_file()
  
IF user wants shops
  → find_nearby_auto_shops()
  
IF user asks about renewal
  → track_registration_insurance()
```

---

## 📞 Support

For tool-specific issues:
- Check [agent.py](agent_server/agent.py) for tool definitions
- Review tool parameters and return values
- Test with sample inputs
- Check error messages for guidance

**Tools are always improving!** 🚀
