"""Page 5 — Comparison Dashboard.

Side-by-side comparison of Long-Context, Template, and RAG approaches.
Includes metrics, overlap analysis, and Excel export.
"""
import time
import io
import logging
from datetime import datetime
from pathlib import Path

import streamlit as st

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.models import ExtractionResult, Requirement
from core.export import export_requirements_excel

logger = logging.getLogger(__name__)

st.set_page_config(page_title="Comparison", page_icon="📊", layout="wide")

# ---------------------------------------------------------------------------
# Check
# ---------------------------------------------------------------------------

if not st.session_state.get("product_profile"):
    st.warning("⚠️ Please set up your **Product Profile** first.")
    st.stop()

profile = st.session_state.product_profile
all_results = st.session_state.get("extraction_results", {})

st.title("📊 Comparison Dashboard")
st.markdown(f"""
Compare extraction approaches side-by-side for **{profile['product_name']}**.
""")
st.divider()

# ---------------------------------------------------------------------------
# Collect results by approach
# ---------------------------------------------------------------------------

def group_by_approach(results: dict) -> dict[str, list[ExtractionResult]]:
    groups = {"long_context": [], "template": [], "rag": []}
    for key, result in results.items():
        if key.startswith("long_context_"):
            groups["long_context"].append(result)
        elif key.startswith("template_"):
            groups["template"].append(result)
        elif key.startswith("rag_"):
            groups["rag"].append(result)
    return groups

groups = group_by_approach(all_results)

if not any(groups.values()):
    st.info("No extraction results yet. Run at least one approach first.")
    st.stop()

# ---------------------------------------------------------------------------
# Overview metrics
# ---------------------------------------------------------------------------

st.subheader("📈 Overview")

col1, col2, col3 = st.columns(3)

approach_info = [
    ("📖 Long-Context", "long_context", col1),
    ("✅ Template", "template", col2),
    ("🔍 RAG", "rag", col3),
]

for label, key, col in approach_info:
    with col:
        results_list = groups.get(key, [])
        if results_list:
            total_reqs = sum(len(r.requirements) for r in results_list)
            total_time = sum(r.duration_seconds for r in results_list)
            total_tokens = sum(r.token_count or 0 for r in results_list)
            n_regs = len(results_list)
            n_errors = sum(1 for r in results_list if r.error)

            st.markdown(f"### {label}")
            st.metric("Requirements", total_reqs)
            st.metric("Duration", f"{total_time:.1f}s")
            st.metric("Regulations", f"{n_regs}" + (f" ({n_errors} errors)" if n_errors else ""))
            st.metric("Input Tokens", f"{total_tokens:,}")
        else:
            st.markdown(f"### {label}")
            st.caption("Not run yet")

# ---------------------------------------------------------------------------
# Per-regulation comparison
# ---------------------------------------------------------------------------

st.divider()
st.subheader("📋 Per-Regulation Comparison")

# Find all regulations that have at least one result
all_reg_names = set()
for results_list in groups.values():
    for r in results_list:
        all_reg_names.add(r.regulation)

if all_reg_names:
    # Comparison table
    rows = []
    for reg in sorted(all_reg_names):
        row = {"Regulation": reg}
        for approach in ["long_context", "template", "rag"]:
            match = [r for r in groups.get(approach, []) if r.regulation == reg]
            if match:
                r = match[0]
                row[f"{approach}_count"] = len(r.requirements)
                row[f"{approach}_time"] = f"{r.duration_seconds:.1f}s"
                row[f"{approach}_error"] = "❌" if r.error else "✅"
            else:
                row[f"{approach}_count"] = "—"
                row[f"{approach}_time"] = "—"
                row[f"{approach}_error"] = "—"
        rows.append(row)

    # Display as readable table
    header_cols = st.columns([2, 1, 1, 1, 1, 1, 1, 1, 1, 1])
    headers = ["Regulation",
               "LC #", "LC Time", "LC",
               "Tmpl #", "Tmpl Time", "Tmpl",
               "RAG #", "RAG Time", "RAG"]
    for h, c in zip(headers, header_cols):
        c.markdown(f"**{h}**")

    for row in rows:
        cols = st.columns([2, 1, 1, 1, 1, 1, 1, 1, 1, 1])
        cols[0].write(row["Regulation"])
        cols[1].write(row.get("long_context_count", "—"))
        cols[2].write(row.get("long_context_time", "—"))
        cols[3].write(row.get("long_context_error", "—"))
        cols[4].write(row.get("template_count", "—"))
        cols[5].write(row.get("template_time", "—"))
        cols[6].write(row.get("template_error", "—"))
        cols[7].write(row.get("rag_count", "—"))
        cols[8].write(row.get("rag_time", "—"))
        cols[9].write(row.get("rag_error", "—"))

# ---------------------------------------------------------------------------
# Category distribution
# ---------------------------------------------------------------------------

