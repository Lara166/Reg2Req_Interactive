"""Page 1 — Product Profile Questionnaire.

Interactive form where the user describes their product. Based on the input,
the system automatically suggests relevant EU/German regulations.
"""
import streamlit as st
import yaml
from pathlib import Path


st.set_page_config(page_title="Product Profile", page_icon="📋", layout="wide")

# ---------------------------------------------------------------------------
# Load sources config
# ---------------------------------------------------------------------------

@st.cache_data
def load_sources():
    p = Path(__file__).parent.parent / "config" / "sources.yaml"
    return yaml.safe_load(p.read_text(encoding="utf-8"))

sources = load_sources()
regulations = sources.get("regulations", {})
product_categories = sources.get("product_categories", {})

# ---------------------------------------------------------------------------
# Page header
# ---------------------------------------------------------------------------

st.title("📋 Product Profile")
st.markdown("""
Describe your product below. The system will automatically suggest relevant
EU and German regulations based on your product category.
""")
st.divider()

# ---------------------------------------------------------------------------
# Questionnaire form
# ---------------------------------------------------------------------------

col1, col2 = st.columns([1, 1])

with col1:
    st.subheader("Product Information")

    product_name = st.text_input(
        "Product Name *",
        placeholder="e.g. E-Bike Battery Pack, Industrial Robot Arm, Smart Smoke Detector",
        value=st.session_state.get("_pf_name", ""),
    )

    description = st.text_area(
        "Product Description",
        placeholder="Brief description of the product, its function, and key components...",
        height=120,
        value=st.session_state.get("_pf_desc", ""),
    )

    category = st.selectbox(
        "Product Category *",
        options=list(product_categories.keys()),
        format_func=lambda x: f"{x.replace('_', ' ').title()}  —  {', '.join(product_categories[x].get('subcategories', [])[:3])}...",
        index=0,
    )

    subcategories = product_categories.get(category, {}).get("subcategories", [])
    subcategory = st.selectbox(
        "Subcategory (optional)",
        options=["—"] + subcategories,
    )
    if subcategory == "—":
        subcategory = None

with col2:
    st.subheader("Market & Lifecycle")

    target_market = st.radio(
        "Target Market *",
        options=["EU", "DE", "EU + DE"],
        horizontal=True,
        index=2,
    )

    lifecycle_focus = st.multiselect(
        "Lifecycle Phases of Interest",
        options=["design", "production", "transport", "use", "recycling"],
        default=["design", "production", "use"],
    )

    st.markdown("---")
    st.subheader("Relevant 17 Main Characteristics")
    st.caption("Select which TUM MPD characteristics are most relevant for your product:")

    all_characteristics = [
        "Geometry", "Kinematics", "Strength", "Energy", "Materials",
        "Signal", "Safety", "Ergonomics", "Production", "Regulations",
        "Assembly", "Transport", "Handling", "Maintenance", "Recycling",
        "Costs", "Deadline",
    ]
    selected_characteristics = st.multiselect(
        "Focus characteristics",
        options=all_characteristics,
        default=["Materials", "Safety", "Recycling", "Regulations", "Production"],
        label_visibility="collapsed",
    )

st.divider()

# ---------------------------------------------------------------------------
# Auto-filter regulations
# ---------------------------------------------------------------------------

st.subheader("🔍 Suggested Regulations")
st.caption("Based on your product category, the following regulations may apply:")

# Filter regulations by category
def get_relevant_regulations(cat: str) -> list[str]:
    relevant = []
    for name, info in regulations.items():
        applies = info.get("applies_to", [])
        if cat in applies or "all" in applies:
            relevant.append(name)
    return relevant

suggested = get_relevant_regulations(category)

# Display regulations with checkboxes
if suggested:
    # Group by priority
    high = [r for r in suggested if regulations[r].get("priority") == "high"]
    medium = [r for r in suggested if regulations[r].get("priority") == "medium"]
    low = [r for r in suggested if regulations[r].get("priority") == "low"]

    selected_regs = []

    if high:
        st.markdown("**🔴 High Priority**")
        for reg in high:
            info = regulations[reg]
            checked = st.checkbox(
                f"**{reg}** — {info.get('full_name', '')}",
                value=True,
                key=f"reg_{reg}",
            )
            if checked:
                selected_regs.append(reg)

    if medium:
        st.markdown("**🟡 Medium Priority**")
        for reg in medium:
            info = regulations[reg]
            checked = st.checkbox(
                f"**{reg}** — {info.get('full_name', '')}",
                value=True,
                key=f"reg_{reg}",
            )
            if checked:
                selected_regs.append(reg)

    if low:
        st.markdown("**🟢 Low Priority**")
        for reg in low:
            info = regulations[reg]
            checked = st.checkbox(
                f"**{reg}** — {info.get('full_name', '')}",
                value=False,
                key=f"reg_{reg}",
            )
            if checked:
                selected_regs.append(reg)

    # Also show other regulations as expandable
    other = [r for r in regulations if r not in suggested]
    if other:
        with st.expander(f"📎 Other regulations ({len(other)} available)"):
            for reg in other:
                info = regulations[reg]
                checked = st.checkbox(
                    f"{reg} — {info.get('full_name', '')}",
                    value=False,
                    key=f"reg_{reg}",
                )
                if checked:
                    selected_regs.append(reg)
else:
    st.warning("No regulations found for this category. Check config/sources.yaml.")
    selected_regs = []

st.divider()

# ---------------------------------------------------------------------------
# Summary & Save
# ---------------------------------------------------------------------------

st.subheader("📄 Profile Summary")

col_s1, col_s2 = st.columns([1, 1])
with col_s1:
    st.markdown(f"**Product:** {product_name or '—'}")
    st.markdown(f"**Category:** {category}")
    st.markdown(f"**Subcategory:** {subcategory or '—'}")
    st.markdown(f"**Market:** {target_market}")

with col_s2:
    st.markdown(f"**Lifecycle:** {', '.join(lifecycle_focus)}")
    st.markdown(f"**Focus Characteristics:** {', '.join(selected_characteristics)}")
    st.markdown(f"**Regulations:** {len(selected_regs)} selected")

st.markdown("")

# Save button
if st.button("✅ Save Product Profile", type="primary", use_container_width=True):
    if not product_name:
        st.error("Please enter a product name.")
    elif not selected_regs:
        st.error("Please select at least one regulation.")
    else:
        profile = {
            "product_name": product_name,
            "category": category,
            "subcategory": subcategory,
            "target_market": target_market,
            "description": description,
            "lifecycle_focus": lifecycle_focus,
            "relevant_regulations": selected_regs,
            "focus_characteristics": selected_characteristics,
        }
        st.session_state.product_profile = profile
        st.session_state._pf_name = product_name
        st.session_state._pf_desc = description
        st.success(f"✅ Profile saved: **{product_name}** with {len(selected_regs)} regulations.")
        st.balloons()
