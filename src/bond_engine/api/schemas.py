"""Typed Pydantic request and response schemas for the FastAPI layer."""

from __future__ import annotations

from typing import Annotated, Literal, get_type_hints

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, create_model

from bond_engine.analytics.scenarios import AnalyticsResult
from bond_engine.api.services import validate_bond_work
from bond_engine.batch import BatchMode, ErrorPolicy
from bond_engine.batch.engine import BatchRow, CacheStats
from bond_engine.demand.estimation import ElasticityEstimate
from bond_engine.demand.evaluation import DemandEstimate, DemandScenarioResult
from bond_engine.demand.integration import BondDemandResult
from bond_engine.demand.models import DemandModelParameters, DemandSeries
from bond_engine.market_data.models import MarketSnapshot
from bond_engine.models.bonds import BondSpec
from bond_engine.models.enums import CompoundingConvention, DayCountConvention
from bond_engine.models.types import FiniteDecimal, NonEmptyStr, StrictDate
from bond_engine.models.valuation import ValuationContext
from bond_engine.pricing import PricingResult
from bond_engine.schedules import CashFlow


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


RequestBond = Annotated[BondSpec, AfterValidator(validate_bond_work)]


def _view(name, engine_type, **overrides):
    fields = {key: (annotation, ...) for key, annotation in get_type_hints(engine_type).items()}
    return create_model(name, **(fields | overrides))


# Use the engine field types, with payment detail omitted for compact wire responses.
_detail_fields = {
    name: (
        get_type_hints(PricingResult)[name] | None,
        Field(default=None, exclude_if=lambda v: v is None),
    )
    for name in ("present_values", "accruals")
}
PriceView = _view("PriceView", PricingResult, **_detail_fields)
AnalyticsView = _view("AnalyticsView", AnalyticsResult, base_price=(PriceView, ...))
DemandBondView = _view("DemandBondView", BondDemandResult, pricing=(PriceView, ...))


class DemandPortfolioResponse(BaseModel):
    snapshot_id: str
    valuation_date: str
    settlement_date: str
    count: int
    bonds: list[DemandBondView]


class DemandEvaluationResponse(BaseModel):
    estimate: DemandEstimate
    scenarios: list[DemandScenarioResult] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )


class DemandFitResponse(BaseModel):
    fit: ElasticityEstimate
    prediction: DemandEstimate | None = Field(default=None, exclude_if=lambda v: v is None)


class SampleBondsResponse(BaseModel):
    provenance: str
    count: int
    bonds: list[BondSpec]


class SamplesResponse(BaseModel):
    provenance: str
    bonds: list[BondSpec]
    market: MarketSnapshot
    context: ValuationContext
    demand_models: list[DemandModelParameters]
    demand_observations: list[DemandSeries]


class HealthResponse(BaseModel):
    status: str
    package_name: str
    version: str
    engine_phase: str
    prototype_notice: str


class CapabilitiesResponse(BaseModel):
    phase: str
    pricing_implemented: bool
    batch_implemented: bool
    demand_implemented: bool
    supported_bond_types: list[str]
    supported_day_counts: list[str]
    supported_business_day_conventions: list[str]
    supported_frequencies: list[str]
    supported_stubs: list[str]
    supported_compounding: list[str]
    batch_modes: list[str]
    error_policies: list[str]
    prototype_limits: dict[str, int]
    known_limitations: list[str]


class ValidateRequest(InputModel):
    check_schedules: bool = False
    bonds: list[RequestBond] | None = None
    bonds_csv: str | None = None
    market: MarketSnapshot | None = None
    context: ValuationContext | None = None


class ValidateResponse(BaseModel):
    valid: bool
    bonds_count: int | None = None
    by_type: dict[str, int] | None = None
    currencies: list[str] | None = None
    snapshot_id: str | None = None
    valuation_date: str | None = None
    settlement_date: str | None = None
    cross_check: str | None = None


class CashFlowsRequest(InputModel):
    bond: RequestBond
    market: MarketSnapshot | None = None
    context: ValuationContext | None = None


class CashFlowsResponse(BaseModel):
    bond_id: str
    currency: str
    settlement_date: str | None = None
    eligible_count: int
    cash_flows: list[CashFlow]


