"""Country-Specific Salary Intelligence Engine for Global Cloud Security & AWS Roles."""

from __future__ import annotations

from typing import Any

BENCHMARK_DATE = "2026-12-03"

# Market-calibrated benchmarks for Cloud Security / AWS / DevSecOps / CloudOps roles
# Distinguishes gross vs net, annual vs monthly, tax regime, and typical relocation/visa benefits.
COUNTRY_SALARY_BENCHMARKS: dict[str, dict[str, Any]] = {
    "Saudi Arabia": {
        "country": "Saudi Arabia",
        "cities": ["Riyadh", "Jeddah", "Dammam / Eastern Province", "NEOM"],
        "currency": "SAR",
        "period": "monthly_gross_tax_free",
        "tax_note": "0% personal income tax; total package typically includes basic salary + 25% housing + 10% transport + medical insurance + annual flight + Iqama sponsorship.",
        "bands": {
            "graduate_associate": {"reasonable_minimum": 14000, "competitive_target": 18000, "negotiation_range": "SAR 16,000 – 22,000 / month"},
            "mid_level": {"reasonable_minimum": 22000, "competitive_target": 28000, "negotiation_range": "SAR 25,000 – 34,000 / month"},
            "senior_lead": {"reasonable_minimum": 34000, "competitive_target": 42000, "negotiation_range": "SAR 38,000 – 50,000 / month"},
        },
        "source_note": "KSA Cloud Security & AWS market ranges (Riyadh/GCC 2026)",
        "benchmark_date": BENCHMARK_DATE,
    },
    "Malaysia": {
        "country": "Malaysia",
        "cities": ["Kuala Lumpur", "Cyberjaya", "Penang", "Petaling Jaya"],
        "currency": "MYR",
        "period": "monthly_gross",
        "tax_note": "Progressive income tax + EPF/SOCSO; Employment Pass (EP) sponsorship for foreign graduates/specialists.",
        "bands": {
            "graduate_associate": {"reasonable_minimum": 6000, "competitive_target": 8000, "negotiation_range": "MYR 7,000 – 9,500 / month"},
            "mid_level": {"reasonable_minimum": 9500, "competitive_target": 13000, "negotiation_range": "MYR 11,500 – 16,000 / month"},
            "senior_lead": {"reasonable_minimum": 15000, "competitive_target": 20000, "negotiation_range": "MYR 18,000 – 25,000 / month"},
        },
        "source_note": "Kuala Lumpur AWS/Cloud Security market benchmarks (2026)",
        "benchmark_date": BENCHMARK_DATE,
    },
    "Germany": {
        "country": "Germany",
        "cities": ["Berlin", "Munich", "Frankfurt", "Hamburg"],
        "currency": "EUR",
        "period": "annual_gross",
        "tax_note": "Gross annual EUR (~38–42% tax+social); EU Blue Card threshold met easily for MSc IT/Cybersecurity; relocation package + 30 days PTO standard.",
        "bands": {
            "graduate_associate": {"reasonable_minimum": 58000, "competitive_target": 68000, "negotiation_range": "EUR 62,000 – 74,000 / year"},
            "mid_level": {"reasonable_minimum": 72000, "competitive_target": 85000, "negotiation_range": "EUR 78,000 – 95,000 / year"},
            "senior_lead": {"reasonable_minimum": 90000, "competitive_target": 108000, "negotiation_range": "EUR 98,000 – 120,000 / year"},
        },
        "source_note": "Germany Cloud Security / DevSecOps gross annual benchmarks (2026)",
        "benchmark_date": BENCHMARK_DATE,
    },
    "Singapore": {
        "country": "Singapore",
        "cities": ["Singapore"],
        "currency": "SGD",
        "period": "annual_gross",
        "tax_note": "Low progressive income tax (~7–15%); Employment Pass (EP / COMPASS) sponsorship required for international hires.",
        "bands": {
            "graduate_associate": {"reasonable_minimum": 72000, "competitive_target": 90000, "negotiation_range": "SGD 80,000 – 102,000 / year"},
            "mid_level": {"reasonable_minimum": 105000, "competitive_target": 132000, "negotiation_range": "SGD 120,000 – 150,000 / year"},
            "senior_lead": {"reasonable_minimum": 145000, "competitive_target": 175000, "negotiation_range": "SGD 160,000 – 205,000 / year"},
        },
        "source_note": "Singapore Cloud Security & AWS Engineering benchmarks (2026)",
        "benchmark_date": BENCHMARK_DATE,
    },
    "Australia": {
        "country": "Australia",
        "cities": ["Sydney", "Melbourne", "Brisbane", "Canberra"],
        "currency": "AUD",
        "period": "annual_gross_plus_super",
        "tax_note": "Gross annual AUD + 11.5–12% Superannuation; Skills in Demand (Subclass 482) visa sponsorship for Cloud/Cybersecurity.",
        "bands": {
            "graduate_associate": {"reasonable_minimum": 95000, "competitive_target": 115000, "negotiation_range": "AUD 105,000 – 128,000 + Super"},
            "mid_level": {"reasonable_minimum": 130000, "competitive_target": 155000, "negotiation_range": "AUD 142,000 – 175,000 + Super"},
            "senior_lead": {"reasonable_minimum": 165000, "competitive_target": 195000, "negotiation_range": "AUD 180,000 – 220,000 + Super"},
        },
        "source_note": "Australia Cloud Security / DevSecOps benchmarks (2026)",
        "benchmark_date": BENCHMARK_DATE,
    },
    "UAE": {
        "country": "UAE",
        "cities": ["Dubai", "Abu Dhabi"],
        "currency": "AED",
        "period": "monthly_gross_tax_free",
        "tax_note": "0% personal income tax; UAE residence visa + medical insurance + annual ticket standard.",
        "bands": {
            "graduate_associate": {"reasonable_minimum": 14000, "competitive_target": 18000, "negotiation_range": "AED 16,000 – 22,000 / month"},
            "mid_level": {"reasonable_minimum": 22000, "competitive_target": 28000, "negotiation_range": "AED 25,000 – 35,000 / month"},
            "senior_lead": {"reasonable_minimum": 34000, "competitive_target": 44000, "negotiation_range": "AED 38,000 – 52,000 / month"},
        },
        "source_note": "Dubai/Abu Dhabi Cloud Security & AWS benchmarks (2026)",
        "benchmark_date": BENCHMARK_DATE,
    },
    "Netherlands": {
        "country": "Netherlands",
        "cities": ["Amsterdam", "Rotterdam", "Utrecht", "Eindhoven"],
        "currency": "EUR",
        "period": "annual_gross",
        "tax_note": "Highly Skilled Migrant (IND) sponsorship + 30% ruling tax benefit for eligible relocated specialists + 8% holiday allowance.",
        "bands": {
            "graduate_associate": {"reasonable_minimum": 58000, "competitive_target": 68000, "negotiation_range": "EUR 62,000 – 75,000 / year"},
            "mid_level": {"reasonable_minimum": 75000, "competitive_target": 88000, "negotiation_range": "EUR 80,000 – 98,000 / year"},
            "senior_lead": {"reasonable_minimum": 95000, "competitive_target": 112000, "negotiation_range": "EUR 102,000 – 125,000 / year"},
        },
        "source_note": "Netherlands Cloud Security / DevSecOps benchmarks (2026)",
        "benchmark_date": BENCHMARK_DATE,
    },
    "United Kingdom": {
        "country": "United Kingdom",
        "cities": ["London", "Manchester", "Edinburgh"],
        "currency": "GBP",
        "period": "annual_gross",
        "tax_note": "Skilled Worker visa sponsorship required; pension match + bonus common.",
        "bands": {
            "graduate_associate": {"reasonable_minimum": 48000, "competitive_target": 58000, "negotiation_range": "GBP 52,000 – 65,000 / year"},
            "mid_level": {"reasonable_minimum": 68000, "competitive_target": 82000, "negotiation_range": "GBP 75,000 – 92,000 / year"},
            "senior_lead": {"reasonable_minimum": 90000, "competitive_target": 110000, "negotiation_range": "GBP 98,000 – 125,000 / year"},
        },
        "source_note": "UK Cloud Security / AWS Engineering benchmarks (2026)",
        "benchmark_date": BENCHMARK_DATE,
    },
    "Switzerland": {
        "country": "Switzerland",
        "cities": ["Zurich", "Geneva", "Basel"],
        "currency": "CHF",
        "period": "annual_gross",
        "tax_note": "High cost of living offset by lower tax than EU neighbors; B-permit sponsorship required for non-EU nationals.",
        "bands": {
            "graduate_associate": {"reasonable_minimum": 95000, "competitive_target": 110000, "negotiation_range": "CHF 102,000 – 120,000 / year"},
            "mid_level": {"reasonable_minimum": 120000, "competitive_target": 140000, "negotiation_range": "CHF 130,000 – 155,000 / year"},
            "senior_lead": {"reasonable_minimum": 150000, "competitive_target": 175000, "negotiation_range": "CHF 160,000 – 195,000 / year"},
        },
        "source_note": "Switzerland Cloud Security / InfoSec benchmarks (2026)",
        "benchmark_date": BENCHMARK_DATE,
    },
    "Remote": {
        "country": "Remote",
        "cities": ["Worldwide Remote (EOR / Contractor)"],
        "currency": "USD",
        "period": "annual_gross",
        "tax_note": "Depends on employer location-adjusted vs global-pay band; often includes equity + equipment stipend.",
        "bands": {
            "graduate_associate": {"reasonable_minimum": 55000, "competitive_target": 72000, "negotiation_range": "USD 60,000 – 85,000 / year"},
            "mid_level": {"reasonable_minimum": 80000, "competitive_target": 105000, "negotiation_range": "USD 90,000 – 125,000 / year"},
            "senior_lead": {"reasonable_minimum": 115000, "competitive_target": 145000, "negotiation_range": "USD 130,000 – 170,000 / year"},
        },
        "source_note": "Worldwide Remote Cloud Security / DevSecOps benchmarks (2026)",
        "benchmark_date": BENCHMARK_DATE,
    },
}


