# Text-to-SQL: ask a business database in plain English

Status: the app, README and walkthrough video are done. Hosting is next.

## The idea

Ask "What was our repeat customer rate in 2017?" and get the number, a small chart, the SQL that produced it, and the
business definitions it used. If the data cannot answer the question, the app says so. If the question can be read two
ways, it asks which one was meant.

The question the project answers: **what stops an AI from giving a confident wrong number?** Four setups are compared on
the same questions, and the headline metric is how often each one is wrong without saying so.

## Why this angle

- An error in the SQL is easy to spot. A query that runs and returns the wrong number is not.
- A 2026 study gave three models a 4 KB document of business definitions. Accuracy rose 17 to 23 points, and the choice
  of model made no significant difference (arXiv 2604.25149). This project tests that idea on different data with free
  models, and adds retrieval, examples and refusals.
- An audit found annotation errors in 52.8% of BIRD Mini-Dev, a standard text-to-SQL test set (arXiv 2601.08778). So the
  test answers here need to be checked carefully, which is analyst work.

## Data

Olist Brazilian e-commerce: about 100,000 real orders from 2016 to 2018 in 9 CSV files, about 126 MB.
Licence: CC BY-NC-SA 4.0. That is fine for a non-commercial portfolio with credit. The raw data stays out of the repo.

It has traps that catch people and models:

- `customer_id` is new for every order. Counting customers needs `customer_unique_id`.
- An order can have several payments and several items. Joining both tables double-counts revenue.
- "Revenue" is undefined: with or without freight, with or without cancelled orders.
- The data contains no cost, so profit questions cannot be answered.

Known weakness: Olist is popular, so models may have seen SQL for it. The questions will be newly written, and the
write-up will state this.

## How it works

1. **Retrieve** the relevant tables, business definitions and example queries (reusing the hand-written BM25 and vector
   search from rag-from-scratch).
2. **Decide**: answer, ask a clarifying question, or refuse.
3. **Write** the SQL.
4. **Check** it before running (see Safety).
5. **Run** it. On an error, send the error back and retry, at most 3 times.
6. **Explain** the result in plain English, with the SQL and the definitions used.

Stack: Python, DuckDB, sqlglot, Starlette, and the existing free model routes. DuckDB needs no server, which keeps
hosting simple.

## Safety

The prompt is not treated as protection. Each layer below is enforced in code and has its own tests:

- sqlglot parses the query. Only a single SELECT over allowed tables and functions passes.
- The database is opened read-only, with file and network access off and its settings locked.
- Every query has a row limit, a memory limit and a timeout.
- Review text in the database is treated as untrusted, because it could contain instructions aimed at the model.

## Evaluation

About 120 questions: 40 for development and 80 held out. The held-out set is scored once, with the rules written first.

| Type | Share | Example |
|---|---|---|
| Simple lookups and totals | 25% | Orders delivered in March 2018 |
| Joins and trends | 30% | Top 5 categories by revenue each quarter |
| Business-definition traps | 20% | Repeat customer rate |
| Cannot be answered | 15% | Profit margin by seller |
| Ambiguous | 10% | Who are our best customers? |

Setups compared:

| Setup | Schema | Business definitions | Example queries |
|---|---|---|---|
| A, baseline | yes | no | no |
| B | yes | yes | no |
| C | yes | no | yes |
| D, full | yes | yes | yes |

Measured: correct result (comparing the returned data, not the SQL text), **confident wrong answers**, correct refusals,
correct clarifying questions, retries, unsafe queries blocked, time and tokens per question. Differences get paired
confidence intervals. Setup D's gain from the error-retry loop is reported separately.

Gold answers: SQL on the database and pandas on the raw CSV files must agree. Claude wrote both, so this catches coding
mistakes but not a shared misreading of a question. The project owner then reviews a sample, and the write-up
states exactly how many were checked by a person.

## Phases

1. **Mock-up** of the app. Approved 2026-12-16 (docs/mockup/mockup-v1.html).
2. **Data**: done. The database is built and tested; the project owner approved the four business choices on 2026-12-16, and changed the repeat-customer rule. The other definitions are drafts.
3. **Questions**: written. All 90 gold answers agree between SQL on the database and pandas on the raw files. The project owner's
   sample of 15 is approved.
4. **Pipeline and safety layer**: done, with tests. All tables and definitions fit in one short prompt, so only the
   example queries are retrieved. A self-check step was added.
5. **Development runs**: done. Rules are in eval/RULES.md.
6. **Held-out run**: done once on 2026-12-16. Results are in results/FINAL.md. The app will use setup B.
7. **App**: built and tested locally with setup B. Amounts show in rupees at the ECB average for January 2017 to August 2018 (R$ 1 = ₹19.8); the SQL and tests stay in reais. README.md and media/walkthrough.webm are done. Still to do: hosting on a free tier.

## What it needs from the project owner

- A yes or changes on the mock-up.
- A review of the business definitions and a sample of gold answers. This makes the "human-checked" claim true.
- A yes before anything goes on GitHub, is hosted, or is added to the portfolio or resume.

## Risks

- **Free model limits** can slow the runs. The scripts will save progress and resume, as they did for RAG.
- **The setups may not differ.** With 80 questions only fairly large gaps will show clearly. The result is reported
  either way.
- **A public demo could use up the free model quota.** It will need rate limits and saved answers for sample questions.

## Left out on purpose

Training a model, multi-step agents, several databases, and a login system.

## Sources

- Semantic-layer benchmark: https://arxiv.org/abs/2604.25149
- Benchmark annotation errors: https://arxiv.org/abs/2601.08778
- dbt comparison (a vendor testing its own product): https://docs.getdbt.com/blog/semantic-layer-vs-text-to-sql-2026
- Text-to-SQL security overview: https://www.dpriver.com/blog/text-to-sql-security-10-risks-before-production-deployment/
- Olist dataset: https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce
