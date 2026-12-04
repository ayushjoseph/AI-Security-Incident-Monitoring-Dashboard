import json
import ipaddress

from pathlib import Path

# Project paths
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"

INPUT_FILE = DATA_DIR / "brute_force_alerts.json"
OUTPUT_FILE = DATA_DIR / "enriched_alerts.json"

# Enrichment configuration
ENRICHMENT_VERSION = "1.0"
def classify_ip(ip):
    """Classify an IP address by its network scope."""

    try:
        address = ipaddress.ip_address(ip)

        if address.is_loopback:
            return "LOOPBACK"

        if address.is_private:
            return "PRIVATE"

        if address.is_global:
            return "PUBLIC"

        return "SPECIAL"

    except ValueError:
        return "INVALID"
    

def classify_attack(alert):
    """Classify the detected security event."""

    if alert.get("rule_id") == "AUTH-BRUTEFORCE-001":
        return {
            "category": "AUTHENTICATION_ATTACK",
            "attack_type": "BRUTE_FORCE",
            "mitre_technique": "T1110"
        }
    return {
            "category": "UNCLASSIFIED",
            "attack_type": "UNKNOWN",
            "mitre_technique": None
        } 
def calculate_risk_score(alert):
    """Calculate risk score based on alert characteristics."""

    failed_attempts = alert.get("failed_attempts", 0)
    severity = alert.get("severity", "LOW")

    score = 0

    if severity == "CRITICAL":
        score += 50
    elif severity == "HIGH":
        score += 40
    elif severity == "MEDIUM":
        score += 25
    else:
        score += 10

    if failed_attempts >= 10:
        score += 30
    elif failed_attempts >= 5:
        score += 20

    return min(score, 100)

    
def generate_recommendations(alert):
    """Generate SOC analyst recommendations."""

    recommendations = []

    recommendations.append(
        "Review the affected account's authentication history."
    )

    recommendations.append(
        "Investigate the source IP and identify related activity."
    )

    recommendations.append(
        "Check whether any successful login followed the failed attempts."
    )

    if alert.get("severity") == "HIGH":
        recommendations.append(
            "Escalate the alert to the SOC L2 analyst for investigation."
        )

    return recommendations       

def enrich_alert(alert):
    """Enrich a detected security alert with SOC intelligence."""

    enriched = alert.copy()

    # Classify source IP
    enriched["ip_classification"] = classify_ip(
        alert.get("source_ip", "")
    )

    # Classify attack
    enriched["attack_classification"] = classify_attack(alert)

    # Calculate risk score
    enriched["risk_score"] = calculate_risk_score(alert)

    # Generate SOC recommendations
    enriched["recommendations"] = generate_recommendations(alert)

    # Add enrichment metadata
    enriched["enrichment_version"] = ENRICHMENT_VERSION

    return enriched  
def load_alerts():
    """Load detected alerts from the JSON file."""

    if not INPUT_FILE.exists():
        print(f"Input file not found: {INPUT_FILE}")
        return []

    try:
        with INPUT_FILE.open("r", encoding="utf-8") as file:
            alerts = json.load(file)

        if not isinstance(alerts, list):
            print("Invalid input: expected a JSON list.")
            return []

        return alerts

    except json.JSONDecodeError:
        print("Invalid JSON format in input file.")
        return []
def save_enriched_alerts(alerts):
    """Save enriched alerts to a JSON file."""

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    with OUTPUT_FILE.open("w", encoding="utf-8") as file:
        json.dump(alerts, file, indent=4)

    print(f"Enriched alerts saved: {len(alerts)}")
    print(f"Output file: {OUTPUT_FILE}")   
def run_enrichment_pipeline():
    """Load, enrich, and save security alerts."""

    print("Starting alert enrichment pipeline...")

    # Step 1: Load alerts
    alerts = load_alerts()

    if not alerts:
        print("No alerts available for enrichment.")
        save_enriched_alerts([])
        return

    # Step 2: Enrich each alert
    enriched_alerts = []

    for alert in alerts:
        enriched = enrich_alert(alert)
        enriched_alerts.append(enriched)

    # Step 3: Save enriched alerts
    save_enriched_alerts(enriched_alerts)

    print("Alert enrichment pipeline completed.")     
if __name__ == "__main__":
    run_enrichment_pipeline()
   