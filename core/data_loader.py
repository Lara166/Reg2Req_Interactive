"""Data loader — reads regulation texts and parsed segments.

Supports two data sources from the Reg2Req_Excel_Pipeline project:
1. Raw regulation texts (data/raw/*.txt and data/raw/*.pdf via pdfplumber)
2. Pre-parsed segments (data/processed/parsed/all_segments.json)

Data path is configurable; defaults to looking for the pipeline project
in the same parent directory.
"""
import json
import logging
from pathlib import Path
from typing import Optional

import yaml

logger = logging.getLogger(__name__)

# Default path to the pipeline project data
DEFAULT_PIPELINE_PATH = Path(__file__).parent.parent.parent / "Reg2Req_Excel_Pipeline"


def find_data_root() -> Path:
    """Find the data root directory.

    Checks in order:
    1. Local data/ directory (if regulation data was copied here)
    2. Sibling Reg2Req_Excel_Pipeline project
    """
    local = Path(__file__).parent.parent / "data"
    if (local / "raw").exists():
        return local

    pipeline = DEFAULT_PIPELINE_PATH / "data"
    if pipeline.exists():
        return pipeline

    raise FileNotFoundError(
        "No regulation data found. Either:\n"
        "  1. Copy data/ from Reg2Req_Excel_Pipeline to Reg2Req_Interactive/data/\n"
        "  2. Create a symlink: mklink /D data ..\\Reg2Req_Excel_Pipeline\\data"
    )


def load_sources_config() -> dict:
    """Load sources.yaml with regulation metadata."""
    config_path = Path(__file__).parent.parent / "config" / "sources.yaml"
    return yaml.safe_load(config_path.read_text(encoding="utf-8"))


def get_regulation_names() -> list[str]:
    """Return list of all regulation short names."""
    cfg = load_sources_config()
    return list(cfg.get("regulations", {}).keys())


def get_regulation_info(name: str) -> dict:
    """Get metadata for a specific regulation."""
    cfg = load_sources_config()
    return cfg.get("regulations", {}).get(name, {})


def get_regulations_for_product(category: str) -> list[str]:
    """Filter regulations relevant to a product category.
    
    Returns regulation names where `applies_to` includes the category or 'all'.
    """
    cfg = load_sources_config()
    relevant = []
    for name, info in cfg.get("regulations", {}).items():
        applies = info.get("applies_to", [])
        if category in applies or "all" in applies:
            relevant.append(name)
    return relevant


def load_regulation_text(regulation_name: str) -> Optional[str]:
    """Load the full text of a regulation.

    Tries in order:
    1. TXT file in data/raw/{name}.txt or data/raw/{name}*.txt
    2. PDF file via pdfplumber
    
    Returns the full text as string, or None if not found.
    """
    data_root = find_data_root()
    raw_dir = data_root / "raw"

    # Try TXT files
    for pattern in [f"{regulation_name}.txt", f"{regulation_name}_*.txt",
                    f"*{regulation_name}*.txt"]:
        matches = list(raw_dir.glob(pattern))
        if matches:
            # Take the largest file (most complete)
            best = max(matches, key=lambda p: p.stat().st_size)
            logger.info("Loading regulation text: %s (%d KB)",
                       best.name, best.stat().st_size // 1024)
            return best.read_text(encoding="utf-8", errors="replace")

    # Try PDF files
    for pattern in [f"{regulation_name}.pdf", f"{regulation_name}_*.pdf",
                    f"*{regulation_name}*.pdf"]:
        matches = list(raw_dir.glob(pattern))
        if matches:
            best = max(matches, key=lambda p: p.stat().st_size)
            return _extract_pdf_text(best)

    # Search subdirectories (eurlex/ etc.)
    for subdir in raw_dir.iterdir():
        if subdir.is_dir():
            for pattern in [f"*{regulation_name}*"]:
                matches = list(subdir.glob(pattern))
                for m in matches:
                    if m.suffix == ".txt":
                        return m.read_text(encoding="utf-8", errors="replace")
                    elif m.suffix == ".pdf":
                        return _extract_pdf_text(m)

    logger.warning("Regulation text not found for: %s", regulation_name)
    return None


def _extract_pdf_text(pdf_path: Path) -> Optional[str]:
    """Extract text from a PDF file using pdfplumber."""
    try:
        import pdfplumber
        logger.info("Extracting PDF text: %s (%d KB)",
                   pdf_path.name, pdf_path.stat().st_size // 1024)
        pages = []
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                text = page.extract_text()
                if text:
                    pages.append(text)
        return "\n\n".join(pages) if pages else None
    except ImportError:
        logger.warning("pdfplumber not installed — cannot read PDFs")
        return None
    except Exception as e:
        logger.error("Failed to extract PDF %s: %s", pdf_path, e)
        return None


def load_parsed_segments(regulation_name: Optional[str] = None) -> list[dict]:
    """Load pre-parsed segments.

    Args:
        regulation_name: If provided, filter to segments from this regulation only.
        
    Returns list of segment dicts with keys like:
        doc_id, text, hierarchy_path, segment_type, article_number, etc.
    """
    data_root = find_data_root()

    # Try paragraph-level segments first (more granular)
    segments_file = data_root / "processed" / "parsed" / "all_segments.json"
    if not segments_file.exists():
        # Try article-level from RAG
        rag_root = data_root.parent / "RAG" if "Reg2Req_Excel_Pipeline" in str(data_root) else data_root.parent / "RAG"
        segments_file = rag_root / "parsed" / "all_segments.json"

    if not segments_file.exists():
        logger.warning("No parsed segments found")
        return []

    logger.info("Loading segments from: %s", segments_file)
    segments = json.loads(segments_file.read_text(encoding="utf-8"))

    if regulation_name:
        filtered = [
            s for s in segments
            if regulation_name.lower() in s.get("doc_id", "").lower()
            or regulation_name.lower() in s.get("hierarchy_path", "").lower()
        ]
        logger.info("Filtered %d / %d segments for %s",
                    len(filtered), len(segments), regulation_name)
        return filtered

    return segments


def estimate_tokens(text: str) -> int:
    """Rough token estimate (1 token ≈ 4 chars for English)."""
    return len(text) // 4


def list_available_regulations() -> dict[str, dict]:
    """List all available regulations with metadata and data status.

    Returns dict mapping name -> {full_name, category, has_text, has_segments, token_estimate}
    """
    cfg = load_sources_config()
    result = {}

    for name, info in cfg.get("regulations", {}).items():
        text = load_regulation_text(name)
        segments = load_parsed_segments(name)
        result[name] = {
            "full_name": info.get("full_name", name),
            "category": info.get("category", "unknown"),
            "priority": info.get("priority", "medium"),
            "has_text": text is not None,
            "has_segments": len(segments) > 0,
            "segment_count": len(segments),
            "token_estimate": estimate_tokens(text) if text else 0,
        }

    return result
