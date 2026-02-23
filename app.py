"""Reg2Req Interactive — Main Streamlit App.

Compare three extraction approaches for translating EU/German regulations
into engineering requirements in TUM Requirement List format.

Usage:
    streamlit run app.py
"""
import streamlit as st
from pathlib import Path
import yaml

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Reg2Req Interactive",
    page_icon="📐",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Load config
# ---------------------------------------------------------------------------

@st.cache_data
def load_config():
    config_path = Path(__file__).parent / "config" / "config.yaml"
    return yaml.safe_load(config_path.read_text(encoding="utf-8"))

cfg = load_config()

# ---------------------------------------------------------------------------
# Session state defaults
# ---------------------------------------------------------------------------

if "product_profile" not in st.session_state:
    st.session_state.product_profile = None

if "extraction_results" not in st.session_state:
    st.session_state.extraction_results = {}

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

with st.sidebar:
    st.image("https://upload.wikimedia.org/wikipedia/commons/thumb/c/c8/Logo_of_the_Technical_University_of_Munich.svg/200px-Logo_of_the_Technical_University_of_Munich.svg.png", width=120)
    st.markdown("### Reg2Req Interactive")
    st.caption("Regulatory → Engineering Requirements")
    st.divider()

    if st.session_state.product_profile:
        p = st.session_state.product_profile
        st.success(f"**Product:** {p['product_name']}")
        st.caption(f"Category: {p['category']}")
        st.caption(f"Market: {p['target_market']}")
        n_regs = len(p.get("relevant_regulations", []))
        st.caption(f"Regulations: {n_regs} selected")
    else:
        st.info("No product profile set. Start with **📋 Product Profile**.")

    st.divider()
    st.caption("Built for TUM Master's Thesis")
    st.caption("MPD Requirement List Format (Pahl & Beitz)")

# ---------------------------------------------------------------------------
# Home page
# ---------------------------------------------------------------------------

st.title("📐 Reg2Req Interactive")
st.markdown("""
**Translating EU & German Regulations into Engineering Requirements**

This tool compares three different approaches for extracting product-relevant
requirements from regulatory texts, outputting them in the standardized
**TUM MPD Requirement List** format.
""")

col1, col2, col3 = st.columns(3)

with col1:
    st.markdown("### 📖 Long-Context")
    st.markdown("""
    Feed the **complete regulation** text to Gemini 2.5 Flash
    (1M token context window) in a single prompt.

    - ✅ Simplest approach
    - ✅ Full document understanding
    - ⚠️ Limited by context window
    """)

with col2:
    st.markdown("### ✅ Template / Checklist")
    st.markdown("""
    Systematically check each of the **17 Main Characteristics**
    (Pahl & Beitz) against the regulation.

    - ✅ Structured, complete coverage
    - ✅ Category-aware extraction
    - ⚠️ Multiple LLM calls needed
    """)

with col3:
    st.markdown("### 🔍 RAG")
    st.markdown("""
    Use **vector search** to retrieve relevant chunks,
    then extract requirements from top-k matches.

    - ✅ Scales to many regulations
    - ✅ Efficient token usage
    - ⚠️ Depends on retrieval quality
    """)

st.divider()

# Workflow overview
st.markdown("### 🔄 Workflow")
st.markdown("""
1. **📋 Product Profile** — Describe your product, select category & regulations
2. **📖 Long-Context** — Full-text extraction with Gemini
3. **✅ Template** — Checklist-guided extraction per characteristic
4. **🔍 RAG** — Retrieval-augmented extraction
5. **📊 Comparison** — Side-by-side comparison & Excel export
""")

# TUM format preview
with st.expander("📐 TUM Requirement List Format (Preview)"):
    st.markdown("""
    | Column | Description | Example |
    |--------|------------|---------|
    | **ID** | Hierarchical identifier | R1.1, BC2.1, O3.1 |
    | **Type** | R / BC / O / DS | R (Requirement) |
    | **Description** | Clear, singular requirement | "Maximum lead concentration in homogeneous material" |
    | **Main Characteristic** | One of 17 categories | Materials |
    | **Variable / symbol** | Engineering variable | c_Pb |
    | **min** | Minimum value | — |
    | **exact / nominal** | Target value | — |
    | **max** | Maximum value | 0.1 |
    | **Unit** | Engineering unit | % (w/w) |
    | **Violation consequence** | Impact of non-compliance | "Product cannot be placed on EU market" |
    | **Source** | Article reference | "RoHS Art. 4(1)" |
    | **Priority** | 1=Shall, 2=Should, 3=Nice | 1 |
    | **Status** | A=Active, D=Draft | A |
    | **Deadline** | Effective date | 2024-07-01 |
    """)

# Quick stats
st.divider()
results = st.session_state.get("extraction_results", {})
if results:
    total = sum(len(r.requirements) for r in results.values() if hasattr(r, "requirements"))
    st.metric("Total Requirements Extracted", total)
else:
    st.info("👈 Start by setting up your **Product Profile** in the sidebar navigation.")
