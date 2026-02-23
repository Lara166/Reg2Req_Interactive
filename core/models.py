"""Pydantic models for TUM Requirement List format.

Based on the MPD (Methoden der Produktentwicklung) lecture at TUM,
specifically section 2.6.7 "Requirement List" (Pahl & Beitz standard).

Output schema maps regulatory text into engineering requirements with
quantifiable values (min/max/nominal + unit).
"""
from __future__ import annotations

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class RequirementType(str, Enum):
    """Requirement types from TUM MPD methodology."""
    R = "R"       # Requirement (Forderung) — must be met
    BC = "BC"     # Boundary Condition (Randbedingung) — fixed constraint
    O = "O"       # Objective (Wunsch) — should/nice-to-have
    DS = "DS"     # Design Specification — derived/allocated requirement


class MainCharacteristic(str, Enum):
    """17 Main Characteristics from TUM MPD Checklist (Pahl & Beitz).

    Used as category taxonomy for requirements.
    """
    GEOMETRY = "Geometry"
    KINEMATICS = "Kinematics"
    STRENGTH = "Strength"
    ENERGY = "Energy"
    MATERIALS = "Materials"
    SIGNAL = "Signal"
    SAFETY = "Safety"
    ERGONOMICS = "Ergonomics"
    PRODUCTION = "Production"
    REGULATIONS = "Regulations"
    ASSEMBLY = "Assembly"
    TRANSPORT = "Transport"
    HANDLING = "Handling"
    MAINTENANCE = "Maintenance"
    RECYCLING = "Recycling"
    COSTS = "Costs"
    DEADLINE = "Deadline"


class Priority(int, Enum):
    """Priority levels from TUM MPD format."""
    SHALL = 1       # Must — mandatory requirement
    SHOULD = 2      # Should — important but negotiable
    NICE_TO_HAVE = 3  # Nice-to-have


class Status(str, Enum):
    """Status from TUM MPD format."""
    ACTIVE = "A"    # Active — agreed between provider and receiver
    DRAFT = "D"     # Draft — preliminary, changes possible


# ---------------------------------------------------------------------------
# Core Requirement model (TUM format)
# ---------------------------------------------------------------------------

class Requirement(BaseModel):
    """Single requirement in TUM Requirement List format.

    Maps directly to the columns of the standard Requirement List table:
    ID | Type | Description | Variable | min | exact/nominal | max | Unit |
    What may happen when violated? | Source | Priority | Status | Deadline
    """
    id: str = Field(
        description="Hierarchical ID, e.g. R1.1, BC2.1, O3.1"
    )
    type: RequirementType = Field(
        description="R=Requirement, BC=Boundary Condition, O=Objective, DS=Design Spec"
    )
    description: str = Field(
        description="Clear, singular requirement description (max 2 sentences). "
                    "Must be verifiable, solution-neutral, free of hidden assumptions."
    )
    main_characteristic: MainCharacteristic = Field(
        description="Category from TUM MPD checklist (17 categories)"
    )
    variable: Optional[str] = Field(
        default=None,
        description="Engineering variable/symbol if quantifiable, e.g. m, T, c_Pb"
    )
    min_value: Optional[float] = Field(
        default=None,
        description="Minimum threshold value"
    )
    nominal_value: Optional[float] = Field(
        default=None,
        description="Exact/nominal value"
    )
    max_value: Optional[float] = Field(
        default=None,
        description="Maximum threshold value"
    )
    unit: Optional[str] = Field(
        default=None,
        description="Engineering unit, e.g. %, kg, mg/kg, °C, mm, N/mm"
    )
    violation_consequence: Optional[str] = Field(
        default=None,
        description="What may happen when violated? e.g. 'Product cannot be placed on EU market'"
    )
    source: str = Field(
        description="Regulation + Article reference, e.g. 'EU 2023/1542 Art. 8(1)'"
    )
    priority: Priority = Field(
        default=Priority.SHALL,
        description="1=Shall, 2=Should, 3=Nice-to-have"
    )
    status: Status = Field(
        default=Status.ACTIVE,
        description="A=Active (in force), D=Draft (not yet applicable)"
    )
    deadline: Optional[str] = Field(
        default=None,
        description="When the requirement becomes effective, e.g. '2027-08-18' or 'ab 2031'"
    )


# ---------------------------------------------------------------------------
# LLM response schema (what the LLM returns)
# ---------------------------------------------------------------------------

class LLMRequirement(BaseModel):
    """Schema for a single requirement as returned by the LLM.
    
    Simplified version without auto-generated ID (added post-hoc).
    """
    type: str = Field(description="R, BC, O, or DS")
    description: str = Field(description="Clear requirement text, max 2 sentences")
    main_characteristic: str = Field(description="One of the 17 TUM categories")
    variable: Optional[str] = Field(default=None)
    min_value: Optional[float] = Field(default=None)
    nominal_value: Optional[float] = Field(default=None)
    max_value: Optional[float] = Field(default=None)
    unit: Optional[str] = Field(default=None)
    violation_consequence: Optional[str] = Field(default=None)
    source: str = Field(description="Article reference from the regulation")
    priority: int = Field(default=1, description="1=Shall, 2=Should, 3=Nice-to-have")
    status: str = Field(default="A", description="A=Active, D=Draft")
    deadline: Optional[str] = Field(default=None)


class LLMExtractionResponse(BaseModel):
    """Complete LLM response for requirement extraction."""
    requirements: list[LLMRequirement] = Field(
        default_factory=list,
        description="List of extracted requirements in TUM format"
    )
    regulation_name: Optional[str] = Field(default=None)
    summary: Optional[str] = Field(
        default=None,
        description="Brief summary of what the regulation covers for this product"
    )


# ---------------------------------------------------------------------------
# Product Profile (stored in session state)
# ---------------------------------------------------------------------------

class ProductProfile(BaseModel):
    """User's product profile from the interactive questionnaire."""
    product_name: str = Field(description="Name of the product, e.g. 'E-Bike Battery Pack'")
    category: str = Field(description="Product category from sources.yaml")
    subcategory: Optional[str] = Field(default=None)
    target_market: str = Field(default="EU", description="Target market: EU, DE, or both")
    description: str = Field(
        default="",
        description="Free-text product description for LLM context"
    )
    lifecycle_focus: list[str] = Field(
        default_factory=lambda: ["design", "production"],
        description="Lifecycle phases: design, production, transport, use, recycling"
    )
    relevant_regulations: list[str] = Field(
        default_factory=list,
        description="Auto-filtered + manually adjusted regulation names"
    )


# ---------------------------------------------------------------------------
# Extraction Result (wraps requirements + metadata per approach)
# ---------------------------------------------------------------------------

class ExtractionResult(BaseModel):
    """Result from one extraction approach."""
    approach: str = Field(description="long_context, template, or rag")
    model: str = Field(description="LLM model used, e.g. gemini-2.5-flash")
    regulation: str = Field(description="Regulation name, e.g. BatteryReg")
    requirements: list[Requirement] = Field(default_factory=list)
    duration_seconds: float = Field(default=0.0)
    token_count: Optional[int] = Field(default=None)
    cost_estimate: Optional[float] = Field(default=None)
    error: Optional[str] = Field(default=None)
