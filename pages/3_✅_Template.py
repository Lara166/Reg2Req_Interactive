"""Page 3 — Template / Checklist Extraction.

Systematically checks each of the 17 Main Characteristics (Pahl & Beitz)
against the regulation text. Runs one LLM call per batch of characteristics.
"""
import time
import logging

import streamlit as st
import yaml
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.models import (
    Requirement, RequirementType, MainCharacteristic, Priority, Status,
    LLMExtractionResponse, ExtractionResult,
)
from core.llm_client import create_client
from core.prompts import TEMPLATE_SYSTEM, TEMPLATE_USER, TUM_CATEGORIES
from core.data_loader import load_regulation_text, get_regulation_info, estimate_tokens

logger = logging.getLogger(__name__)

st.set_page_config(page_title="Template Extraction", page_icon="✅", layout="wide")

# ---------------------------------------------------------------------------
# Check product profile
# ---------------------------------------------------------------------------

if not st.session_state.get("product_profile"):
    st.warning("⚠️ Please set up your **Product Profile** first.")
    st.stop()

profile = st.session_state.product_profile

st.title("✅ Template / Checklist Extraction")
st.markdown(f"""
Systematically check each **Main Characteristic** against the regulation.
This ensures structured, complete coverage of all requirement categories.

**Product:** {profile['product_name']} | **Category:** {profile['category']}
""")
st.divider()

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

ALL_CHARACTERISTICS = [e.value for e in MainCharacteristic]

with st.sidebar:
    st.subheader("⚙️ Template Settings")
    provider = st.selectbox("LLM Provider", ["gemini", "openai"], index=0,
                           key="tmpl_provider")
    model_name = st.text_input(
        "Model",
        value="gemini-2.5-flash" if provider == "gemini" else "gpt-4.1-mini",
        key="tmpl_model",
    )
    max_response_tokens = st.slider("Max Response Tokens", 2048, 16384, 8192, 1024,
                                    key="tmpl_tokens")
    batch_mode = st.radio(
        "Processing Mode",
        ["All characteristics at once", "Batch (5 per call)", "One by one"],
        index=0,
        key="tmpl_batch",
    )

# ---------------------------------------------------------------------------
# Characteristic selection
# ---------------------------------------------------------------------------

st.subheader("📋 Checklist: Main Characteristics")
st.caption("Select which TUM MPD characteristics to check:")

# Use focus characteristics from profile as defaults
defaults = profile.get("focus_characteristics", ALL_CHARACTERISTICS[:5])

selected_chars = st.multiselect(
    "Characteristics to check",
    options=ALL_CHARACTERISTICS,
    default=[c for c in defaults if c in ALL_CHARACTERISTICS],
    label_visibility="collapsed",
)

if st.button("Select All", key="sel_all"):
    selected_chars = ALL_CHARACTERISTICS

# ---------------------------------------------------------------------------
# Regulation selection
# ---------------------------------------------------------------------------

st.divider()
st.subheader("📑 Regulations")

regs = profile.get("relevant_regulations", [])
if not regs:
    st.warning("No regulations in profile.")
    st.stop()

selected_regs = st.multiselect(
    "Regulations to process",
    options=regs,
    default=regs[:3],
    key="tmpl_regs",
)

# ---------------------------------------------------------------------------
# Helper: split characteristics into batches
# ---------------------------------------------------------------------------

def make_batches(chars: list[str], mode: str) -> list[list[str]]:
    if mode == "All characteristics at once":
        return [chars]
    elif mode == "Batch (5 per call)":
        return [chars[i:i+5] for i in range(0, len(chars), 5)]
    else:
        return [[c] for c in chars]

# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------

