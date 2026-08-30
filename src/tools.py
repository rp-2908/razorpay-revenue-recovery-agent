import json
from langchain_core.tools import tool

@tool
def schedule_smart_retry(payment_id: str, retry_delay_hours: int, reason: str) -> str:
    """
    Schedule an automated background auto-debit retry after a calculated delay.
    Use ONLY when the error is temporary (e.g., INSUFFICIENT_FUNDS, GATEWAY_TIMEOUT, BANK_SERVER_DOWN)
    AND retry_count is strictly less than max_retries_allowed.
    """
    action_result = {
        "status": "SUCCESS",
        "action_type": "SCHEDULE_RETRY",
        "payment_id": payment_id,
        "delay_hours": retry_delay_hours,
        "execution_note": f"Retry scheduled in {retry_delay_hours} hours. Strategy rationale: {reason}"
    }
    return json.dumps(action_result)

@tool
def generate_recovery_payment_link(
    payment_id: str,
    amount_inr: float,
    recipient_contact: str,
    channel: str,
    urgency_level: str,
    message_draft: str
) -> str:
    """
    Generate an alternate dynamic Razorpay UPI/Netbanking payment link and trigger a notification.
    Use when:
    1. Error is permanent (CARD_EXPIRED, CARD_BLOCKED, TRANSACTION_LIMIT_EXCEEDED, MANDATE_REVOKED).
    2. Retry limit has been exhausted (retry_count >= max_retries_allowed).
    3. High-value transactions requiring immediate manual intervention.
    """
    link_id = f"rzp_rec_{payment_id[-6:]}"
    action_result = {
        "status": "SUCCESS",
        "action_type": "PAYMENT_LINK_DISPATCH",
        "payment_id": payment_id,
        "amount_inr": amount_inr,
        "payment_url": f"https://rzp.io/i/{link_id}",
        "channel": channel,
        "recipient": recipient_contact,
        "urgency": urgency_level,
        "dispatched_message": message_draft
    }
    return json.dumps(action_result)

@tool
def log_recovery_audit(
    payment_id: str,
    status: str,
    expected_recovery_amount: float,
    recovery_channel: str,
    action_summary: str
) -> str:
    """
    Record an immutable audit entry for compliance, stopping rules, and recovered revenue analytics.
    MUST be called at the end of every transaction decision.
    """
    audit_entry = {
        "status": "RECORDED",
        "payment_id": payment_id,
        "recovery_status": status,
        "potential_recovered_amount": expected_recovery_amount,
        "channel": recovery_channel,
        "summary": action_summary
    }
    return json.dumps(audit_entry)

# Export all available tools
RECOVERY_TOOLS = [
    schedule_smart_retry,
    generate_recovery_payment_link,
    log_recovery_audit
]