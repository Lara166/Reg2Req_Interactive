"""Page 4 — RAG Extraction.

Retrieval-Augmented Generation: use vector search to find relevant chunks,
then extract requirements from the top-k retrieved passages.
"""
import time
import logging

import streamlit as st
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from core.models import (
    Requirement, RequirementType, MainCharacteristic, Priority, Status,
    LLMExtractionResponse, ExtractionResult,
)
from core.llm_client import create_client
from core.prompts import RAG_SYSTEM, RAG_USER
from core.data_loader import (
    load_parsed_segments, get_regulation_info, estimate_tokens, find_data_root,
)

logger = logging.getLogger(__name__)

st.set_page_config(page_title="RAG Extraction", page_icon="🔍", layout="wide")

# ---------------------------------------------------------------------------
# Check product profile
# ---------------------------------------------------------------------------

if not st.session_state.get("product_profile"):
    st.warning("⚠️ Please set up your **Product Profile** first.")
    st.stop()

profile = st.session_state.product_profile

st.title("🔍 RAG Extraction")
st.markdown(f"""
Use **vector search** to retrieve the most relevant regulation chunks,
then extract requirements from the retrieved passages.

**Product:** {profile['product_name']} | **Category:** {profile['category']}
""")
st.divider()

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

with st.sidebar:
    st.subheader("⚙️ RAG Settings")
    provider = st.selectbox("LLM Provider", ["gemini", "openai"], index=0, key="rag_provider")
    model_name = st.text_input(
        "Model",
        value="gemini-2.5-flash" if provider == "gemini" else "gpt-4.1-mini",
        key="rag_model",
    )
    max_response_tokens = st.slider("Max Response Tokens", 2048, 16384, 8192, 1024,
                                    key="rag_tokens")
    top_k = st.slider("Top-K chunks to retrieve", 5, 50, 20, 5, key="rag_topk")
    embedding_model = st.text_input("Embedding Model", "all-MiniLM-L6-v2", key="rag_embed")

# ---------------------------------------------------------------------------
# ChromaDB setup
# ---------------------------------------------------------------------------

@st.cache_resource
def get_chroma_collection(embed_model: str):
    """Initialize or load ChromaDB collection."""
    try:
        import chromadb
        from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
    except ImportError:
        return None, "chromadb or sentence-transformers not installed. Run: pip install chromadb sentence-transformers"

    ef = SentenceTransformerEmbeddingFunction(model_name=embed_model)

    # Try loading existing DB from pipeline project
    pipeline_db = Path(__file__).parent.parent.parent / "Reg2Req_Excel_Pipeline" / "RAG" / "vectordb"
    local_db = Path(__file__).parent.parent / "data" / "vectordb"

    db_path = None
    if pipeline_db.exists():
        db_path = str(pipeline_db)
    elif local_db.exists():
        db_path = str(local_db)

    if db_path:
        try:
            client = chromadb.PersistentClient(path=db_path)
            # Try to get existing collection
            collections = client.list_collections()
            if collections:
                col = client.get_collection(name=collections[0].name, embedding_function=ef)
                return col, None
        except Exception as e:
            logger.warning("Failed to load existing ChromaDB: %s", e)

    # Build a new in-memory collection from parsed segments
    client = chromadb.Client()
    collection = client.create_collection(name="regulations", embedding_function=ef)
    return collection, "new"


def build_collection_from_segments(collection, regulation_name: str = None):
    """Build vector collection from parsed segments."""
    segments = load_parsed_segments(regulation_name)
    if not segments:
        return 0

    # Batch add to ChromaDB
    batch_size = 500
    added = 0
    for i in range(0, len(segments), batch_size):
        batch = segments[i:i+batch_size]
        ids = [f"{s.get('doc_id', 'doc')}_{j}" for j, s in enumerate(batch, start=i)]
        documents = [s.get("text", "") for s in batch]
        metadatas = [{
            "doc_id": s.get("doc_id", ""),
            "article": s.get("article_number", ""),
            "hierarchy": s.get("hierarchy_path", ""),
            "segment_type": s.get("segment_type", ""),
        } for s in batch]

        # Filter out empty documents
        valid = [(id_, doc, meta) for id_, doc, meta in zip(ids, documents, metadatas) if doc.strip()]
        if not valid:
            continue
        v_ids, v_docs, v_metas = zip(*valid)

        try:
            collection.add(ids=list(v_ids), documents=list(v_docs), metadatas=list(v_metas))
            added += len(v_ids)
        except Exception as e:
            logger.warning("ChromaDB batch add error: %s", e)

    return added


# ---------------------------------------------------------------------------
# Regulation selection
# ---------------------------------------------------------------------------

regs = profile.get("relevant_regulations", [])
if not regs:
    st.warning("No regulations in profile.")
    st.stop()

selected_regs = st.multiselect(
    "Regulations to process",
    options=regs,
    default=regs[:3],
    key="rag_regs",
)

# ---------------------------------------------------------------------------
# Build index button
# ---------------------------------------------------------------------------

st.subheader("📦 Vector Index")

collection, status_msg = get_chroma_collection(embedding_model)

if collection is None:
    st.error(f"❌ {status_msg}")
    st.stop()

