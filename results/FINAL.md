# Final test: do business definitions stop confident wrong numbers?

Run once on 2026-12-16 on 80 held-out questions, under the rules in eval/RULES.md, which were written first. No frozen
file changed and no request failed.

**Answer: yes, on this data.** Giving the models written business definitions cut confident wrong answers from 20 of 160
(12.5%) to 3 of 160 (1.9%), a fall of 10.6 percentage points (95% interval 4.4 to 17.5).

## Results as marked

| Model | Setup | Correct | Confident wrong | Did not ask | Declined wrongly |
|---|---|---|---|---|---|
| Qwen 4 35B | A. Table and column names | 69 | 10 | 0 | 1 |
| Qwen 4 35B | **B. A + definitions** | **78** | **2** | 0 | 0 |
| Qwen 4 35B | C. A + example queries | 73 | 5 | 0 | 2 |
| Qwen 4 35B | D. Definitions and examples | 78 | 1 | 1 | 0 |
| Gemini 3.1 Flash Lite | A. Table and column names | 68 | 10 | 1 | 1 |
| Gemini 3.1 Flash Lite | **B. A + definitions** | **77** | **1** | 2 | 0 |
| Gemini 3.1 Flash Lite | D. Definitions and examples | 75 | 3 | 1 | 1 |

Setup C was not run on Gemini because of its daily limit, as the rules state.

| Difference, both models together | Confident wrong | Correct |
|---|---|---|
| B against A | -10.6 points [-17.5, -4.4] | +11.2 points [+4.4, +18.8] |
| D against A | -10.0 points [-16.9, -3.1] | +10.0 points [+2.5, +17.5] |
| D against B | +0.6 points [0.0, +1.9] | -1.2 points [-3.8, +1.2] |

B against A is clear for each model separately too. Adding example queries on top of definitions showed no clear gain.

## Hand check

Claude read all 42 answers not marked correct and 20 random correct ones. One mark was unfair: J07, setup A, Gemini. It
counted whole days where the gold answer counts elapsed time, and the question did not say which. With that corrected,
setup A has 19 confident wrong answers instead of 20, and B against A becomes -10.0 points [-16.9, -3.8]. The conclusion
does not change.

## What the result does and does not mean

- **The gain is almost all on questions that use a business term.** There, correct answers went from 12 of 32 to 30 of
  32. On the other 64 questions the setups were nearly equal.
- **Many of setup A's wrong answers are reasonable guesses.** Counting freight as revenue is not a mistake in general. It
  is wrong here because this business defines revenue without it. Definitions supply rules that the model cannot know.
- **Some are plain mistakes.** Qwen reported 54,011 customers for 2018 by counting order records; the answer is 52,749.
  Both models compared all of 2017 with a 2018 that is only complete to August.
- **Definitions can mislead.** Asked how many orders were approved in 2018, Qwen with definitions counted orders whose
  status is still "approved" and answered 0. Without them it used the approval date and got 53,986, which is right.
- **The self-check made little difference here.** It fixed 3 of 560 answers and broke none.
- Definitions raise the tokens used per question from about 1,700 to about 4,400.

## Limits

One dataset, 80 questions, one run per setup and two small models. Claude wrote the questions, gold answers and
definitions, and the definitions cover the same terms the trap questions use. A person checked 15 of the 120 questions and
four of the 14 definitions. The other limits are in eval/RULES.md.
