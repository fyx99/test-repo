# Specification: invoice-block-resolution-agent

> **Guidelines**: Read [guidelines.md](../guidelines.md) and [guidelines-agent.md](../guidelines-agent.md) before executing ANY tasks below. Follow all constraints described there throughout execution.

## Basic Setup

- [ ] Read `product-requirements-document.md` and `intent.md` for full context before writing any code
- [ ] Bootstrap agent code in `assets/invoice-block-resolution-agent/` using skill `sap-agent-bootstrap` (invoke from inside `assets/invoice-block-resolution-agent/`, use copy commands — do NOT create files manually)
- [ ] Install dependencies, validate the agent starts and responds at `/.well-known/agent.json`

## Agent Configuration

- [ ] Set agent name to `Invoice Block Resolution Agent` and description to `Autonomous AI agent that investigates blocked supplier invoices in SAP S/4HANA, performs three-way match variance analysis, and either releases the invoice block automatically or escalates with a structured recommendation to the AP clerk.` in `app/agent.py`
- [ ] Define the following plain Python constants in `app/agent.py` (NOT as `@agent_config` decorators — only temperature uses `@agent_config`):
  - `CONFIDENCE_THRESHOLD = 0.85` — minimum score required for autonomous release
  - `MAX_AUTO_RELEASE_AMOUNT = 50000.0` — maximum invoice gross amount (EUR) eligible for auto-release; above this always escalates
  - `QUANTITY_TOLERANCE_PCT = 0.05` — default quantity deviation tolerance (5%) when PO tolerance key is unavailable
  - `PRICE_TOLERANCE_PCT = 0.03` — default price deviation tolerance (3%) when PO tolerance key is unavailable

## System Prompt

- [ ] Implement `get_system_prompt()` in `app/agent.py` using the `@prompt_section` decorator with the following instructions:
  - The agent is an expert in SAP three-way match invoice verification (PO ↔ GR ↔ Invoice).
  - The agent MUST NEVER hallucinate SAP data — all values must come from tool call results.
  - Investigation sequence: (1) retrieve blocked invoice, (2) retrieve referenced PO and items, (3) retrieve GR confirmations per PO line, (4) retrieve pricing conditions and info record, (5) compute variances, (6) apply confidence model, (7) execute action.
  - For each invoice line: compute `qty_delta_pct = abs(invoiced_qty - gr_qty) / po_qty` and `price_delta_pct = abs(invoiced_price - po_price) / po_price`.
  - Confidence is HIGH if ALL lines satisfy: `qty_delta_pct <= QUANTITY_TOLERANCE_PCT` AND `price_delta_pct <= PRICE_TOLERANCE_PCT`, AND total invoice amount <= `MAX_AUTO_RELEASE_AMOUNT`, AND root cause is not inconclusive.
  - If confidence is HIGH: call `release_invoice_block`. Otherwise: call `escalate_to_clerk`.
  - Always provide a structured reasoning summary including: block reason code, per-line variance table, root cause classification, confidence score, and action taken.
  - Root cause classifications: `QUANTITY_DEVIATION`, `PRICE_DEVIATION`, `COMBINED_DEVIATION`, `WITHIN_TOLERANCE`, `INCONCLUSIVE`.

## Tools

### Tool: get_blocked_invoice
- [ ] Create `app/tools/get_blocked_invoice.py` with a LangChain `StructuredTool`
- [ ] Input schema: `invoice_id: str` (SupplierInvoice document number), `fiscal_year: str`
- [ ] Uses MCP tool mapped from `API_SUPPLIERINVOICE_PROCESS_SRV` to call `GET /A_SupplierInvoice(SupplierInvoice='{invoice_id}',FiscalYear='{fiscal_year}')` and `GET /A_SupplierInvoice(...)/to_SuplrInvcItemPurOrdRef` for line items
- [ ] Returns: invoice header (CompanyCode, InvoicingParty, InvoiceGrossAmount, DocumentCurrency, PaymentBlockingReason, PostingDate) + list of line items (SupplierInvoiceItem, PurchaseOrder, PurchaseOrderItem, SupplierInvoiceItemAmount, InvoicedQuantity, PurchaseOrderQuantityUnit)
- [ ] If `PaymentBlockingReason` is empty or null, raise a descriptive error: "Invoice is not blocked; nothing to investigate."

