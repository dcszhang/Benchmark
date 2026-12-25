# data/clinician_validation/

De-identified, NCCN-text-free clinician audit and adjudication tables released under CC BY 4.0:

- `reference_audit_243.csv`: 243-case stratified reference audit by two oncologists blinded to model outputs (`241` both valid, `1` both invalid, `1` discordant; linear weighted Cohen's kappa = `0.665`; `2` flagged cases excluded).
- `targeted_zero_correct_audit_77.csv`: 77-case targeted reference audit of zero-correct cases (`42` both clearly valid, `35` open to debate by at least one oncologist, `0` clinically wrong).
- `scorer_adjudication_194.csv`: Scorer–clinician agreement across `194` retained ODBB cases (`219` assigned ratings, `25` shared cases, `215` evaluable ratings after excluding `1` "unsure" and `3` blank; `199/215 = 92.6%` exact agreement; all `16` disagreements between `correct` and `partial` — `9` upgraded, `7` downgraded).

All clinical case text, reference answers, model text, and free-text notes have been removed.
