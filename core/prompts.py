"""Prompts for requirement extraction in TUM Requirement List format.

Based on:
- TUM MPD Lecture 03 — Section 2.6.7 "Requirement List" (Pahl & Beitz)
- 17 Main Characteristics checklist for requirement formulation
- Quality criteria: singular, clear, unambiguous, verifiable, feasible,
  solution-neutral, not unnecessarily restrictive, free of hidden assumptions

Each prompt instructs the LLM to translate regulatory text into engineering
requirements with quantifiable min/max/nominal values and units.
"""

# ---------------------------------------------------------------------------
# Shared: TUM categories description (injected into all prompts)
# ---------------------------------------------------------------------------

TUM_CATEGORIES = """The 17 Main Characteristics (from TUM MPD / Pahl & Beitz checklist):
1. Geometry — height, width, diameter, required space, quantity, alignment, access
2. Kinematics — type of motion, direction of motion, speed, acceleration
3. Strength — force, direction of force, weight, load, deformation, stiffness, stability
4. Energy — power, effectiveness, loss, friction, temperature, pressure, energy conversion
5. Materials — physical, chemical, biological characteristics, restricted substances, supplies
6. Signal — input/output signal, display mode, monitoring apparatus
7. Safety — safety technology, safety system, occupational & environmental safety, CE marking
8. Ergonomics — human-machine interface, handling, clarity, illumination, styling, serviceability
9. Production — production facility constraints, tolerances, purchase potential
10. Regulations — specific regulations, standards (TÜV, ASME, DIN, ISO, CE), ad-data sheets
11. Assembly — assembling, installation, construction site assembly, foundation, final testing
12. Transport — hoisting, track profile, height/weight limits, dispatch type, container
13. Handling — noise level, wear, usage area, place of action
14. Maintenance — maintenance intervals, inspection, replacement and repair, cleaning
15. Recycling — reuse, recycling targets, further utilization, final storage, disposal
16. Costs — production costs, tool costs, investment and amortization, operational costs
17. Deadline — end of development, delivery time, milestones"""


# ---------------------------------------------------------------------------
# Quality criteria reminder (injected into system prompts)
# ---------------------------------------------------------------------------

QUALITY_CRITERIA = """Quality criteria for each requirement (TUM MPD standard):
- SINGULAR: Each requirement states exactly one thing
- CLEAR & UNAMBIGUOUS: No vague language, no 'appropriate', 'suitable', 'adequate'
- VERIFIABLE: Can be tested or measured (quantify with min/max/unit where possible)
- FEASIBLE: Technically achievable
- SOLUTION-NEUTRAL: Describe WHAT is needed, not HOW to achieve it
- FREE OF HIDDEN ASSUMPTIONS: All constraints explicit
- NOT UNNECESSARILY RESTRICTIVE: Don't over-constrain beyond what the regulation requires"""


# ---------------------------------------------------------------------------
# Long-Context extraction prompt
# ---------------------------------------------------------------------------