### Tool: get_purchase_order
- [ ] Create `app/tools/get_purchase_order.py` with a LangChain `StructuredTool`
- [ ] Input schema: `purchase_order: str`, `purchase_order_item: str` (optional; if omitted fetches all items)
- [ ] Uses MCP tool mapped from `CE_PURCHASEORDER_0001` to call `GET /PurchaseOrder/{purchase_order}` for header and `GET /PurchaseOrderItem/{purchase_order}/{item}` or `GET /PurchaseOrder/{purchase_order}/_PurchaseOrderItem` for items
- [ ] Also fetches pricing elements via `GET /PurchaseOrderItem/{purchase_order}/{item}/_PurOrdPricingElement`
- [ ] Returns: PO header (Supplier, CompanyCode, PurchasingOrganization) + per-item data (OrderQuantity, NetPriceAmount, NetPriceCurrency, Material, Plant, GoodsReceiptIndicator, InvoiceReceiptIndicator)

### Tool: get_goods_receipts
- [ ] Create `app/tools/get_goods_receipts.py` with a LangChain `StructuredTool`
- [ ] Input schema: `purchase_order: str`, `purchase_order_item: str`
- [ ] Uses MCP tool mapped from `SSPOPENITMGOODSRECEIPT_0001` to call `GET /A_SSPOpenItemGoodsReceipt` with `$filter=PurchaseOrder eq '{purchase_order}' and PurchaseOrderItem eq '{purchase_order_item}'`
- [ ] Returns: list of GR records with confirmed quantity (OpenQuantity, PurchaseOrderQuantityUnit) per PO line — sums all GR lines to produce total confirmed quantity

### Tool: get_pricing_conditions
- [ ] Create `app/tools/get_pricing_conditions.py` with a LangChain `StructuredTool`
- [ ] Input schema: `material: str`, `vendor: str`, `purchasing_org: str`, `plant: str` (optional)
- [ ] Uses MCP tool mapped from `API_PURGPRCGCONDITIONRECORD_SRV` to call `GET /A_PurgPrcgConditionRecord` with filter on material/vendor/purchasing org
- [ ] Also fetches validity periods via `GET /A_PurgPrcgCndnRecdValidity` per condition record to identify currently active records
- [ ] Returns: list of active condition records (ConditionType, ConditionRateValue, ConditionCurrency, ValidityStartDate, ValidityEndDate)

### Tool: get_info_record
- [ ] Create `app/tools/get_info_record.py` with a LangChain `StructuredTool`
- [ ] Input schema: `vendor: str`, `material: str`, `purchasing_org: str`, `plant: str` (optional)
- [ ] Uses MCP tool mapped from `API_INFORECORD_PROCESS_SRV` to call `GET /A_PurchasingInfoRecord` with filter on vendor and material, then expand `to_PurgInfoRecdOrgPlantData` for org/plant-specific pricing data
- [ ] Returns: info record header (PurchasingInfoRecord, Supplier, Material) + org/plant data (LastPurchaseOrderPrice, PriceUnit, Currency, PlannedDeliveryDuration) from `A_PurgInfoRecdOrgPlantData`

### Tool: release_invoice_block
- [ ] Create `app/tools/release_invoice_block.py` with a LangChain `StructuredTool`
- [ ] Input schema: `invoice_id: str`, `fiscal_year: str`, `reason: str` (human-readable rationale for the release)
- [ ] Uses MCP tool mapped from `API_SUPPLIERINVOICE_PROCESS_SRV` to call `PATCH /A_SupplierInvoice(SupplierInvoice='{invoice_id}',FiscalYear='{fiscal_year}')` with body `{"PaymentBlockingReason": ""}` to clear the block
- [ ] Returns: confirmation dict with invoice_id, fiscal_year, action="released", reason, timestamp
- [ ] This tool has a **side effect** — document clearly in the docstring that it modifies SAP data

### Tool: escalate_to_clerk
- [ ] Create `app/tools/escalate_to_clerk.py` with a LangChain `StructuredTool`
- [ ] Input schema: `invoice_id: str`, `fiscal_year: str`, `vendor: str`, `invoice_amount: float`, `currency: str`, `root_cause: str`, `variance_summary: list[dict]` (per-line deltas), `recommendation: str` (RELEASE or KEEP_BLOCK), `confidence_score: float`, `reasoning: str`
- [ ] Constructs a structured escalation payload and logs it (simulates notification delivery in local/test mode; in production this would call a notification service)
- [ ] Returns: confirmation dict with escalation_id (UUID), invoice_id, clerk_notified=True, timestamp

## MCP Tool Wiring

