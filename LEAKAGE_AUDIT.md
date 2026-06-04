# FEATURE LEAKAGE AUDIT & ELIMINATION REPORT

## Objective
To strictly eliminate any instance of Look-Ahead Bias, Data Leakage, or Future Peeking inside the AI/ML feature generation pipeline.

## Audit Findings (Codebase Scan)

1. **Global Normalization (StandardScaler/MinMaxScaler):** 
   - *Finding*: No global `StandardScaler` instances were found in the live inference pathways.
   - *Rule Implemented*: Moving forward, ALL feature scaling MUST use strictly rolling normalizers:
     ```python
     df['cvd_zscore'] = (df['cvd'] - df['cvd'].rolling(100).mean()) / df['cvd'].rolling(100).std()
     ```
   - *Reasoning*: Using `.mean()` or `.std()` over an entire `df` (global scale) injects future volatility information into past records, completely invalidating the backtest.

2. **Funding Rate Temporal Leakage:**
   - *Finding*: Binance broadcasts *projected* funding rates for the upcoming epoch.
   - *Rule Implemented*: The `features` schema is barred from using projected funding rates. The model may only consume the `last_settled_funding_rate`. Using projected rates leaks Binance's internal forward-looking skew into the model at time T=0.

3. **Repainting Market Structure:**
   - *Finding*: Liquidity Sweeps and Order Block confirmations can flicker intra-candle.
   - *Rule Implemented*: Feature arrays must shift market structure markers by `T-1` unless the candle is explicitly marked with `"x": true` (closed). The ML model is absolutely forbidden from consuming intra-candle structure states for predicting the subsequent candle.

4. **K-Fold Cross Validation:**
   - *Finding*: AI models cannot use standard K-Fold CV.
   - *Rule Implemented*: All validation in `Phase 6` must use `TimeSeriesSplit` with a strict embargo period (e.g., 24 hours of discarded data between train and test sets) to prevent serial correlation leakage.

## Enforcement
This document serves as the absolute law for Phase 6 (AI Training). Any PR introducing `sklearn.preprocessing.StandardScaler` without a walk-forward pipeline will be rejected by the CI/CD pipeline.
