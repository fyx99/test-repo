# Automated Invoice Block Resolution Agent

Danfoss - AI agent for autonomous investigation and resolution of blocked supplier invoices in SAP S/4HANA

## Business challenge

Danfoss processes thousands of invoices daily across its company codes. A significant portion get blocked during automated three-way matching in SAP — due to quantity deviations between ordered, delivered, and invoiced quantities, or price discrepancies between purchase order conditions and the actual invoice amount. Resolving blocks today is a manual, time-intensive process: AP clerks individually investigate each blocked invoice, pulling up the PO, checking goods receipt history, comparing pricing conditions, and cross-referencing purchasing info records — taking 10–15 minutes per invoice and requiring deep SAP knowledge.

## Key Milestones

1. **Invoice Block Detected**: Agent is triggered in real-time when an invoice is blocked in SAP S/4HANA (event-driven)
2. **SAP Data Gathered**: Agent autonomously retrieves all relevant data — invoice line items, referenced PO, goods receipts, pricing conditions, purchasing info records, and supplier master
3. **Variance Analysis Completed**: Agent computes quantity delta (invoiced vs. GR-confirmed quantity) and price delta (invoiced price vs. PO / info record price), and determines block root cause
4. **Decision Reached**: Agent applies confidence scoring — high-confidence release candidates are identified; ambiguous or high-risk cases are flagged for human review
5. **Action Executed**: Agent either autonomously releases the invoice block in SAP or escalates to the AP clerk with a structured recommendation (root cause, variance breakdown, suggested action)

## Business Architecture (RBA)

### End-to-End Process

Source to Pay (E2E-216)

### Process Hierarchy

```
Source to Pay (E2E-216)
└── Invoice to Pay (generic)
    └── Process Supplier Invoices (generic)
        └── Receive and Process Supplier Invoices (BA-2951)
    └── Process Accounts Payables and Release Payment (generic)
        └── Process Accounts Payable (AP) (BA-2683)
└── Procure to Receipt (generic)
    └── Purchase Products and Services (generic)
        └── Manage Purchase Order (BA-2922)
```

### Summary

The challenge sits at the intersection of the Invoice to Pay phase (supplier invoice processing and AP payment release) and the Procure to Receipt phase (purchase order and goods receipt data). The agent automates the cross-referencing of these phases that today requires manual AP clerk effort.

## Fit Gap Analysis

| Requirement (business) | Standard asset(s) found | API ORD ID | MCP Server ORD ID | Gap? | Notes / assumptions |
| ---------------------- | ----------------------- | ---------- | ----------------- | ---- | ------------------- |
| Read blocked invoice details and line items | SAP S/4HANA Cloud — Supplier Invoice Processing (SC5711, SC5729) | `sap.s4:apiResource:API_SUPPLIERINVOICE_PROCESS_SRV:v1` | — | No | OData API available; no MCP server found in landscape |
| Read purchase order details and conditions | SAP S/4HANA Cloud — Purchase Order Processing (SC416, SC5215), Purchase Price Management (SC3110, SC5617) | `sap.s4:apiResource:CE_PURCHASEORDER_0001:v1` | — | No | OData API available; no MCP server found |
| Read goods receipt / confirmation data | SAP S/4HANA Cloud — Supplier Invoice Receipt Management (SC5595, SC4421) | `sap.s4:apiResource:SSPOPENITMGOODSRECEIPT_0001:v1` | — | No | OData API available; no MCP server found |
| Read purchasing info records (historical pricing) | SAP S/4HANA Cloud — Purchase Price Management | `sap.s4:apiResource:API_INFORECORD_PROCESS_SRV:v1` | — | No | OData API available |
| Read pricing condition records | SAP S/4HANA Cloud — Purchase Price Management (SC5617, SC3110) | `sap.s4:apiResource:API_PURGPRCGCONDITIONRECORD_SRV:v1` | — | No | OData API available |
| AI-driven variance analysis and root cause determination | None | — | — | **Yes** | No standard SAP product performs autonomous root cause analysis; custom AI agent required |
| Autonomous invoice block release with confidence gating | None | — | — | **Yes** | No SAP standard workflow for AI-gated auto-release; agent must call Supplier Invoice API to update block status |
| AP clerk escalation with structured recommendation | Partial — SAP workflow or notification tools available, but not pre-built for this pattern | — | — | **Maybe** | Agent handles recommendation formatting; notification delivery can use SAP BTP event mesh or email |

