import json
from src.agent import process_failed_payment

# Load test cases
with open("data/failed_payments.json", "r") as f:
    incidents = json.load(f)

print(f"Loaded {len(incidents)} failed payment records.\n")

# Run the first 2 records as a sanity test
for item in incidents[:2]:
    print(f"⚙️ Processing {item['payment_id']} ({item['failure_code']})...")
    result = process_failed_payment(item)
    print("Action Taken:", json.dumps(result.get("recovery_action"), indent=2))
    print("Audit Log:   ", json.dumps(result.get("audit_log"), indent=2))
    print("=" * 60)