st.divider()
st.subheader("📊 Category Distribution (Main Characteristics)")

for label, key, _ in approach_info:
    results_list = groups.get(key, [])
    if not results_list:
        continue

    all_reqs = []
    for r in results_list:
        all_reqs.extend(r.requirements)

    if not all_reqs:
        continue

    # Count by category
    cat_counts = {}
    for req in all_reqs:
        c = req.main_characteristic.value if hasattr(req.main_characteristic, "value") else str(req.main_characteristic)
        cat_counts[c] = cat_counts.get(c, 0) + 1

    # Sort by count
    sorted_cats = sorted(cat_counts.items(), key=lambda x: -x[1])

    st.markdown(f"**{label}** ({len(all_reqs)} requirements)")
    chart_data = {cat: count for cat, count in sorted_cats}
    st.bar_chart(chart_data)

# ---------------------------------------------------------------------------
# Type distribution
# ---------------------------------------------------------------------------

st.divider()
st.subheader("📊 Requirement Type Distribution")

type_data = {}
for label, key, _ in approach_info:
    results_list = groups.get(key, [])
    if not results_list:
        continue

    all_reqs = []
    for r in results_list:
        all_reqs.extend(r.requirements)

    type_counts = {}
    for req in all_reqs:
        t = req.type.value if hasattr(req.type, "value") else str(req.type)
        type_counts[t] = type_counts.get(t, 0) + 1

    type_data[key] = type_counts

if type_data:
    type_rows = []
    type_labels = {"R": "Requirement", "BC": "Boundary Condition", "O": "Objective", "DS": "Design Spec"}
    for t in ["R", "BC", "O", "DS"]:
        row = {"Type": f"{t} ({type_labels.get(t, t)})"}
        for approach in ["long_context", "template", "rag"]:
            row[approach] = type_data.get(approach, {}).get(t, 0)
        type_rows.append(row)
    st.dataframe(type_rows, use_container_width=True, hide_index=True)

# ---------------------------------------------------------------------------
# Overlap analysis
# ---------------------------------------------------------------------------

st.divider()
st.subheader("🔗 Overlap Analysis")
st.caption("How many requirements are found by multiple approaches (based on source article matching)?")

for reg in sorted(all_reg_names):
    sources_by_approach = {}
    for approach in ["long_context", "template", "rag"]:
        match = [r for r in groups.get(approach, []) if r.regulation == reg]
        if match and match[0].requirements:
            # Extract article references
            sources_by_approach[approach] = set()
            for req in match[0].requirements:
                # Normalize source to just article number
                src = req.source.replace(reg, "").strip()
                sources_by_approach[approach].add(src)

    if len(sources_by_approach) >= 2:
        approaches = list(sources_by_approach.keys())
        with st.expander(f"**{reg}** — {len(approaches)} approaches"):
            for i in range(len(approaches)):
                for j in range(i + 1, len(approaches)):
                    a, b = approaches[i], approaches[j]
                    overlap = sources_by_approach[a] & sources_by_approach[b]
                    only_a = sources_by_approach[a] - sources_by_approach[b]
                    only_b = sources_by_approach[b] - sources_by_approach[a]
                    st.markdown(
                        f"**{a}** vs **{b}**: "
                        f"{len(overlap)} shared, "
                        f"{len(only_a)} only in {a}, "
                        f"{len(only_b)} only in {b}"
                    )

# ---------------------------------------------------------------------------
# Excel export
# ---------------------------------------------------------------------------

st.divider()
st.subheader("📥 Export")

export_approach = st.radio(
    "Export which approach?",
    ["All approaches", "Long-Context only", "Template only", "RAG only"],
    horizontal=True,
)

if st.button("📥 Export to Excel (TUM Format)", type="primary", use_container_width=True):
    # Collect results to export
    to_export = []
    if export_approach == "All approaches":
        for results_list in groups.values():
            to_export.extend(results_list)
    elif export_approach == "Long-Context only":
        to_export = groups.get("long_context", [])
    elif export_approach == "Template only":
        to_export = groups.get("template", [])
    elif export_approach == "RAG only":
        to_export = groups.get("rag", [])

    if not to_export:
        st.error("No results to export.")
    else:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        product_safe = profile["product_name"].replace(" ", "_")[:20]
        filename = f"requirements_{product_safe}_{timestamp}.xlsx"
        output_path = Path(__file__).parent.parent / "data" / "outputs" / filename

        try:
            path = export_requirements_excel(
                results=to_export,
                output_path=output_path,
                product_name=profile["product_name"],
            )

            # Also provide download button
            with open(path, "rb") as f:
                excel_bytes = f.read()

            st.download_button(
                label=f"⬇️ Download {filename}",
                data=excel_bytes,
                file_name=filename,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            st.success(f"✅ Exported to {path}")
        except Exception as e:
            st.error(f"Export failed: {e}")