- [ ] Wire MCP tool loading in `app/agent.py` using `get_mcp_tools()` from `mcp_tools.py` — follow the canonical lazy-loading pattern from `guidelines-agent.md`
- [ ] Generate `mcp-mock.json` using the `mcp-mock-config` skill after tools are defined — this is required before tests can run; use the tool schemas from `app/tools/` as input
- [ ] Validate `mcp-mock.json` contains mock responses for all 7 tools: `get_blocked_invoice`, `get_purchase_order`, `get_goods_receipts`, `get_pricing_conditions`, `get_info_record`, `release_invoice_block`, `escalate_to_clerk`

## Business Step Instrumentation

- [ ] Verify `auto_instrument()` is called at top of `main.py` before any AI framework imports
- [ ] Add OpenTelemetry span `@tracer.start_as_current_span("M1_invoice_block_detected")` wrapping the initial invoice retrieval logic
- [ ] Emit on achievement: `logger.info("M1.achieved: Invoice block detected for invoice %s, vendor %s, company code %s", invoice_id, vendor_id, company_code)`
- [ ] Emit on miss: `logger.warning("M1.missed: Failed to retrieve or confirm block status for invoice %s — escalating", invoice_id)`
- [ ] Add span `@tracer.start_as_current_span("M2_sap_data_gathered")` wrapping all 4 read tool calls (PO, GR, pricing, info record)
- [ ] Emit on achievement: `logger.info("M2.achieved: All SAP data retrieved for invoice %s — PO %s, %d GR lines, %d pricing conditions", invoice_id, po_number, gr_count, condition_count)`
- [ ] Emit on miss: `logger.warning("M2.missed: Incomplete SAP data for invoice %s — missing: %s — escalating without analysis", invoice_id, missing_data_objects)`
- [ ] Add span `@tracer.start_as_current_span("M3_variance_analysis")` wrapping the variance computation logic
- [ ] Emit on achievement: `logger.info("M3.achieved: Variance analysis complete for invoice %s — root cause: %s, max qty delta: %.1f%%, max price delta: %.1f%%", invoice_id, root_cause, qty_delta_pct*100, price_delta_pct*100)`
- [ ] Emit on miss: `logger.warning("M3.missed: Variance analysis could not be completed for invoice %s — escalating", invoice_id)`
- [ ] Add span `@tracer.start_as_current_span("M4_decision_reached")` wrapping the confidence model evaluation
- [ ] Emit on achievement: `logger.info("M4.achieved: Decision reached for invoice %s — action: %s, confidence: %.2f", invoice_id, action, confidence_score)`
- [ ] Emit on miss: `logger.warning("M4.missed: Decision model returned no result for invoice %s — defaulting to escalation", invoice_id)`
- [ ] Add span `@tracer.start_as_current_span("M5_action_executed")` wrapping the final release or escalation tool call
- [ ] Emit on achievement: `logger.info("M5.achieved: Action executed for invoice %s — %s", invoice_id, action_detail)`
- [ ] Emit on miss: `logger.error("M5.missed: Action execution failed for invoice %s — %s — manual intervention required", invoice_id, error_detail)`

## Testing

- [ ] `conftest.py` only sets `IBD_TESTING=true` — this causes the agent to run with mock MCP tool results during tests
- [ ] Write unit test `tests/test_get_blocked_invoice.py` — test happy path (returns blocked invoice with PO reference) and error path (invoice not blocked raises error); run immediately after writing
- [ ] Write unit test `tests/test_get_purchase_order.py` — test returns PO header + item quantities + pricing elements; run immediately after writing
- [ ] Write unit test `tests/test_get_goods_receipts.py` — test returns list of GR records with confirmed quantities; run immediately after writing
- [ ] Write unit test `tests/test_get_pricing_conditions.py` — test returns active condition records filtered by validity date; run immediately after writing
- [ ] Write unit test `tests/test_get_info_record.py` — test returns info record with last purchase order price; run immediately after writing
- [ ] Write unit test `tests/test_release_invoice_block.py` — test successful release returns confirmation with action="released"; run immediately after writing
- [ ] Write unit test `tests/test_escalate_to_clerk.py` — test escalation returns confirmation with clerk_notified=True; run immediately after writing
- [ ] Write integration test `tests/test_invoice_block_resolution_integration.py` — end-to-end scenario: blocked invoice (price deviation within tolerance) → agent investigates → auto-releases; use real LLM via AI Core; mock all SAP tool calls via `IBD_TESTING` fixture; assert agent response contains "released" or "escalated" and includes variance summary
- [ ] Run `pytest` from `assets/invoice-block-resolution-agent/` (no args, no extra flags)
- [ ] Verify `assets/invoice-block-resolution-agent/app/agent.py` has exactly 3 decorated functions — run `grep -c "^@agent_model\|^@agent_config\|^@prompt_section" assets/invoice-block-resolution-agent/app/agent.py` and confirm it returns 3
- [ ] Run `pytest` again from `assets/invoice-block-resolution-agent/` (no args) to generate final `test_report.json`
- [ ] Verify `test_report.json` exists in `assets/invoice-block-resolution-agent/`