if st.button("🚀 Run Template Extraction", type="primary", use_container_width=True):
    if not selected_chars:
        st.error("Select at least one characteristic.")
        st.stop()
    if not selected_regs:
        st.error("Select at least one regulation.")
        st.stop()

    try:
        client = create_client(
            provider=provider, model=model_name,
            max_tokens=max_response_tokens,
        )
    except Exception as e:
        st.error(f"Failed to create LLM client: {e}")
        st.stop()

    batches = make_batches(selected_chars, batch_mode)
    total_work = len(selected_regs) * len(batches)
    results = []
    progress = st.progress(0, text="Starting template extraction...")
    step = 0

    for reg_name in selected_regs:
        text = load_regulation_text(reg_name)
        if not text:
            st.warning(f"⚠️ No text available for {reg_name}")
            step += len(batches)
            continue

        info = get_regulation_info(reg_name)
        all_reqs_for_reg = []
        total_duration = 0
        errors = []

        for batch in batches:
            step += 1
            progress.progress(
                step / total_work,
                text=f"{reg_name}: checking {', '.join(batch[:3])}{'...' if len(batch) > 3 else ''}",
            )

            # Format checklist
            checklist = "\n".join(f"- {c}" for c in batch)

            # Truncate text if needed for non-Gemini providers
            reg_text = text
            if provider == "openai" and estimate_tokens(text) > 100_000:
                # Truncate to ~100k tokens for OpenAI
                reg_text = text[:400_000]
                st.caption(f"⚠️ Truncated {reg_name} text for OpenAI context limit")

            user_prompt = TEMPLATE_USER.format(
                product_name=profile["product_name"],
                category=profile["category"],
                description=profile.get("description", ""),
                regulation_name=reg_name,
                checklist_categories=checklist,
                regulation_text=reg_text,
            )

            start_time = time.time()
            try:
                response = client.chat(
                    system_prompt=TEMPLATE_SYSTEM,
                    user_prompt=user_prompt,
                    response_schema=LLMExtractionResponse,
                    max_tokens=max_response_tokens,
                )
                duration = time.time() - start_time
                total_duration += duration

                raw_reqs = response.get("requirements", [])
                for raw in raw_reqs:
                    try:
                        req_type = RequirementType(raw.get("type", "R"))
                        char_val = raw.get("main_characteristic", "Regulations")
                        try:
                            main_char = MainCharacteristic(char_val)
                        except ValueError:
                            main_char = MainCharacteristic.REGULATIONS
                        try:
                            prio = Priority(raw.get("priority", 1))
                        except ValueError:
                            prio = Priority.SHALL
                        try:
                            status = Status(raw.get("status", "A"))
                        except ValueError:
                            status = Status.ACTIVE

                        idx = len(all_reqs_for_reg) + 1
                        req = Requirement(
                            id=f"{req_type.value}{idx}",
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
                        all_reqs_for_reg.append(req)
                    except Exception as parse_err:
                        logger.warning("Skipping: %s", parse_err)

            except Exception as e:
                total_duration += time.time() - start_time
                errors.append(str(e))
                st.error(f"❌ {reg_name} [{', '.join(batch[:2])}]: {e}")

        result = ExtractionResult(
            approach="template",
            model=model_name,
            regulation=reg_name,
            requirements=all_reqs_for_reg,
            duration_seconds=total_duration,
            token_count=estimate_tokens(text) if text else 0,
            error="; ".join(errors) if errors else None,
        )
        results.append(result)

    progress.progress(1.0, text="Done!")

    # Store in session state
    for r in results:
        st.session_state.extraction_results[f"template_{r.regulation}"] = r

    total_reqs = sum(len(r.requirements) for r in results)
    st.success(f"✅ Template extraction: {total_reqs} requirements from {len(results)} regulations.")

# ---------------------------------------------------------------------------
# Display results
# ---------------------------------------------------------------------------

st.divider()
st.subheader("📊 Results")

tmpl_results = {k: v for k, v in st.session_state.get("extraction_results", {}).items()
                 if k.startswith("template_")}

if not tmpl_results:
    st.info("No template results yet. Click **Run** above.")
else:
    for key, result in tmpl_results.items():
        with st.expander(
            f"**{result.regulation}** — {len(result.requirements)} requirements "
            f"({result.duration_seconds:.1f}s)",
            expanded=True,
        ):
            if result.error:
                st.warning(f"Note: {result.error}")

            if not result.requirements:
                st.warning("No requirements extracted.")
                continue

            # Group by main characteristic
            by_char = {}
            for req in result.requirements:
                c = req.main_characteristic.value
                by_char.setdefault(c, []).append(req)

            for char_name, char_reqs in sorted(by_char.items()):
                st.markdown(f"**{char_name}** ({len(char_reqs)})")
                rows = []
                for req in char_reqs:
                    rows.append({
                        "ID": req.id,
                        "Type": req.type.value,
                        "Description": req.description[:80] + "..." if len(req.description) > 80 else req.description,
                        "Variable": req.variable or "",
                        "min": req.min_value if req.min_value is not None else "",
                        "max": req.max_value if req.max_value is not None else "",
                        "Unit": req.unit or "",
                        "Source": req.source,
                    })
                st.dataframe(rows, use_container_width=True, hide_index=True)
