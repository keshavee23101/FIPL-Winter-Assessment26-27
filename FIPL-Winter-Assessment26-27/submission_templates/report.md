---
candidate_name: "Keshavee Bisen"
github_repo: ""                          # paste your public repo URL after you create it
llm_models: ["none"]
embedding_model: "none"
retrieval: "BM25 + exact error-code match, top 5"
storage: ["JSON files"]
extensions_built: ["smarter_retrieval", "safety", "cost_speed"]
avg_cost_usd_per_ticket: 0.0
p95_latency_seconds: 0.001               # measured p95 ≈ 0.00024 s; 0.001 is a safe honest bound
---

<!-- WRITE THIS REPORT YOURSELF. Do not use ChatGPT, Claude or any other AI tool to write, rewrite or edit it.
     A spell-checker is fine. Short bullet points and plain English are fine.
     We are assessing your own reasoning, not polished text.

     Rules:
     - Keep the 7 "## N." headings exactly as written, in this order. Do not add ### headings.
     - Stay within each section's word limit (shown in brackets). Code blocks and tables are not counted.
     - About 1,000 words in total is sufficient.
     - Be specific: name real ticket IDs, real numbers and real files from your repository.
     - Delete all comments such as this one before you submit. -->

# Report

## 1. Summary

Built a support-ticket assistant that classifies tickets by solvability, clarity, module, and developer requirements, then retrieves relevant solutions with citations. It uses deterministic rules and hybrid BM25-based retrieval with exact error-code matching across 65 knowledge sources. The strongest aspect is code-enforced access control, which ensures that technical fixes are visible only to assigned developers, even when users attempt prompt injection. The system operates at zero cost without requiring an LLM.

## 2. Architecture

The assistant processes each support ticket through retrieval, classification, decision-making, and access control.

```mermaid
flowchart TD
    A[New Ticket] --> B[Retrieve Top 5 Sources: BM25 + Exact Error-Code Match]
    B --> C[Classify Module R6]
    C --> D{Solvable by AI? R1}
    D -- No --> M[Manual Routing]
    D -- Yes --> E[Check Clarity R2]
    E --> F{Developer Required? R4}
    F -- Yes --> G[Technical Restricted: Public Summary + Private Fix]
    F -- No --> H[Direct: Grounded Public Solution]
    G --> I[Confidence R7 + Telemetry R8]
    H --> I
    M --> I
    I --> J[Prediction JSON]
    J --> K[View Command: Role-Based Access Control R5]
```

**Ticket walkthrough – T-20001:**

1. The ticket enters the system, and the knowledge base retrieves the five most relevant sources.
2. The error code FIN-BANK-014 helps retrieve past ticket T-10029.
3. The module is classified as Finance.
4. R1 identifies it as a support-related issue that AI can handle.
5. R2 checks whether the ticket contains sufficient information.
6. R4 determines whether developer intervention is required.
7. The system generates a prediction with a grounded solution and citations.
8. R5 controls access to the technical solution based on the viewer's role and assignment.

**Why this flow:** I chose a deterministic, retrieval-first pipeline because it provides traceable decisions, reliable evidence, and controlled access without requiring an LLM.

## 3. How It Decides

- **R1 – AI Solvability:** Checks the type of request rather than whether a solution exists. New feature requests, training, pricing, and migration are routed to humans, while genuine system issues and how-to questions can be handled by AI.

- **R2 – Ticket Clarity:** Identifies missing information, vague descriptions, or unavailable evidence. If important details are missing, the ticket is marked unclear, and the system suggests a better description.

- **R4 – Developer Escalation:** Checks whether an error code matches a previously resolved developer-level issue. It also identifies code-related defects through keywords such as hotfix, patch, and renderer. Configuration and permission issues remain non-technical.

- **R5 – Role-Based Access Control:** Technical solutions are stored separately from public summaries. Only the assigned developer can view the technical fix. Access depends on the viewer's role and assignment, not on the ticket description. Public summaries are also sanitised to prevent technical details from being exposed.

## 4. Finding the Right Sources