def get_salary_guidance(
    country: str,
    level: str = "mid_level",
    optional_field: bool = True,
    approved_ranges: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Returns truthful country-specific salary benchmark; never commits to a binding offer or auto-excludes lower-salary roles."""
    c_norm = country if country in COUNTRY_SALARY_BENCHMARKS else "Remote"
    entry = COUNTRY_SALARY_BENCHMARKS[c_norm]
    band = entry["bands"].get(level, entry["bands"]["mid_level"])
    approved_val = (approved_ranges or {}).get(c_norm)
    return {
        "country": entry["country"],
        "currency": entry["currency"],
        "period": entry["period"],
        "level": level,
        "salary_flexibility": "high_priority_international_opportunity",
        "auto_exclude_below_default": False,
        "recommended_form_answer": (
            "Negotiable — flexible and aligned with market benchmark, role scope, and total compensation/relocation package"
            if optional_field
            else (approved_val or f"Negotiable (market reference: {band['negotiation_range']}; pending applicant approval for fixed figure)")
        ),
        "requires_approval_for_mandatory_numeric": approved_val is None,
        "reasonable_minimum": band["reasonable_minimum"],
        "competitive_target": band["competitive_target"],
        "negotiation_range": band["negotiation_range"],
        "tax_and_benefits_note": entry["tax_note"],
        "benchmark_date": entry["benchmark_date"],
        "binding_commitment": False,
    }


def list_all_salary_benchmarks() -> list[dict[str, Any]]:
    return list(COUNTRY_SALARY_BENCHMARKS.values())
