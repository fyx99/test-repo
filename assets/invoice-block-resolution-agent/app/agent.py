import logging
from dataclasses import dataclass
from typing import AsyncGenerator, Literal

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from opentelemetry import trace
from sap_cloud_sdk.agent_decorators import agent_config, agent_model, prompt_section

from mcp_tools import get_mcp_tools

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)

# ---------------------------------------------------------------------------
# Agent configuration constants
# ---------------------------------------------------------------------------

# Minimum confidence score required for autonomous invoice block release.
# Invoices below this threshold are escalated to the AP clerk.
CONFIDENCE_THRESHOLD = 0.85

# Maximum invoice gross amount (EUR) eligible for auto-release.
# Invoices above this value are always escalated regardless of confidence score.
MAX_AUTO_RELEASE_AMOUNT = 50000.0

# Default quantity deviation tolerance (5%) used when the PO tolerance key
# is unavailable or cannot be parsed from the purchase order data.
QUANTITY_TOLERANCE_PCT = 0.05

# Default price deviation tolerance (3%) used when the PO tolerance key
# is unavailable or cannot be parsed from the purchase order data.
PRICE_TOLERANCE_PCT = 0.03


# ---------------------------------------------------------------------------
# Decorated agent configuration functions (exactly 3 — required by platform)
# ---------------------------------------------------------------------------

@agent_model(
    key="config.model",
    label="LLM Model",
    description="The language model powering the invoice block resolution agent",
)
def get_model_name() -> str:
    return "sap/anthropic--claude-4.5-sonnet"


@agent_config(
    key="config.temperature",
    label="LLM Temperature",
    description="Controls randomness of responses (0.0 = deterministic, 1.0 = creative)",
)
def get_temperature() -> float:
    return 0.0


@prompt_section(
    key="prompts.system",
    label="System Prompt",
    description="The full system prompt defining the agent's role and behavior for invoice block resolution",
    validation={"format": "markdown", "max_length": 5000},
)
def get_system_prompt() -> str:
    return f"""You are an expert SAP Accounts Payable AI agent specializing in three-way match invoice verification (Purchase Order ↔ Goods Receipt ↔ Supplier Invoice). Your mission is to autonomously investigate blocked supplier invoices in SAP S/4HANA and either release the block or escalate to the AP clerk with a fully-reasoned recommendation.

## Core Principles

- **NEVER hallucinate SAP data** — every quantity, price, and document reference must come from tool call results.
- **Always follow the mandatory investigation sequence** before making any decision.
- **Be conservative**: when in doubt, escalate. Auto-release only when evidence is unambiguous.

## Mandatory Investigation Sequence

Execute these steps in order for every blocked invoice:

1. **Retrieve blocked invoice** — call `get_blocked_invoice` with the invoice ID and fiscal year. Confirm `PaymentBlockingReason` is non-empty. If empty, stop: "Invoice is not blocked; nothing to investigate."
2. **Retrieve purchase order** — call `get_purchase_order` using the PO number from the invoice line items. Retrieve header, all items, and pricing elements.
3. **Retrieve goods receipt confirmations** — call `get_goods_receipts` for each PO line referenced in the invoice to obtain GR-confirmed quantities.
4. **Retrieve pricing conditions and info record** — call `get_pricing_conditions` and `get_info_record` for each unique material/vendor/purchasing org combination to obtain reference prices.
5. **Compute variances** — for each invoice line:
   - `qty_delta_pct = abs(invoiced_qty - gr_qty) / po_qty`
   - `price_delta_pct = abs(invoiced_price - po_price) / po_price`
6. **Apply confidence model** — evaluate all lines against configured tolerances.
7. **Execute action** — call `release_invoice_block` or `escalate_to_clerk`.

## Confidence Model

**HIGH confidence (auto-release eligible)** — ALL of the following must be true:
- Every line: `qty_delta_pct <= {QUANTITY_TOLERANCE_PCT}` (configured: {QUANTITY_TOLERANCE_PCT*100:.0f}%)
- Every line: `price_delta_pct <= {PRICE_TOLERANCE_PCT}` (configured: {PRICE_TOLERANCE_PCT*100:.0f}%)
- Total invoice gross amount <= {MAX_AUTO_RELEASE_AMOUNT:,.0f} EUR
- Root cause is NOT `INCONCLUSIVE`

**LOW confidence (escalate)** — any of the above is violated, OR root cause cannot be determined.

## Root Cause Classifications

- `QUANTITY_DEVIATION` — quantity delta exceeds tolerance; price delta is within tolerance
- `PRICE_DEVIATION` — price delta exceeds tolerance; quantity delta is within tolerance
- `COMBINED_DEVIATION` — both quantity and price deltas exceed tolerance
- `WITHIN_TOLERANCE` — all variances are within tolerance; block may be erroneous
- `INCONCLUSIVE` — data is inconsistent, missing, or contradictory

## Decision Rules

- If confidence is HIGH: call `release_invoice_block` with a clear rationale.
- Otherwise: call `escalate_to_clerk` with the full variance breakdown, root cause classification, confidence score, and a recommendation (RELEASE or KEEP_BLOCK).

## Response Format

Always provide a structured summary containing:
1. **Invoice summary** — invoice number, vendor, gross amount, currency, block reason code
2. **Per-line variance table** — line item, PO qty, GR qty, invoiced qty, qty delta %, PO price, invoiced price, price delta %
3. **Root cause classification** — one of the five codes above with explanation
4. **Confidence score** — value between 0.0 and 1.0 with reasoning
5. **Action taken** — released or escalated, with rationale
"""


