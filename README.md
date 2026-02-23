# Reg2Req Interactive

**Translating EU & German Regulations into Engineering Requirements**

Streamlit app that compares three extraction approaches for converting regulatory texts into product requirements in the standardized **TUM MPD Requirement List** format (Pahl & Beitz).

## Approaches

| Approach | Description |
|----------|-------------|
| 📖 **Long-Context** | Full regulation text → Gemini 2.5 Flash (1M context) |
| ✅ **Template** | Systematic check per 17 Main Characteristics |
| 🔍 **RAG** | Vector search + targeted extraction |

## Output Format

TUM MPD Requirement List with columns: ID, Type (R/BC/O/DS), Description, Main Characteristic, Variable, min/max/nominal, Unit, Violation Consequence, Source, Priority, Status, Deadline.

## Local Setup

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
cp .env.example .env          # Add your API keys
streamlit run app.py
```

## API Keys Required

- **GEMINI_API_KEY** — Google AI Studio (free tier available)
- **OPENAI_API_KEY** — OpenAI Platform (for GPT-4.1-mini)

## Built For

TUM Master's Thesis — Comparing approaches for automated regulatory requirement extraction.
