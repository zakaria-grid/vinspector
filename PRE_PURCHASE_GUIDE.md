# The Pre-Purchase Paranoia Agent

> **A detective-style AI agent that investigates used vehicles before purchase, uncovering hidden problems and protecting buyers from costly mistakes.**

---

## 🕵️ What It Does

The Pre-Purchase Paranoia Agent is your personal vehicle detective. Unlike generic car shopping assistants, it approaches every used vehicle with **healthy skepticism**, systematically investigating potential red flags and building a comprehensive risk profile.

### Core Investigation Capabilities

✅ **VIN Decoding & Analysis**
- Extracts manufacturer, year, country of origin
- Identifies flood-prone manufacturing locations
- Cross-references with historical disaster events (hurricanes, floods)

✅ **Title History Investigation**
- Detects salvage, flood, lemon law buybacks
- Identifies odometer rollback fraud
- Tracks ownership history and frequency

✅ **Market Price Verification**
- Compares asking price to market value
- Flags suspiciously low prices (>20% below market = red flag)
- Provides negotiation leverage insights

✅ **Recall & Complaint Search**
- Searches NHTSA database for recalls
- Aggregates common failure patterns
- Identifies safety-critical issues

✅ **Flood Damage Detection**
- Multi-factor flood risk scoring
- Cross-references VIN origin + title brand + service history
- Provides inspection checklist for flood indicators

✅ **Seller Credibility Analysis**
- Detects "curbstoners" (unlicensed dealers posing as private sellers)
- Flags suspicious listing patterns
- Analyzes seller behavior red flags

✅ **Hidden Cost Estimation**
- Calculates immediate repair needs
- Forecasts 12-month maintenance costs
- Estimates total first-year cost of ownership

✅ **Pre-Purchase Inspection Checklists**
- Model-specific inspection points
- Prioritizes checks based on discovered red flags
- Includes questions to ask seller during test drive

---

## 🎯 Key Features

### Detective Persona

The agent adopts a hard-nosed investigator tone:
- **Skeptical**: "They say it's 'mint condition,' but let me verify that..."
- **Direct**: "This is a HARD NO" vs. "Proceed with caution"
- **Protective**: "My job is to keep you from getting burned"

### Flag-Based Reporting

Findings are categorized into three tiers:

**🔴 RED FLAGS** (Deal breakers):
- Salvage/flood title
- Odometer rollback
- Confirmed curbstoner
- Price >20% below market (hiding damage)
- Critical unfixed safety recalls

**🟡 YELLOW FLAGS** (Investigate further):
- High complaint count for this model
- 3+ previous owners
- Price 10-20% below market
- Missing service records

**✅ GREEN FLAGS** (Positive signs):
- Clean title
- Single owner
- Complete service history
- Fair market price

### Conditional Reasoning

The agent chains tools based on findings:
```
IF price < market * 0.85:
    → check_title_history()
    IF title == "salvage" OR "flood":
        → detect_flood_damage()
        → analyze_listing_photos()
        → VERDICT: WALK AWAY
```

### Actionable Outputs

Every investigation concludes with:
- **Verdict**: WALK AWAY / PROCEED WITH CAUTION / GOOD BUY IF INSPECTED
- **Prioritized next steps** (e.g., "Get pre-purchase inspection focusing on frame damage")
- **Negotiation talking points** (e.g., "Use the transmission complaints to negotiate down $2,000")
- **Downloadable investigation report** (JSON with all findings)
- **Calendar reminder** for inspection appointment

---

## 🚀 Quick Start

### Local Development

```bash
# Set up environment
uv run quickstart

# Start the agent server
uv run start-app

# Open browser to http://localhost:8000
```

### Investigation Workflow

**Option 1: Upload Carfax Report**
1. Click "Upload" tab
2. Drop Carfax PDF + listing photos
3. Click "Start Investigation"
4. Agent analyzes documents and delivers verdict

**Option 2: Enter VIN Manually**
1. Click "Enter VIN" tab
2. Paste 17-character VIN
3. Enter asking price (optional)
4. Select seller type (private/dealer)
5. Click "Investigate Vehicle"

