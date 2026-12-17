"""Decides where a question goes: documents (RAG), shop database, help, or nowhere.

Run on its own to test the router:  python router.py
"""

from typing import Literal

from pydantic import BaseModel, ValidationError

from config import ROUTER_MODEL, client

RouteName = Literal["docs", "data", "help", "other"]


class Route(BaseModel):
    route: RouteName


PROMPT = """Classify the question.
- "docs": answered by the written company documents of Bluefern (an online
  retailer): company facts, offices, teams, staff rules (office hours, leave,
  sick leave, expenses, parking, staff discount), customer policies (shipping,
  returns and refunds rules, warranty, exchanges, support hours, discount
  codes) and product care/usage guidance
- "data": needs numbers or records from the shop database: customers, products,
  categories, orders, order items, quantities, revenue, returns that actually
  happened, product reviews and ratings
  (a policy or rule -> "docs"; counts, totals or lists of records -> "data")
- "help": about the assistant itself or what it knows: what data or tables
  exist, how the data is structured, which documents there are, what kind of
  questions can be asked, greetings like "hello, what can you do?"
- "other": anything else

Question: {question}"""


def classify(question: str) -> RouteName:
    response = client.interactions.create(
        model=ROUTER_MODEL,
        input=PROMPT.format(question=question),
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": Route.model_json_schema(),
        },
        store=False,
    )
    try:
        return Route.model_validate_json(response.output_text).route
    except ValidationError:
        return "other"  # safe fallback if the model returns something odd


# --- Router test: 3 docs, 3 data, 1 help, 1 off-topic -------------------------
# Docs questions are answered in Knowledge/; the returns pair checks that a
# policy question and a records question about the same topic split correctly.
TEST_CASES: list[tuple[str, RouteName]] = [
    ("How much is mileage reimbursed per mile?", "docs"),
    ("How long do customers have to return an item?", "docs"),
    ("What warranty do electronics come with?", "docs"),
    ("How many customers are based in New York?", "data"),
    ("Which products have never been ordered by any customer?", "data"),
    ("How many items were returned because they were faulty?", "data"),
    ("What can you tell me about our shop data and how the tables relate?", "help"),
    ("What's a good recipe for banana bread?", "other"),
]

if __name__ == "__main__":
    correct = 0
    for question, expected in TEST_CASES:
        got = classify(question)
        ok = got == expected
        correct += ok
        print(
            f"[{'OK ' if ok else 'BAD'}] {got:<5} (expected {expected:<5})  {question}"
        )
    print(f"\n{correct}/{len(TEST_CASES)} routed correctly")
