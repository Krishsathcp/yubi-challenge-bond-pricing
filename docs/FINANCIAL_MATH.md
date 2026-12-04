# Financial Mathematics Specification

> **Implementation status:** Phase 7 implements economic demand elasticity separately from settlement pricing, implied yields, and interest-rate risk.

This document specifies the intended mathematical formulation, assumptions, applicability limits, and market conventions for `yubi-challenge-bond-pricing`.

---

## 1. Notation and Units

Unless explicitly stated otherwise in a `PricingResult`:

- $F$: Contractual face value ($F > 0$). Principal redemption is face value multiplied by the redemption factor.
- $t_v$: Explicit valuation date; $t_s$: Explicit settlement date ($t_s \ge t_v$).
- $c$: Annualized contractual coupon rate expressed as a decimal fraction (e.g., $0.075$ for $7.5\%$).
- $f$: Coupon payment frequency per year ($f \in \{1, 2, 4, 12\}$ for annual, semi-annual, quarterly, monthly).
- $t_i$: Payment date of the $i$-th future cash flow ($t_i > t_s$), for $i = 1, \dots, N$.
- $CF_i$: Total contractual cash flow paid at $t_i$ (coupon + any scheduled principal/redemption).
- $\alpha(d_1, d_2)$: Day-count fraction between dates $d_1$ and $d_2$ under the instrument's day-count convention.
- $y$: Annualized yield-to-maturity (decimal fraction) quoted on compounding frequency $m$ (default $m = f$ for conventional fixed-rate bonds).

---

## 2. Discount Factors and Present Value of Cash Flows

### 2.1 Curve-Based Present Value (General Instruments)

Given a zero/discount curve from a versioned `MarketSnapshot`, each cash flow $CF_i$ at payment date $t_i > t_s$ is discounted to settlement using the snapshot discount factor $DF(t_s, t_i) = DF(t_v, t_i) / DF(t_v, t_s)$:

$$PV_{\text{curve}}(t_s) = \sum_{i=1}^{N} CF_i \cdot DF(t_s, t_i)$$

If the curve provides continuously compounded zero rates $z(t)$, $DF(t_v, t) = \exp(-z(t) \cdot \tau(t_v, t))$. If discrete compounding with frequency $m$ is specified, $DF(t_v, t) = \left(1 + \frac{z(t)}{m}\right)^{-m \cdot \tau(t_v, t)}$.

### 2.2 Yield-Based Present Value (Conventional Fixed-Rate Bonds)

For a conventional fixed-rate bond priced at a flat yield $y$ with compounding frequency $m$ (typically $m = f$) and remaining period exponent $\tau_i$ measured in compounding periods from $t_s$ to $t_i$:

$$PV(y) = \sum_{i=1}^{N} \frac{CF_i}{\left(1 + \frac{y}{m}\right)^{\tau_i}}$$

When compounding matches regular coupon frequency and payment dates follow the yield convention's regular timeline, $\tau_i = w + (i - 1)$, where $w \in (0, 1]$ is the remaining fraction of the current coupon period. For other frequencies, stubs, or adjusted dates, derive the exponents from the instrument's yield convention.

**Applicability note:** Flat-YTM discounting assumes deterministic cash flows and a single constant yield across all maturities. It applies directly to option-free fixed-rate and zero-coupon bonds, whereas floating-rate notes (FRNs) require forward-rate projection on reset dates and discounting via the zero curve (plus discount margin when using an FRN DM model).

---

## 3. Coupon Payments

### 3.1 Fixed-Rate Bonds

For accrual period $[a_i^{\text{start}}, a_i^{\text{end}}]$:

$$\text{Coupon}_i = F \cdot c \cdot \alpha_{\text{coupon}}(a_i^{\text{start}}, a_i^{\text{end}})$$

Under `ACT/ACT ICMA` with regular periods, $\alpha_{\text{coupon}}$ equals $1 / f$ for full regular periods and uses the reference period convention for short/long stub periods. Under `30/360`, `ACT/360`, or `ACT/365 Fixed`, $\alpha_{\text{coupon}}$ equals the direct day-count fraction over the accrual period.

### 3.2 Zero-Coupon Bonds

Zero-coupon bonds generate one principal obligation equal to face value times redemption factor. Its contractual date is maturity, and the payment date uses the bond’s payment convention and calendar.

