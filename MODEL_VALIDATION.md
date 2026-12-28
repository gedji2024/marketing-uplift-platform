# Validation note

Self-review by the project author with AI help. It is not an independent validation.

## Decisions

| Model | Status | Why |
|---|---|---|
| Bank propensity (logistic regression) | **Not promoted** (`challenger`) | Ranks acceptably on future months (AUC 0.667) but predicts about 16 % on average when the real rate is 44.5 %. Calibration error 0.288, limit 0.05. |
| Women's e-mail uplift (T-learner, logistic) | **Promoted** (`champion`) | Qini interval excludes zero. No superiority over propensity targeting is claimed. |
| Men's e-mail uplift (S-learner, XGBoost) | **Not promoted** (`challenger`) | Qini interval includes zero. Contact everyone if the cost is low. |

## What was checked
- **Leakage.** Call duration is dropped by dbt and refused by the gate. Adding it raises future-month AUC from 0.644 to 0.722 for
  XGBoost, which is information nobody has before the call.
- **Split.** Time-based for the bank data. A random split gives AUC 0.80 and reverses the ranking of the two algorithms.
- **Experiment.** Arm sizes and covariates are consistent with randomisation.
- **Selection.** Hyper-parameters and learners chosen without the test set. Other learners are reported, never swapped in.
- **Serving.** Features computed by the stream consumer equal the dbt features for all 64,000 customers.

## Drift
- Bank test period versus training: 12 of 18 features in alert, all five economic indicators among them. The score PSI is 1.39.
- PSI flags the shift but not its size in the target. Only labels showed that the rate had moved from 6 % to 44 %.
- Exploratory: refitting the calibration each month on earlier months' outcomes cuts the calibration error from 0.295 to 0.040
  (4,249 calls). This assumes that outcomes are known by the end of the month. It was tried after the gate failed, so it needs fresh data.
- Negative control: the randomly split e-mail data raises no alert (largest PSI 0.001).

## Limits
- The campaign changed after 2008 (who was called, how many calls), so the bank shift mixes population, policy and economy.
- The bank calls were not randomised: the propensity model says who subscribes, not whom the call persuades.
- Bootstrap intervals hold the trained model fixed. They leave out training variability.
- One e-mail test from 2008, one retailer, two weeks of follow-up. Nothing here transfers to a bank or an insurer as is.
- Fairness was not assessed. Age and marital status are model inputs and would need legal review before any real use.

## Before any real use
Monthly recalibration with a tested label delay; a randomised holdout kept at all times; a stop rule when calibration error exceeds 0.05
for a month; independent validation.
