# Protocol - written and committed before any test-set evaluation

What had been looked at when this was written: column names, missing codes, arm sizes, covariate
summaries, and the calendar order of the bank calls. No outcome was cross-tabulated with
treatment or features. Hillstrom is a well-known benchmark, so published results are prior
knowledge: the literature reports more heterogeneity for the women's e-mail, which is why it is primary.

## 1. A/B test (Hillstrom, all 64,000 customers, three randomised arms)
- Sample-ratio check: chi-square against 1/3 each; alarm if p < 0.001.
- Balance: standardised mean difference (SMD) for each covariate and arm versus control; concern if |SMD| > 0.10.
  Omnibus: AUC-free likelihood-ratio test of a logistic regression of arm on covariates.
- Effect: difference in means, unequal-variance 95 % CI, for {men's, women's} x {visit, conversion, spend}.
  Six tests, Holm-corrected at 5 %. Also a regression-adjusted estimate (Lin estimator) as a precision check.
- Power: minimum detectable effect at 80 % power, two-sided 5 %, from the control-arm variance. No "observed power".

## 2. Propensity (UCI Bank Marketing, bank-additional-full)
- `duration` is excluded: it is known only after the call. It is dropped in dbt staging-to-mart and a dbt test
  enforces that. One ablation measures the leak; that model may never be registered.
- Primary split is by time: train May 2008-Apr 2009, validation May 2009, test Jun 2009-Nov 2010.
  Secondary: random 60/20/20 split, only to show how optimistic it is.
- Candidates: {logistic regression, XGBoost} x {with, without the five macro-economic indicators}; small
  XGBoost grid. Choice by validation AUC. Platt recalibration on validation.
- Test metrics: ROC AUC (primary), PR AUC, Brier, 10-bin ECE, lift in top decile; 1,000-sample bootstrap CIs;
  paired bootstrap of selected XGBoost minus selected logistic regression.
- Gate for the `champion` alias (all needed): no forbidden feature; AUC CI lower bound >= 0.60; ECE <= 0.05;
  Brier better than a constant prediction at the validation rate. Otherwise the model stays `challenger`.

## 3. Uplift (Hillstrom)
- Primary: women's e-mail vs no e-mail, outcome `visit`. Secondary: men's e-mail vs no e-mail.
  Conversion (about 0.9 %) is too rare to model per customer.
- 60/40 train/test by hash of customer id. Learners: T-learner logistic (simple reference), S-, T- and X-learner
  with XGBoost, each at two fixed regularisation levels. Choice by mean Qini coefficient in 5-fold CV on train.
- Curve: g(f) = f x (mean outcome treated - mean outcome control among the top fraction f). Units: incremental
  visits per customer in the population. Qini coefficient = area between g and the random line f x ATE.
- Test: 1,000 bootstrap samples stratified by arm (model held fixed). Reported once for the CV-selected
  learner; other learners are shown as secondary and cannot replace it.
- Success criteria: (a) Qini CI lower bound > 0; (b) paired CI of Qini(uplift) - Qini(propensity) > 0, where
  propensity = P(visit | x) trained on contacted customers, the usual "target likely responders" policy.
- Gate for `champion`: criterion (a). If only (a) holds, no superiority over propensity is claimed.

## 4. Decision under assumed cost
- Assumed: 2.00 per incremental visit, 0.10 per contact, so contact when predicted uplift > 0.05.
  These numbers are illustrative. A 0.10 cost stands for a contact with real cost (mail, agent, fatigue);
  a bare e-mail is far cheaper, hence the cost grid 0.002-0.20.
- Net value per customer = 2.00 x incremental visits (inverse-probability weighting, known probability) - cost x contact rate.
- Compared on test with contact-everyone, contact-no-one, random at the same rate, and propensity at the same rate;
  paired bootstrap CIs. A policy is "better" only if the CI of the difference excludes 0.

## 5. Streaming
- Kafka broker + consumer that writes to SQLite with the event id as primary key, then commits offsets.
- 6,000 test-set customers replayed at 300 events/s; consumer killed 3 times (SIGKILL) between the database
  commit and the offset commit; broker killed once (SIGKILL) and restarted.
- Pass if: 0 missing, 0 duplicated decisions, redelivered events > 0 (otherwise the test proved nothing), and
  streamed scores equal batch scores within 1e-6. An append-only table records every delivery as a control.
- Latency p50/p95/p99 from producer timestamp to database commit, for a separate run without failures.

## 6. Drift
- PSI (10 train-quantile bins) for each feature and score. Warn 0.10, alert 0.25.
- Bank test months vs train: real drift expected. Hillstrom test vs train: random split, so any alert is false.

## Deviations
All made on 2026-12-28, after the first full run. None changes a model, a split, a metric or a gate.
- First full run registered the uncalibrated propensity pipeline while the metrics described the calibrated one.
  Fixed: the registered object is now the evaluated one. Test metrics were unchanged.
- Streaming latency: the first run started producer and consumer together, so it mostly measured Python start-up
  (p50 46 ms, p95 4,725 ms). The producer now waits until the consumer is ready. Cold start is a real cost and is reported.
- Added after seeing the propensity gate fail, so exploratory: monthly recalibration on earlier test months (section 6).
  It cannot change the gate decision.
- The test evaluation was re-run several times while fixing code. No model, split, metric or threshold changed between runs.
- scikit-learn 1.10 renamed the logistic penalty: alpha = 1/C. Same models.