### 3.3 Floating-Rate Bonds (FRNs)

For each accrual period $[a_i^{\text{start}}, a_i^{\text{end}}]$ with reference rate fixing $r_i$ and quoted spread $s$:

$$\text{Coupon}_i = F \cdot \text{clamp}(r_i + s, \text{floor}, \text{cap}) \cdot \alpha(a_i^{\text{start}}, a_i^{\text{end}})$$

- Fixings strictly before the snapshot as-of date require an observation and raise `MissingHistoricalFixingError` if absent. On the as-of date, a supplied observation takes precedence and an absent observation is projected. Fixings after the snapshot are projected from the bound reference-index curve.
- Floor and cap apply to the all-in coupon rate after adding spread. The result may be negative. Projected floors and caps clamp the deterministic cash-flow scenario. Option time value is outside the model.

---

## 4. Accrued Interest

Let $[a_{\text{cur}}^{\text{start}}, a_{\text{cur}}^{\text{end}}]$ be the coupon accrual period containing $t_s$ (with $a_{\text{cur}}^{\text{start}} \le t_s < a_{\text{cur}}^{\text{end}}$):

$$AI(t_s) = F \cdot c \cdot \alpha_{\text{accrual}}(a_{\text{cur}}^{\text{start}}, t_s)$$

- Accrued interest is zero at the start of the accrual period. Adjusted payment dates can differ from accrual boundaries. Zero-coupon bonds have no coupon accrual in this model. For FRNs, use the applicable coupon rate for the current period, including the fixing or projection, spread, floor, and cap.
- For `ACT/ACT ICMA`, divide accrued days in a regular reference period by its actual length times $f$. For a stub crossing multiple notional reference periods, sum the fraction from each intersection using that period's denominator. See [ICMA Appendix A5](https://www.icmagroup.org/assets/documents/ICMA-PMH-Appendix-A5-March-2022.pdf).
- Ex-dividend conventions (if added for specific sovereign markets) must explicitly zero or negate accrued interest during the ex-dividend window rather than silently approximating.

---

## 5. Clean and Dirty Price

$$P_{\text{dirty}} = PV(t_s)$$

$$P_{\text{clean}} = P_{\text{dirty}} - AI(t_s)$$

The identity $P_{\text{dirty}} = P_{\text{clean}} + AI(t_s)$ applies to signed accrued interest in consistent units. Check it at working precision and account for output rounding when comparing published fields. Prices may be reported in currency units or per $100$ of face value ($100 \cdot P / F$).

---

## 6. Yield-to-Maturity (YTM)

Given a market or target dirty price $P_{\text{target}} > 0$ and deterministic cash flows $\{CF_i\}_{i=1}^N$ with $CF_i \ge 0$ and $CF_N > 0$, YTM $y^*$ solves:

$$f(y) = PV(y) - P_{\text{target}} = 0$$

- **Solver:** Deterministic safeguarded Newton-Raphson (using analytical $\frac{d PV}{d y}$) with a sign-changing bracket in $y > -m$ and a bisection or Brent fallback. For positive exponents and the stated cash-flow assumptions, PV decreases strictly from infinity to zero, giving a unique mathematical root. Report a convergence error if configured bounds cannot bracket it or the iteration limit is reached.
- **Applicability:** Strictly well-defined for fixed-rate and zero-coupon bonds with known future cash flows. For FRNs, YTM is only defined conditionally on projected forward coupons and should be clearly distinguished from discount margin (DM).

---

## 7. Duration, Convexity, and DV01

### 7.1 Macaulay Duration ($D_{\text{Mac}}$)

For conventional fixed-rate and zero-coupon bonds priced at yield $y$:

$$D_{\text{Mac}} = \frac{1}{P_{\text{dirty}}} \sum_{i=1}^{N} t_{y, i} \cdot PV_i(y)$$

where $t_{y, i} = \tau_i / m$ is time in years from settlement to cash flow $i$, and $PV_i(y) = CF_i / (1 + y/m)^{\tau_i}$. Throughout the yield-based risk formulas, $P_{\text{dirty}} = \sum_i PV_i(y)$ under the same yield convention. For a zero-coupon bond, $D_{\text{Mac}} = t_{y, 1}$ (remaining maturity in years).

### 7.2 Modified Duration ($D_{\text{mod}}$)

