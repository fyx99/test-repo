# Product Requirements Document (PRD)

**Title:** Automated Invoice Block Resolution Agent  
**Date:** 2026-04-30  
**Owner:** Danfoss – Accounts Payable Transformation  
**Solution Category:** AI Agent

---

## Product Purpose & Value Proposition

**Elevator Pitch:**  
Every blocked invoice today costs Danfoss 10–15 minutes of skilled AP labor. This agent eliminates that waste by autonomously investigating each block against SAP S/4HANA data — and either releasing the invoice immediately or handing the AP clerk a pre-filled recommendation, not a blank slate.

**Business Need:**  
Danfoss processes thousands of supplier invoices daily across multiple company codes. A material portion are blocked by the automated three-way matching engine due to quantity deviations (invoiced quantity vs. goods-receipt-confirmed quantity) or price discrepancies (invoiced price vs. PO condition / purchasing info record). Resolving each blocked invoice currently requires an AP clerk to manually navigate across several SAP transactions — MIRO/MIR4, ME23N, MB51/MIGO, and MEI1/ME18 — pulling procurement and finance data that exists in SAP but is never surfaced together. This is repetitive, deep-SAP-knowledge-dependent work with no decision support.

**Expected Value:**  
- Reduction in average handling time per blocked invoice from ~12 minutes to near-zero for auto-released cases and ~3 minutes for escalated cases (clerk reviews a structured summary instead of performing raw data retrieval)
- Faster invoice clearance cycles, reducing risk of late-payment penalties and improving supplier relationships
- Consistent, documented audit trail for every block resolution decision

**Product Objectives (Prioritized):**
1. Automate data retrieval and variance analysis for 100% of newly blocked invoices in real time
2. Achieve autonomous release for high-confidence cases without human intervention
3. Deliver structured, actionable escalation summaries to AP clerks for all remaining cases
4. Maintain a full audit trail of agent reasoning and actions for every invoice investigated

---

## User Profiles & Personas

### Primary Persona: Maria — AP Clerk

Maria is a 34-year-old Accounts Payable specialist at Danfoss, responsible for resolving blocked invoices across two company codes. She processes 60–80 blocked invoices per week, spending the bulk of her day switching between SAP transactions to compare PO quantities, check GRs, pull pricing conditions, and manually calculate variances. She is proficient in SAP MIRO and MM workflows but finds the process exhausting and error-prone, especially under month-end pressure. Her success metric is clearing the blocked invoice backlog before payment run deadlines. She does not want to be replaced by the agent — she wants it to handle the routine cases so she can focus on complex disputes and supplier negotiations.

### Secondary Persona: Lars — AP Manager / Controller

Lars is a 45-year-old AP Controller who oversees the invoice-to-pay process for Danfoss. He is responsible for ensuring invoices are paid on time, disputes are properly documented, and audit requirements are met. He does not process invoices himself but monitors backlog size, escalation rates, and exception trends. He needs confidence that the agent's autonomous decisions are defensible — every auto-release must be traceable, and the escalation queue must contain only genuinely ambiguous cases, not routine ones that the system failed to resolve.

### Other User Types

- **Purchasing / Procurement Manager**: Indirect stakeholder. Benefits from feedback loop identifying recurring PO data quality issues that drive blocks.
- **SAP Basis / Integration Administrator**: Responsible for managing the agent's service user credentials and API authorization scope in S/4HANA.

---

## Goals and Non-Goals

### Goals (In Scope)

- Real-time detection and investigation of newly blocked invoices in SAP S/4HANA
- Autonomous retrieval of all relevant SAP data: invoice line items, referenced PO, goods receipt confirmations, pricing condition records, and purchasing info records
- Computed variance analysis: quantity delta (invoiced vs. GR-confirmed), price delta (invoiced price vs. PO/info record price)
- Confidence-gated decision: autonomous release for high-confidence cases; structured escalation to AP clerk for ambiguous cases
- Write-back to SAP S/4HANA to release invoice blocks (via Supplier Invoice OData API)
- Structured escalation payload (root cause, variance amounts, recommended action, confidence score) delivered to the responsible AP clerk
- Full audit trail of agent steps, data retrieved, calculations performed, and decisions taken

