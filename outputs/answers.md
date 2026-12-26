# Answers to the business questions (Q1 to Q12)

Q12 is the experiment headline; its confidence intervals are in outputs/experiment.md. Queries are in `sql/questions/`. Run `python pipeline/run_cleaning.py` then `python pipeline/run_economics.py` to reproduce.

| # | Question | Answer | Query |
|---|---|---|---|
| 1 | Delivered orders after cleaning (all 16 weeks) | delivered_orders=316,981 | `sql/questions/q01.sql` |
| 2 | Net GMV by city since launch, ranked | rank=1, city=Bengaluru, gmv=32,768,928.70, refunds=645,156.96, net_gmv=32,123,771.74<br>rank=2, city=Mumbai, gmv=29,750,190.00, refunds=586,162.51, net_gmv=29,164,027.49<br>rank=3, city=Gurugram, gmv=17,351,666.92, refunds=334,294.26, net_gmv=17,017,372.66<br>rank=4, city=Hyderabad, gmv=17,133,019.82, refunds=317,167.30, net_gmv=16,815,852.52 | `sql/questions/q02.sql` |
| 3 | Night share of orders since launch (%) | night_orders=29,343, all_orders=173,726, night_share_pct=16.89 | `sql/questions/q03.sql` |
| 4 | Average order value (GMV), night vs day | period=night, orders=29,343, aov_gmv=475.08<br>period=day, orders=144,383, aov_gmv=575.30 | `sql/questions/q04.sql` |
| 5 | On-time %, night vs day | period=night, orders=29,343, on_time_orders=23,566, on_time_pct=80.31<br>period=day, orders=144,383, on_time_orders=96,136, on_time_pct=66.58 | `sql/questions/q05.sql` |
| 6 | Contribution margin per order, night vs day | period=night, orders=29,343, margin_per_order=-21.52, margin_per_order_after_refunds=-34.44<br>period=day, orders=144,383, margin_per_order=97.17, margin_per_order_after_refunds=86.76 | `sql/questions/q06.sql` |
| 7 | City with the most negative margin per night order | worst_rank=1, city=Hyderabad, night_orders=5,061, margin_per_night_order=-52.14, margin_per_night_order_after_refunds=-63.64<br>worst_rank=2, city=Gurugram, night_orders=5,239, margin_per_night_order=-50.65, margin_per_night_order_after_refunds=-63.53<br>worst_rank=3, city=Mumbai, night_orders=8,973, margin_per_night_order=-9.41, margin_per_night_order_after_refunds=-22.73<br>worst_rank=4, city=Bengaluru, night_orders=10,070, margin_per_night_order=-1.77, margin_per_night_order_after_refunds=-15.06 | `sql/questions/q07.sql` |
| 8 | Night repeat rate (%) | night_customers=8,968, repeat_customers=7,687, night_repeat_rate_pct=85.72 | `sql/questions/q08.sql` |
| 9 | Refund rate (% of GMV), night vs day | period=night, gmv=13,940,154.26, refunded_gmv=378,998.28, refund_rate_pct=2.72<br>period=day, gmv=83,063,651.18, refunded_gmv=1,503,782.75, refund_rate_pct=1.81 | `sql/questions/q09.sql` |
| 10 | Duplicate order rows removed | raw_rows=340,249, distinct_order_ids=336,547, duplicate_rows_removed=3,702 | `sql/questions/q10.sql` |
| 11 | Raw rows stamped in UTC | utc_rows=102,224, legacy_pos_rows=102,224 | `sql/questions/q11.sql` |
| 12 | Night orders per assigned user, free delivery vs control, % lift | free_users=21,098, control_users=20,902, free_night_orders=15,754, control_night_orders=13,589, free_per_user=0.7467, control_per_user=0.6501, lift_pct=14.85 | `sql/questions/q12.sql` |

**Read question 5 with care.** Night has the higher on-time share because its promise is longer: 15 minutes against 10 by day. Within the same 10 minutes, night delivers 28.35% and day 66.58%; the median delivery takes 13 minutes at night and 9 by day (`sql/memo_evidence/08_on_time_same_limit.sql`).

## Detail

### Q1. Delivered orders after cleaning (all 16 weeks)

| delivered_orders |
|---|
| 316,981 |

### Q2. Net GMV by city since launch, ranked

| rank | city | gmv | refunds | net_gmv |
|---|---|---|---|---|
| 1 | Bengaluru | 32,768,928.70 | 645,156.96 | 32,123,771.74 |
| 2 | Mumbai | 29,750,190.00 | 586,162.51 | 29,164,027.49 |
| 3 | Gurugram | 17,351,666.92 | 334,294.26 | 17,017,372.66 |
| 4 | Hyderabad | 17,133,019.82 | 317,167.30 | 16,815,852.52 |

### Q3. Night share of orders since launch (%)

| night_orders | all_orders | night_share_pct |
|---|---|---|
| 29,343 | 173,726 | 16.89 |

### Q4. Average order value (GMV), night vs day

| period | orders | aov_gmv |
|---|---|---|
| night | 29,343 | 475.08 |
| day | 144,383 | 575.30 |

### Q5. On-time %, night vs day

| period | orders | on_time_orders | on_time_pct |
|---|---|---|---|
| night | 29,343 | 23,566 | 80.31 |
| day | 144,383 | 96,136 | 66.58 |

### Q6. Contribution margin per order, night vs day

| period | orders | margin_per_order | margin_per_order_after_refunds |
|---|---|---|---|
| night | 29,343 | -21.52 | -34.44 |
| day | 144,383 | 97.17 | 86.76 |

### Q7. City with the most negative margin per night order

| worst_rank | city | night_orders | margin_per_night_order | margin_per_night_order_after_refunds |
|---|---|---|---|---|
| 1 | Hyderabad | 5,061 | -52.14 | -63.64 |
| 2 | Gurugram | 5,239 | -50.65 | -63.53 |
| 3 | Mumbai | 8,973 | -9.41 | -22.73 |
| 4 | Bengaluru | 10,070 | -1.77 | -15.06 |

### Q8. Night repeat rate (%)

| night_customers | repeat_customers | night_repeat_rate_pct |
|---|---|---|
| 8,968 | 7,687 | 85.72 |

### Q9. Refund rate (% of GMV), night vs day

| period | gmv | refunded_gmv | refund_rate_pct |
|---|---|---|---|
| night | 13,940,154.26 | 378,998.28 | 2.72 |
| day | 83,063,651.18 | 1,503,782.75 | 1.81 |

### Q10. Duplicate order rows removed

| raw_rows | distinct_order_ids | duplicate_rows_removed |
|---|---|---|
| 340,249 | 336,547 | 3,702 |

### Q11. Raw rows stamped in UTC

| utc_rows | legacy_pos_rows |
|---|---|
| 102,224 | 102,224 |

### Q12. Night orders per assigned user, free delivery vs control, % lift

| free_users | control_users | free_night_orders | control_night_orders | free_per_user | control_per_user | lift_pct |
|---|---|---|---|---|---|---|
| 21,098 | 20,902 | 15,754 | 13,589 | 0.7467 | 0.6501 | 14.85 |
