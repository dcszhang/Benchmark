# Clinician Adjudication Protocol

ODBB uses two clinician-review components to audit deterministic scorer
judgments and gold-answer quality. The reviewers are clinician co-first authors;
the study therefore does not describe these reviews as independent external
validation.

## First-Wave Scorer Adjudication

The scorer-verdict component covers 225 unique items sampled with a frozen seed
and stratified by surface, model, correctness status, failure-label family, and
item type. The two clinicians provide 250 clinician-item ratings: each reviews
125 items, with 25 items reviewed by both. Clinicians review the model output,
gold answer, and scorer verdict. The task is to judge whether the scorer verdict
is reasonable for the provided output and gold contract, not to rewrite the
benchmark item.

Each review item has mutually exclusive choices: agree with the scorer, disagree because the output should be correct, disagree because the output should be incorrect, or unsure. Disagreement notes identify the local reason for the adjudication decision.

## Gold-Answer Audit

The separate gold audit samples 343 records from the complete benchmark source
tracks: 243 NCCN-derived records and 100 CRC records. Both clinician co-first
authors review every sampled gold answer without access to model outputs. The
audit checks whether the answer, decisive slots, and route or therapy contract
are clinically coherent for the item context.

## Sampling Design

Sampling is stratified to cover NCCN structured-decision items, CRC case items,
failure-label families, and both correct and incorrect scorer verdicts as
applicable to each component. Sampling records store random seeds, strata, item
IDs, and inclusion decisions for reproducibility.

## Agreement Statistics

Agreement is reported as raw agreement and Cohen's weighted kappa, with the
estimand specified separately for each clinician-review component. For a
two-rater setting, kappa is computed as:

`kappa = (p_o - p_e) / (1 - p_e)`

where `p_o` is observed agreement and `p_e` is expected agreement under the empirical marginal distributions of the raters. Confidence intervals are computed from bootstrap resampling over adjudicated items.
