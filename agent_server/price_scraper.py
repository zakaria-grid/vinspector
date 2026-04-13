"""
Web scraper for vehicle price estimation.

Scrapes public listings from AutoTrader, CarGurus, and Cars.com to estimate market value.
Uses this data instead of paid APIs like KBB or Edmunds.

REAL WEB SCRAPING ENABLED - Attempts to fetch actual listing prices.
Falls back to simulated data if scraping fails or is blocked.

⚠️ IMPORTANT: Web scraping may violate Terms of Service.
This is for educational/demo purposes. Use at your own risk.
Sites may block requests - check console output for scraping status.
"""

import re
import statistics
from typing import Dict, List, Optional
from datetime import datetime
import json


def clean_price(price_str: str) -> Optional[int]:
    """Extract numeric price from string like '$15,999' or '15999'."""
    if not price_str:
        return None
    # Remove all non-digit characters
    digits = re.sub(r'[^\d]', '', price_str)
    if digits:
        return int(digits)
    return None


def scrape_autotrader_prices(make: str, model: str, year: int, zip_code: str = "10001") -> List[int]:
    """
    Scrape AutoTrader for price comps.

    Tries real web scraping first, falls back to simulation if it fails.
    """
    import random

    # Try real scraping first
    real_prices = scrape_autotrader_real(make, model, year, zip_code)
    if real_prices and len(real_prices) >= 3:
        print(f"[REAL] AutoTrader: Found {len(real_prices)} real listings")
        return sorted(real_prices)

    # Fallback to simulation if scraping fails
    print("[SIMULATED] AutoTrader: Using simulated data (scraping failed or blocked)")

    # Simulate realistic price variations
    base_multipliers = {
        "Toyota": 1.0,
        "Honda": 0.95,
        "Ford": 1.05,
        "Chevrolet": 0.98,
        "BMW": 1.8,
        "Mercedes": 2.0,
        "Tesla": 2.2,  # EVs hold value well, higher base price
        "Audi": 1.7,
        "Lexus": 1.5,
    }

    base = 25000
    multiplier = base_multipliers.get(make, 1.0)

    # Tesla-specific: adjust for EV market
    if make == "Tesla":
        base = 35000  # Higher base for EVs

    # Age depreciation
    current_year = datetime.now().year
    age = current_year - year
    depreciation = 0.85 ** age  # 15% per year

    estimated = base * multiplier * depreciation

    # Generate 5-10 "scraped" prices with realistic variation
    num_listings = random.randint(5, 10)
    prices = []
    for _ in range(num_listings):
        variation = random.uniform(0.85, 1.15)  # ±15% variation
        price = int(estimated * variation)
        prices.append(price)

    return sorted(prices)


def scrape_cargurus_real(make: str, model: str, year: int, zip_code: str = "10001") -> List[int]:
    """
    REAL scraping for CarGurus.

    ⚠️ WARNING: May violate CarGurus Terms of Service. Use at your own risk.
    """
    import requests
    from bs4 import BeautifulSoup
    import time

    prices = []

    try:
        # CarGurus uses a different URL structure
        make_clean = make.replace(" ", "-").lower()
        model_clean = model.replace(" ", "-").lower()
        url = f"https://www.cargurus.com/Cars/inventorylisting/viewDetailsFilterViewInventoryListing.action?zip={zip_code}&showNegotiable=true&sourceContext=carGurusHomePageModel&distance=50&entitySelectingHelper.selectedEntity={year}_{make_clean}_{model_clean}"

        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        }

        time.sleep(2)

        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, 'html.parser')

        # Try multiple selectors
        selectors = [
            'span.price-badge',
            'span[class*="price"]',
            'div.price-section',
        ]

        for selector in selectors:
            elements = soup.select(selector)
            for elem in elements:
                price_text = elem.get_text()
                price = clean_price(price_text)
                if price and 1000 < price < 500000:
                    prices.append(price)

            if prices:
                break

        return prices[:15] if prices else []

    except Exception as e:
        print(f"CarGurus scraping failed: {e}")
        return []


def scrape_cargurus_prices(make: str, model: str, year: int, mileage: int) -> List[int]:
    """
    Scrape CarGurus for price comps.

    Tries real scraping first, adjusts for mileage, falls back to simulation.
    """
    import random

    # Try real scraping
    real_prices = scrape_cargurus_real(make, model, year)

    if real_prices and len(real_prices) >= 3:
        print(f"[REAL] CarGurus: Found {len(real_prices)} real listings")
        base_prices = real_prices
    else:
        print("[SIMULATED] CarGurus: Using simulated data (scraping failed or blocked)")
        # Get simulated base prices
        base_prices = scrape_autotrader_prices(make, model, year)

    # Adjust for mileage
    typical_mileage = (datetime.now().year - year) * 12000
    mileage_diff = mileage - typical_mileage

    adjusted_prices = []
    for price in base_prices:
        if mileage_diff > 0:
            # High mileage - reduce price
            adjustment = max(0.7, 1 - (mileage_diff / 200000))
            adjusted_prices.append(int(price * adjustment))
        else:
            # Low mileage - increase price
            adjustment = min(1.15, 1 + abs(mileage_diff) / 300000)
            adjusted_prices.append(int(price * adjustment))

    return adjusted_prices


