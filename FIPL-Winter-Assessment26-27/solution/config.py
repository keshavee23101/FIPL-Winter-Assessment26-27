"""Central configuration: module list, paths, model/telemetry settings.

Everything tunable lives here or in environment variables so that no behaviour
is hidden inside the logic modules. Values are read from the environment with
sensible defaults, so the system runs out of the box with no setup.
"""
from __future__ import annotations

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = REPO_ROOT / "data"
MODULES_DIR = DATA_DIR / "modules"
INDEX_DIR = REPO_ROOT / "index"
DEFAULT_PAST_TICKETS = DATA_DIR / "tickets" / "past_tickets.json"

# ---------------------------------------------------------------------------
# Domain constants
# ---------------------------------------------------------------------------
# The five real modules, plus "other" for anything that does not fit.
MODULES = ["finance", "inventory", "sales", "procurement", "hr_payroll"]
OTHER = "other"

# Error-code prefix -> module. Error codes are the most reliable module signal
# in the data (the portal-selected `module` field is often wrong or empty).
ERRCODE_PREFIX_MODULE = {
    "FIN": "finance",
    "INV": "inventory",
    "SAL": "sales",
    "PRC": "procurement",
    "HR": "hr_payroll",
    # SEC (security/permission) and SYS (platform) are cross-cutting -> no module.
}

MODULE_NOTE_IDS = {m: "MOD-" + m.upper() for m in MODULES}

# ---------------------------------------------------------------------------
# Model / telemetry
# ---------------------------------------------------------------------------
# The default pipeline uses no LLM: it is fully deterministic and costs $0.
# An optional LLM enrichment layer (solution/llm.py) activates only when a key
# is configured; see README. MODEL_NAME is recorded in telemetry either way.
USE_LLM = os.getenv("USE_LLM", "0") == "1"
MODEL_NAME = os.getenv("MODEL_NAME", "deterministic-rules-v1" if not USE_LLM else "unset")

# Per-token prices in USD (only used when an LLM is enabled). Defaults are 0 so
# a local or rule-based run reports a true cost of 0.
PRICE_INPUT_PER_1K = float(os.getenv("PRICE_INPUT_PER_1K", "0"))
PRICE_OUTPUT_PER_1K = float(os.getenv("PRICE_OUTPUT_PER_1K", "0"))

# Name written into metrics.json. Set CANDIDATE_NAME in your environment / .env.
CANDIDATE_NAME = os.getenv("CANDIDATE_NAME", "UNKNOWN - set CANDIDATE_NAME")

# ---------------------------------------------------------------------------
# Retrieval / decision thresholds (all explicit, all here)
# ---------------------------------------------------------------------------
TOP_K = int(os.getenv("TOP_K", "5"))          # sources considered per ticket
CITE_MIN_SCORE = 0.12                          # min relevance to cite a source
CITE_MAX = 4                                    # max citations emitted
SIMILAR_MIN_SCORE = 0.10                        # min score to list as "similar"
