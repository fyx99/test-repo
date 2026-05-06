# Invoice Block Resolution Agent

Autonomous AI agent that investigates blocked supplier invoices in SAP S/4HANA, performs three-way match variance analysis, and either releases the invoice block automatically or escalates with a structured recommendation to the AP clerk.

## Overview

Uses A2A Protocol, LangGraph, LiteLLM, and Application Foundation SDK.

## Structure

- `app/main.py` - A2A server entry
- `app/agent_executor.py` - Request handling
- `app/agent.py` - Agent logic and configuration
- `app/tools/` - SAP OData API tool implementations
- `mcp-mock.json` - Mock tool responses for local/test mode

## Tools

| Tool | API | Operation |
|------|-----|-----------|
| `get_blocked_invoice` | API_SUPPLIERINVOICE_PROCESS_SRV | Read invoice header + line items |
| `get_purchase_order` | CE_PURCHASEORDER_0001 | Read PO header + items + pricing |
| `get_goods_receipts` | SSPOPENITMGOODSRECEIPT_0001 | Read GR-confirmed quantities |
| `get_pricing_conditions` | API_PURGPRCGCONDITIONRECORD_SRV | Read active condition records |
| `get_info_record` | API_INFORECORD_PROCESS_SRV | Read purchasing info record |
| `release_invoice_block` | API_SUPPLIERINVOICE_PROCESS_SRV | Clear payment block (write) |
| `escalate_to_clerk` | Notification service | Deliver escalation summary |

## Configuration

Key parameters (in `app/agent.py`):
- `CONFIDENCE_THRESHOLD = 0.85` — minimum confidence for auto-release
- `MAX_AUTO_RELEASE_AMOUNT = 50000.0` — EUR cap for autonomous release
- `QUANTITY_TOLERANCE_PCT = 0.05` — default 5% quantity deviation tolerance
- `PRICE_TOLERANCE_PCT = 0.03` — default 3% price deviation tolerance
