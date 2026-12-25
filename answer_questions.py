
import duckdb
import pandas as pd
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
OUTPUT = BASE / "output"

con = duckdb.connect()

# Load datasets into DuckDB
files = {
    "cleaned_orders": OUTPUT / "cleaned_orders.csv",
    "launch_orders": OUTPUT / "orders_with_margin.csv",
    "store_nights": OUTPUT / "store_nights.csv",
    "cleaning_summary": OUTPUT / "cleaning_summary.csv",
    "raw_orders": DATA / "orders.csv",
    "assignments": DATA / "experiment_assignment.csv"
}

for table, path in files.items():
    con.register(table, pd.read_csv(path))

questions = [
    "Total cleaned delivered orders",
    "Net GMV by city, ranked",
    "Night order share percentage",
    "Average order value by hour band",
    "On-time delivery percentage",
    "Contribution margin per order",
    "Worst night profitability city",
    "Night repeat rate",
    "Refund rate by hour band",
    "Duplicate rows removed",
    "Raw UTC timestamp rows",
    "Experiment frequency and lift"
]

sql_text = (
    BASE / "business_questions.sql"
).read_text(encoding="utf-8")

queries = [
    q.strip()
    for q in sql_text.split(";")
    if q.strip()
]

assert len(queries) == 12

answers = []

print("=" * 60)
print("ZIP PTO NIGHT OWL - 12 BUSINESS QUESTIONS")
print("=" * 60)

for i, query in enumerate(queries):

    result = con.execute(query).df()

    print(f"\nQ{i+1}: {questions[i]}")
    print("-" * 60)
    print(result.to_string(index=False))

    answers.append({
        "Question Number": i + 1,
        "Question": questions[i],
        "Answer": result.to_string(index=False),
        "SQL Query": query + ";"
    })

    result.to_csv(
        OUTPUT / f"Q{i+1:02d}_answer.csv",
        index=False
    )

pd.DataFrame(answers).to_csv(
    OUTPUT / "business_answers.csv",
    index=False
)

con.close()

print("\n" + "=" * 60)
print("ALL 12 QUESTIONS COMPLETED SUCCESSFULLY")
print("Answer table saved in output/business_answers.csv")
