# Clinician Adjudication Protocol

SMTB uses independent clinician validation to audit deterministic scorer judgments and gold-answer quality.

## First-Wave Scorer Adjudication

The first wave samples 225 model-output judgments stratified by surface, model, correctness status, failure-label family, and item type. Clinicians review the model output, gold answer, and scorer verdict. The task is to judge whether the scorer verdict is reasonable for the provided output and gold contract, not to rewrite the benchmark item.

Each review item has mutually exclusive choices: agree with the scorer, disagree because the output should be correct, disagree because the output should be incorrect, or unsure. Disagreement notes identify the local reason for the adjudication decision.

## Second-Wave Gold Audit

The second wave samples 80 gold-answer records for independent review. The audit checks whether the gold answer, decisive slots, and route or therapy contract are clinically coherent for the item context.

## Sampling Design

Sampling is stratified to cover NCCN structured-decision items, CRC case items, failure-label families, and both correct and incorrect scorer verdicts. Sampling records store random seeds, strata, item IDs, and inclusion decisions for reproducibility.

## Agreement Statistics

Agreement is reported as raw agreement and Cohen's kappa. For a two-rater setting, kappa is computed as:

`kappa = (p_o - p_e) / (1 - p_e)`

where `p_o` is observed agreement and `p_e` is expected agreement under the empirical marginal distributions of the raters. Confidence intervals are computed from bootstrap resampling over adjudicated items.
