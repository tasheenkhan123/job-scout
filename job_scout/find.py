"""Command: find companies for a city + industry and save them.

    python -m job_scout.find bengaluru software
"""

import argparse

from job_scout import db
from job_scout.companies import settings
from job_scout.companies.finder import find_companies


def main() -> None:
    parser = argparse.ArgumentParser(description="Find small and mid-sized companies and save them to SQLite.")
    parser.add_argument("city", help="e.g. bengaluru")
    parser.add_argument("industry", help="e.g. software (see [osm.industry_tags] in sources.toml)")
    args = parser.parse_args()
    city, industry = args.city.lower(), args.industry.lower()

    companies = find_companies(city, industry)

    conn = db.connect()
    new, updated = db.upsert_companies(conn, companies)
    drop = settings.load()["filter"]["drop_sizes"]
    rows = db.list_companies(conn, city, industry, exclude_sizes=drop)

    print(f"\nSaved: {new} new, {updated} updated.")
    print(f"{len(rows)} small/mid {industry} companies in {city} (sizes {drop} hidden):\n")
    for r in rows:
        print(f"  {r['name'][:38]:38}  {r['domain'][:30]:30}  {r['size']:8}  {r['sources']}")


if __name__ == "__main__":
    main()