### Non-Goals (Out of Scope)

- Processing invoices that are not blocked (free invoices and invoices in normal workflow are out of scope)
- Resolving payment disputes originating outside of three-way matching (e.g., quality disputes, contract disagreements)
- Creating or modifying purchase orders or goods receipt documents
- Replacing the AP clerk for invoices escalated by the agent — human decision is final on escalated cases
- Building a UI for the AP clerk — escalation delivery mechanism (email, SAP workflow, notification) is a configuration decision, not a new application

---

## Requirements

### Must-Have Requirements

**R1: Real-Time Trigger on Invoice Block**
- **Problem to Solve**: AP clerks discover blocked invoices only when they manually check the blocked invoice worklist, introducing processing delays.
- **User Story**: As an AP system, I need the agent to be triggered immediately when an invoice is blocked in SAP S/4HANA so that investigation begins without human intervention or delay.
- **Acceptance Criteria**:
  - Given a supplier invoice is blocked by the three-way matching engine, when the block event is emitted, then the agent begins investigation within seconds.
- **Maps to Objective**: #1 — automate data retrieval for 100% of newly blocked invoices
- **Priority Rank**: 1

**R2: Autonomous SAP Data Retrieval**
- **Problem to Solve**: AP clerks spend the majority of their investigation time navigating multiple SAP transactions to gather data that is queryable via APIs.
- **User Story**: As the agent, I need to retrieve all data required for variance analysis from SAP S/4HANA without human assistance so that no clerk time is consumed on data gathering.
- **Acceptance Criteria**:
  - Given a blocked invoice ID, the agent retrieves: invoice header and all line items, referenced PO with conditions and tolerances, all goods receipt documents for the PO, active pricing condition records for the material/vendor/purchasing org, and purchasing info record with historical price.
  - All retrieval completes successfully or the agent logs the specific failure and escalates.
- **Maps to Objective**: #1
- **Priority Rank**: 2

**R3: Variance Analysis and Root Cause Classification**
- **Problem to Solve**: Determining whether a block is due to a quantity deviation, a price deviation, or both requires manual comparison across multiple documents.
- **User Story**: As the agent, I need to calculate the exact quantity and price deltas and classify the block root cause so that the decision logic has a structured, evidence-based input.
- **Acceptance Criteria**:
  - Given retrieved SAP data, the agent computes: invoiced quantity vs. GR-confirmed quantity (per line), invoiced unit price vs. PO price and info record price (per line), and variance percentage for each.
  - Root cause is classified as: quantity deviation, price deviation, combined, or inconclusive.
- **Maps to Objective**: #1, #2
- **Priority Rank**: 3

**R4: Confidence-Gated Autonomous Release**
- **Problem to Solve**: Auto-releasing all invoices regardless of variance size would introduce financial risk; requiring human review of every case defeats the purpose.
- **User Story**: As the agent, I need to apply a confidence model to determine whether an invoice is safe to release autonomously or must be escalated so that routine safe cases are cleared without human involvement and ambiguous cases receive proper oversight.
- **Acceptance Criteria**:
  - Given a completed variance analysis, if the deviation is within configured tolerance and root cause is unambiguous, the agent releases the block autonomously and logs the decision.
  - If the deviation exceeds tolerance, root cause is inconclusive, or invoice value exceeds a configured threshold, the agent escalates without releasing.
  - Confidence threshold and tolerance parameters are configurable without code changes.
- **Maps to Objective**: #2, #3
- **Priority Rank**: 4