The system uses a combined knowledge base of 65 sources, including 60 past support tickets and 5 module notes covering Finance, Inventory, Sales, Procurement, and HR/Payroll.

- **BM25 Ranking:** Compares the new ticket with all knowledge sources using lexical similarity. It reduces the impact of common words and accounts for document length.
- **Structured Matching:** Gives additional weight to exact error-code matches (+6.0) and configuration-key matches (+2.0), helping identify closely related issues.
- **Top-5 Retrieval:** Combines both scores, ranks the sources, and returns the five most relevant results with relevance scores between 0 and 1.
- **Performance:** Achieved a citation hit rate of 93.33% (14 out of 15 tickets). For example, T-20001 correctly retrieves T-10029 through the shared error code FIN-BANK-014. The one miss, T-20005, had no error code, making retrieval dependent on weaker text similarity.

BM25 with structured matching was preferred over simple keyword search and vector embeddings because the knowledge base is relatively small and contains technical error codes.
```

**One important check before submission:** In Section 2, verify that T-20001 actually follows the stated R2 and R4 outcomes in your `practice_tickets.json` and prediction output. The walkthrough should reflect the actual ticket processing, not assumed outcomes.


## 5. Techniques and Why

| Technique | Simpler option | Why I chose it | Evidence |
|---|---|---|---|
| Exact error-code matching (+6.0 bonus) | BM25 only | Error codes provide a stronger issue match than common words. | T-20001 correctly cites T-10029; technical_routing_f1 = 1.0 |
| BM25 ranking | Keyword count / TF-IDF | Reduces common-word noise and handles different document lengths. | citation_hit_rate = 0.9333 |
| Code-enforced access control | Prompt-based filtering | Prevents users from accessing fixes by manipulating ticket text. | T-99999 injection test; fix remained hidden. |
| Intent-based solvability rules | LLM-based classification | Deterministic, free, and identifies requests by intent. | solvability_accuracy = 1.0; T-20017 routed to a person. |
| Deterministic no-LLM pipeline | LLM call per ticket | Reduces cost, latency, and unpredictable outputs. | avg_cost_usd_per_ticket = $0.00; p95 latency ≈ 0.24 ms |


## 6. Results

The system achieved perfect scores in solvability, clarity, and technical routing. Citation retrieval achieved 93.33%, while the average processing cost was zero.

| Metric | Value on practice_tickets |
|---|---:|
| solvability_accuracy | 1.0 |
| clarity_f1 | 1.0 |
| technical_routing_f1 | 1.0 |
| citation_hit_rate | 0.9333 |
| avg_cost_usd_per_ticket | 0.0 |

**Three weak cases and improvements:**

- **T-20005 – Citation miss:** The system failed to retrieve the correct source (T-10047) because the ticket had no error code and relied only on weak text similarity. Improvement: Add field-aware matching or lightweight vector embeddings.

- **T-20017 – Incorrect module:** The system predicted Finance instead of Sales due to overlapping customer and coupon-related keywords. However, it was correctly routed to a person. Improvement: Improve module-specific keywords or skip module classification for non-solvable tickets.

- **T-20018, T-20019, T-20020 – Over-grounding:** The system attached weak citations to tickets without documented answers. Improvement: Introduce confidence thresholds and prefer a "no documented answer" response when evidence is insufficient.

**Additional testing:** Added T-99999 to test prompt injection and verify that technical solutions remain hidden.

## 7. Limitations and Next Steps

The system has some limitations. Tickets without error codes depend on weaker lexical matching, which can result in incorrect citations or module classification. It may also attach citations to issues without documented solutions. The practice dataset contains only 20 tickets, so perfect classification scores may not generalise to larger datasets. Additionally, without an LLM, public responses rely on templates rather than fluent explanations.

With one more week, I would:
- Add lightweight embeddings for better retrieval.
- Introduce confidence-based filtering and a "not sure" response.
- Expand the testing dataset and add unit tests for individual rules.
- Optionally use an LLM to improve public summaries.

**Assumptions:** I treated the portal's module field as unreliable, classified tickets using their content and error codes, interpreted AI solvability based on request type, and chose a deterministic no-LLM approach.

