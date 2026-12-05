# Reviewer guide

With Docker running in Linux mode and uv on the host, run from the repository root.

```powershell
uv run --no-project --python 3.12.16 python scripts/run_evaluator.py
```

Use `--no-browser` for headless execution. The launcher prints the localhost URL and stop command. Allow three to five minutes for the human walkthrough. All market and demand samples are synthetic or explicitly assumed.

1. **Open Demo Summary.** Review the three exact financial comparisons and current-run budget. Click **Enter Dashboard**. Overview loads ten positions and 81 eligible obligations. The sample valuation date is 2026-06-15 and settlement is 2026-06-17.
2. **Price the fixed bond.** In **Bond Pricing**, select `SYNTH-USD-FIXED-ANNUAL-01`, keep the sample context and market-curve method, and click **Price bond**. Clean is about 102.234683 and dirty is about 102.263450 per 100. Accrued interest is about USD 0.287671 on face value USD 1,000. The result identifies `DECIMAL_REFERENCE`.
3. **Trace the obligations.** Open **Cash Flow Explorer** and select the same bond if needed. Examine its four eligible payment rows, coupon and principal separation, and present-value details. Contractual and adjusted payment dates have separate meanings.
4. **Price the FRN.** Return to **Bond Pricing**, select `SYNTH-USD-FRN-HIST-05` and price using the same context. Clean is approximately 101.546045 per 100. In **Cash Flow Explorer**, inspect that bond's eight obligations and look for `OBSERVED` and `PROJECTED` coupon provenance. The known fixing and projected coupons come from the same snapshot.
5. **Run the hybrid batch.** Open **Portfolio Batch Pricing**, keep the sample source, choose `optimized`, and click **Run batch pricing**. Expect ten successes and ten `NUMPY_FLOAT64` paths. Compare per-100 results and keep monetary amounts in each row's currency. Switch to `reference` to inspect the Decimal path.
6. **Evaluate demand.** In **Demand Elasticity**, open **Constant elasticity**. Select the fixed annual sample assumption and enter a scenario price of `100` per 100 face, then click **Evaluate**. The assumed elasticity is −0.5 and the quantity at baseline is 8,400 bond units. A price shock changes modeled demand. The separate Risk Analytics page shocks yields and discount curves.
7. **Inspect evidence.** Open **Performance Benchmarks** for recorded 100,000-position medians of 16.393762 and 54.433029 seconds, then **Validation & Methodology** for the benchmark agreement and historical reference evidence. These are Python-engine runs. The synchronous API caps each portfolio request at 5,000 positions.

The [frozen prices](../data/reference/phase9_pricing.json) and [captured API exchanges](api_examples.json) contain the exact outputs. For the automated check, run `uv run --no-project --python 3.12.16 python scripts/docker_smoke.py` from the repository root with Docker and uv on the host. The [README](../README.md) also documents full HTTP replay and CLI-only execution.

Use **Execution Summary** to return to the run report and the printed Docker stop command to shut down the container.

## Release walkthrough

Dismiss the Execution Summary with Enter Dashboard, X, or Escape. It stays over Overview until dismissed, and the sidebar reopens it. In Portfolio Batch Pricing, download either three-instrument template and expand the format guide. The equivalent JSON and CSV files validate to the same fixed-rate, zero-coupon and floating-rate terms and produce identical batch rows under identical settings. Spreadsheet exports prefix formula-like text fields while preserving exact Decimal columns and original JSON. The health indicator retries failed probes automatically. The printed Docker stop command ends the evaluator instance.

The v1.3 CLI doctor describes all implemented financial paths. In Risk Analytics, implied yield uses safeguarded Decimal iteration and requires a positive target. Compact fixed and zero-coupon batches avoid allocating full cash-flow detail; select detailed output to inspect complete cash-flow rows.

For local Phase 25 compatibility checks, select a regular fixed-rate sample and declare LONG_FRONT. Pricing preflight should report that the contractual grid lacks a partial period. Generic price and risk yields disable ACT/ACT ICMA, while the bond accrual control retains it. Manual constant demand restricts provenance to assumed or synthetic.