class PriceRequestPayload(InputModel):
    bond: RequestBond
    market: MarketSnapshot | None = None
    context: ValuationContext | None = None
    annual_yield: FiniteDecimal | None = None
    yield_day_count: DayCountConvention | None = None
    yield_compounding: CompoundingConvention | None = None
    compounding_frequency: int | None = Field(default=None, ge=1, le=12)
    discount_curve_id: str | None = None
    include_details: bool = True


class PriceResponse(BaseModel):
    pricing_implemented: bool = True
    execution_path: str = "DECIMAL_REFERENCE"
    result: PriceView


class BatchRequestPayload(InputModel):
    bonds: list[RequestBond] | None = None
    bonds_csv: str | None = None
    market: MarketSnapshot | None = None
    context: ValuationContext | None = None
    mode: BatchMode = BatchMode.AUTO
    chunk_size: int = Field(default=1000, ge=1, le=5000)
    include_details: bool = False
    error_policy: ErrorPolicy = ErrorPolicy.COLLECT_ERRORS
    annual_yield: FiniteDecimal | None = None
    compounding_frequency: int | None = Field(default=None, ge=1, le=12)


class BatchResponse(BaseModel):
    requested_mode: str
    method: str
    chunk_size: int
    valuation_date: str
    settlement_date: str
    snapshot_id: str | None
    total_positions: int
    succeeded_positions: int
    failed_positions: int
    path_counts: dict[str, int]
    fallback_reasons: dict[str, int]
    elapsed_ms: float
    throughput_bonds_per_sec: float
    rows: list[BatchRow]
    schedule_cache: CacheStats
    discount_cache: CacheStats
    fixing_projection_cache: CacheStats


class AnalyticsRequestPayload(InputModel):
    bond: RequestBond
    market: MarketSnapshot | None = None
    context: ValuationContext | None = None
    target_price: FiniteDecimal | None = None
    quote_basis: Literal["PER_100", "TOTAL_MONETARY"] = "PER_100"
    price_type: Literal["CLEAN", "DIRTY"] = "DIRTY"
    yield_day_count: DayCountConvention | None = None
    yield_compounding: CompoundingConvention | None = None
    compounding_frequency: int | None = Field(default=None, ge=1, le=12)
    shocks_bps: list[FiniteDecimal] | None = None


class AnalyticsResponse(BaseModel):
    yield_assumption: str
    result: AnalyticsView


class DemandEvaluateRequest(InputModel):
    model: DemandModelParameters
    price: FiniteDecimal
    face_value: FiniteDecimal | None = None
    shocks: list[FiniteDecimal] | None = None


class DemandArcRequest(InputModel):
    series: DemandSeries
    first_id: NonEmptyStr
    second_id: NonEmptyStr
    as_of: StrictDate | None = None


class DemandFitRequest(InputModel):
    series: DemandSeries
    as_of: StrictDate | None = None
    predict_price: FiniteDecimal | None = None


class DemandPortfolioRequest(InputModel):
    bonds: list[RequestBond] | None = None
    market: MarketSnapshot | None = None
    context: ValuationContext | None = None
    models: list[DemandModelParameters] | None = None
    observations: list[DemandSeries] | None = None
    fit_series_ids: list[str] | None = None
    convert_price: bool = False
    yield_day_count: DayCountConvention | None = None
    yield_compounding: CompoundingConvention | None = None
    compounding_frequency: int | None = Field(default=None, ge=1, le=12)
    rate_shocks_bps: list[FiniteDecimal] | None = None


class BenchmarkWorkload(BaseModel):
    family: str
    bonds: int
    cash_flows: int
    unique_schedule_signatures: int
    decimal_median_s: float
    hybrid_median_s: float
    speedup: float
    bonds_per_sec: int
    flows_per_sec: int


class BenchmarkEvidence(BaseModel):
    source_document: str
    provenance: str
    market_data: str
    environment: dict[str, str | int]
    methodology: str
    workloads: list[BenchmarkWorkload]
    kernel_median_ms_at_100k: dict[str, float]
    memory_at_100k_mib: dict[str, float]
    numerical_verification: dict[str, int]


class ValidationEvidence(BaseModel):
    source_document: str
    provenance: str
    historical_phase9_counts: dict[str, int | float]
    tolerance_policy: dict[str, str]
    determinism_and_precision: dict[str, str]
    supported_scope: list[str]
    known_limitations: list[str]
