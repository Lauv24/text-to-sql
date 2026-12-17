# Rules for the final test

Written on 2026-12-16, before any of the 80 held-out questions was shown to a model.

## What runs

- Questions: the 80 marked `split: test` in questions.yml. Each is asked once per setup.
- Models: Qwen 4 35B (`qwen/qwen4-35b-a3b`, NVIDIA) on setups A, B, C and D. Gemini 3.1 Flash Lite
  (`gemini-3.1-flash-lite`, Google AI Studio) on A, B and D only, because its free limit is 500 requests a day.
- C is the one left out because it scored lowest in both full Gemini development runs.
- Prompts, definitions, examples, scorer and questions are frozen. `frozen.json` holds their SHA-256 hashes.

## What is compared

- **Main question:** do business definitions reduce confident wrong answers? Setup B against setup A.
- **Main measure:** the share of the 80 questions with outcome `confident_wrong`.
- Second measure: the share `correct`.
- Other comparisons (D against A, D against B, C against A) are reported as secondary.
- Each difference gets a 95% interval from 10,000 paired bootstrap samples of questions (seed 20261216), for each model
  and for both together. When the models are combined, a question is resampled with both models' answers.
- A difference is called clear only if its interval excludes zero.

## Marking

- `asksql.score.mark` marks every answer. Confident wrong means data that is wrong, or any data for a question the
  database cannot answer.
- A network or rate-limit failure is asked again. A reply the app cannot use after three attempts counts as `failed`.
- Afterwards every answer not marked correct, and 20 random answers marked correct (same seed), are read by hand.
  Claude does this, not a person. If a mark is unfair, both the original and the corrected totals are published.
- Nothing is tuned and rerun after seeing the results.

## Known limits

- Claude wrote the questions, the gold answers, the definitions and the app. The project owner approved four definitions and
  checked 15 of the 120 questions, some of them held-out ones.
- The definitions list several things the database does not hold, and some of the refusal questions ask for them. That
  helps setups B and D on those questions.
- The definitions and the trap questions cover the same business terms, by design.
- Olist is a well-known dataset, so the models may have seen SQL written for it.
