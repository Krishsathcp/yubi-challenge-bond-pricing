"""Midpoint elasticity and centered binary64 log-log regression."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, DecimalException, localcontext
from math import isfinite, sqrt

import numpy as np

from bond_engine.demand.models import DemandScope, DemandSeries
from bond_engine.models.decimal_policy import working_context
from bond_engine.models.exceptions import InvalidDateRangeError, NumericalDomainError


@dataclass(frozen=True, slots=True)
class ArcElasticity:
    scope: DemandScope
    observation_ids: tuple[str, str]
    elasticity: Decimal
    quantity_midpoint_change: Decimal
    price_midpoint_change: Decimal


@dataclass(frozen=True, slots=True)
class ElasticityEstimate:
    scope: DemandScope
    sample_size: int
    latest_observation_date: date
    price_range: tuple[Decimal, Decimal]
    quantity_range: tuple[Decimal, Decimal]
    intercept: float
    elasticity: float
    r_squared: float | None
    residual_sum_squares: float
    residual_standard_error: float
    elasticity_standard_error: float | None
    reference_price: Decimal
    reference_quantity: Decimal
    relative_log_intercept: float
    diagnostics: tuple[str, ...]
    numerical_policy: str = "FLOAT64_CENTERED_OLS"
    prediction_semantics: str = "GEOMETRIC_SCALE"


def _check_as_of(series: DemandSeries, as_of: date | None) -> date:
    latest = max(row.observation_date for row in series.observations)
    if as_of is not None and latest > as_of:
        raise InvalidDateRangeError("Demand series contains observations after the as-of date.")
    return latest


def arc_elasticity(
    series: DemandSeries,
    first_id: str,
    second_id: str,
    *,
    as_of: date | None = None,
) -> ArcElasticity:
    """Compute midpoint changes using observations from the same validated series."""
    _check_as_of(series, as_of)
    rows = {row.observation_id: row for row in series.observations}
    if first_id not in rows or second_id not in rows:
        raise NumericalDomainError("Arc endpoints must both exist in the selected series.")
    first, second = rows[first_id], rows[second_id]
    if first.price == second.price or (first.quantity == second.quantity == 0):
        raise NumericalDomainError(
            "Arc elasticity requires different prices and nonzero mean quantity."
        )
    with localcontext(working_context()):
        try:
            dp = 2 * (second.price - first.price) / (second.price + first.price)
            dq = 2 * (second.quantity - first.quantity) / (second.quantity + first.quantity)
            return ArcElasticity(series.scope, (first_id, second_id), dq / dp, dq, dp)
        except DecimalException as exc:
            raise NumericalDomainError(
                "Arc elasticity exceeded the Decimal numerical domain."
            ) from exc


def fit_log_log(series: DemandSeries, *, as_of: date | None = None) -> ElasticityEstimate:
    """Fit OLS in centered log coordinates with classical model-based uncertainty."""
    latest = _check_as_of(series, as_of)
    rows = series.observations
    if len(rows) < 3 or any(row.quantity <= 0 for row in rows):
        raise NumericalDomainError(
            "Log-log regression requires at least three strictly positive quantities."
        )
    first = rows[0]
    try:
        with localcontext(working_context()):
            x = np.array([float((row.price / first.price).ln()) for row in rows], dtype=np.float64)
            y = np.array(
                [float((row.quantity / first.quantity).ln()) for row in rows], dtype=np.float64
            )
            log_price = float(first.price.ln())
            log_quantity = float(first.quantity.ln())
    except (DecimalException, OverflowError) as exc:
        raise NumericalDomainError("Regression inputs exceed the supported log domain.") from exc
    if not np.isfinite(x).all() or not np.isfinite(y).all():
        raise NumericalDomainError("Regression log inputs must be finite.")
    if np.ptp(x) <= 1e-12:
        raise NumericalDomainError("Regression price log range must exceed 1e-12.")
    mx, my = float(x.mean()), float(y.mean())
    centered_x, centered_y = x - mx, y - my
    xx = float(np.sum(centered_x**2))
    yy = float(np.sum(centered_y**2))
    slope = float(np.sum(centered_x * centered_y)) / xx
    relative_alpha = my - slope * mx
    alpha = log_quantity + relative_alpha - slope * log_price
    rss = float(np.sum((centered_y - slope * centered_x) ** 2))
    sigma = sqrt(rss / (len(rows) - 2))
    r2 = None if yy == 0 else 1 - rss / yy
    diagnostics = [
        "Observational association under the fitted model.",
        "Classical coefficient SE assumes independent homoskedastic log errors.",
    ]
    if series.scope.source_type.value == "synthetic":
        diagnostics.append("Synthetic calibration. No inference about actual investors.")
    stderr = None
    if sigma <= 1e-14 * max(1.0, float(np.max(np.abs(y)))):
        diagnostics.append("Coefficient SE unavailable: residual variation is at numerical floor.")
    else:
        stderr = sigma / sqrt(xx)
    if r2 is None:
        diagnostics.append("R-squared unavailable for constant log quantity.")
    if slope > 0:
        diagnostics.append("Positive-slope demand estimate.")
    if not all(
        isfinite(number)
        for number in (alpha, slope, relative_alpha, rss, sigma, r2 or 0, stderr or 0)
    ):
        raise NumericalDomainError("Regression produced non-finite statistics.")
    return ElasticityEstimate(
        series.scope,
        len(rows),
        latest,
        (min(row.price for row in rows), max(row.price for row in rows)),
        (min(row.quantity for row in rows), max(row.quantity for row in rows)),
        alpha,
        slope,
        r2,
        rss,
        sigma,
        stderr,
        first.price,
        first.quantity,
        relative_alpha,
        tuple(diagnostics),
    )