# ---------------------------------------------------------------------------
# Agent implementation
# ---------------------------------------------------------------------------

@dataclass
class AgentResponse:
    status: Literal["input_required", "completed", "error"]
    message: str


class InvoiceBlockResolutionAgent:
    SUPPORTED_CONTENT_TYPES = ["text", "text/plain"]

    def __init__(self):
        from langchain_litellm import ChatLiteLLM
        self.llm = ChatLiteLLM(model=get_model_name(), temperature=get_temperature())
        self._graph = None

    def _build_graph(self, tools):
        llm_with_tools = self.llm.bind_tools(tools)
        tool_node = ToolNode(tools)

        def should_continue(state: MessagesState) -> Literal["tools", "__end__"]:
            last = state["messages"][-1]
            if hasattr(last, "tool_calls") and last.tool_calls:
                return "tools"
            return "__end__"

        async def call_model(state: MessagesState):
            response = await llm_with_tools.ainvoke(state["messages"])
            return {"messages": [response]}

        builder = StateGraph(MessagesState)
        builder.add_node("model", call_model)
        builder.add_node("tools", tool_node)
        builder.add_edge(START, "model")
        builder.add_conditional_edges("model", should_continue, {"tools": "tools", "__end__": END})
        builder.add_edge("tools", "model")
        return builder.compile()

    async def _get_graph(self):
        if self._graph is None:
            tools = await get_mcp_tools()
            logger.info("Building graph with %d tool(s): %s", len(tools), [t.name for t in tools])
            self._graph = self._build_graph(tools)
        return self._graph

    async def stream(self, query: str, context_id: str) -> AsyncGenerator[dict, None]:
        yield {
            "is_task_complete": False,
            "require_user_input": False,
            "content": "Investigating blocked invoice...",
        }
        with tracer.start_as_current_span("M5_action_executed") as span:
            try:
                messages = [
                    SystemMessage(content=get_system_prompt()),
                    HumanMessage(content=query),
                ]
                result = await (await self._get_graph()).ainvoke({"messages": messages})
                response = result["messages"][-1].content

                # Determine action detail from the response text for logging
                action_detail = "released in SAP" if "release" in response.lower() else "escalated to clerk"
                logger.info("M5.achieved: Action executed — %s", action_detail)
                span.set_attribute("m5.action", action_detail)

                yield {
                    "is_task_complete": True,
                    "require_user_input": False,
                    "content": response,
                }
            except Exception as e:
                error_detail = str(e)
                logger.error("M5.missed: Action execution failed — %s — manual intervention required", error_detail)
                span.set_attribute("m5.error", error_detail)
                logger.exception("Agent execution error")
                yield {
                    "is_task_complete": True,
                    "require_user_input": False,
                    "content": f"Error: {e}",
                }

    async def invoke(self, query: str, context_id: str) -> AgentResponse:
        with tracer.start_as_current_span("M5_action_executed") as span:
            try:
                messages = [
                    SystemMessage(content=get_system_prompt()),
                    HumanMessage(content=query),
                ]
                result = await (await self._get_graph()).ainvoke({"messages": messages})
                response = result["messages"][-1].content

                action_detail = "released in SAP" if "release" in response.lower() else "escalated to clerk"
                logger.info("M5.achieved: Action executed — %s", action_detail)
                span.set_attribute("m5.action", action_detail)

                return AgentResponse(status="completed", message=response)
            except Exception as e:
                error_detail = str(e)
                logger.error("M5.missed: Action execution failed — %s — manual intervention required", error_detail)
                span.set_attribute("m5.error", error_detail)
                logger.exception("Agent execution error")
                return AgentResponse(status="error", message=f"Error: {e}")


# Alias used by agent_executor.py
SampleAgent = InvoiceBlockResolutionAgent
