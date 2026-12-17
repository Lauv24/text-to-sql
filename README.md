# Ask the Orders: plain-English questions to SQL

Ask a shop's database a question in plain English and get the number, the SQL that produced it and the business
definitions behind it. If a question is unclear, the app asks what you mean. If the data cannot answer it, the app says so.

The project tests one question: **what stops an AI from giving a confident wrong number?** A query that fails is easy to
spot. A query that runs and returns the wrong number is not.

![The top five categories by revenue, with the tables the query used](docs/demo_answer.jpg)

Captioned walkthrough, recorded with live answers: [media/walkthrough.webm](media/walkthrough.webm)

## Result

On 80 held-out questions and two models, written business definitions cut confident wrong answers from **20 of 160 to 3 of
160**, a fall of 10.6 percentage points (95% interval 4.4 to 17.5).

| What the model is given | Qwen 4 35B: correct | confident wrong | Gemini 3.1 Flash Lite: correct | confident wrong |
|---|---|---|---|---|
| A. Table and column names | 69 of 80 | 10 | 68 of 80 | 10 |
| **B. A + business definitions (used by the app)** | **78 of 80** | **2** | **77 of 80** | **1** |
| C. A + example queries | 73 of 80 | 5 | not run (daily limit) | |
| D. Definitions and examples | 78 of 80 | 1 | 75 of 80 | 3 |

- The gain is almost all on questions that use a business term such as "revenue": 12 of 32 correct without definitions, 30
  of 32 with them. On the other questions the setups were nearly equal.
- Many of setup A's wrong answers were reasonable guesses. A model cannot know that this business leaves freight out of
  revenue unless someone writes it down.
- Adding example queries on top of definitions showed no clear gain.
- Definitions can also mislead. Asked how many orders were approved in 2018, Qwen answered 0 with them and 53,986, the
  right number, without them.

The rules were written before the test, 15 files were frozen with hashes, and the test was run once. Two of those files, `eval/RULES.md` and
`semantic/definitions.yml`, no longer match their hash: afterwards a person's name was replaced with "the project owner" in
their notes. The text sent to the models did not change. Full report:
[results/FINAL.md](results/FINAL.md). Rules: [eval/RULES.md](eval/RULES.md).

![The Results tab, where every test question and answer can be opened](docs/demo_results.jpg)

## How it works

```mermaid
flowchart LR
    Q[Question] --> M[Model decides:<br/>answer, ask or refuse]
    D[(Table notes and<br/>14 definitions)] --> M
    M -->|unclear| A[Asks what you mean]
    M -->|not in the data| R[Says so, with the reason]
    M -->|SQL| C{sqlglot check:<br/>one SELECT, known<br/>tables and functions}
    C -->|rejected or error:<br/>3 attempts in total| M
    C -->|passes| DB[(DuckDB<br/>read-only, locked)]
    DB --> S[One self-check<br/>of the SQL and result]
    S --> O[Number, chart or table<br/>+ SQL + definitions]
```

**Safety does not depend on the prompt.** Two barriers are enforced in code and tested separately: the parser allows one
SELECT over known tables and functions, and the database is opened read-only with file access, network access and
extensions off, plus limits on time, memory and rows.

**Definitions are the important file.** [semantic/definitions.yml](semantic/definitions.yml) holds 14 of them. Each comes
with a measured example of what a common mistake would do. For instance, the repeat customer rate for 2017 is 1.71%, but
grouping by `customer_id` gives 0%, because this data has a new `customer_id` for every order.

**Money is shown in Indian rupees.** The data is in Brazilian reais. Amounts are converted at R$ 1 = ₹19.8, the average
European Central Bank rate for January 2017 to August 2018. The app finds money columns by tracing them through the SQL
rather than guessing from their names. It also converts rupee amounts in a question before asking. The SQL and the tests
stay in reais.

## How the answers were checked

- All 90 questions with a numeric or table answer were solved twice: SQL on the database, and pandas on the raw CSV files.
  All 90 agree.
- An answer is marked on the data it returns, not on its SQL text, because many queries can be right.
- Every answer not marked correct was read by hand, along with 20 correct ones. One mark was unfair. Correcting it changes
  20 wrong answers to 19, and the conclusion holds.

## Limits

- One dataset, 80 test questions, one run per setup and two small models.
- Claude wrote the questions, the checked answers and the definitions, and did the hand check. A person reviewed 15 of the
  120 questions and 4 of the 14 definitions.
- The definitions cover the same terms that the harder questions use, by design.
- Olist is a well-known dataset, so the models may have seen SQL written for it.
- The app can still be wrong, which is why it always shows the SQL.

## Run it

You need Python 3.12 and a free [NVIDIA](https://build.nvidia.com) API key in the environment variable `NVIDIA_API_KEY`.
A `GEMINI_API_KEY` is optional and is used if the first model does not answer.

1. Install the packages: `pip install -r requirements.txt`
2. Download the [Olist dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) and unzip the CSV files into
   `data/raw/`.
3. Build the database: `python src/asksql/build_db.py`
4. Start the app: `python -m uvicorn app.server:app --port 8010`, then open http://127.0.0.1:8010

Run the tests with `python -m pytest`. They need the database but no API key. To check every gold answer against pandas,
run `python scripts/verify_gold.py`.

Questions you type are sent to the model provider. The app does not store them. It allows 12 questions per visitor every
5 minutes and 400 a day in total.

## Files

| Folder | What is in it |
|---|---|
| `src/asksql/` | Database build, pipeline, SQL safety, scoring, currency |
| `semantic/` | Definitions, table notes and example queries |
| `eval/` | 120 questions, the rules and the frozen file hashes |
| `results/` | Every answer from the test, and the final report |
| `app/` | Web server and page |
| `tests/` | Automated tests |

## Credits

Data: [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), licensed
CC BY-NC-SA 4.0. Non-commercial use. The raw data is not included here. The idea of testing written definitions follows
[arXiv 2604.25149](https://arxiv.org/abs/2604.25149). Built with Claude Code.
