"""Quick example: Extract requirements from BattG using Gemini Long-Context.

Run:  .venv\Scripts\python.exe example_run.py
"""
import sys, time, json
from pathlib import Path

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).parent))

from core.data_loader import load_regulation_text, estimate_tokens, get_regulation_info
from core.llm_client import create_client
from core.prompts import LONG_CONTEXT_SYSTEM, LONG_CONTEXT_USER
from core.models import LLMExtractionResponse

# ── Configuration ──────────────────────────────────────────────
REGULATION = "elektrog"        # German ElektroG — ~30k tokens
PRODUCT_NAME = "Smart Smoke Detector"
CATEGORY = "electronics"
DESCRIPTION = "IoT-connected smoke detector with lithium battery, WiFi module, and plastic housing for residential use."
TARGET_MARKET = "EU + DE"
LIFECYCLE = "design, production, use, recycling"
PROVIDER = "gemini"            # or "openai"
MAX_TOKENS = 65536             # High budget — Gemini 2.5 Flash uses thinking tokens

# ── Load regulation text ───────────────────────────────────────
print(f"\n{'='*60}")
print(f"Reg2Req Interactive — Example Run")
print(f"{'='*60}")

text = load_regulation_text(REGULATION)
if not text:
    print(f"❌ Regulation text not found for '{REGULATION}'")
    sys.exit(1)

tokens = estimate_tokens(text)
info = get_regulation_info(REGULATION)
print(f"Regulation: {REGULATION} — {info.get('full_name', REGULATION)}")
print(f"Text size:  {len(text):,} chars / ~{tokens:,} tokens")
print(f"Product:    {PRODUCT_NAME} ({CATEGORY})")
print(f"Provider:   {PROVIDER}")

# ── Create LLM client ─────────────────────────────────────────
print(f"\n→ Creating {PROVIDER} client...")
client = create_client(PROVIDER, max_tokens=MAX_TOKENS)

# ── Build prompt ───────────────────────────────────────────────
user_prompt = LONG_CONTEXT_USER.format(
    product_name=PRODUCT_NAME,
    category=CATEGORY,
    description=DESCRIPTION,
    target_market=TARGET_MARKET,
    lifecycle_focus=LIFECYCLE,
    regulation_name=REGULATION,
    regulation_full_name=info.get("full_name", REGULATION),
    regulation_text=text,
)
print(f"→ Prompt ready ({estimate_tokens(user_prompt):,} tokens)")

# ── Call LLM ───────────────────────────────────────────────────
print(f"→ Calling {PROVIDER}...")
start = time.time()

response = client.chat(
    system_prompt=LONG_CONTEXT_SYSTEM,
    user_prompt=user_prompt,
    response_schema=LLMExtractionResponse,
    max_tokens=MAX_TOKENS,
)

duration = time.time() - start
print(f"→ Response received in {duration:.1f}s")

# ── Display results ────────────────────────────────────────────
reqs = response.get("requirements", [])
print(f"\n{'='*60}")
print(f"📋 {len(reqs)} Requirements Extracted")
print(f"{'='*60}\n")

for i, req in enumerate(reqs, 1):
    typ = req.get("type", "?")
    desc = req.get("description", "")
    cat = req.get("main_characteristic", "")
    var = req.get("variable", "")
    min_v = req.get("min_value", "")
    max_v = req.get("max_value", "")
    unit = req.get("unit", "")
    src = req.get("source", "")
    prio = req.get("priority", "")

    # Format value range
    val_str = ""
    if min_v or max_v:
        val_str = f"  [{min_v or '—'} .. {max_v or '—'}] {unit or ''}"
    elif var:
        val_str = f"  ({var})"

    print(f"  {typ}{i:>3}  [{cat:<14}] {desc[:80]}")
    if val_str:
        print(f"        {val_str}")
    print(f"        Source: {src} | Priority: {prio}")
    print()

# ── Summary ────────────────────────────────────────────────────
type_counts = {}
cat_counts = {}
for r in reqs:
    t = r.get("type", "?")
    c = r.get("main_characteristic", "?")
    type_counts[t] = type_counts.get(t, 0) + 1
    cat_counts[c] = cat_counts.get(c, 0) + 1

print(f"{'='*60}")
print(f"Summary:")
print(f"  Types:      {dict(sorted(type_counts.items()))}")
print(f"  Categories: {dict(sorted(cat_counts.items()))}")
print(f"  Duration:   {duration:.1f}s")
print(f"  Provider:   {PROVIDER} ({client.model})")
print(f"{'='*60}")
