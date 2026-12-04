
import ipaddress
import json
import sys

from datetime import datetime, timezone
from pathlib import Path


# Input and output locations
DATA_DIR = Path(__file__).resolve().parent / "data"

INPUT_FILE = DATA_DIR / "windows_4625.json"
OUTPUT_FILE = DATA_DIR / "windows_4625_normalized.json"


# Windows NTSTATUS descriptions
STATUS_CODES = {
    "0xc000006d": "STATUS_LOGON_FAILURE",
    "0xc000006a": "STATUS_WRONG_PASSWORD",
    "0xc0000234": "STATUS_ACCOUNT_LOCKED_OUT",
    "0xc0000072": "STATUS_ACCOUNT_DISABLED",
    "0xc000006f": "STATUS_INVALID_LOGON_HOURS",
    "0xc0000070": "STATUS_INVALID_WORKSTATION",
    "0xc0000071": "STATUS_PASSWORD_EXPIRED",
}


# Windows logon type descriptions
LOGON_TYPES = {
    "2": "INTERACTIVE",
    "3": "NETWORK",
    "4": "BATCH",
    "5": "SERVICE",
    "7": "UNLOCK",
    "8": "NETWORK_CLEARTEXT",
    "9": "NEW_CREDENTIALS",
    "10": "REMOTE_INTERACTIVE",
    "11": "CACHED_INTERACTIVE",
}


def clean_text(value):
    """Convert empty values into None."""

    if value is None:
        return None

    value = str(value).strip()

    if value in ("", "-"):
        return None

    return value


def normalize_timestamp(value):
    """Convert event timestamp into standardized UTC format."""

    value = clean_text(value)

    if value is None:
        return None, "Timestamp is missing"

    try:
        timestamp = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if timestamp.tzinfo is None:
            return None, "Timestamp has no timezone information"

        timestamp = timestamp.astimezone(timezone.utc)

        normalized = (
            timestamp.isoformat(timespec="microseconds")
            .replace("+00:00", "Z")
        )

        return normalized, None

    except ValueError:
        return None, "Invalid timestamp format"


def normalize_ip(value):
    """Validate and normalize IPv4 and IPv6 addresses."""

    value = clean_text(value)

    if value is None:
        return None, None, None, None

    try:
        address = ipaddress.ip_address(value)

        if address.is_loopback:
            scope = "loopback"
        elif address.is_unspecified:
            scope = "unspecified"
        elif address.is_link_local:
            scope = "link_local"
        elif address.is_private:
            scope = "private"
        else:
            scope = "public"

        return str(address), address.version, scope, None

    except ValueError:
        return None, None, None, "Invalid IP address"


def normalize_status_code(value):
    """Normalize Windows hexadecimal status codes."""

    value = clean_text(value)

    if value is None:
        return None, None

    value = value.lower()

    description = STATUS_CODES.get(
        value,
        "UNKNOWN_STATUS_CODE"
    )

    return value, description


def normalize_event(event):
    """Validate and normalize one Windows 4625 event."""

    warnings = []

    # Event identification
    event_id = clean_text(event.get("event_id"))
    event_record_id = clean_text(event.get("event_record_id"))
    target_user = clean_text(event.get("target_user"))

    if not event_id:
        warnings.append("Event ID is missing")
    elif event_id != "4625":
        warnings.append("Unexpected event ID")

    if not event_record_id:
        warnings.append("Event record ID is missing")

    if not target_user:
        warnings.append("Target username is missing")

    # Timestamp
    timestamp, timestamp_error = normalize_timestamp(
        event.get("time_created_utc")
    )

    if timestamp_error:
        warnings.append(timestamp_error)

    # Source IP
    source_ip, ip_version, ip_scope, ip_error = normalize_ip(
        event.get("source_ip")
    )

    if ip_error:
        warnings.append(ip_error)

    # Status codes
    status_code, status_name = normalize_status_code(
        event.get("status_code")
    )

    sub_status_code, sub_status_name = normalize_status_code(
        event.get("sub_status_code")
    )

    # Logon type
    logon_type = clean_text(event.get("logon_type"))

    logon_type_name = (
        LOGON_TYPES.get(logon_type, "UNKNOWN_LOGON_TYPE")
        if logon_type
        else None
    )

    if logon_type and logon_type_name == "UNKNOWN_LOGON_TYPE":
        warnings.append("Unrecognized logon type")

    # Source port
    raw_port = clean_text(event.get("source_port"))
    source_port = None

    if raw_port is not None:
        try:
            source_port = int(raw_port)

            if not 0 <= source_port <= 65535:
                raise ValueError

        except ValueError:
            source_port = None
            warnings.append("Invalid source port")

    # Build normalized event
    normalized_event = {
        "schema_version": "1.0",
        "event_id": event_id,
        "event_record_id": event_record_id,
        "timestamp_utc": timestamp,
        "computer": clean_text(event.get("computer")),
        "channel": clean_text(event.get("channel")),
        "provider": clean_text(event.get("provider")),

        "account": {
            "target_user": target_user,
            "target_domain": clean_text(
                event.get("target_domain")
            ),
        },

        "logon": {
            "type": logon_type,
            "type_name": logon_type_name,
        },

        "network": {
            "source_ip": source_ip,
            "ip_version": ip_version,
            "address_scope": ip_scope,
            "source_port": source_port,
            "workstation": clean_text(
                event.get("workstation")
            ),
        },

        "failure": {
            "reason_resource_id": clean_text(
                event.get("failure_reason")
            ),
            "status_code": status_code,
            "status_name": status_name,
            "sub_status_code": sub_status_code,
            "sub_status_name": sub_status_name,
        },

        "authentication": {
            "package": clean_text(
                event.get("authentication_package")
            ),
            "logon_process": clean_text(
                event.get("logon_process")
            ),
        },

        "process": {
            "name": clean_text(event.get("process_name")),
        },

        "subject": {
            "user": clean_text(event.get("subject_user")),
            "domain": clean_text(event.get("subject_domain")),
        },

        "validation": {
            "status": "valid" if not warnings else "review",
            "warnings": warnings,
        },
    }

    return normalized_event


def main():

    try:
        # Read original Windows event data.
        if not INPUT_FILE.exists():
            raise FileNotFoundError(
                f"Input file not found: {INPUT_FILE}"
            )

        raw_events = json.loads(
            INPUT_FILE.read_text(encoding="utf-8")
        )

        if not isinstance(raw_events, list):
            raise ValueError(
                "Input JSON must contain a list of events."
            )

        # Normalize each event.
        normalized_events = []

        for index, event in enumerate(raw_events):

            if not isinstance(event, dict):
                raise ValueError(
                    f"Event at index {index} is not a JSON object."
                )

            normalized_events.append(
                normalize_event(event)
            )

        # Save normalized data separately.
        DATA_DIR.mkdir(parents=True, exist_ok=True)

        OUTPUT_FILE.write_text(
            json.dumps(
                normalized_events,
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        valid_count = sum(
            event["validation"]["status"] == "valid"
            for event in normalized_events
        )

        review_count = len(normalized_events) - valid_count

        print("Log normalization completed!")

        print(f"Total events: {len(normalized_events)}")
        print(f"Valid events: {valid_count}")
        print(f"Events needing review: {review_count}")

        print(f"\nOutput saved to: {OUTPUT_FILE}")

    except (
        FileNotFoundError,
        json.JSONDecodeError,
        ValueError,
        OSError,
    ) as error:

        print(f"Normalization error: {error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
