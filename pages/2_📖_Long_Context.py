"""Page 2 — Long-Context Extraction.

Feeds the complete regulation text to Gemini 2.5 Flash (1M context)
in a single prompt and extracts requirements in TUM format.
"""
import json
import time
import logging

import streamlit as st
import yaml
from pathlib import Path

# Add project root to path for imports
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.models import (
    Requirement, RequirementType, MainCharacteristic, Priority, Status,
    LLMExtractionResponse, ExtractionResult,
)
from core.llm_client import GeminiClient, OpenAIClient, create_client
from core.prompts import LONG_CONTEXT_SYSTEM, LONG_CONTEXT_USER
from core.data_loader import load_regulation_text, get_regulation_info, estimate_tokens

logger = logging.getLogger(__name__)

st.set_page_config(page_title="Long-Context", page_icon="📖", layout="wide")

# ---------------------------------------------------------------------------
# Check product profile
# ---------------------------------------------------------------------------

if not st.session_state.get("product_profile"):
    st.warning("⚠️ Please set up your **Product Profile** first.")
    st.stop()

profile = st.session_state.product_profile

# ---------------------------------------------------------------------------
# Page header
# ---------------------------------------------------------------------------

st.title("📖 Long-Context Extraction")
st.markdown(f"""
Feed the **complete regulation text** to the LLM in a single prompt.
Using Gemini 2.5 Flash with 1M token context window.

**Product:** {profile['product_name']} | **Category:** {profile['category']}
""")
st.divider()

# ---------------------------------------------------------------------------
# Settings sidebar
# ---------------------------------------------------------------------------

with st.sidebar:
    st.subheader("⚙️ Long-Context Settings")
    provider = st.selectbox("LLM Provider", ["gemini", "openai"], index=0)
    model_name = st.text_input(
        "Model",
        value="gemini-2.5-flash" if provider == "gemini" else "gpt-4.1-mini",
    )
    max_response_tokens = st.slider("Max Response Tokens", 2048, 16384, 8192, 1024)
    temperature = st.slider("Temperature", 0.0, 1.0, 0.0, 0.05)

# ---------------------------------------------------------------------------
# Regulation selection
# ---------------------------------------------------------------------------

st.subheader("📑 Select Regulations to Process")

regs = profile.get("relevant_regulations", [])
if not regs:
    st.warning("No regulations selected in profile.")
    st.stop()

# Show regulation status
reg_data = {}
for reg_name in regs:
    text = load_regulation_text(reg_name)
    tokens = estimate_tokens(text) if text else 0
    reg_data[reg_name] = {
        "available": text is not None,
        "tokens": tokens,
        "text": text,
        "info": get_regulation_info(reg_name),
    }

# Display as table
col_h1, col_h2, col_h3, col_h4 = st.columns([3, 2, 1, 1])
col_h1.markdown("**Regulation**")
col_h2.markdown("**Full Name**")
col_h3.markdown("**Tokens**")
col_h4.markdown("**Status**")

selected_for_extraction = []
for reg_name, data in reg_data.items():
    col1, col2, col3, col4 = st.columns([3, 2, 1, 1])
    with col1:
        checked = st.checkbox(reg_name, value=data["available"], key=f"lc_{reg_name}")
    with col2:
        st.caption(data["info"].get("full_name", "")[:60])
    with col3:
        t = data["tokens"]
        color = "🟢" if t < 200_000 else "🟡" if t < 900_000 else "🔴"
        st.caption(f"{color} {t:,}")
    with col4:
        st.caption("✅ Ready" if data["available"] else "❌ Missing")
    if checked and data["available"]:
        selected_for_extraction.append(reg_name)

st.divider()

# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------