### Key findings

- SAP S/4HANA Cloud is active in the Danfoss landscape (fullyAppropriate technical fit, perfect functional fit per LeanIX); all required procurement and AP data is accessible via standard OData APIs.
- Five OData APIs directly cover the data the agent needs: Supplier Invoice, Purchase Order, Goods Receipt Confirmations, Purchasing Info Record, and Condition Record for Pricing in Purchasing.
- No MCP servers are registered in UMS for any of these APIs — agent tool calls will be implemented directly against the OData endpoints.
- Standard SAP products cover invoice processing and AP management, but none provide autonomous AI-driven block analysis or confidence-gated auto-release — this is the core gap.
- The legacy SAP ERP FI module (phaseOut) and Oracle e-Business Suite / Accounts Payables (active) are also present; the agent should target the S/4HANA Cloud system as the system of record.
- The hybrid decision model (auto-release when confident, escalate when ambiguous) requires a confidence-scoring mechanism as a first-class design concern in the agent.

## Recommendations

### AI Agent for Autonomous Invoice Block Resolution

#### Executive Summary

Build a pro-code Python AI agent on SAP App Foundation that is triggered in real-time when an invoice block occurs in SAP S/4HANA. The agent retrieves all relevant procurement and AP data via OData APIs, performs structured variance analysis, applies a confidence model, and either autonomously releases the block or escalates with a fully-reasoned recommendation to the AP clerk.

#### Recommended Solution

A Python-based AI agent (A2A protocol) deployed on SAP App Foundation with the following toolset:
- **get_blocked_invoice**: Retrieve invoice header, line items, block reason, and referenced PO number via Supplier Invoice OData API
- **get_purchase_order**: Retrieve PO header, item quantities, pricing conditions, and tolerances via Purchase Order OData API
- **get_goods_receipts**: Retrieve confirmed GR quantities per PO line via Goods Receipt Confirmations OData API
- **get_pricing_conditions**: Retrieve active condition records for the material/vendor/purchasing org combination via Condition Record for Pricing OData API
- **get_info_record**: Retrieve purchasing info record with historical price data and validity periods via Purchasing Info Record OData API
- **release_invoice_block**: Update the invoice block status in SAP S/4HANA via Supplier Invoice API (write operation, only executed when confidence threshold is met)
- **escalate_to_clerk**: Send a structured escalation payload (root cause, variance %, recommendation, confidence score) to the AP clerk via notification

The agent uses SAP AI Core (LLM) for reasoning, OpenTelemetry instrumentation for observability, and is extensible so Danfoss can tune tolerance thresholds and confidence models without modifying core agent code.

#### Problem Statement

AP clerks spend 10–15 minutes per blocked invoice performing repetitive data retrieval and comparison across SAP objects. At scale across thousands of daily invoices, this creates bottlenecks, delayed payments, and supplier relationship risk.

#### Affected User Roles

- Accounts Payable Clerk — primary beneficiary; receives only escalations requiring human judgment
- AP Manager / Controller — oversight of agent decisions and escalation handling
- Procurement / Purchasing Manager — indirect beneficiary via improved PO data accuracy feedback

#### Important factors

##### Eliminates repetitive SAP data retrieval for AP clerks
The agent autonomously performs all data gathering (invoice ↔ PO ↔ GR ↔ pricing conditions ↔ info record) that today requires 10–15 minutes of manual lookup per invoice.

##### Confidence-gated autonomy preserves human control
High-confidence cases are auto-resolved; ambiguous cases always involve a human decision. This ensures the agent does not introduce financial risk through incorrect auto-releases.

##### All required SAP APIs are standard and available
No custom ABAP development required to expose data. Five standard OData APIs in SAP S/4HANA Cloud cover all data access needs of the agent.

#### Potential risks

##### Incorrect auto-release of genuinely problematic invoices
If the confidence threshold is miscalibrated, the agent may release invoices that should remain blocked. Mitigation: start in recommendation-only mode, gather accuracy metrics, then progressively enable auto-release with a conservative threshold.

##### API access and authorization scope
The agent requires write access to the Supplier Invoice API (to release blocks). SAP authorization setup for the service user must be carefully scoped to prevent unintended modifications beyond block status updates.

#### Recommended solution category

AI Agent

#### Intent fit
92%