**Option 3: Chat Investigation**
Ask the agent directly:
- "Investigate VIN: 1HGBH41JXMN109186, asking price $14,500"
- "Check if this vehicle has a flood title"
- "Is the price fair for a 2018 Honda Civic with 65,000 miles?"

---

## 🔬 Investigation Tools

The agent has access to 11 specialized investigation tools:

| Tool | Purpose | Example Use |
|------|---------|-------------|
| `decode_vin()` | Extract vehicle identity + flood risk | Detects Louisiana origin (Katrina zone) |
| `check_title_history()` | Find salvage/flood/lemon titles | Uncovers hidden "rebuilt" status |
| `verify_market_price()` | Compare asking price to market | Flags $14K asking vs $18K market = red flag |
| `search_complaints_and_recalls()` | Find NHTSA recalls + common issues | "412 reports of transmission failure at 60K miles" |
| `detect_flood_damage()` | Multi-factor flood risk analysis | Combines VIN + title + service patterns |
| `analyze_seller_credibility()` | Detect curbstoners (unlicensed dealers) | "Seller has 8 active listings but claims 'private'" |
| `estimate_hidden_costs()` | Calculate repair + maintenance costs | "$3,200 in immediate repairs needed" |
| `generate_inspection_checklist()` | Model-specific inspection points | "Check for transmission shudder (known issue)" |
| `schedule_inspection_reminder()` | Create calendar appointment | Downloadable .ics file |
| `generate_investigation_report()` | Export findings as JSON | Complete investigation report |

---

## 📊 Example Investigation Output

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  🕵️ INVESTIGATION COMPLETE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

VEHICLE: 2017 Honda Civic
VIN: 1HGBH41JXMN109186
ASKING PRICE: $14,400

VERDICT: ⚠️ PROCEED WITH EXTREME CAUTION

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  🔴 RED FLAGS: 2
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

❌ Title shows: SALVAGE - FLOOD
   → Vehicle was declared total loss due to flood damage
   → Impact: Electrical issues, rust, safety problems for years
   → Recommendation: WALK AWAY - Do not buy flood vehicles

❌ Price 22% below market
   → Market value: $18,500 | Asking: $14,400 | Difference: -$4,100
   → This price is too good to be true
   → Seller is trying to unload problem vehicle

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  🟡 YELLOW FLAGS: 1
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

⚠️  412 NHTSA complaints about transmission failure
   → Common issue: Transmission fails between 50K-80K miles
   → Repair cost: ~$3,500
   → Action: If you proceed, get transmission inspected

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  ✅ GREEN FLAGS: 0
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

None found.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  📋 NEXT STEPS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

1. ❌ DO NOT PROCEED with this vehicle
2. Flood-damaged vehicles have long-term problems
3. Find a clean-title vehicle instead
```

---

## 🎨 UI Design Philosophy

### Detective Noir Theme

The UI uses a dark detective aesthetic to match the investigative persona:

**Color Palette:**
- Deep Navy (#0a1929) - Background
- Red (#dc2626) - Red flags, danger
- Amber (#f59e0b) - Yellow flags, caution
- Green (#10b981) - Green flags, safe
- Light Gray (#e5e7eb) - Text

**Visual Elements:**
- 🕵️ Detective icon (replaces generic car icon)
- Real-time flag counters (animated on update)
- Evidence timeline visualization
- Investigation board layout

---

## 🏗️ Technical Architecture

### Data Sources (Simulated → Real)

**Current (Phase 1 - Demo):**
- Simulated VIN decoder (pattern matching)
- Mock title history database
- Rule-based market pricing
- Static recall/complaint data

**Future (Phase 2 - Production):**
- NHTSA API for VIN decode + recalls
- NMVTIS for title history
- KBB/Edmunds API for pricing
- Vector Search on complaint narratives

### Databricks Platform Integration

**Unity Catalog Tables:**
```
pre_purchase_agent.vehicle_data.vin_decoder_cache
pre_purchase_agent.vehicle_data.title_history
pre_purchase_agent.safety_data.nhtsa_complaints
```

**Vector Search Indexes:**
```
pre_purchase_agent.safety_data.complaints_vector_index
  → Embedding-based search on complaint narratives
  → Find similar issues across different model years
