"""Company scoring for MVP.

Uses simple heuristics to flag COMPANY_OK and provide a score + reasons.
Tune the CONFIG dict to match your ideal clients.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Tuple


@dataclass
class ScoreResult:
    ok: bool
    score: int
    reasons: List[str]


CONFIG: Dict[str, object] = {
    # Ideal company size (SMB/mid-market)
    "min_employees": 5,
    "max_employees": 500,

    # Prefer companies with a website
    "require_website": False,

    # Countries you can easily serve (edit as needed)
    "country_allowlist": {
        "united states",
        "canada",
        "united kingdom",
        "australia",
        "new zealand",
        "singapore",
        "india",
    },

    # Industries to prefer/avoid
    "industry_allowlist": {
        "marketing",
        "advertising",
        "information technology",
        "computer software",
        "internet",
        "e-commerce",
        "saas",
        "design",
        "branding",
        "digital",
        "professional services",
        "business consulting",
    },
    "industry_blocklist": {
        "government",
        "education",
        "healthcare",
        "non-profit",
        "politics",
    },

    # Keyword/technology signals (simple substring match)
    "positive_keywords": {
        "startup",
        "saas",
        "ecommerce",
        "b2b",
        "ai",
        "automation",
        "marketing",
        "branding",
        "web",
        "mobile",
        "product",
        "growth",
        "self-employed",
        "self employed",
    },
    "negative_keywords": {
        "nonprofit",
        "government",
        "grant",
        "public sector",
    },

    # Scoring weights
    "weights": {
        "employees": 25,
        "industry": 20,
        "website": 10,
        "keywords": 20,
        "tech": 15,
        "country": 10,
    },

    # Minimum score to pass
    "min_score": 60,
}


def _to_int(value: str | None) -> int | None:
    if not value:
        return None
    value = value.strip().replace(",", "")
    if not value:
        return None
    try:
        return int(float(value))
    except ValueError:
        return None


def _normalize(text: str | None) -> str:
    return (text or "").strip().lower()


def _tokenize(text: str | None) -> List[str]:
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", _normalize(text))
    return [t for t in cleaned.split() if t]


def _contains_any(haystack: str, needles: Iterable[str]) -> bool:
    haystack = _normalize(haystack)
    return any(n in haystack for n in needles)


def score_company(row: Dict[str, str], config: Dict[str, object] | None = None) -> ScoreResult:
    cfg = config or CONFIG
    reasons: List[str] = []
    score = 0

    # Employees
    employees = _to_int(row.get("# Employees"))
    min_emp = int(cfg["min_employees"])
    max_emp = int(cfg["max_employees"])
    if employees is not None and min_emp <= employees <= max_emp:
        score += int(cfg["weights"]["employees"])
    else:
        reasons.append("employee_count_out_of_range")

    # Website
    website = row.get("Website", "")
    if website:
        score += int(cfg["weights"]["website"])
    elif cfg.get("require_website", True):
        reasons.append("missing_website")

    # Country
    country = _normalize(row.get("Company Country"))
    allow_countries = set(cfg["country_allowlist"])  # type: ignore[arg-type]
    if not allow_countries or country in allow_countries:
        score += int(cfg["weights"]["country"])
    else:
        reasons.append("country_not_in_allowlist")

    # Industry
    industry = _normalize(row.get("Industry"))
    allow_ind = set(cfg["industry_allowlist"])  # type: ignore[arg-type]
    block_ind = set(cfg["industry_blocklist"])  # type: ignore[arg-type]
    if industry and _contains_any(industry, block_ind):
        reasons.append("industry_blocklisted")
    elif industry and _contains_any(industry, allow_ind):
        score += int(cfg["weights"]["industry"])
    else:
        reasons.append("industry_not_preferred")

    # Keywords + Tech signals
    keywords = " ".join([row.get("Keywords", ""), row.get("Short Description", "")])
    tech = row.get("Technologies", "")
    pos = set(cfg["positive_keywords"])  # type: ignore[arg-type]
    neg = set(cfg["negative_keywords"])  # type: ignore[arg-type]

    if _contains_any(keywords, neg):
        reasons.append("negative_keywords")
    elif _contains_any(keywords, pos):
        score += int(cfg["weights"]["keywords"])
    else:
        reasons.append("no_positive_keywords")

    if _contains_any(tech, pos):
        score += int(cfg["weights"]["tech"])
    else:
        reasons.append("no_positive_tech")

    ok = score >= int(cfg["min_score"])
    return ScoreResult(ok=ok, score=score, reasons=reasons)


def _write_csv(output_path: str | Path, rows: List[Dict[str, str]]) -> None:
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(rows[0].keys()) if rows else []
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def analyze_csv(
    input_path: str | Path,
    # output_path: str | Path | None = None,
    high_score_output_path: str | Path | None = None,
    low_score_output_path: str | Path | None = None,
) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    """Read CSV and append scoring columns.

    Returns (all_rows, ok_rows). Writes output CSV if output_path is provided.
    """
    in_path = Path(input_path)
    rows: List[Dict[str, str]] = []
    ok_rows: List[Dict[str, str]] = []
    low_rows: List[Dict[str, str]] = []

    with in_path.open("r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            result = score_company(row)
            row["COMPANY_OK"] = "YES" if result.ok else "NO"
            row["SCORE"] = str(result.score)
            row["REASONS"] = ";".join(result.reasons)
            rows.append(row)
            if result.ok:
                ok_rows.append(row)
            else:
                low_rows.append(row)

    # if output_path:
    #     _write_csv(output_path, rows)
    if high_score_output_path:
        _write_csv(high_score_output_path, ok_rows)
    if low_score_output_path:
        _write_csv(low_score_output_path, low_rows)

    return rows, ok_rows


if __name__ == "__main__":
    # Example usage
    input_csv = "/home/roshan/Documents/autoPitcher/data/MVP_COMPANIES_LIST.csv"
    threshold = int(CONFIG["min_score"])
    high_score_csv = f"/home/roshan/Documents/autoPitcher/data/companies_score_gte_{threshold}.csv"
    low_score_csv = f"/home/roshan/Documents/autoPitcher/data/companies_score_lt_{threshold}.csv"
    analyze_csv(input_csv, high_score_csv, low_score_csv)
    print(f"Score >= {threshold} CSV written to {high_score_csv}")
    print(f"Score < {threshold} CSV written to {low_score_csv}")
