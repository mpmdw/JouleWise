# BYTES post-release deviation log

This log records departures identified after event B for disclosure in Paper 1.
The release-time log is bound at
[`8a5496581:docs/registrations/bytes_deviation_log.md`](https://github.com/mpmdw/JouleWise/blob/8a5496581/docs/registrations/bytes_deviation_log.md).

| Found | Departure | Effect on Paper 1 | Authority |
| --- | --- | --- | --- |
| 2026-12-04, independent review of PR #995 | Registration §10's first sentence describes one pack-wide family protected at 0.05. The same section fixes the divisors per boundary (H1 21; H2 9, 9 and 11), and the frozen analysis applies those, H2's within each selection and basis. The stated guarantee does not follow from the registered divisors: the union bound across the six primary families is 0.30. | The paper keeps the registered sentence, states the per-family control and the 0.30 bound, claims no pack-wide guarantee and adds a post hoc pack-wide sensitivity table. No registered estimate or outcome word changes. | [RL-237 items 1–2](https://github.com/mpmdw/JouleWise/blob/ddcece181/docs/research-audits/2026-11-10-fable/RESEARCH-LEAD-DECISIONS.md#L29577-L29582); [RL-243, RL-237 amendment](https://github.com/mpmdw/JouleWise/blob/3c04907f3/docs/research-audits/2026-11-10-fable/RESEARCH-LEAD-DECISIONS.md#L29694) |
| 2026-12-04, review of PR #991 | registration §11 says `predictions.json` holds "the manifest's SHA-256", and RL-201 §4.3 and the release record's prose call `3cd3956e…` "the bytes manifest"; the file and the record carry the digest of the analysis input manifest (the frozen manifest plus the session rows), and the frozen manifest `76452108…` is bound through the registration and estimator digests | both digests print under their right names, and no estimate, word or binding changes | [RL-243, RL-201c amendment](https://github.com/mpmdw/JouleWise/blob/3c04907f3/docs/research-audits/2026-11-10-fable/RESEARCH-LEAD-DECISIONS.md#L29694) |