if status_msg == "new":
    st.info("No existing vector database found. Building from parsed segments...")
    if st.button("🔨 Build Vector Index", key="build_idx"):
        with st.spinner("Building vector index..."):
            n = build_collection_from_segments(collection)
        if n > 0:
            st.success(f"✅ Indexed {n} segments.")
        else:
            st.warning("No segments found. Make sure regulation data is available.")
else:
    try:
        count = collection.count()
        st.success(f"✅ Vector index loaded: {count:,} chunks indexed.")
    except Exception:
        st.info("Vector index available.")

# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------

st.divider()

if st.button("🚀 Run RAG Extraction", type="primary", use_container_width=True):
    if not selected_regs:
        st.error("Select at least one regulation.")
        st.stop()

    if collection is None:
        st.error("Vector index not available.")
        st.stop()

    try:
        client = create_client(
            provider=provider, model=model_name,
            max_tokens=max_response_tokens,
        )
    except Exception as e:
        st.error(f"Failed to create LLM client: {e}")
        st.stop()

    results = []
    progress = st.progress(0, text="Starting RAG extraction...")

    # Build query from product profile
    base_query = (
        f"{profile['product_name']} {profile['category']} "
        f"{profile.get('description', '')} "
        f"requirements obligations manufacturer"
    )

    for i, reg_name in enumerate(selected_regs):
        progress.progress(i / len(selected_regs), text=f"Retrieving chunks for {reg_name}...")

        # Query with regulation-specific context
        query = f"{base_query} {reg_name}"

        try:
            # Retrieve relevant chunks
            where_filter = None
            try:
                # Try to filter by regulation if metadata supports it
                results_db = collection.query(
                    query_texts=[query],
                    n_results=top_k,
                    where={"doc_id": {"$contains": reg_name.lower()}},
                )
            except Exception:
                results_db = collection.query(
                    query_texts=[query],
                    n_results=top_k,
                )

            documents = results_db.get("documents", [[]])[0]
            metadatas = results_db.get("metadatas", [[]])[0]

            if not documents:
                st.warning(f"⚠️ No chunks retrieved for {reg_name}")
                continue

            # Format chunks for LLM
            chunks_text = ""
            for j, (doc, meta) in enumerate(zip(documents, metadatas), 1):
                article = meta.get("article", "")
                hierarchy = meta.get("hierarchy", "")
                header = f"[Chunk {j}] {hierarchy or article}"
                chunks_text += f"\n{header}\n{doc}\n"

            user_prompt = RAG_USER.format(
                product_name=profile["product_name"],
                category=profile["category"],
                description=profile.get("description", ""),
                chunks=chunks_text,
            )

            start_time = time.time()
            response = client.chat(
                system_prompt=RAG_SYSTEM,
                user_prompt=user_prompt,
                response_schema=LLMExtractionResponse,
                max_tokens=max_response_tokens,
            )
            duration = time.time() - start_time

            # Parse requirements
            raw_reqs = response.get("requirements", [])
            requirements = []
            for k, raw in enumerate(raw_reqs, 1):
                try:
                    req_type = RequirementType(raw.get("type", "R"))
                    try:
                        main_char = MainCharacteristic(raw.get("main_characteristic", "Regulations"))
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

                    req = Requirement(
                        id=f"{req_type.value}{k}",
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
                    logger.warning("Skipping: %s", parse_err)

            result = ExtractionResult(
                approach="rag",
                model=model_name,
                regulation=reg_name,
                requirements=requirements,
                duration_seconds=duration,
                token_count=estimate_tokens(chunks_text),
            )
            results.append(result)

        except Exception as e:
            result = ExtractionResult(
                approach="rag",
                model=model_name,
                regulation=reg_name,
                requirements=[],
                duration_seconds=0,
                error=str(e),
            )
            results.append(result)
            st.error(f"❌ {reg_name}: {e}")

    progress.progress(1.0, text="Done!")

    for r in results:
        st.session_state.extraction_results[f"rag_{r.regulation}"] = r

    total_reqs = sum(len(r.requirements) for r in results)
    st.success(f"✅ RAG extraction: {total_reqs} requirements from {len(results)} regulations.")

# ---------------------------------------------------------------------------
# Display results
# ---------------------------------------------------------------------------

st.divider()
st.subheader("📊 Results")

rag_results = {k: v for k, v in st.session_state.get("extraction_results", {}).items()
                if k.startswith("rag_")}

if not rag_results:
    st.info("No RAG results yet. Click **Run** above.")
else:
    for key, result in rag_results.items():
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

            rows = []
            for req in result.requirements:
                rows.append({
                    "ID": req.id,
                    "Type": req.type.value,
                    "Description": req.description[:80] + "..." if len(req.description) > 80 else req.description,
                    "Category": req.main_characteristic.value,
                    "Variable": req.variable or "",
                    "min": req.min_value if req.min_value is not None else "",
                    "max": req.max_value if req.max_value is not None else "",
                    "Unit": req.unit or "",
                    "Source": req.source,
                    "Priority": req.priority.value,
                })
            st.dataframe(rows, use_container_width=True, hide_index=True)
