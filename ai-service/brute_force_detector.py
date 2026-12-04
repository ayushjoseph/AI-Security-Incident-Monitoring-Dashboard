
import argparse
import json
from pdb import main
from pdb import main
import sys

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path


# Project paths
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

INPUT_FILE = DATA_DIR / "windows_4625_normalized.json"
OUTPUT_FILE = DATA_DIR / "brute_force_alerts.json"


# Detection rule configuration
RULE_ID = "AUTH-BRUTEFORCE-001"
RULE_NAME = "Repeated Failed Login Attempts"

DEFAULT_THRESHOLD = 5
DEFAULT_WINDOW_MINUTES = 10


def parse_timestamp(value):
    """Parse an ISO timestamp and convert it to UTC."""

    if not isinstance(value, str) or not value.strip():
        return None

    try:
        timestamp = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if timestamp.tzinfo is None:
            return None

        return timestamp.astimezone(timezone.utc)

    except ValueError:
        return None

def prepare_events(raw_events):
    """Extract usable failed-login events."""

    candidates = []
    skipped = 0

    for event in raw_events:

        if not isinstance(event, dict):
            skipped += 1
            continue

        if event.get("event_id") != "4625":
            skipped += 1
            continue

        validation = event.get("validation", {})

        if validation.get("status") != "valid":
            skipped += 1
            continue

        account = event.get("account") or {}
        network = event.get("network") or {}

        username = account.get("target_user")
        source_ip = network.get("source_ip")
        timestamp = parse_timestamp(event.get("timestamp_utc"))

        if not username or not source_ip or timestamp is None:
            skipped += 1
            continue

        candidates.append({
            "target_user": username.strip(),
            "source_ip": source_ip.strip(),
            "timestamp": timestamp,
            "event_record_id": event.get("event_record_id"),
        })

    return candidates, skipped
def group_events(events):
    """Group failed-login events by username and source IP."""

    grouped = defaultdict(list)

    for event in events:
        key = (
            event["target_user"].lower(),
            event["source_ip"]
        )

        grouped[key].append(event)

    return grouped
def detect_brute_force(grouped_events, threshold, window_minutes):
    """Detect repeated failed logins within a time window."""

    alerts = []
    window = timedelta(minutes=window_minutes)

    for (username, source_ip), events in grouped_events.items():

        events.sort(key=lambda event: event["timestamp"])

        for index, event in enumerate(events):

            window_start = event["timestamp"]
            window_end = window_start + window

            matching_events = [
                item for item in events
                if window_start <= item["timestamp"] <= window_end
            ]

            if len(matching_events) >= threshold:

                alerts.append({
                    "rule_id": RULE_ID,
                    "rule_name": RULE_NAME,
                    "severity": "HIGH",
                    "target_user": username,
                    "source_ip": source_ip,
                    "failed_attempts": len(matching_events),
                    "window_minutes": window_minutes,
                    "first_seen": matching_events[0]["timestamp"].isoformat(),
                    "last_seen": matching_events[-1]["timestamp"].isoformat(),
                    "event_record_ids": [
                        item["event_record_id"]
                        for item in matching_events
                    ],
                })

                break

    return alerts
def save_alerts(alerts):
    """Save detected alerts to a JSON file."""

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    with OUTPUT_FILE.open("w", encoding="utf-8") as file:
        json.dump(alerts, file, indent=4)

    print(f"Alerts saved: {len(alerts)}")
    print(f"Output file: {OUTPUT_FILE}")
def main():
    """Run the brute-force detection pipeline."""

    if not INPUT_FILE.exists():
        print(f"Input file not found: {INPUT_FILE}")
        sys.exit(1)

    with INPUT_FILE.open("r", encoding="utf-8") as file:
        raw_events = json.load(file)

    if not isinstance(raw_events, list):
        print("Invalid input: expected a JSON list of events.")
        sys.exit(1)

    events, skipped = prepare_events(raw_events)

    grouped_events = group_events(events)

    alerts = detect_brute_force(
        grouped_events,
        DEFAULT_THRESHOLD,
        DEFAULT_WINDOW_MINUTES
    )

    save_alerts(alerts)

    print(f"Events loaded: {len(raw_events)}")
    print(f"Events prepared: {len(events)}")
    print(f"Events skipped: {skipped}")
    print(f"Alerts detected: {len(alerts)}")


if __name__ == "__main__":
        main()