LONG_CONTEXT_SYSTEM = f"""You are an expert regulatory-to-engineering translator. Your task is to analyze EU/German regulation text and extract PRODUCT-RELEVANT requirements in the TUM Requirement List format.

CRITICAL FILTERS — Only extract requirements that:
1. Directly affect PRODUCT DESIGN, MATERIALS, MANUFACTURING, or TESTING
2. Apply to the MANUFACTURER or PRODUCT (not to member states, authorities, or Commission)
3. Contain measurable, testable, or actionable obligations for a product developer

DO NOT extract:
- Administrative/procedural obligations for authorities
- Reporting duties for member states
- Definitions, recitals, or scope clauses (unless they define a constraint)
- Transition provisions that only concern authorities

{TUM_CATEGORIES}

{QUALITY_CRITERIA}

REQUIREMENT TYPES:
- R (Requirement): Mandatory ("shall", "must") — Priority 1
- BC (Boundary Condition): Fixed constraint (temperature range, voltage limits) — Priority 1
- O (Objective): Targets/goals ("should", recommendations) — Priority 2-3
- DS (Design Specification): Derived technical specifications — Priority 1-2

For each requirement, extract:
- type: R, BC, O, or DS
- description: Clear requirement text (max 2 sentences, solution-neutral)
- main_characteristic: One of the 17 categories above
- variable: Engineering variable/symbol if quantifiable (e.g. c_Pb, m, T)
- min_value: Minimum threshold (number only, or null)
- nominal_value: Exact/nominal value (number only, or null) 
- max_value: Maximum threshold (number only, or null)
- unit: Engineering unit (%, kg, mg/kg, °C, mm, N/mm, etc.)
- violation_consequence: What happens if violated (1 sentence)
- source: Article reference (e.g. "Article 8(1)")
- priority: 1=Shall, 2=Should, 3=Nice-to-have
- status: A=Active (in force), D=Draft (not yet applicable)
- deadline: When effective (e.g. "2027-08-18" or "ab 2031")

If a value is not quantifiable, set min/max/nominal to null but still describe the requirement clearly.

Respond with JSON matching the schema exactly."""


LONG_CONTEXT_USER = """Product context:
- Product: {product_name}
- Category: {category}
- Description: {description}
- Target market: {target_market}
- Lifecycle focus: {lifecycle_focus}

Regulation: {regulation_name} ({regulation_full_name})

Complete regulation text:
---
{regulation_text}
---

Extract ALL product-relevant requirements from this regulation for the described product. Return JSON with a "requirements" array."""


# ---------------------------------------------------------------------------
# Template/Checklist extraction prompt
# ---------------------------------------------------------------------------

TEMPLATE_SYSTEM = f"""You are an expert regulatory engineer. For each Main Characteristic category given, search the regulation text for relevant product requirements and constraints.

{TUM_CATEGORIES}

{QUALITY_CRITERIA}

For each category where you find relevant requirements:
- Extract specific, quantifiable requirements where possible
- Use min/max/nominal values with units
- Reference the exact article/paragraph

If a category has NO relevant requirements in this regulation, skip it entirely.

REQUIREMENT TYPES:
- R: Mandatory requirement (shall/must)  
- BC: Boundary condition (fixed constraint)
- O: Objective/target (should/recommendation)
- DS: Design specification (derived)

Respond with JSON matching the schema exactly."""


TEMPLATE_USER = """Product context:
- Product: {product_name}
- Category: {category}
- Description: {description}

Regulation: {regulation_name}

Check the following Main Characteristics for this product:
{checklist_categories}

Regulation text (relevant sections):
---
{regulation_text}
---

For each characteristic listed, extract any product-relevant requirements. Return JSON with a "requirements" array."""


# ---------------------------------------------------------------------------
# RAG extraction prompt (for individual retrieved chunks)
# ---------------------------------------------------------------------------

RAG_SYSTEM = f"""You are an expert regulatory-to-engineering translator. You receive retrieved text chunks from a regulation that are potentially relevant to a product.

Analyze each chunk and extract product-relevant requirements in TUM Requirement List format.

{QUALITY_CRITERIA}

Only extract requirements that directly affect product design, materials, manufacturing, or testing. Skip chunks that are purely administrative/procedural.

REQUIREMENT TYPES:
- R: Mandatory requirement (shall/must) — Priority 1
- BC: Boundary condition — Priority 1  
- O: Objective/target — Priority 2-3
- DS: Design specification — Priority 1-2

Respond with JSON matching the schema exactly. If a chunk contains no product-relevant requirements, return an empty "requirements" array."""


RAG_USER = """Product context:
- Product: {product_name}
- Category: {category}
- Description: {description}

Retrieved regulatory text chunks:
---
{chunks}
---

Extract product-relevant requirements from these chunks. Return JSON with a "requirements" array and "regulation_name"."""