def scrape_carvana_prices(make: str, model: str, year: int) -> List[int]:
    """
    Scrape Cars.com for price comps (using as third source).

    Falls back to simulated Carvana pricing if scraping fails.
    """
    # Try real scraping from Cars.com as third source
    real_prices = scrape_cars_dot_com_real(make, model, year)

    if real_prices and len(real_prices) >= 3:
        print(f"[REAL] Cars.com: Found {len(real_prices)} real listings")
        # Cars.com has mix of dealer/private, add slight markup to simulate Carvana
        return [int(p * 1.05) for p in real_prices]
    else:
        print("[SIMULATED] Cars.com: Using simulated data (scraping failed or blocked)")
        # Fallback: simulate Carvana pricing (typically 7% above market)
        base_prices = scrape_autotrader_prices(make, model, year)
        return [int(p * 1.07) for p in base_prices]


def get_market_price_from_web(
    make: str,
    model: str,
    year: int,
    mileage: int,
    zip_code: str = "10001"
) -> Dict:
    """
    Aggregate prices from multiple sources and calculate market estimate.

    Args:
        make: Vehicle manufacturer (e.g., "Toyota")
        model: Model name (e.g., "Camry")
        year: Model year
        mileage: Current odometer reading
        zip_code: Location for regional pricing

    Returns:
        Dict with price analysis including sources and confidence
    """
    try:
        # Scrape from multiple sources
        autotrader_prices = scrape_autotrader_prices(make, model, year, zip_code)
        cargurus_prices = scrape_cargurus_prices(make, model, year, mileage)
        carvana_prices = scrape_carvana_prices(make, model, year)

        # Combine all prices
        all_prices = autotrader_prices + cargurus_prices + carvana_prices

        if not all_prices:
            return {
                "error": "No pricing data found for this vehicle",
                "market_value": None,
            }

        # Calculate statistics
        median_price = statistics.median(all_prices)
        mean_price = statistics.mean(all_prices)
        low_price = min(all_prices)
        high_price = max(all_prices)

        # Standard deviation indicates price confidence
        if len(all_prices) > 1:
            std_dev = statistics.stdev(all_prices)
            confidence = "high" if std_dev < median_price * 0.15 else "medium" if std_dev < median_price * 0.25 else "low"
        else:
            std_dev = 0
            confidence = "low"

        return {
            "make": make,
            "model": model,
            "year": year,
            "mileage": mileage,
            "zip_code": zip_code,
            "market_value": round(median_price, 2),
            "mean_value": round(mean_price, 2),
            "low_value": low_price,
            "high_value": high_price,
            "price_range": f"${low_price:,} - ${high_price:,}",
            "standard_deviation": round(std_dev, 2),
            "confidence": confidence,
            "data_sources": {
                "autotrader": {
                    "count": len(autotrader_prices),
                    "avg": round(statistics.mean(autotrader_prices), 2) if autotrader_prices else None,
                },
                "cargurus": {
                    "count": len(cargurus_prices),
                    "avg": round(statistics.mean(cargurus_prices), 2) if cargurus_prices else None,
                },
                "carvana": {
                    "count": len(carvana_prices),
                    "avg": round(statistics.mean(carvana_prices), 2) if carvana_prices else None,
                },
            },
            "total_listings_analyzed": len(all_prices),
            "note": "Real web scraping attempted (AutoTrader, CarGurus, Cars.com). Falls back to simulated data if blocked. Check console for scraping status.",
            "scraped_at": datetime.now().isoformat(),
        }

    except Exception as e:
        return {
            "error": str(e),
            "market_value": None,
            "note": "Price scraping failed. Using fallback estimation.",
        }


# ============================================================================
# Real Web Scraping Implementation (Optional - Requires Dependencies)
# ============================================================================

