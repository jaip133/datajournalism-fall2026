# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = []
# ///
"""Create Datawrapper horizontal bar charts of bills by legislative status.

Run from this folder with: uv run assignment6.py
"""

import csv
from collections import Counter
from io import StringIO
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


CSV_FILE = Path(__file__).resolve().parent / "bill_categories_sample.csv"
API_URL = "https://api.datawrapper.de/v3"
STATUSES = (
    "New",
    "Under Council Review",
    "Enacted",
    "Under Congressional Review",
    "Official Law",
)
CATEGORIES = ("Housing", "Education", "Business")
BAR_COLOR = "#bf7836"
BYLINE = "Jai Parikh"
SOURCE_NAME = "D.C. Council"
SOURCE_URL = "https://dccouncil.gov/"
OVERLAP_NOTE = (
    "Categories can overlap: a bill may be included in more than one chart."
)


def count_bills_by_status() -> dict[str, dict[str, int]]:
    """Count categorized bills for each requested status and category."""
    counts = {category: Counter() for category in CATEGORIES}
    with CSV_FILE.open(encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        required_columns = {"Status", *CATEGORIES}
        missing = required_columns - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"CSV is missing required columns: {', '.join(sorted(missing))}")

        for row in reader:
            status = (row.get("Status") or "").strip()
            if status.casefold() == "withdrawn" or status not in STATUSES:
                continue
            for category in CATEGORIES:
                if (row.get(category) or "").strip().casefold() == "true":
                    counts[category][status] += 1

    return {
        category: {status: counts[category][status] for status in STATUSES}
        for category in CATEGORIES
    }


def api_request(path: str, method: str, api_key: str, body: bytes, content_type: str) -> bytes:
    """Send one authenticated request to the Datawrapper API."""
    request = Request(
        f"{API_URL}{path}",
        data=body,
        method=method,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": content_type,
        },
    )
    try:
        with urlopen(request, timeout=30) as response:
            return response.read()
    except HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Datawrapper returned HTTP {error.code}: {details}") from error
    except URLError as error:
        raise RuntimeError(f"Could not connect to Datawrapper: {error.reason}") from error


def create_chart(category: str, totals: dict[str, int], api_key: str) -> str:
    """Create and publish one category's horizontal bar chart; return its URL."""
    title = f"{category} bills by legislative status"
    intro = (
        f"Number of D.C. Council bills marked in the {category.lower()} category, "
        "grouped by legislative status. Withdrawn bills are excluded; statuses "
        "with no matching bills are shown as zero."
    )

    chart_response = api_request(
        "/charts",
        "POST",
        api_key,
        json.dumps(
            {
                "title": title,
                "type": "d3-bars",
                "metadata": {
                    "describe": {
                        "intro": intro,
                        "byline": BYLINE,
                        "source-name": SOURCE_NAME,
                        "source-url": SOURCE_URL,
                    },
                    "annotate": {"notes": OVERLAP_NOTE},
                    "visualize": {
                        "custom-colors": {"Number of bills": BAR_COLOR},
                        "thick": True,
                    },
                },
            }
        ).encode("utf-8"),
        "application/json",
    )
    chart_id = json.loads(chart_response)["id"]

    data = StringIO(newline="")
    writer = csv.writer(data, lineterminator="\n")
    writer.writerow(["Legislative status", "Number of bills"])
    for status in STATUSES:
        writer.writerow([status, totals[status]])
    api_request(
        f"/charts/{chart_id}/data",
        "PUT",
        api_key,
        data.getvalue().encode("utf-8"),
        "text/csv",
    )
    api_request(
        f"/charts/{chart_id}",
        "PATCH",
        api_key,
        json.dumps(
            {
                "metadata": {
                    "describe": {
                        "intro": intro,
                        "byline": BYLINE,
                        "source-name": SOURCE_NAME,
                        "source-url": SOURCE_URL,
                    },
                    "annotate": {"notes": OVERLAP_NOTE},
                    "visualize": {
                        "custom-colors": {"Number of bills": BAR_COLOR},
                        "thick": True,
                    },
                }
            }
        ).encode("utf-8"),
        "application/json",
    )
    api_request(
        f"/charts/{chart_id}/publish",
        "POST",
        api_key,
        b"{}",
        "application/json",
    )
    return f"https://www.datawrapper.de/_/{chart_id}"


def main() -> None:
    if not CSV_FILE.exists():
        raise FileNotFoundError(f"Required input file not found: {CSV_FILE}")

    totals = count_bills_by_status()
    api_key = input("Datawrapper API key: ").strip()
    if not api_key:
        raise ValueError("An API key is required to create the charts.")

    for category in CATEGORIES:
        url = create_chart(category, totals[category], api_key)
        print(f"Created {category} chart: {url}")


if __name__ == "__main__":
    main()
