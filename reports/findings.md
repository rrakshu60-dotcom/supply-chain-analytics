# Findings (auto-generated from the data)

_Data: 180,519 order lines · 65,752 orders · 20,652 customers · 118 products · Jan 2015 – Jan 2018._

## Headline KPIs

| KPI | Value | Target | Status |
|---|---|---|---|
| on_time_rate | 42.7% | 85.0% | missed |
| avg_days_late | 0.57 days | 0.50 days | missed |
| profit_margin | 10.8% | 12.0% | missed |
| revenue | 36,784,735 | — | — |
| avg_order_value | 559.45 | — | — |
| loss-making line share | 18.7% | — | — |
| cancelled / fraud-flagged orders | 4.3% | — | — |

## 1. Delivery promises, not carriers, drive lateness

- **First Class** is on time for only **0.0%** of lines: it promises 1.0 days and takes 2.0 on average. **Standard Class** is on time 60.2% of the time (promise 4.0 vs actual 4.0 days).
- Chi-square test of shipping_mode vs lateness: χ²=40,059, p<1e-300, Cramér's V=0.48 (**medium** effect). For comparison, the strongest *other* dimension is order_region with V=0.021.
- 95% bootstrap CIs of on-time rate: First Class 0.0% [0.0%–0.0%]; Second Class 20.2% [19.8%–20.6%]; Same Day 52.1% [51.0%–53.1%]; Standard Class 60.2% [59.9%–60.5%].
- Recommendation: re-base the published lead time for each mode to its observed actual (gap ranges +0.0 to +2.0 days) or fix the fulfilment process behind First Class; target on-time 85% is missed overall.

## 2. Where the money is made and lost

- By market: highest revenue **Europe** (29.5% of revenue); margin ranges 10.4% (Pacific Asia) to 11.1% (USCA).
- By order_region: highest revenue **Western Europe** (16.0% of revenue); margin ranges 9.8% (North Africa) to 13.4% (Southern Africa).
- Kruskal-Wallis on line profit: 4 of 6 dimensions differ significantly at α=0.05. The largest effect is **category_name** (ε²=0.113, medium); department_name ε²=0.049, order_region ε²=0.000, market ε²=0.000, shipping_mode ε²=0.000, customer_segment ε²=0.000 — i.e. *what* is sold matters far more for profit than *where* or *to whom*.
- Discount rate vs line profit: Spearman ρ=-0.054 (p=2.2e-115). Statistically significant (huge n) but the association is weak — discount level explains little of the profit variation; loss-making lines come mostly from product price/cost mix.
- 18.7% of order lines lose money. Overall margin is 10.8% vs a 12% target.
- Fraud-flagged orders by payment type: **TRANSFER** 8.2% of orders vs 0% for every other type. Every fraud flag sits on one payment type — a rule-based review queue for it would cover 100% of flagged orders.

## 3. A structural break in the data

- Change-point detection on monthly avg_order_value finds a break at **Nov 2017**: mean 594.71 before vs 232.84 after (-61%, 3 months after).
- The shift exceeds the 25% materiality threshold, so trend charts annotate it and month-on-month comparisons across the break should not be read as business performance without confirming the cause (order counts and revenue diverge — consistent with a catalogue/system change in the extract).

## 4. Can we predict a late delivery at order time?

- Time-based split: trained on 138,211 lines before 2017-04-22, tested on the 34,554 most recent (late rate in test 57.3%). Only order-time features; actual shipping days and delivery status are excluded (no leakage).
- ROC-AUC: baseline (train late-rate) 0.500, logistic regression 0.748, gradient boosting 0.777.
- Permutation importance (best model, gradient boosting): shipping_mode (0.223), order_hour (0.043), scheduled_days (0.005).
- The model is useful for prioritising orders at risk.

## 5. Web traffic vs sales

- Overlap window 2017-09-01 → 2018-01-31: 72 products viewed; Spearman correlation of page views vs units sold ρ=0.47 (p=0.00345).
- 36 viewed products had no sales and 35 sold products had no tracked views in the window — a tracking/catalogue mismatch to raise with the web team before using views as a demand signal.

## Data quality

| source   | rule                                                              |   rows_affected | action                                                                                             |
|:---------|:------------------------------------------------------------------|----------------:|:---------------------------------------------------------------------------------------------------|
| orders   | rows read                                                         |          180519 | raw                                                                                                |
| orders   | trim category_name                                                |            1475 | leading/trailing spaces removed                                                                    |
| orders   | trim customer_street                                              |            1829 | leading/trailing spaces removed                                                                    |
| orders   | trim department_name                                              |             362 | leading/trailing spaces removed                                                                    |
| orders   | trim order_region                                                 |           17925 | leading/trailing spaces removed                                                                    |
| orders   | trim product_name                                                 |            1774 | leading/trailing spaces removed                                                                    |
| orders   | PII columns                                                       |               5 | dropped: customer_email, customer_password, customer_fname, customer_lname, customer_street        |
| orders   | exact duplicate lines                                             |               0 | dropped                                                                                            |
| orders   | excluded order statuses                                           |            7754 | flagged (CANCELED, SUSPECTED_FRAUD); excluded from delivery KPIs, kept for fraud/cancellation KPIs |
| orders   | derived is_late vs vendor late_delivery_risk (non-excluded lines) |               0 | mismatches (0 = vendor flag reproduced from shipping days)                                         |
| web_logs | rows read                                                         |          469977 | raw                                                                                                |
| web_logs | trim department_name                                              |          469977 | leading/trailing spaces removed                                                                    |
| web_logs | exact duplicate hits                                              |            3249 | dropped                                                                                            |
| web_logs | product not in order product master                               |           36808 | 4 distinct names kept as unmatched                                                                 |

Integrity checks (0 = pass):

| check                                           |   failing |
|:------------------------------------------------|----------:|
| order_items rows = cleaned order lines          |         0 |
| order_id unique in orders                       |         0 |
| order-level attributes constant within an order |         0 |
| every item has an order                         |         0 |
| every item has a product                        |         0 |
| every order has a customer                      |         0 |
| sales reconcile (items vs flat file)            |         0 |