$$D_{\text{mod}} = -\frac{1}{P_{\text{dirty}}} \frac{\partial P_{\text{dirty}}}{\partial y} = \frac{D_{\text{Mac}}}{1 + y / m}$$

Under continuous compounding ($m \to \infty$), $D_{\text{mod}} = D_{\text{Mac}}$.

### 7.3 Convexity ($C$)

$$C = \frac{1}{P_{\text{dirty}}} \frac{\partial^2 P_{\text{dirty}}}{\partial y^2} = \frac{1}{P_{\text{dirty}} \left(1 + \frac{y}{m}\right)^2} \sum_{i=1}^{N} \frac{\tau_i (\tau_i + 1)}{m^2} \cdot PV_i(y)$$

### 7.4 Dollar Value of a Basis Point (DV01)

Analytical local DV01 (per 1 bp = $10^{-4}$ change in yield):

$$\text{DV01} = -\frac{\partial P_{\text{dirty}}}{\partial y} \cdot 10^{-4} = P_{\text{dirty}} \cdot D_{\text{mod}} \cdot 10^{-4}$$

And symmetric finite-difference parallel curve shift DV01 (applicable to both curve-priced fixed bonds and FRNs):

$$\text{DV01}_{\text{curve}} = \frac{PV(z - 1\text{ bp}) - PV(z + 1\text{ bp})}{2}$$

**Applicability distinction:** The closed-form metrics assume fixed cash flows invariant to yield changes. Phase 6 applies that assumption to FRN observed and projected amounts for both yield and discount-only shocks. Section 12 defines the implemented sensitivities. Reprojecting floating coupons under a shock is outside this model.

---

## 8. Price Elasticity of Demand vs. Yield Price Sensitivity

It is critical not to conflate **yield price sensitivity** with **economic price elasticity of demand**:

- **Yield price sensitivity (Modified Duration):** Measures how a bond's *fair price* $P$ changes with respect to *yield* $y$: $\frac{1}{P} \frac{\partial P}{\partial y} = -D_{\text{mod}}$ (a contractual discounting identity).
- **Economic price elasticity of demand ($\varepsilon_d$):** Measures how *investor quantity demanded* $Q$ responds to changes in *quoted market price* $P$ across an order book, primary issuance book-building, or secondary demand schedule:

$$\varepsilon_d = \frac{\partial Q / Q}{\partial P / P} = \frac{P}{Q} \frac{\partial Q}{\partial P}$$

For positive prices and quantities on a downward-sloping demand curve, $\varepsilon_d < 0$. For a bond whose price decreases with yield, demand increases with yield under the same curve. Percentage yield elasticity is undefined at zero yield and its sign depends on the sign of yield.

### Implemented Demand Models

Quantity is requested or indicated demand, expressed in bond units or face-value notional. Executed trade volume, order size, and investor demand measure different things. Price uses clean monetary value per bond or clean price per 100 face value. A consistently scaled price and quantity retain the same dimensionless elasticity.

The constant model gives $Q(P)=Q_0(P/P_0)^{\varepsilon}$ and $dQ/dP=\varepsilon Q(P)/P$ under the 28-digit Decimal policy. Its point elasticity is $\varepsilon$. Classification uses the exact magnitude of the coefficient, with zero perfectly inelastic, magnitudes below one inelastic, one unit elastic, and magnitudes above one elastic. Positive slopes are flagged. Constant elasticity is a local modeling assumption, especially for large shocks.

1. **Arc (Midpoint) Elasticity** between two observed price-quantity points $(P_1, Q_1)$ and $(P_2, Q_2)$:
   $$\varepsilon_{\text{arc}} = \frac{(Q_2 - Q_1) / \left(\frac{Q_1 + Q_2}{2}\right)}{(P_2 - P_1) / \left(\frac{P_1 + P_2}{2}\right)}$$
2. **Log-Linear Regression Elasticity** over $K \ge 3$ strictly positive observations $\{(P_k, Q_k)\}_{k=1}^K$ via deterministic ordinary least squares on $\ln Q_k = \alpha + \varepsilon_d \ln P_k + u_k$.

