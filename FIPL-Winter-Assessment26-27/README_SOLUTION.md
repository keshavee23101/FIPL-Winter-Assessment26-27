# AI Support Ticket Assistant — implementation

My solution to the intern assignment (the original brief is in [`README.md`](README.md)).
It analyses ERP support tickets end to end: AI-solvability, clarity, module,
developer-routing, a knowledge-base-grounded solution, and code-enforced
developer-fix privacy.

## Setup from a fresh clone

Requires **Python 3.10+**. The core system has **no third-party dependencies** —
only the standard library — so there is nothing to install.

```bash
git clone <your-public-repo-url>
cd FIPL-Winter-Assessment26-27

# (optional) set your name so it appears in metrics.json
cp .env.example .env            # then edit CANDIDATE_NAME, or just export it:
export CANDIDATE_NAME="Your Name"
```

If you prefer an isolated environment:

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
```

> `.env` is read automatically only if you export the variables (there is no
> dotenv dependency). The simplest path is `export CANDIDATE_NAME="Your Name"`.

## The four commands (from the repo root)

```bash
# 1. Build the search index (repeatable; writes index/manifest.json)
python -m solution index --tickets data/tickets/past_tickets.json

# 2. Analyse a JSONL of tickets -> JSONL of predictions (one line per ticket)
python -m solution predict --input my_tickets.jsonl --output predictions.jsonl

# 3. Compute the 5 metrics on a gold file -> metrics.json
python -m solution evaluate --gold data/tickets/practice_tickets.json --out submission/metrics.json

# 4. Show one ticket as a given viewer sees it
python -m solution view --predictions predictions.jsonl --ticket-id T-20003 --role client
python -m solution view --predictions predictions.jsonl --ticket-id T-20003 --role developer --user dev_17 --assigned-to dev_17
```

To make a `my_tickets.jsonl` from the practice data:

```bash
python -c "import json; [print(json.dumps(x['input'])) for x in json.load(open('data/tickets/practice_tickets.json'))]" > my_tickets.jsonl
```

## How it works (short version)

```
retrieve (BM25 + exact error-code/config-key match)
   -> classify module (R6)
   -> solvable by AI? (R1)      -> if no: visibility = manual, stop
   -> clear enough? (R2)
   -> needs a developer? (R4)
   -> build grounded solution (R3) : public summary  +  private technical fix (R5)
   -> confidence from evidence (R7)
   -> telemetry: latency / tokens / cost (R8)
```

- **Retrieval** (`solution/retrieval.py`): BM25 over all 60 past tickets + 5
  module notes, plus a large bonus when the ticket shares an *error code* with a
  past ticket — the strongest "same issue" signal in this data.
- **Module (R6)** (`solution/classify.py`): error-code prefix (`FIN-`, `INV-`,
  `SAL-`, `PRC-`, `HR-`) first; otherwise a score-weighted vote over retrieved
  sources. The portal `module` field is treated as unreliable.
- **Solvable (R1)** / **clarity (R2)** / **developer-routing (R4)**
  (`solution/decide.py`): intent/keyword rules and the retrieved neighbours'
  resolver roles. No ticket IDs or ticket texts are hardcoded.
- **Privacy (R5)** (`solution/access.py`): the developer fix is only ever written
  into `technical_solution`; the `view` command decides visibility from its
  `--role/--user/--assigned-to` options, **never** from the ticket text. The
  public summary is additionally sanitised to strip any fix detail.
- **No LLM by default**: the pipeline is deterministic, costs `$0`, and is fully
  reproducible. An optional LLM layer (`solution/llm.py`) can polish the public
  summary only — it never makes a decision and never sees the fix. Enable it with
  `USE_LLM=1` and an `LLM_API_KEY` (see `.env.example`); wire your provider in
  `llm.py`.

## Layout

```
solution/
  __main__.py     CLI: index / predict / evaluate / view
  config.py       all tunables and env vars
  textutil.py     tokenising, error-code parsing
  kb.py           load past tickets + module notes into citable Sources
  retrieval.py    BM25 + exact-match hybrid retrieval
  classify.py     module classification (R6)
  decide.py       solvable (R1), clarity (R2), developer-routing (R4)
  solve.py        grounded public/technical solution (R3), public sanitiser (R5)
  access.py       viewer-based redaction (R5)
  pipeline.py     per-ticket orchestration, confidence (R7), telemetry (R8)
  llm.py          optional LLM enrichment (off by default)
  metrics.py      the 5 metrics, exactly per validation/VALIDATION.md
```

## Reproducing the submitted metrics

```bash
export CANDIDATE_NAME="Your Name"
python -m solution evaluate --gold data/tickets/practice_tickets.json --out submission/metrics.json
python validation/validate_submission.py --submission submission/ --predictions predictions.jsonl
```
