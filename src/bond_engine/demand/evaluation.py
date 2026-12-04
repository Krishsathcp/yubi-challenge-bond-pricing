"""Deterministic demand evaluation and ordered price shocks."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, DecimalException, localcontext

from bond_engine.demand.estimation import ElasticityEstimate
from bond_engine.demand.models import DemandModelParameters, DemandScope, PriceBasis, QuantityUnit
from bond_engine.models.decimal_policy import working_context
from bond_engine.models.exceptions import NumericalDomainError

DemandModel = DemandModelParameters | ElasticityEstimate
DEFAULT_PRICE_SHOCKS = tuple(Decimal(value) for value in (-20, -10, -5, -1, 0, 1, 5, 10, 20))


@dataclass(frozen=True, slots=True)
class DemandEstimate:
    scope: DemandScope
    price: Decimal
    quantity: Decimal
    elasticity: Decimal
    derivative: Decimal
    classification: str
    model_type: str
    indicative_value: Decimal | None
    price_quantity_index: Decimal | None
    diagnostics: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DemandScenarioResult:
    shock_type: str
    shock: Decimal
    base: DemandEstimate
    scenario: DemandEstimate | None = None
    absolute_price_change: Decimal | None = None
    percentage_price_change: Decimal | None = None
    absolute_quantity_change: Decimal | None = None
    percentage_quantity_change: Decimal | None = None
    error: str | None = None


def _positive(value: Decimal, name: str) -> None:
    if not isinstance(value, Decimal) or not value.is_finite() or value <= 0:
        raise NumericalDomainError(f"{name} must be a strictly positive finite Decimal.")


def evaluate_demand(
    model: DemandModel, price: Decimal, *, face_value: Decimal | None = None
) -> DemandEstimate:
    _positive(price, "Demand price")
    if face_value is not None:
        _positive(face_value, "Face value")
    with localcontext(working_context()):
        try:
            return _evaluate(model, price, face_value)
        except DecimalException as exc:
            raise NumericalDomainError(
                "Demand evaluation exceeded the Decimal numerical domain."
            ) from exc


def _evaluate(model: DemandModel, price: Decimal, face: Decimal | None) -> DemandEstimate:
    diagnostics = []
    if isinstance(model, DemandModelParameters):
        kind = "CONSTANT_ELASTICITY"
        elasticity = model.elasticity
        quantity = model.baseline_quantity
        if elasticity and price != model.baseline_price:
            quantity *= (price / model.baseline_price) ** elasticity
    else:
        kind = "LOG_LOG_OLS_GEOMETRIC"
        elasticity = Decimal(str(model.elasticity))
        adjusted = Decimal(str(model.relative_log_intercept))
        quantity = (
            model.reference_quantity
            * (adjusted + elasticity * (price / model.reference_price).ln()).exp()
        )
        if not model.price_range[0] <= price <= model.price_range[1]:
            diagnostics.append("Price lies outside the calibration range.")
    if not quantity.is_finite() or quantity <= 0:
        raise NumericalDomainError(
            "Predicted quantity is outside positive Decimal representability."
        )
    if elasticity > 0:
        diagnostics.append("Positive-slope demand.")
    if elasticity == 0:
        classification = "PERFECTLY_INELASTIC"
    elif elasticity.copy_abs() < 1:
        classification = "INELASTIC"
    elif elasticity.copy_abs() == 1:
        classification = "UNIT_ELASTIC"
    else:
        classification = "ELASTIC"
    value, index = _value(model.scope, price, quantity, face)
    return DemandEstimate(
        model.scope,
        price,
        quantity,
        elasticity,
        elasticity * quantity / price,
        classification,
        kind,
        value,
        index,
        tuple(diagnostics),
    )


def _value(
    scope: DemandScope,
    price: Decimal,
    quantity: Decimal,
    face: Decimal | None,
) -> tuple[Decimal | None, Decimal | None]:
    product = price * quantity
    if scope.price_basis is PriceBasis.CLEAN_PER_100:
        if scope.quantity_unit is QuantityUnit.FACE_NOTIONAL:
            return product / 100, None
        return (product * face / 100, None) if face is not None else (None, product)
    if scope.quantity_unit is QuantityUnit.BOND_UNITS:
        return product, None
    return (product / face, None) if face is not None else (None, product)


def evaluate_scenario(
    model: DemandModel,
    base: DemandEstimate,
    price: Decimal,
    shock: Decimal,
    shock_type: str,
    *,
    face_value: Decimal | None = None,
) -> DemandScenarioResult:
    try:
        result = evaluate_demand(model, price, face_value=face_value)
        with localcontext(working_context()):
            dp, dq = result.price - base.price, result.quantity - base.quantity
            return DemandScenarioResult(
                shock_type,
                shock,
                base,
                result,
                dp,
                dp / base.price * 100,
                dq,
                dq / base.quantity * 100,
            )
    except (NumericalDomainError, DecimalException) as exc:
        return DemandScenarioResult(shock_type, shock, base, error=str(exc))


def price_scenarios(
    model: DemandModel,
    price: Decimal,
    shocks: Sequence[Decimal] = DEFAULT_PRICE_SHOCKS,
    *,
    face_value: Decimal | None = None,
) -> tuple[DemandScenarioResult, ...]:
    base = evaluate_demand(model, price, face_value=face_value)
    rows = []
    with localcontext(working_context()):
        for shock in shocks:
            if not isinstance(shock, Decimal) or not shock.is_finite():
                raise NumericalDomainError("Price shocks must be finite Decimal percentages.")
            try:
                scenario_price = price if not shock else price * (1 + shock / 100)
            except DecimalException as exc:
                rows.append(DemandScenarioResult("PRICE_PERCENT", shock, base, error=str(exc)))
            else:
                rows.append(
                    evaluate_scenario(
                        model, base, scenario_price, shock, "PRICE_PERCENT", face_value=face_value
                    )
                )
    return tuple(rows)