The midpoint rejects equal prices and two zero quantities. Reversing endpoints preserves the estimate. See [OpenStax midpoint elasticity](https://openstax.org/books/principles-economics-2e/pages/5-1-price-elasticity-of-demand-and-price-elasticity-of-supply).

Log-log regression starts with Decimal logs relative to a reference observation, then centers the binary64 offsets. It computes $\hat\varepsilon=S_{xy}/S_{xx}$ and rejects a log-price range of $10^{-12}$ or less. It requires at least three positive quantities. The residual standard error is $\sqrt{RSS/(n-2)}$, and the classical coefficient standard error divides it by $\sqrt{S_{xx}}$. It assumes independent homoskedastic log errors and correct model specification. At negligible residual variation, the coefficient standard error is unavailable. Constant log quantity makes $R^2$ undefined. Coefficient uncertainty differs from uncertainty in mean demand and in a future individual observation. The engine supplies neither prediction intervals nor confidence intervals. See [NIST least squares](https://www.itl.nist.gov/div898/handbook/pmd/section4/pmd431.htm?pageid=293&pg=page&s=1406).

Fitted prediction exponentiates the fitted log directly. It is a geometric-scale estimate and uses no arithmetic-mean bias correction. Prices outside calibration range are flagged. Observational OLS can reflect omitted variables, price-demand simultaneity, credit risk, rates, liquidity, investor segmentation, regime changes, and sparse observations. A high fit statistic establishes neither causality nor out-of-sample forecast quality. See [UCLA log regression interpretation](https://stats.oarc.ucla.edu/other/mult-pkg/faq/general/faqhow-do-i-interpret-a-regression-model-when-some-variables-are-log-transformed/).

### Provenance Requirement

Phase 7 labels are `observed`, `synthetic`, and `assumed`. Calibration requires observed or synthetic data. Supplied model coefficients use assumed or synthetic provenance. Future rows fail an explicit as-of cut. Synthetic fixture formulas and perturbations are documented in the [input schema](DOMAIN_AND_INPUT_SCHEMA.md#demand-series-and-model-inputs). Legacy snapshots retain the previous simulated label.

### Demand from prices and scenarios

The integration uses market clean price per 100 by default. Explicit conversion permits clean monetary price per bond. Yield and curve shocks enter the demand model through exact Phase 6 clean-price repricing with coupon amounts frozen. Direct effects of yields on investor demand and any feedback into fair value are outside the model.

For bond units and per-100 pricing, indicative value is $P Q F/100$. For face notional and per-100 pricing, it is $P Q/100$. Monetary pricing uses $P Q$ for bond units and $P Q/F$ for face notional. Missing conversion inputs leave a price-times-quantity index. Indicative value is a model output without execution or revenue semantics.

---

## 9. Implemented Market Conventions

### Day-Count Conventions

| Convention | Definition | Typical Use |
| --- | --- | --- |
| `ACT/360` | $\frac{\text{actual days}(d_1, d_2)}{360}$ | Money markets, USD/EUR FRNs |
| `ACT/365F` | $\frac{\text{actual days}(d_1, d_2)}{365}$, including in leap years | Instruments specifying a fixed 365-day basis |
| `ACT/ACT ISDA` | Split at January 1 boundaries and sum the days in each segment divided by 365 or 366 for that segment's Gregorian year | Instruments specifying ISDA |
| `ACT/ACT ICMA` | Sum overlap days divided by reference-period days times coupon frequency for each reference period | Instruments specifying ICMA |
| `30U/360` | US basis with optional February end-of-month adjustments | Instruments specifying US 30/360 |
| `30E/360` | Eurobond basis ($\min(D_1, 30)$, $\min(D_2, 30)$) | Instruments that specify Eurobond basis |

Resolve Indian G-Sec conventions against the applicable instrument terms and market rules before adding market presets. See [ISDA day-count references](https://www.isda.org/2009/10/02/market-practice-statement/) and the [ISDA convention comparison](https://www.isda.org/a/HAxgE/ISDA-Response-to-ROC-CDEv3-Consultation-103122.pdf#page=15).

`year_fraction` accepts an ordered `[start, end)` date interval. Reversed dates raise `InvalidDateRangeError` for every convention. Equal dates return zero for valid inputs, including valid frequency and coverage for ICMA. The implementation combines exact rational contributions before one `Decimal` division with 28 significant digits, half-even rounding, exponent bounds −999999 to 999999, no clamp, and traps for invalid operations, zero division, overflow, and inexact underflow. Monetary rounding is a separate step.

Both 30/360 variants return $[360(Y_2-Y_1)+30(M_2-M_1)+D'_2-D'_1]/360$. For `30U/360`, first apply February adjustments only when `end_of_month=True`: set the ending day to 30 if both dates are final February days, and the starting day to 30 if the start is a final February day. Then set an ending 31 to 30 if the adjusted starting day is at least 30. Finally set a starting 31 to 30. With `end_of_month=False` (the default), only the 31st rules apply. `30E/360` clips each day independently to 30, including when the flag is true.

For ICMA, the schedule supplies an ordered, contiguous partition of `ReferencePeriod(start, end)` pairs from the contractual unadjusted roll anchors, with the periodic `CouponFrequency`. A short stub uses its full notional period. A long stub uses the partial and adjacent full periods' references, including any boundary outside the actual accrual interval. The day-count implementation validates tenor and complete coverage. See [ICMA Appendix A5](https://www.icmagroup.org/assets/documents/ICMA-PMH-Appendix-A5-March-2022.pdf).

### Business-Day & Scheduling Conventions

- **`Following`:** Roll forward to the next good business day.
- **`Modified Following`:** Roll forward unless doing so crosses into the next calendar month, in which case roll backward (`Preceding`).
- **`Preceding`:** Roll backward to the previous good business day.
- **`Modified Preceding`:** Roll backward unless this crosses a calendar month, then apply Following from the original date.
- **`Unadjusted`:** Keep unadjusted calendar dates even if non-business days.

`add_months` accepts signed calendar-month offsets. It clips the anchor's day to the target month's length, and preserves calendar month-end when enabled and the anchor is at month-end. Generate each schedule date directly from the contractual anchor and its total offset to avoid drift after February. Calendar month-end is the month's final Gregorian day. Last business day is the final eligible date under a specified calendar.

`HolidayCalendar` uses explicit holiday dates and configurable weekend weekdays (`Monday=0`). `is_holiday` checks explicit membership, and `is_business_day` excludes both holidays and weekends. Covered dates are inclusive. Unknown IDs, exhausted coverage, and business-day searches beyond the Gregorian range raise `CalendarError`. `UNADJUSTED` returns the input without consulting coverage. Modified rolls check coverage in the primary direction before deciding whether to use the opposite direction.

`WEEKENDS_ONLY` uses Saturday and Sunday across the Python date range. `SYNTH_INR`, `SYNTH_USD`, and `SYNTH_EUR` cover 2023-01-01 through 2033-12-31. They use selected fixed-date holidays with no substitute observance rules. These calendars are synthetic fixtures for sample bonds. Production use requires supplied holiday data for the actual calendar.

`advance` counts eligible dates strictly after or before the input for nonzero offsets. Zero uses Following. `calculate_settlement_date` uses the same counting rule with a nonnegative lag, so a T+0 nonbusiness date rolls forward. The helper derives a separate date and leaves an explicit `ValuationContext.settlement_date` in force.

### Independent reference checks

QuantLib 1.44 comparisons use `Actual360(False)`, standard `Actual365Fixed`, `ActualActual.ISDA`, schedule-aware `ActualActual.ISMA` for matching unadjusted regular and stub structures, `Thirty360.USA` for the enabled February rules, `Thirty360.BondBasis` for the disabled rules, and `Thirty360.European`. Year fractions use absolute tolerance `1e-14` after converting the oracle float via its decimal string. Calendar adjustments and advances must match exact dates in an equivalent bespoke QuantLib calendar with the same weekend and holiday sets. Tests leave the global evaluation date untouched. See [QuantLib Actual/Actual implementation](https://raw.githubusercontent.com/lballabio/QuantLib/v1.44/ql/time/daycounters/actualactual.cpp) and [QuantLib Thirty360 implementation](https://raw.githubusercontent.com/lballabio/QuantLib/v1.44/ql/time/daycounters/thirty360.cpp).

## 10. Implemented Schedules and Cash Flows

### Contractual grids and entitlement

`generate_coupon_schedule` uses the dated date, or issue when dated date is absent, as the accrual start. `NONE` and back stubs build forward from that start. Front stubs build backward from contractual maturity. The tenor is 12, 6, 3, or 1 calendar month for annual, semiannual, quarterly, or monthly coupons. Every offset is calculated from the original roll anchor, including month-end handling. `NONE` requires an exact grid. A short stub retains the partial period. A long stub combines the partial period and its nearest complete period. A declared stub with no partial period raises an error. Explicit first and penultimate dates constrain the generated grid. An incompatible date or a combination requiring a second irregular edge raises `InvalidBondTermsError`.

Payment conventions apply after generation and never change an accrual boundary or ICMA reference period. Each coupon is a distinct obligation, even when adjusted payments coincide. Principal is a separate obligation at adjusted maturity. `generate_cash_flows` returns the full contract when no context is supplied. With a context, it filters by `payment_date > settlement_date` before resolving floating coupons. Settlement before issue raises `InvalidDateRangeError`. Contractual maturity alone does not terminate entitlement when payment rolls later. After the last payment the result is empty. Ordering is by payment date, contractual date, and coupon before principal on ties. The model assumes coupon entitlement follows payment date and has no ex-coupon terms.

Coupon products use the computed accrual fraction and an exact intermediate product within the supported arithmetic range, then round once to the established 28-digit Decimal working precision. No currency minor-unit rounding is applied. Cash flows carry the bond currency. Their amounts are undiscounted.

### Floating resets and projection

The supported FRN has a single reset in advance per coupon. The fixing calendar and reset business-day convention roll the accrual start into the reset date and roll the accrual end into the projection end. Both must be business days and the adjusted projection interval must be strictly positive. The fixing is the reset date minus the fixing lag in fixing-calendar business days. Zero lag uses the adjusted reset date. Coupon accrual still uses the original, unadjusted period. Reset-in-arrears, independent index value-date offsets, averaging, and overnight compounding are outside the contract.

Rates are tagged `OBSERVED` or `PROJECTED`. The snapshot’s as-of date governs fixing availability, including when valuation is later. A missing same-day fixing can be projected because date-only inputs do not specify publication time. A missing earlier fixing is an error. For a discount-factor or zero-rate projection curve, the period rate is $(DF(t_1)/DF(t_2)-1)/\alpha_{index}(t_1,t_2)$ on the adjusted projection interval. `ProjectionCurveBinding.index_day_count` declares the quotation basis independently of both the curve time basis and the bond coupon basis. Currency is checked at lookup. Each index must have its own binding when projection is needed.

### Curve evaluation

Supported curve time and index bases are ACT/360, ACT/365F, and ACT/ACT ISDA. Discount factors are anchored at 1 and requests before the anchor fail. Negative rates and discount factors above 1 are valid. Factors must be finite and positive.

| Stored values | Interpolation and coverage |
| --- | --- |
| Discount factors | `LOG_LINEAR_DF` interpolates the log of discount factors by curve year fraction and preserves exact nodes. The anchor is available even if omitted from the nodes. `NONE` ends coverage at the last node. `FLAT_ZERO` extends the final continuously compounded zero rate implied by the last positive-time factor. |
| Zero rates | `LINEAR_ZERO` interpolates zero quotes in curve time. Outside the node range, `NONE` rejects a request, `FLAT_ZERO` holds the nearest quote, and `LINEAR_ZERO` extends the nearest segment using at least two nodes. The anchor discount factor is always 1. |
| Period forward quotes | `PIECEWISE_CONSTANT_FORWARD` steps by period start, within the range of quoted start dates. Quotes are simple rates for precisely `forward_tenor_months` calendar months using a clipped month shift. `NONE` is required for extrapolation. An interval that differs from this tenor or requires a different business-day tenor rule needs a discount-factor or zero-rate projection curve instead. |

Zero quotes convert using $DF(t)=1/(1+zt)$ for simple compounding, $DF(t)=\exp(-zt)$ for continuous compounding, or $DF(t)=(1+z/m)^{-mt}$ for periodic compounding. Periodic quotes require explicit positive `compounding_frequency` ($m$). Simple denominators and periodic bases must be strictly positive. Period forward quotes are evaluated directly as period rates.

### Schedule and cash-flow reference checks

Phase 4 checks exact contractual and payment dates against QuantLib 1.44 schedules with matched payment calendars. Monetary comparisons use `1e-9 + 1e-12 * abs(reference)` currency units. FRN reference rates additionally use absolute tolerance `1e-14`, with a QuantLib index and log-linear discount curve under equivalent value dates and tenor semantics. The floating tests isolate their index histories and evaluation date. See the [QuantLib Ibor index implementation](https://github.com/lballabio/QuantLib/blob/v1.44/ql/indexes/iborindex.cpp).

## 11. Implemented Reference Pricing

### Settlement valuation

The market method validates snapshot identity and dates, then selects the bond-currency discount curve. Each eligible PV is its monetary cash flow multiplied by the curve factor at payment divided by the same curve's factor at settlement. The ratio is required even when using a snapshot earlier than valuation. FRN cash flows use observed fixings or their own index projection curve. An inactive bond returns zeros and an empty breakdown after validating the supplied context and snapshot. An inactive bond needs no discount curve.

The explicit-yield method uses elapsed year fractions from settlement to the adjusted payment date. It supports simple, continuous, and periodic compounding with the same formulas and domains as the curve conversions in Section 10. Periodic pricing requires explicit compounding frequency. The caller supplies a non-ICMA yield day-count basis. This method prices from a given yield using time-based discounting. Street-yield conventions and root solving are outside this contract.

### Earned coupons and entitlement

For each coupon payable strictly after settlement, accrue from the unadjusted start through the earlier of settlement and the unadjusted end. A pending coupon that has already completed accrual contributes its full amount. A coupon already paid on or before settlement contributes zero, including when payment precedes the contractual accrual end. At an unadjusted boundary a new coupon starts from zero and any delayed coupon remains fully earned. Rolled maturity payments can remain eligible after maturity. Coincident obligations remain separate. Zero-coupon bonds have no accrued coupon interest. FRN accrued interest uses the coupon's applicable observed or projected rate and retains its provenance.

### Precision and reference verification

The entire path uses the fixed 28-significant-digit half-even working policy. Dirty price is the stable ordered sum of PV rows. Monetary clean is dirty less accrued. Per-100 dirty and accrued scale by face value, and per-100 clean is the difference between those scaled values. Finite-precision reconciliation can have a working-unit residual. Monetary minor-unit rounding is absent from the arithmetic. The CLI uses policy rounding only in the text view, where displayed clean equals displayed dirty less displayed accrued. JSON emits working values as decimal strings.

QuantLib 1.44 checks use settlement explicitly as both the eligibility and NPV date. Yield examples use equivalent flat time-based curves. Tests compare ordinary accrued interest on matched ICMA schedules and use independent fixtures for the project's pending-payment policy. Monetary and per-100 comparisons use absolute tolerance `1e-9` in their respective units plus relative tolerance `1e-12`. See the [QuantLib yield term structure documentation](https://www.quantlib.org/slides/dima-ql-intro-2.pdf#page=89).

## 12. Implemented Yield and Interest-Rate Risk

### Implied yield

Use the same settlement payment times and discount factors as explicit-yield pricing. Normalize the target and evaluated PV to price per 100. For a clean quote, add accrued interest before solving. The solver prepares and freezes payment amounts (including any FRN projections), dates, and year fractions once. With nonnegative payments, at least one positive payment, and strictly positive times, each positive payment decreases strictly with yield, so there is at most one root. Mixed-sign or zero-time profiles, nonpositive dirty targets, and inactive bonds return explicit statuses without a yield. FRN implied yield reflects the frozen snapshot cash flows.

Start at zero. On the positive side, double the trial yield from 1%. On the negative side, approach the periodic boundary $-m$ or the simple boundary $-1/\max_i(t_i)$ by halving the distance, and double negative continuous trials from −1%. Trial evaluation requires the valid compounding domain. The continuous model has no mathematical yield floor and is limited by Decimal representability. Once endpoints straddle the target, bisect. Default limits are 512 bracket trials and 512 bisections. Report a separate no-bracket, arithmetic/domain failure, or iteration-limit status as appropriate.

Convergence requires an exact Decimal zero residual or both a yield interval width of at most $10^{-20}\max(1,|y|)$ and a per-100 price error at most $\max(\min(10^{-18},10^{-10}P_{100}),10^{-18}P_{100})$. The absolute cap tightens near tiny targets so that rounding a tiny price to a coarse absolute tolerance cannot establish convergence. All operations use the established 28-digit working context.

### Yield metrics

Current yield is annual fixed coupon run rate divided by positive market clean value. A positively priced zero-coupon instrument has zero current coupon yield. FRN current yield is unavailable.

For each PV with time $t$, define slope weight $s$ and curvature weight $k$ as follows:

| Compounding | $s=-D'/D$ | $k=D''/D$ |
| --- | --- | --- |
| Simple, $b=1+yt$ | $t/b$ | $2t^2/b^2$ |
| Continuous | $t$ | $t^2$ |
| Periodic, $b=1+y/m$ | $t/b$ | $t(t+1/m)/b^2$ |

Macaulay-style timing, yield duration, and convexity are PV-weighted averages of $t$, $s$, and $k$ using dirty price as denominator. Periodic duration equals Macaulay-style timing divided by $b$. Continuous duration equals that timing. Simple duration uses its own derivative. Signed or nonpositive values leave normalized metrics unavailable. Analytical DV01 is $10^{-4}\sum_i PV_i s_i$. Central DV01 is $[P(y-10^{-4})-P(y+10^{-4})]/2$. Both use the positive-loss convention for ordinary positive-flow bonds and are available in monetary and per-100 units when defined. A bump crossing the domain leaves central DV01 unavailable.

### Scenarios and curve PV01

Yield scenarios reprice frozen terms at the requested shocked yield. The duration approximation is $P(1-D_{yield}\Delta y)$ and the quadratic approximation adds $P C (\Delta y)^2/2$. Reported approximation error is quadratic minus exact value. Percentage changes use dirty value as the denominator. Accrued interest stays fixed in all scenarios. Shock order is preserved and invalid bumped prices produce row-level diagnostics.

The discount-only market shock multiplies each anchor-relative discount factor by $\exp(-s\,T(anchor,date))$ with ACT/365F. The payment factor divided by the settlement factor is equivalently the base settlement-relative factor times $\exp(-s\,T(settlement,payment))$. This works for both discount-factor and zero-rate source curves and leaves fixings, projected coupons, and the snapshot unchanged. Discount-curve PV01 is half the difference between values under −1 bp and +1 bp discount shocks. Neither this measure nor yield DV01 includes FRN re-projection sensitivity. Combined and projection-only shocks are outside Phase 6. Economic demand elasticity is a separate quantity-price relationship.

### Independent reference validation

QuantLib 1.44 annual periodic comparisons use annual cash flows at exact integer year fractions, so conventional timing agrees with the generic time model. Absolute tolerances are `1e-11` for yield, `1e-10` for duration, and `1e-9` for convexity, monetary DV01, PV01, and scenario values. The curve cases independently reprice a negative continuous flat curve at a settlement later than its anchor. See the [QuantLib interest-rate documentation](https://www.quantlib.org/slides/dima-ql-intro-2.pdf#page=83).

## 13. Binary64 Batch Settlement Pricing

The kernel converts prepared monetary cash flows and Decimal payment-to-settlement discount ratios to float64. It multiplies and sums each ordered segment with NumPy. Decimal computes accrued interest, clean price, and scaled quotations using the kernel's dirty price. Detailed output tracks the exact contractual obligations and Decimal discount factors alongside binary64-derived PVs.

The conservative envelope permits at most 256 eligible nonnegative amounts per position, face values from `1e-60` to `1e60`, nonzero amounts and accrual magnitudes from `1e-120` to `1e120`, and factors from `1e-100` to `1e100`. Those bounds keep nonzero products and sums far inside the normal binary64 range. Non-finite sums, signed obligations, extreme notionals, unqualified ranges, and clean cancellation below one quarter of positive dirty value fall back to Decimal. Empty segments preserve exact zeros.

Nonnegative reduction bounds accumulation error by a small multiple of the segment length times binary64 epsilon. The clean guard bounds amplification from subtraction. These checks complement the fixture and measured portfolio comparisons rather than replacing them. Explicit yields use the existing Decimal method for all conventions and their original mathematical domains.


### Safeguarded implied yield

For an obligation with time `t` measured from settlement, its analytical price derivative is its discounted value times `-t/(1 + y t)` for simple yield, `-t/(1 + y/m)` for periodic yield, or `-t` for continuous yield. Sum these terms, then use the same face-value normalization as the price residual. A requested clean or dirty price must be strictly positive before quote conversion or accrued-interest adjustment.

Newton steps stay strictly inside the sign-changing yield bracket. Unsuitable derivatives, oversized steps, or periodic safeguarding select the midpoint. A low residual is accepted only when the bracket meets the existing yield-width tolerance or a nearby sign probe certifies an equally narrow bracket. Exact zero residual still converges immediately. Cash-flow timing, Decimal precision, residual tolerance and financial convention domains are unchanged.