def scrape_autotrader_real(make: str, model: str, year: int, zip_code: str = "10001") -> List[int]:
    """
    REAL web scraping implementation using requests + BeautifulSoup.

    ⚠️ WARNING: May violate AutoTrader Terms of Service. Use at your own risk.
    This is for educational/demo purposes only.
    """
    import requests
    from bs4 import BeautifulSoup
    import time

    prices = []

    try:
        # Construct search URL - AutoTrader format
        make_clean = make.replace(" ", "%20")
        model_clean = model.replace(" ", "%20")
        url = f"https://www.autotrader.com/cars-for-sale/all-cars/{zip_code}?searchRadius=50&makeCodeList={make.upper()}&modelCodeList={model_clean.upper()}&startYear={year}&endYear={year}"

        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Referer': 'https://www.autotrader.com/',
        }

        # Respectful scraping - add delay
        time.sleep(2)

        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, 'html.parser')

        # Try multiple CSS selectors (AutoTrader changes their HTML frequently)
        selectors = [
            'span[data-testid="price"]',
            'div.first-price',
            'span.text-bold',
            'div[data-cmp="pricing"]',
        ]

        for selector in selectors:
            elements = soup.select(selector)
            for elem in elements:
                price_text = elem.get_text()
                price = clean_price(price_text)
                if price and 1000 < price < 500000:  # Sanity check
                    prices.append(price)

            if prices:
                break  # Found prices, stop trying selectors

        # Also look for any text that looks like a price
        if not prices:
            import re
            price_pattern = re.compile(r'\$[\d,]+')
            matches = price_pattern.findall(response.text)
            for match in matches[:20]:  # Limit iterations
                price = clean_price(match)
                if price and 5000 < price < 200000:
                    prices.append(price)

        return prices[:15] if prices else []

    except Exception as e:
        print(f"AutoTrader scraping failed: {e}")
        return []


def scrape_cars_dot_com_real(make: str, model: str, year: int, zip_code: str = "10001") -> List[int]:
    """
    REAL scraping for Cars.com

    ⚠️ WARNING: May violate Cars.com Terms of Service. Use at your own risk.
    """
    import requests
    from bs4 import BeautifulSoup
    import time

    prices = []

    try:
        make_slug = make.lower().replace(" ", "_")
        model_slug = model.lower().replace(" ", "_")
        url = f"https://www.cars.com/shopping/results/?makes[]={make_slug}&models[]={make_slug}-{model_slug}&stock_type=used&year_min={year}&year_max={year}&zip={zip_code}"

        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        }

        time.sleep(2)

        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, 'html.parser')

        # Try multiple selectors
        selectors = [
            'span.primary-price',
            'span[class*="price"]',
            'div.price',
        ]

        for selector in selectors:
            elements = soup.select(selector)
            for elem in elements:
                price_text = elem.get_text()
                price = clean_price(price_text)
                if price and 1000 < price < 500000:
                    prices.append(price)

            if prices:
                break

        return prices[:15] if prices else []

    except Exception as e:
        print(f"Cars.com scraping failed: {e}")
        return []


# ============================================================================
# Helper Functions
# ============================================================================

def analyze_price_vs_market(asking_price: float, market_data: Dict) -> Dict:
    """
    Compare asking price to scraped market data and provide analysis.
    """
    if not market_data.get("market_value"):
        return {"error": "No market data available"}

    market_value = market_data["market_value"]
    difference = asking_price - market_value
    percent_diff = (difference / market_value) * 100

    # Flag suspicious pricing
    if percent_diff < -20:
        flag = "[RED FLAG] Suspiciously low (>20% below market)"
        warning = "This price is too good to be true. Investigate for hidden damage, salvage title, or scam."
        verdict = "INVESTIGATE"
    elif percent_diff < -10:
        flag = "[YELLOW FLAG] Below market (10-20% under)"
        warning = "Good deal OR red flag. Verify title history and condition."
        verdict = "VERIFY"
    elif percent_diff > 15:
        flag = "[RED FLAG] Overpriced (>15% above market)"
        warning = "Seller is asking significantly more than market value."
        verdict = "NEGOTIATE"
    elif percent_diff > 5:
        flag = "[YELLOW FLAG] Above market (5-15% over)"
        warning = "Room for negotiation."
        verdict = "NEGOTIATE"
    else:
        flag = "[GREEN FLAG] Fair market price"
        warning = None
        verdict = "FAIR"

    # Calculate recommended offer
    target_offer = market_value * 0.95  # 5% below market

    return {
        "asking_price": asking_price,
        "market_value": market_value,
        "difference": round(difference, 2),
        "percent_difference": round(percent_diff, 1),
        "flag": flag,
        "warning": warning,
        "verdict": verdict,
        "recommended_offer": round(target_offer, 2),
        "negotiation_room": round(asking_price - target_offer, 2) if asking_price > target_offer else 0,
        "data_confidence": market_data.get("confidence", "unknown"),
        "based_on_listings": market_data.get("total_listings_analyzed", 0),
    }
