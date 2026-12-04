
import argparse
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

FIELD_MAP = {
    "target_user": "TargetUserName",
    "target_domain": "TargetDomainName",
    "logon_type": "LogonType",
    "workstation": "WorkstationName",
    "source_ip": "IpAddress",
    "source_port": "IpPort",
    "failure_reason": "FailureReason",
    "status_code": "Status",
    "sub_status_code": "SubStatus",
    "authentication_package": "AuthenticationPackageName",
    "logon_process": "LogonProcessName",
    "process_name": "ProcessName",
    "subject_user": "SubjectUserName",
    "subject_domain": "SubjectDomainName",
}


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def get_child(parent, name):
    if parent is None:
        return None

    for child in list(parent):
        if local_name(child.tag) == name:
            return child

    return None


def get_text(parent, name):
    element = get_child(parent, name)

    if element is None or element.text is None:
        return None

    return element.text.strip() or None


def parse_event(xml_text):
    root = ET.fromstring(xml_text)

    system = get_child(root, "System")
    event_data = get_child(root, "EventData")

    if system is None:
        raise ValueError("Missing System section in event XML.")

    raw_fields = {}

    if event_data is not None:
        for entry in list(event_data):
            if local_name(entry.tag) == "Data":
                field_name = entry.attrib.get("Name")

                if field_name:
                    raw_fields[field_name] = (
                        entry.text.strip()
                        if entry.text and entry.text.strip()
                        else None
                    )

    provider = get_child(system, "Provider")
    time_created = get_child(system, "TimeCreated")

    normalized_fields = {
        output_name: raw_fields.get(source_name)
        for output_name, source_name in FIELD_MAP.items()
    }

    return {
        "event_id": get_text(system, "EventID"),
        "event_record_id": get_text(system, "EventRecordID"),
        "time_created_utc": (
            time_created.attrib.get("SystemTime")
            if time_created is not None
            else None
        ),
        "computer": get_text(system, "Computer"),
        "channel": get_text(system, "Channel"),
        "provider": (
            provider.attrib.get("Name")
            if provider is not None
            else None
        ),
        **normalized_fields,
    }



def collect_failed_logins(max_events):
    powershell_script = f"""
$ErrorActionPreference = 'Stop'

try {{
    $events = @(Get-WinEvent -FilterHashtable @{{
        LogName = 'Security'
        Id = 4625
    }} -MaxEvents {max_events} -ErrorAction Stop)

    $eventXml = @(
        $events | ForEach-Object {{
            $_.ToXml()
        }}
    )

    ConvertTo-Json -InputObject $eventXml -Compress -Depth 5

}} catch {{
    [Console]::Error.WriteLine($_.FullyQualifiedErrorId)
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 2
}}
"""

    result = subprocess.run(
        [
            "powershell.exe",
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            powershell_script,
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"PowerShell collection failed: {result.stderr.strip()}"
        )

    output = result.stdout.strip()

    if not output:
        return []

    parsed_xml = json.loads(output)

    if isinstance(parsed_xml, str):
        parsed_xml = [parsed_xml]

    return [
        parse_event(event_xml)
        for event_xml in parsed_xml
    ]


    
def main():
    parser = argparse.ArgumentParser(
        description="Collect Windows Security Event ID 4625."
    )

    parser.add_argument(
        "--max-events",
        type=int,
        default=5,
        help="Number of recent failed-logon events to collect.",
    )

    args = parser.parse_args()

    if not 1 <= args.max_events <= 500:
        parser.error("--max-events must be between 1 and 500.")

    try:
        events = collect_failed_logins(args.max_events)

        # Save collected events as JSON.
        output_path = (
            Path(__file__).resolve().parent
            / "data"
            / "windows_4625.json"
        )

        output_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        output_path.write_text(
            json.dumps(events, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        print(json.dumps(events, indent=2, ensure_ascii=False))

        print(
            f"Collected {len(events)} Event ID 4625 record(s).",
            file=sys.stderr,
        )

        print(f"Saved {len(events)} events to {output_path}")

    except (
        RuntimeError,
        subprocess.TimeoutExpired,
        json.JSONDecodeError,
        ET.ParseError,
        ValueError,
    ) as error:
        print(f"Collector error: {error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
