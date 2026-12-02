"""
Utility Helpers
================
Shared utility functions for safe CSV export and UTC date/time formatting.
"""

import csv
import io
from datetime import datetime, timezone
from typing import Dict, List

from backend.utils.security import sanitize_csv_cell


def export_attendance_csv(records: List[Dict]) -> str:
    """Export attendance records to CSV string with formula-injection protection."""
    output = io.StringIO()
    fieldnames = [
        "studentId",
        "studentName",
        "subjectId",
        "date",
        "time",
        "status",
        "confidence",
        "sessionId",
        "markedBy",
    ]

    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()

    for record in records:
        writer.writerow({field: sanitize_csv_cell(record.get(field, "")) for field in fieldnames})

    return output.getvalue()


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return utc_now().isoformat()


def parse_iso_datetime(value: str) -> datetime:
    """Parse an ISO-8601 string, assuming UTC if naive."""
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def parse_date(date_str: str) -> datetime:
    """Parse a date string in YYYY-MM-DD format."""
    return datetime.strptime(date_str, "%Y-%m-%d")
