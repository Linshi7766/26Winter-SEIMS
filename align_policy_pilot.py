"""Join verified publication events to the existing recruitment pilot."""

import csv
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from recruitment_baseline import CITY, INDUSTRY, month_offset

ROOT = Path(__file__).resolve().parent
SOURCE = "平台4"


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def align(recruitment, policies):
    counts = {}
    for row in recruitment:
        if (row["city"], row["industry"], row["source"]) != (CITY, INDUSTRY, SOURCE):
            continue
        if row["status"] != "observed":
            continue
        month = row["month"]
        if month in counts:
            raise ValueError(f"Duplicate recruitment month: {month}")
        counts[month] = int(row["count"])

    events = defaultdict(set)
    for row in policies:
        if row["decision"] != "include" or (row["city"], row["industry"]) != (CITY, INDUSTRY):
            continue
        published = date.fromisoformat(row["published_date"])
        events[published.isoformat()[:7]].add(row["policy_id"])

    joined = []
    for month in sorted(counts):
        if not "2024-01" <= month <= "2025-12":
            continue
        previous = month_offset(month, -1)
        cutoff = date.fromisoformat(month + "-01") - timedelta(days=1)
        matched = sorted(events.get(previous, ()))
        joined.append({
            "target_month": month, "cutoff_date": cutoff.isoformat(),
            "city": CITY, "industry": INDUSTRY, "recruitment_source": SOURCE,
            "previous_month_recruitment_count": counts.get(previous),
            "verified_policy_events_previous_month": len(matched) if matched else None,
            "policy_ids": "｜".join(matched), "policy_month_coverage": "partial_unverified",
            "actual_target_month_recruitment_count": counts[month],
        })
    return joined


def main():
    rows = align(
        read_rows(ROOT / "outputs" / "v0.1" / "monthly_postings.csv"),
        read_rows(ROOT / "policy" / "pilot_events.csv"),
    )
    if not rows:
        raise ValueError("No matching recruitment months in the pilot")
    output = ROOT / "policy" / "pilot_joined_months.csv"
    with output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} target months, {sum(bool(r['policy_ids']) for r in rows)} with matched events")


if __name__ == "__main__":
    main()
