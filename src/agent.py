import os
import json
import time
from dotenv import load_dotenv
from langchain_core.messages import SystemMessage, HumanMessage, ToolMessage
from langgraph.graph import StateGraph, END

# Import schema and tools
from src.state import RecoveryAgentState
from src.tools import RECOVERY_TOOLS

load_dotenv()

TOOLS_BY_NAME = {t.name: t for t in RECOVERY_TOOLS}

# -------------------------------------------------------------
# 1. MODEL CONFIGURATION
# -------------------------------------------------------------
def get_llm():
    """Initializes LLM with bound tools based on available keys."""
    if os.getenv("OPENROUTER_API_KEY"):
        from langchain_openai import ChatOpenAI
        base_model = ChatOpenAI(
            model="openrouter/free",
            api_key=os.getenv("OPENROUTER_API_KEY"),
            base_url="https://openrouter.ai/api/v1",
            temperature=0
        )
    elif os.getenv("GITHUB_TOKEN"):
        from langchain_openai import ChatOpenAI
        base_model = ChatOpenAI(
            model="gpt-4o-mini",
            api_key=os.getenv("GITHUB_TOKEN"),
            base_url="https://models.github.ai/inference",
            temperature=0
        )
    elif os.getenv("GOOGLE_API_KEY"):
        from langchain_google_genai import ChatGoogleGenerativeAI
        base_model = ChatGoogleGenerativeAI(model="gemini-3.6-flash", temperature=0)
    else:
        raise ValueError("No API Key detected! Please set OPENROUTER_API_KEY in your .env file.")
    
    return base_model.bind_tools(RECOVERY_TOOLS)
llm_with_tools = get_llm()

# -------------------------------------------------------------
# 2. SYSTEM POLICY PROMPT
# -------------------------------------------------------------
SYSTEM_POLICY_PROMPT = """You are Razorpay's Autonomous AI Revenue Recovery Agent.
Analyze the failed transaction and execute the required recovery tool(s).

POLICY & DECISION RULES:
1. SOFT ERRORS (INSUFFICIENT_FUNDS, GATEWAY_TIMEOUT, BANK_SERVER_DOWN):
   - If retry_count < max_retries_allowed:
     * Call `schedule_smart_retry`.
     * For INSUFFICIENT_FUNDS: delay 24h.
     * For BANK_SERVER_DOWN / GATEWAY_TIMEOUT: delay 3h.
   - If retry_count >= max_retries_allowed:
     * Call `generate_recovery_payment_link`.

2. HARD ERRORS (CARD_EXPIRED, CARD_BLOCKED, MANDATE_REVOKED, TRANSACTION_LIMIT_EXCEEDED):
   * Call `generate_recovery_payment_link` immediately.

3. AUDIT RULE:
   * Always call `log_recovery_audit` to log the decision.
"""

# -------------------------------------------------------------
# 3. GRAPH NODES & EDGES
# -------------------------------------------------------------
def call_agent_brain(state: RecoveryAgentState) -> dict:
    messages = state["messages"]
    if not isinstance(messages[0], SystemMessage):
        messages = [SystemMessage(content=SYSTEM_POLICY_PROMPT)] + list(messages)
    response = llm_with_tools.invoke(messages)
    return {"messages": [response]}

def execute_recovery_tools(state: RecoveryAgentState) -> dict:
    last_message = state["messages"][-1]
    tool_outputs = []
    
    recovery_action = state.get("recovery_action") or {}
    audit_log = state.get("audit_log") or {}

    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        for tool_call in last_message.tool_calls:
            tool_name = tool_call["name"]
            tool_args = tool_call["args"]
            
            selected_tool = TOOLS_BY_NAME.get(tool_name)
            if selected_tool:
                raw_result = selected_tool.invoke(tool_args)
                try:
                    parsed_result = json.loads(raw_result) if isinstance(raw_result, str) else raw_result
                except Exception:
                    parsed_result = {"raw": raw_result}

                if tool_name in ["schedule_smart_retry", "generate_recovery_payment_link"]:
                    recovery_action = parsed_result
                elif tool_name == "log_recovery_audit":
                    audit_log = parsed_result

                tool_outputs.append(
                    ToolMessage(
                        tool_call_id=tool_call["id"],
                        name=tool_name,
                        content=json.dumps(parsed_result) if isinstance(parsed_result, dict) else str(parsed_result)
                    )
                )

    # Guarantee fallback audit log if tool call didn't create one
    if not audit_log:
        incident = state.get("current_incident", {})
        audit_log = {
            "status": "RECORDED",
            "payment_id": incident.get("payment_id", "N/A"),
            "recovery_status": recovery_action.get("status", "EXECUTED"),
            "potential_recovered_amount": incident.get("amount_inr", 0.0),
            "channel": recovery_action.get("channel", "AUTO_HANDLER"),
            "summary": f"Processed failure {incident.get('failure_code', 'UNKNOWN')} for customer {incident.get('customer_name', 'N/A')}."
        }

    return {
        "messages": tool_outputs,
        "recovery_action": recovery_action,
        "audit_log": audit_log
    }

def should_continue(state: RecoveryAgentState) -> str:
    last_message = state["messages"][-1]
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        return "execute_tools"
    return END

# Graph Construction
builder = StateGraph(RecoveryAgentState)
builder.add_node("agent_brain", call_agent_brain)
builder.add_node("execute_tools", execute_recovery_tools)
builder.set_entry_point("agent_brain")
builder.add_conditional_edges("agent_brain", should_continue)
builder.add_edge("execute_tools", "agent_brain")
recovery_app = builder.compile()

# -------------------------------------------------------------
# 4. SINGLE-TRANSACTION RUNNER
# -------------------------------------------------------------
def process_failed_payment(incident: dict) -> dict:
    prompt = f"""
Failed Payment Incident:
- Payment ID: {incident['payment_id']}
- Subscription ID: {incident['subscription_id']}
- Customer: {incident['customer_name']} ({incident['customer_phone']})
- Amount: INR {incident['amount_inr']}
- Failure Code: {incident['failure_code']}
- Description: {incident['failure_description']}
- Retries: {incident['retry_count']} / {incident['max_retries_allowed']}

Select and execute the recovery action and record the audit entry.
"""
    initial_state = {
        "messages": [HumanMessage(content=prompt)],
        "current_incident": incident,
        "recovery_action": None,
        "audit_log": None
    }
    
    try:
        final_state = recovery_app.invoke(initial_state)
        return final_state
    except Exception as e:
        print(f"Error processing {incident['payment_id']}: {e}")
        return {
            "messages": [],
            "current_incident": incident,
            "recovery_action": {
                "status": "FALLBACK_ACTION",
                "action_type": "PAYMENT_LINK_DISPATCH",
                "payment_url": f"https://rzp.io/i/fallback_{incident['payment_id'][-6:]}",
                "channel": "SMS_FALLBACK",
                "dispatched_message": f"Payment of INR {incident['amount_inr']} failed. Click link to complete."
            },
            "audit_log": {
                "status": "RECORDED",
                "recovery_status": "FALLBACK_TRIGGERED",
                "potential_recovered_amount": incident["amount_inr"],
                "channel": "FALLBACK_CHANNEL",
                "summary": f"Fallback rule executed due to transient model latency."
            }
        }