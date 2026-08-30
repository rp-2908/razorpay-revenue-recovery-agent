import json
import streamlit as st
import pandas as pd
from src.agent import process_failed_payment

st.set_page_config(
    page_title="Razorpay Autonomous Revenue Recovery Agent",
    page_icon="💳",
    layout="wide"
)

st.title("💳 Razorpay AI Revenue Recovery Agent")
st.caption("Autonomous Dunning & Mandate Recovery Pipeline for Failed Subscriptions (Track 03)")

# Load data
dataset_path = "data/failed_payments.json"
try:
    with open(dataset_path, "r") as f:
        incidents = json.load(f)
except Exception as e:
    st.error(f"Failed to load dataset: {e}")
    incidents = []

# Sidebar Controls
with st.sidebar:
    st.header("⚙️ Execution Controls")
    st.info(f"Loaded **{len(incidents)}** failure incidents.")
    
    mode = st.radio("Execution Mode", ["Batch Processing (All)", "Single Incident Test"])
    
    if mode == "Batch Processing (All)":
        batch_size = st.slider("Batch Size", min_value=1, max_value=max(1, len(incidents)), value=min(5, len(incidents)))
        run_btn = st.button("🚀 Run Batch Recovery", type="primary", use_container_width=True)
    else:
        selected_single_id = st.selectbox("Select Payment ID", [item["payment_id"] for item in incidents])
        run_btn = st.button("⚡ Process Single Incident", type="primary", use_container_width=True)

if "results" not in st.session_state:
    st.session_state.results = []

# Execution Trigger
if run_btn and incidents:
    st.session_state.results = []
    
    if mode == "Batch Processing (All)":
        items_to_process = incidents[:batch_size]
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        for idx, incident in enumerate(items_to_process):
            status_text.text(f"Processing ({idx + 1}/{len(items_to_process)}): {incident['payment_id']} [{incident['failure_code']}]...")
            result = process_failed_payment(incident)
            
            st.session_state.results.append({
                "incident": incident,
                "recovery_action": result.get("recovery_action") or {},
                "audit_log": result.get("audit_log") or {},
                "messages": result.get("messages", [])
            })
            progress_bar.progress((idx + 1) / len(items_to_process))
            
        status_text.text("✅ Processing complete!")
    else:
        incident = next(i for i in incidents if i["payment_id"] == selected_single_id)
        with st.spinner(f"Agent analyzing {incident['payment_id']}..."):
            result = process_failed_payment(incident)
            st.session_state.results.append({
                "incident": incident,
                "recovery_action": result.get("recovery_action") or {},
                "audit_log": result.get("audit_log") or {},
                "messages": result.get("messages", [])
            })
        st.success("Analysis complete!")

# Dashboard View
if st.session_state.results:
    results = st.session_state.results
    
    total_incidents = len(results)
    total_amount_at_risk = sum(r["incident"].get("amount_inr", 0) for r in results)
    smart_retries = sum(1 for r in results if r.get("recovery_action", {}).get("action_type") == "SCHEDULE_RETRY")
    links_dispatched = sum(1 for r in results if r.get("recovery_action", {}).get("action_type") == "PAYMENT_LINK_DISPATCH")
    
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Transactions Processed", f"{total_incidents}")
    with col2:
        st.metric("Revenue Handled", f"₹{total_amount_at_risk:,.2f}")
    with col3:
        st.metric("Smart Retries Scheduled", f"{smart_retries}")
    with col4:
        st.metric("Recovery Links Dispatched", f"{links_dispatched}")

    st.divider()

    st.subheader("📊 Decision & Audit Log")
    table_data = []
    for r in results:
        inc = r["incident"]
        action = r.get("recovery_action") or {}
        audit = r.get("audit_log") or {}
        table_data.append({
            "Payment ID": inc.get("payment_id", "N/A"),
            "Customer": inc.get("customer_name", "N/A"),
            "Amount (INR)": f"₹{inc.get('amount_inr', 0):,.2f}",
            "Failure Code": inc.get("failure_code", "N/A"),
            "Action Type": action.get("action_type", "N/A"),
            "Action Strategy": action.get("execution_note") or action.get("dispatched_message") or "N/A",
            "Audit Status": audit.get("recovery_status", "N/A")
        })
    st.dataframe(pd.DataFrame(table_data), use_container_width=True)

    st.divider()

    st.subheader("🔍 Transaction Deep-Dive & Generated Messages")
    selected_pid = st.selectbox(
        "Select Payment to Inspect:",
        options=[r["incident"]["payment_id"] for r in results]
    )
    selected_record = next(r for r in results if r["incident"]["payment_id"] == selected_pid)
    
    d_col1, d_col2 = st.columns(2)
    with d_col1:
        st.markdown("**Incident Payload:**")
        st.json(selected_record.get("incident", {}))
    with d_col2:
        action = selected_record.get("recovery_action") or {}
        if action.get("action_type") == "SCHEDULE_RETRY":
            st.success(f"**Smart Auto-Retry Scheduled in {action.get('delay_hours', 'N/A')}h**")
            st.write(f"**Rationale:** {action.get('execution_note', 'No note available.')}")
        elif action.get("action_type") == "PAYMENT_LINK_DISPATCH":
            st.warning(f"**Recovery Payment Link Sent ({action.get('channel', 'DEFAULT')})**")
            st.markdown(f"**Payment URL:** `{action.get('payment_url', 'N/A')}`")
            st.info(f"**Customer Nudge:**\n\n> {action.get('dispatched_message', 'N/A')}")
        else:
            st.info("**Action Details:** None")
        
        st.markdown("**Audit Record:**")
        audit_data = selected_record.get("audit_log")
        if isinstance(audit_data, dict) and audit_data:
            st.json(audit_data)
        else:
            st.json({
                "status": "RECORDED",
                "payment_id": selected_record["incident"].get("payment_id"),
                "recovery_status": action.get("status", "COMPLETED"),
                "summary": "Processed automatically without custom audit metadata."
            })