**R5: Autonomous Invoice Block Release in SAP**
- **Problem to Solve**: Even when a clerk decides to release an invoice, they must perform an additional SAP transaction — this manual step remains even in a recommendation-only scenario.
- **User Story**: As the agent, I need to update the invoice block status in SAP S/4HANA for high-confidence cases so that the payment run can include the invoice without any human SAP interaction.
- **Acceptance Criteria**:
  - Given a high-confidence release decision, the agent calls the Supplier Invoice OData API to clear the payment block on the invoice.
  - On success, the agent logs the release action with timestamp and decision evidence.
  - On API failure, the agent logs the error and escalates to the AP clerk.
- **Maps to Objective**: #2
- **Priority Rank**: 5

**R6: Structured Escalation to AP Clerk**
- **Problem to Solve**: When clerks receive escalated invoices, they receive no context — they must start the investigation from scratch.
- **User Story**: As an AP clerk, I need to receive a structured summary of the agent's findings when an invoice cannot be auto-released so that I can make a decision in minutes rather than re-doing the full investigation.
- **Acceptance Criteria**:
  - Given an escalation decision, the agent produces a structured payload containing: invoice number, vendor, amount, block reason, quantity delta per line, price delta per line, root cause classification, confidence score, and a clear recommendation (release / keep block).
  - The payload is delivered to the responsible AP clerk via the configured notification channel.
- **Maps to Objective**: #3
- **Priority Rank**: 6

**R7: Audit Trail for All Decisions**
- **Problem to Solve**: Autonomous financial decisions without audit trails create compliance and dispute resolution risk.
- **User Story**: As an AP Controller, I need a complete record of every agent decision — data retrieved, calculations performed, confidence score, and action taken — so that any release decision can be defended in an audit or supplier dispute.
- **Acceptance Criteria**:
  - For every invoice investigated, the agent logs all retrieved data references, computed variances, root cause classification, confidence score, and final action (release or escalate) with timestamps.
  - Logs are retained and queryable for at least 90 days.
- **Maps to Objective**: #4
- **Priority Rank**: 7

---

## Solution Architecture

**Architecture Overview:**  
A Python-based AI agent deployed on SAP App Foundation. The agent is invoked by an event trigger (SAP S/4HANA invoice block event) and executes a multi-step investigation loop using a set of SAP OData API tools. It applies LLM-assisted reasoning to classify root cause and make the release/escalate decision. All tool calls are instrumented with OpenTelemetry for observability.

**Key Components:**

- **Agent Runtime**: SAP App Foundation (Python, A2A protocol)
- **LLM**: SAP Generative AI Hub (GPT-4o or equivalent) for reasoning and root cause classification
- **SAP S/4HANA Cloud**: System of record — source of all procurement and AP data; target for write-back (block release)
- **Event Bridge**: SAP BTP Event Mesh or equivalent — delivers invoice block events to the agent trigger endpoint
- **Notification Channel**: Email / SAP workflow task / BTP notification service — delivers escalation summaries to AP clerks

**Integration Points:**

- SAP S/4HANA → Agent: Invoice block event (event-driven trigger)
- Agent → SAP S/4HANA: Read — Supplier Invoice OData API (`API_SUPPLIERINVOICE_PROCESS_SRV`)
- Agent → SAP S/4HANA: Read — Purchase Order OData API (`CE_PURCHASEORDER_0001`)
- Agent → SAP S/4HANA: Read — Goods Receipt Confirmations OData API (`SSPOPENITMGOODSRECEIPT_0001`)
- Agent → SAP S/4HANA: Read — Condition Record for Pricing in Purchasing OData API (`API_PURGPRCGCONDITIONRECORD_SRV`)
- Agent → SAP S/4HANA: Read — Purchasing Info Record OData API (`API_INFORECORD_PROCESS_SRV`)
- Agent → SAP S/4HANA: Write — Supplier Invoice OData API (block status update, high-confidence cases only)
- Agent → Notification service: Push escalation summary to AP clerk

**Deployment Environments:**

- Dev/QA: Connected to SAP S/4HANA sandbox; auto-release disabled; all decisions logged as dry-run
- Production: Full auto-release enabled with configurable confidence threshold and value cap

### Agent Extensibility & Instrumentation