if st.button("🚀 Run Long-Context Extraction", type="primary", use_container_width=True):
    if not selected_for_extraction:
        st.error("Select at least one regulation with available text.")
        st.stop()

    # Initialize LLM client
    try:
        client = create_client(
            provider=provider,
            model=model_name,
            max_tokens=max_response_tokens,
            temperature=temperature,
        )
    except Exception as e:
        st.error(f"Failed to create LLM client: {e}")
        st.stop()

    results = []
    progress = st.progress(0, text="Starting extraction...")

    for i, reg_name in enumerate(selected_for_extraction):
        data = reg_data[reg_name]
        progress.progress(
            (i) / len(selected_for_extraction),
            text=f"Processing {reg_name} ({data['tokens']:,} tokens)...",
        )

        # Format user prompt
        user_prompt = LONG_CONTEXT_USER.format(
            product_name=profile["product_name"],
            category=profile["category"],
            description=profile.get("description", ""),
            target_market=profile.get("target_market", "EU"),
            lifecycle_focus=", ".join(profile.get("lifecycle_focus", [])),
            regulation_name=reg_name,
            regulation_full_name=data["info"].get("full_name", reg_name),
            regulation_text=data["text"],
        )

        # Call LLM
        start_time = time.time()
        try:
            response = client.chat(
                system_prompt=LONG_CONTEXT_SYSTEM,
                user_prompt=user_prompt,
                response_schema=LLMExtractionResponse,
                max_tokens=max_response_tokens,
            )
            duration = time.time() - start_time

            # Parse response into Requirement objects
            raw_reqs = response.get("requirements", [])
            requirements = []
            for j, raw in enumerate(raw_reqs, start=1):
                try:
                    # Map type string to enum
                    req_type = RequirementType(raw.get("type", "R"))
                    # Map characteristic
                    char_val = raw.get("main_characteristic", "Regulations")
                    try:
                        main_char = MainCharacteristic(char_val)
                    except ValueError:
                        main_char = MainCharacteristic.REGULATIONS
                    # Map priority
                    try:
                        prio = Priority(raw.get("priority", 1))
                    except ValueError:
                        prio = Priority.SHALL
                    # Map status
                    try:
                        status = Status(raw.get("status", "A"))
                    except ValueError:
                        status = Status.ACTIVE

                    req = Requirement(
                        id=f"{req_type.value}{j}",
                        type=req_type,
                        description=raw.get("description", ""),
                        main_characteristic=main_char,
                        variable=raw.get("variable"),
                        min_value=raw.get("min_value"),
                        nominal_value=raw.get("nominal_value"),
                        max_value=raw.get("max_value"),
                        unit=raw.get("unit"),
                        violation_consequence=raw.get("violation_consequence"),
                        source=f"{reg_name} {raw.get('source', '')}",
                        priority=prio,
                        status=status,
                        deadline=raw.get("deadline"),
                    )
                    requirements.append(req)
                except Exception as parse_err:
                    logger.warning("Skipping requirement %d: %s", j, parse_err)

            result = ExtractionResult(
                approach="long_context",
                model=model_name,
                regulation=reg_name,
                requirements=requirements,
                duration_seconds=duration,
                token_count=data["tokens"],
            )
            results.append(result)

        except Exception as e:
            duration = time.time() - start_time
            result = ExtractionResult(
                approach="long_context",
                model=model_name,
                regulation=reg_name,
                requirements=[],
                duration_seconds=duration,
                error=str(e),
            )
            results.append(result)
            st.error(f"❌ {reg_name}: {e}")

    progress.progress(1.0, text="Done!")

    # Store results in session state
    for r in results:
        key = f"long_context_{r.regulation}"
        st.session_state.extraction_results[key] = r

    st.success(f"✅ Extracted {sum(len(r.requirements) for r in results)} requirements from {len(results)} regulations.")

# ---------------------------------------------------------------------------
# Display results
# ---------------------------------------------------------------------------

st.divider()
st.subheader("📊 Results")

lc_results = {k: v for k, v in st.session_state.get("extraction_results", {}).items()
               if k.startswith("long_context_")}

if not lc_results:
    st.info("No long-context results yet. Click **Run** above.")
else:
    for key, result in lc_results.items():
        with st.expander(
            f"**{result.regulation}** — {len(result.requirements)} requirements "
            f"({result.duration_seconds:.1f}s)",
            expanded=True,
        ):
            if result.error:
                st.error(f"Error: {result.error}")
                continue

            if not result.requirements:
                st.warning("No requirements extracted.")
                continue

            # Convert to display dataframe
            rows = []
            for req in result.requirements:
                rows.append({
                    "ID": req.id,
                    "Type": req.type.value,
                    "Description": req.description[:100] + "..." if len(req.description) > 100 else req.description,
                    "Category": req.main_characteristic.value,
                    "Variable": req.variable or "",
                    "min": req.min_value if req.min_value is not None else "",
                    "max": req.max_value if req.max_value is not None else "",
                    "Unit": req.unit or "",
                    "Source": req.source,
                    "Priority": req.priority.value,
                })

            st.dataframe(rows, use_container_width=True, hide_index=True)

            # Stats
            col_s1, col_s2, col_s3, col_s4 = st.columns(4)
            col_s1.metric("Total", len(result.requirements))
            types = {}
            for r in result.requirements:
                t = r.type.value
                types[t] = types.get(t, 0) + 1
            col_s2.metric("R (Requirements)", types.get("R", 0))
            col_s3.metric("BC (Boundaries)", types.get("BC", 0))
            col_s4.metric("O (Objectives)", types.get("O", 0))