## Post-Implementation: MCP Server Assets (Path A)

> Run after all tests pass. API spec files are in `specification/invoice-block-resolution-agent/api-specs/`. No `mcp-spec-*.json` files exist — follow Path A.

- [ ] Invoke `mcp-translation-file` skill for `supplier-invoice.json` (ORD ID: `sap.s4:apiResource:API_SUPPLIERINVOICE_PROCESS_SRV:v1`); focus on: `GET /A_SupplierInvoice`, `GET /A_SupplierInvoice/.../to_SuplrInvcItemPurOrdRef`, `PATCH /A_SupplierInvoice` (block release); save translation to `specification/invoice-block-resolution-agent/mcps/`
- [ ] Invoke `mcp-translation-file` skill for `purchase-order.json` (ORD ID: `sap.s4:apiResource:CE_PURCHASEORDER_0001:v1`); focus on: `GET /PurchaseOrder`, `GET /PurchaseOrderItem`, `GET /PurchaseOrderItem/_PurOrdPricingElement`; save translation to `specification/invoice-block-resolution-agent/mcps/`
- [ ] Invoke `mcp-translation-file` skill for `goods-receipt.json` (ORD ID: `sap.s4:apiResource:SSPOPENITMGOODSRECEIPT_0001:v1`); focus on: `GET /A_SSPOpenItemGoodsReceipt` with PO/item filter; save translation to `specification/invoice-block-resolution-agent/mcps/`
- [ ] Invoke `mcp-translation-file` skill for `pricing-conditions.json` (ORD ID: `sap.s4:apiResource:API_PURGPRCGCONDITIONRECORD_SRV:v1`); focus on: `GET /A_PurgPrcgConditionRecord`, `GET /A_PurgPrcgCndnRecdValidity`; save translation to `specification/invoice-block-resolution-agent/mcps/`
- [ ] Invoke `mcp-translation-file` skill for `info-record.json` (ORD ID: `sap.s4:apiResource:API_INFORECORD_PROCESS_SRV:v1`); focus on: `GET /A_PurchasingInfoRecord`, `GET /A_PurgInfoRecdOrgPlantData`; save translation to `specification/invoice-block-resolution-agent/mcps/`
- [ ] For each translation file in `specification/invoice-block-resolution-agent/mcps/`, create a corresponding MCP server asset folder:
  - `assets/s4-supplier-invoice-mcp-server/` — covers supplier invoice read + write
  - `assets/s4-purchase-order-mcp-server/` — covers PO header + items + pricing elements
  - `assets/s4-goods-receipt-mcp-server/` — covers GR confirmations
  - `assets/s4-pricing-conditions-mcp-server/` — covers pricing condition records
  - `assets/s4-info-record-mcp-server/` — covers purchasing info records
- [ ] Each MCP server asset needs: `asset.yaml` (with `buildPath: .`, correct ORD ID, type: mcp-server) and the translation file copied in
- [ ] Register all 5 MCP server assets in `solution.yaml` under `assets`
- [ ] Add all 5 MCP server ORD IDs to `assets/invoice-block-resolution-agent/asset.yaml` under `tools.mcp-servers`
- [ ] Add all 5 MCP servers under `requires` in `assets/invoice-block-resolution-agent/asset.yaml`

## Post-Implementation: Agent Evaluation

- [ ] Invoke `sap-aeval-generate-tool-schema` skill from `assets/invoice-block-resolution-agent/` — scans `app/` and writes `tools.json`
- [ ] Invoke `sap-aeval-generate-testcase` skill from `assets/invoice-block-resolution-agent/` passing `tools.json` and `../../product-requirements-document.md` — generates `aeval/eval.yaml` and test cases in `aeval/testcases/`
- [ ] Review generated test cases and replace any `<placeholder>` values with realistic Danfoss invoice data (e.g. real-looking invoice numbers, PO numbers, vendor IDs, amounts in EUR)