**Agent Extensibility:**  
The agent is designed with extension points to allow Danfoss to tune behavior without modifying core agent code:
- Confidence threshold and deviation tolerance parameters are externalized as configuration
- The reasoning prompt (root cause classification instructions) is injectable as an extension instruction
- Additional tools (e.g., supplier scorecard lookup, contract terms retrieval) can be registered as extension tools without redeploying the base agent

**Business Step Instrumentation:**  
All five key milestones (see Milestones section) are instrumented with structured OpenTelemetry log statements following the pattern `[MILESTONE_ID].[achieved|missed]: [description]`. This enables real-time monitoring of agent throughput, step failure rates, and decision distribution (auto-release vs. escalation) in production.

### Automation & Agent Behaviour

**Automation Level:** Autonomous agent with human-in-the-loop escalation path

**Actions the system performs without human approval:**
- Query all SAP data objects (invoice, PO, GR, pricing conditions, info record)
- Compute quantity and price variances per invoice line
- Classify root cause of block
- Release invoice block in SAP S/4HANA (high-confidence cases only, within configured thresholds)

**Actions that require human review or approval:**
- Any invoice where deviation exceeds configured tolerance
- Any invoice where root cause classification is inconclusive
- Any invoice with a total amount exceeding a configured value threshold
- Any case where the SAP write-back API call fails

**Model or engine used:** GPT-4o via SAP Generative AI Hub

**Knowledge & data sources accessed:**
- SAP S/4HANA Cloud: Supplier Invoice, Purchase Order, Goods Receipts, Pricing Conditions, Purchasing Info Records (read)
- SAP S/4HANA Cloud: Supplier Invoice block status (write, gated by confidence model)

**Tools or connectors invoked:**
- `get_blocked_invoice` — Read invoice header and line items, block reason, PO reference (read-only)
- `get_purchase_order` — Read PO items, quantities, pricing conditions, tolerance keys (read-only)
- `get_goods_receipts` — Read GR-confirmed quantities per PO line (read-only)
- `get_pricing_conditions` — Read active pricing condition records for material/vendor/purchasing org (read-only)
- `get_info_record` — Read purchasing info record with historical price and validity (read-only)
- `release_invoice_block` — Update invoice payment block status in SAP (**write** — high-risk, confidence-gated)
- `escalate_to_clerk` — Send structured escalation payload to AP clerk notification channel (write)

**Guardrails & fail-safes:**
- `release_invoice_block` is never called unless confidence score exceeds configured threshold AND invoice value is below configured cap
- If any read tool fails, the agent does not attempt a release decision — it logs the failure and escalates
- If `release_invoice_block` returns an error, the agent escalates to the AP clerk rather than retrying silently
- All agent decisions are logged before any write action is executed
- The agent never modifies PO data, GR documents, or supplier master records

---

## Milestones

### M1: Invoice Block Detected

- **Description**: The agent has received and acknowledged the invoice block event and identified the blocked invoice in SAP.
- **Achieved when**: The agent successfully retrieves the blocked invoice header and confirms a payment block is present.
- **Log on achievement**: `M1.achieved: Invoice block detected for invoice {invoice_id}, vendor {vendor_id}, company code {company_code}`
- **Log on miss**: `M1.missed: Failed to retrieve or confirm block status for invoice {invoice_id} — escalating`

### M2: SAP Data Gathered

- **Description**: The agent has successfully retrieved all required SAP data objects: invoice line items, PO details, goods receipt confirmations, pricing condition records, and purchasing info record.
- **Achieved when**: All five data retrieval tool calls return successfully with non-empty results.
- **Log on achievement**: `M2.achieved: All SAP data retrieved for invoice {invoice_id} — PO {po_number}, {gr_count} GR lines, {condition_count} pricing conditions`
- **Log on miss**: `M2.missed: Incomplete SAP data for invoice {invoice_id} — missing: {missing_data_objects} — escalating without analysis`

### M3: Variance Analysis Completed