```

**UC Functions (Planned):**
```sql
CREATE FUNCTION decode_vin(vin STRING) ...
CREATE FUNCTION estimate_market_value(...) ...
CREATE FUNCTION analyze_ownership_pattern(...) ...
```

---

## 📈 Evaluation Criteria Alignment

### Agentic Behavior (30%)

✅ **Multi-step conditional reasoning**
- Agent sees low price → checks title → detects flood → escalates to "WALK AWAY"
- Chains 5+ tools based on findings
- Weighs conflicting signals (low price + clean title + flood zone = suspicious)

### Wow Factor (30%)

✅ **Memorable and specific**
- Detective persona ("Here's what they're NOT telling you...")
- Surprising insights ("This VIN originated in Hurricane Katrina flood zone")
- Visual flag counter animation

### Utility (20%)

✅ **Actually saves buyers money**
- Detects $5,000+ in hidden repair costs
- Prevents buying flood-damaged vehicles
- Provides negotiation leverage

### Demo Quality (20%)

✅ **Polished presentation**
- Detective noir UI theme
- Real-time flag counters
- Downloadable investigation reports
- No bugs in core investigation flow

---

## 🔮 Roadmap

**Phase 1: Foundation (Complete)**
- ✅ Detective persona implementation
- ✅ Simulated data sources
- ✅ Core investigation tools
- ✅ Flag-based UI

**Phase 2: Data Layer (In Progress)**
- [ ] Unity Catalog table setup
- [ ] Vector Search integration
- [ ] UC Functions deployment

**Phase 3: Real APIs**
- [ ] NHTSA API integration
- [ ] KBB/Edmunds pricing API
- [ ] NMVTIS title check

**Phase 4: Advanced Features**
- [ ] Photo damage detection (vision AI)
- [ ] Investigation memory (Vector Search on past cases)
- [ ] MCP server for NHTSA data

---

## 💡 Pro Tips

**For Buyers:**
- Never skip pre-purchase inspection, even if title is clean
- If seller won't allow inspection, they're hiding something
- Low prices are red flags, not deals (ask why it's so cheap)
- Curbstoners pose as private sellers to avoid regulations

**For Demo:**
- Use VIN: `1HGBH41JXMN109186` for flood damage demo
- Show flag counters animating as agent discovers issues
- Highlight conditional reasoning (low price triggers title check)
- Export investigation report to show thoroughness

---

## 📚 Resources

**NHTSA Database:**
- Recalls: https://api.nhtsa.gov/SafetyRatings/
- Complaints: https://www.nhtsa.gov/recalls

**Title Check:**
- NMVTIS: https://vehiclehistory.bja.ojp.gov/

**Market Pricing:**
- Kelley Blue Book: https://www.kbb.com/
- Edmunds: https://www.edmunds.com/

**Curbstoner Detection:**
- FTC Guide: https://consumer.ftc.gov/articles/buying-used-car

---

## 🤝 Contributing

This is a showcase agent demonstrating Databricks Agent Framework capabilities. To adapt for your use case:

1. Replace simulated data with real APIs
2. Add Unity Catalog tables for your domain
3. Customize investigation workflow
4. Deploy using Databricks Asset Bundles

---

## 📄 License

This project is a demo template for educational purposes. Real production deployment requires:
- NHTSA API compliance
- NMVTIS data access agreement
- Pricing API licenses (KBB/Edmunds)

---

**Built with:**
- Databricks Agent Framework
- OpenAI Agents SDK
- MLflow for tracing
- Unity Catalog (future)
- Vector Search (future)

---

**Questions?**
See [CLAUDE.md](CLAUDE.md) and [AGENTS.md](AGENTS.md) for development guidance.
