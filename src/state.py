from typing import TypedDict, Annotated, Sequence, Optional, Dict, Any
from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

class RecoveryAgentState(TypedDict):
    """
    Main state for the Revenue Recovery Agent.
    - messages: Holds conversational context and tool call history.
    - current_incident: The raw failed payment record being processed.
    - recovery_action: The structured recovery decision made by the agent.
    - audit_log: Final output logged for reporting and metrics.
    """
    messages: Annotated[Sequence[BaseMessage], add_messages]
    current_incident: Dict[str, Any]
    recovery_action: Optional[Dict[str, Any]]
    audit_log: Optional[Dict[str, Any]]