- **Description**: The agent has computed quantity and price deltas for all invoice lines and classified the root cause of the block.
- **Achieved when**: Variance calculations are complete for all lines and root cause is classified as one of: quantity deviation, price deviation, combined, or inconclusive.
- **Log on achievement**: `M3.achieved: Variance analysis complete for invoice {invoice_id} — root cause: {root_cause}, max quantity delta: {qty_delta_pct}%, max price delta: {price_delta_pct}%`
- **Log on miss**: `M3.missed: Variance analysis could not be completed for invoice {invoice_id} — escalating`

### M4: Decision Reached

- **Description**: The agent has applied the confidence model and determined whether to auto-release or escalate.
- **Achieved when**: A decision (release or escalate) has been computed with a confidence score.
- **Log on achievement**: `M4.achieved: Decision reached for invoice {invoice_id} — action: {release|escalate}, confidence: {confidence_score}`
- **Log on miss**: `M4.missed: Decision model returned no result for invoice {invoice_id} — defaulting to escalation`

### M5: Action Executed

- **Description**: The agent has either released the invoice block in SAP or delivered the escalation summary to the AP clerk.
- **Achieved when**: The release API call succeeds OR the escalation notification is confirmed as delivered.
- **Log on achievement**: `M5.achieved: Action executed for invoice {invoice_id} — {released in SAP|escalated to clerk {clerk_id}}`
- **Log on miss**: `M5.missed: Action execution failed for invoice {invoice_id} — {release API error|notification delivery failure} — manual intervention required`

---

## Risks, Assumptions, and Dependencies

### Risks

- **Incorrect auto-release**: Miscalibrated confidence thresholds may cause the agent to release invoices with legitimate blocks. Mitigation: deploy initially in recommendation-only mode; enable auto-release progressively after measuring accuracy.
- **API write-scope exposure**: The service user for `release_invoice_block` must have narrowly scoped SAP authorization. Over-privileged credentials create risk of unintended modifications.
- **Event delivery reliability**: If the SAP block event is not reliably published (e.g., during S/4HANA maintenance), the agent will not be triggered. A scheduled sweep of the blocked invoice worklist should serve as a fallback.

### Assumptions (Validate These)

- SAP S/4HANA Cloud is the system of record for all invoice, PO, GR, and pricing data at Danfoss.
- SAP BTP Event Mesh (or equivalent) is available to relay S/4HANA invoice block events to the agent trigger endpoint.
- The five standard OData APIs are accessible from BTP with the required read + write authorizations.
- Tolerance key configurations in SAP (MM tolerances for three-way matching) are available and current — the agent can read these from the PO to inform confidence thresholds.

### Dependencies

- SAP S/4HANA Cloud OData API connectivity from SAP BTP (principal propagation or service user setup)
- SAP Generative AI Hub access for LLM reasoning
- Event infrastructure (SAP BTP Event Mesh or SAP S/4HANA event publishing) for real-time trigger
- Notification delivery channel configured for AP clerk escalations

---

## Appendix

### Glossary

- **Three-way matching**: The SAP process that compares quantities and prices across purchase order, goods receipt, and supplier invoice to validate an invoice before payment.
- **Block reason**: SAP payment block code set automatically when three-way matching detects a variance exceeding configured tolerances.
- **Purchasing info record**: SAP master data object that stores the agreed price and conditions between a vendor and a purchasing organization for a specific material.
- **Confidence threshold**: A configurable score above which the agent acts autonomously; below it, the agent escalates.

### References

- SAP Supplier Invoice OData API: `API_SUPPLIERINVOICE_PROCESS_SRV`
- SAP Purchase Order OData API: `CE_PURCHASEORDER_0001`
- SAP Goods Receipt Confirmations OData API: `SSPOPENITMGOODSRECEIPT_0001`
- SAP Condition Record for Pricing in Purchasing OData API: `API_PURGPRCGCONDITIONRECORD_SRV`
- SAP Purchasing Info Record OData API: `API_INFORECORD_PROCESS_SRV`
- SAP App Foundation Agent Runtime documentation
- SAP Generative AI Hub — GPT-4o model card
