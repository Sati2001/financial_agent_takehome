# Architecture Document: AI-Native Financial Reporting System
**System Design for ERP Ingestion, Adjustment, and Statement Generation**

---

## 1. System Topology & Justification

### Topology Model: Orchestrator-Worker Pipeline with Deterministic Gates
The system uses an **Orchestrator-Worker Architecture with Deterministic Execution Gates**.


                   ┌─────────────────────────┐
                   │   Raw Inputs & Files    │
                   └────────────┬────────────┘
                                │
                                ▼
                   ┌─────────────────────────┐
                   │   Ingestion Engine      │
                   │ (Deterministic Parsing) │
                   └────────────┬────────────┘
                                │
                                ▼
                   ┌─────────────────────────┐
                   │   COA Mapper Agent      │
                   │ (Semantic Hybrid LLM)   │
                   └────────────┬────────────┘
                                │
                                ▼
                   ┌─────────────────────────┐
                   │    Adjustment Engine    │
                   │ (Deterministic Rules)   │
                   └────────────┬────────────┘
                                │
                                ▼
                   ┌─────────────────────────┐
                   │   Statement Generator   │
                   │ (Deterministic Engine)  │
                   └────────────┬────────────┘
                                │
                                ▼
                   ┌─────────────────────────┐
                   │   Verification Agent    │
                   │ (LLM Exception Engine)  │
                   └─────────────────────────┘


### Justification
* **Why not a Single Autonomous Prompt/Agent?** Passing raw trial balances directly to a single frontier LLM to produce statements results in non-deterministic arithmetic errors, hallucinated balances, and an inability to provide audit-grade cell traceability.
* **Why not a 12-Agent Swarm?** Multi-agent swarms with broad execution autonomy introduce race conditions, exponential latency, high API costs, and loop instability when validating strict mathematical invariants like $\sum \text{Debits} = \sum \text{Credits}$.
* **The Hybrid Choice**: Combines deterministic Python execution for math, FX conversions, graph traversals, and ledger validation with target LLM agents for non-deterministic tasks like ambiguous text parsing, semantic account mapping, and human-readable exception writing.

---

## 2. AI vs. Deterministic Code Boundary

Financial reporting mandates zero tolerance for mathematical error. The functional boundary is structured strictly around deterministic code assertions and generative AI reasoning:

| Sub-Problem | Engine Choice | Rationale & Mechanics |
| :--- | :--- | :--- |
| **Arithmetic & Aggregation** | **100% Deterministic (Pandas / Python)** | Summing trial balances, calculating net income, and aggregating totals across COA parent headers must never be delegated to an LLM. |
| **Double-Entry Validation** | **100% Deterministic Code** | Verifies $\sum \text{Debits} - \sum \text{Credits} == 0$ on all input data and journal entry adjustments. |
| **FX Revaluation Engine** | **100% Deterministic Code** | Multiplies base multi-currency rows by explicit rates pulled from `fx_rates.csv`[cite: 2]. |
| **Circular Entry Detection** | **100% Deterministic (Graph Analysis)** | Uses directed graph traversal (e.g., NetworkX DFS) to catch self-referencing accounts and cycle dependencies. |
| **Account & Semantic Mapping** | **Hybrid (Vector Embeddings + LLM)** | Resolves unstructured account descriptions (e.g., "SaaS Subscriptions") against target COA nodes using semantic search and structured JSON outputs. |
| **Exception Explanation** | **Generative LLM Reasoning** | Converts technical balance sheet errors and validation rejections into clear, plain-English explanations for accounting teams. |

---

## 3. Production Failure Modes & Resolution Engine

Production systems must handle data anomalies gracefully without crashing or polluting generated statements:

| Failure Mode / Data Defect | Detection Strategy | Automated Resolution / Mitigation Pipeline |
| :--- | :--- | :--- |
| **Unbalanced Adjustment (`JE-002`)**[cite: 1] | Assert $\sum \text{Debits} = \sum \text{Credits}$ ($28,500 \neq 25,000$, diff $= 3,500$)[cite: 1]. | Reject entry automatically[cite: 2]. Pass line details to the Verification Agent to write a human-readable rejection explanation, and log to the Human-in-the-Loop (HITL) review queue. |
| **Duplicate Account Code (`6310`, `1110`)** | Detect index frequency $> 1$ per account code in raw TB input. | Sum currency balances deterministically if metadata matches; if metadata conflicts, flag as a potential duplicate posting anomaly. |
| **Orphan Account (`9999`, `6315`)**[cite: 1] | Foreign key check fails against `chart_of_accounts.csv`[cite: 1, 2]. | Route account details through the COA Mapper Agent. If mapping confidence is $< 0.85$, post to an `Unassigned Suspense` node on the statement and alert the controller. |
| **Missing FX Rate (GBP Period-End)**[cite: 2] | Key lookup fails for currency + rate type combination in `fx_rates.csv`[cite: 2]. | Fall back to `period_average` rate[cite: 2]. Tag all impacted converted accounts with an `FX_Uncertainty` warning flag in the lineage manifest. |
| **Ambiguous Category (`1150`, `2170`)**[cite: 2] | COA node has `cf_category = "TBD"`[cite: 2]. | Infer default cash flow category based on account type (Assets $\rightarrow$ Operating/Investing), generate confidence score, and flag for user confirmation. |
| **Circular Intercompany (`JE-008`)**[cite: 1] | Line inspection reveals debit account equals credit account (`2170` $\rightarrow$ `2170`)[cite: 1]. | Isolate and quarantine entry to prevent balance inflation[cite: 2]. Notify user of self-referencing entry[cite: 1]. |

---

## 4. Self-Correction & Verification Loop

Before any financial statement is finalized, it passes through a multi-tier verification loop:
[ Financial Statements Generated ] ──► [ Deterministic Audit Rules ] ──► Pass ──► [ Output Final Statements ]
│
Fail
│
▼
[ LLM Exception Engine ]
│
▼
[ HITL Escalation Queue ]

1. **Pre-Output Assertions**:
   * **Balance Sheet Invariant Check**: Verify Total Assets $=$ Total Liabilities $+$ Total Equity.
   * **P&L to Equity Tie-out**: Verify Net Income from P&L flows directly into Retained Earnings on the Balance Sheet and SOCIE.
   * **Cash Flow Tie-Out**: Verify Ending Cash on Cash Flow Statement equals Cash & Cash Equivalents on the Balance Sheet.
2. **Failure Handling**:
   * If a deterministic rule fails, statement publishing is blocked.
   * The **LLM Verification Agent** inspects the raw ledger context, pinpoints the root cause (e.g., an unmapped orphan account or rejected adjustment), generates an exception report, and places the workflow in the HITL review queue.

---

## 5. Auditability & Cell Lineage Manifest

To ensure auditability, every single calculated cell across the four financial statements carries a complete **Lineage Manifest**:

```json
{
  "statement": "Balance Sheet",
  "line_item": "Cash and Cash Equivalents",
  "calculated_value_usd": 5543200.00,
  "reconciliation_status": "VERIFIED",
  "lineage": [
    {
      "source_file": "trial_balance.csv",
      "account_code": "1110",
      "account_name": "Cash and Cash Equivalents",
      "source_currency": "EUR",
      "source_amount": 825400.00,
      "fx_rate_type": "period_end",
      "fx_rate_applied": 1.095,
      "functional_usd_amount": 903813.00,
      "mapping_confidence": 1.00
    },
    {
      "source_file": "manual_adjustments.json",
      "entry_id": "JE-003",
      "description": "FX revaluation of EUR cash balance to period-end rate",
      "adjustment_usd": 11200.00,
      "impact": "Uplift"
    }
  ]
}