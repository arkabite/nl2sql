"""Run eval/questions.yaml through POST /ask and score the answers.

Start the API first (uvicorn app:app), then:
    python eval/run_eval.py
    python eval/run_eval.py --api-url http://localhost:8001 --questions eval/questions.yaml

Scores
  route accuracy   all questions: did /ask pick the expected route?
  data correctness data questions: do the SQL result rows contain the expected values?
  source hit rate  docs questions: is the expected file among the returned sources?
"""

import argparse
import os
import time
from pathlib import Path
from typing import Any

import requests
import yaml

HERE = Path(__file__).resolve().parent
TOLERANCE = 0.01  # for numbers, e.g. revenue rounded to 2 decimals


# --- Matching -----------------------------------------------------------------
def value_matches(expected: Any, got: Any) -> bool:
    if isinstance(expected, (int, float)) and not isinstance(expected, bool):
        try:
            return abs(float(got) - float(expected)) <= TOLERANCE
        except (TypeError, ValueError):
            return False
    return str(got).strip().casefold() == str(expected).strip().casefold()


def row_contains(result_row: list, expected_row: list) -> bool:
    """Every expected value appears somewhere in the result row."""
    return all(any(value_matches(e, g) for g in result_row) for e in expected_row)


def rows_match(result_rows: list[list], expected_rows: list[list], exact: bool) -> bool:
    if exact and len(result_rows) != len(expected_rows):
        return False
    unused = list(result_rows)
    for exp in expected_rows:
        hit = next((r for r in unused if row_contains(r, exp)), None)
        if hit is None:
            return False
        unused.remove(hit)  # each result row can satisfy only one expected row
    return True


# --- Running ------------------------------------------------------------------
def ask(api_url: str, question: str) -> tuple[dict | None, str | None]:
    try:
        resp = requests.post(f"{api_url}/ask", json={"question": question}, timeout=180)
        resp.raise_for_status()
        return resp.json(), None
    except requests.RequestException as e:
        return None, str(e)


def evaluate(item: dict, result: dict | None) -> dict:
    """Score one question. `check` is True/False, or None when it doesn't apply."""
    expected_route = item["route"]
    got_route = result["route"] if result else "ERROR"
    row = {
        "id": item["id"],
        "expected": expected_route,
        "got": got_route,
        "route_ok": got_route == expected_route,
        "check": None,
        "note": "",
    }

    if expected_route == "docs":
        sources = result.get("sources", []) if result else []
        row["check"] = item["source"] in sources
        row["note"] = ", ".join(sources) or "no sources"
    elif expected_route == "data":
        rows = result.get("rows", []) if result else []
        row["check"] = got_route == "data" and rows_match(
            rows, item["expected_rows"], item.get("exact_rows", False)
        )
        row["note"] = f"{len(rows)} rows: {rows[:3]}" + (
            " ..." if len(rows) > 3 else ""
        )

    if result and result.get("error"):
        row["note"] = f"error: {result['error']}"
    return row


def pct(hits: int, total: int) -> str:
    return f"{hits}/{total} ({hits / total:.0%})" if total else "n/a"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--api-url", default=os.getenv("API_URL", "http://localhost:8000")
    )
    parser.add_argument("--questions", default=HERE / "questions.yaml", type=Path)
    args = parser.parse_args()
    api_url = args.api_url.rstrip("/")

    items = yaml.safe_load(args.questions.read_text(encoding="utf-8"))["questions"]
    print(f"Evaluating {len(items)} questions against {api_url}/ask\n")

    header = f"{'id':<26} {'expected':<8} {'got':<6} {'route':<5} {'check':<5} {'secs':>5}  note"
    print(header)
    print("-" * len(header))

    rows = []
    for item in items:
        start = time.perf_counter()
        result, err = ask(api_url, item["question"])
        secs = time.perf_counter() - start
        row = evaluate(item, result)
        if err:
            row["note"] = f"request failed: {err}"
        rows.append(row)

        check = {True: "ok", False: "FAIL", None: "-"}[row["check"]]
        route = "ok" if row["route_ok"] else "FAIL"
        print(
            f"{row['id']:<26} {row['expected']:<8} {row['got']:<6} {route:<5} {check:<5} "
            f"{secs:>5.1f}  {row['note'][:70]}"
        )

    docs = [r for r in rows if r["expected"] == "docs"]
    data = [r for r in rows if r["expected"] == "data"]
    print()
    print(f"Route accuracy:   {pct(sum(r['route_ok'] for r in rows), len(rows))}")
    print(f"Data correctness: {pct(sum(r['check'] for r in data), len(data))}")
    print(f"Source hit rate:  {pct(sum(r['check'] for r in docs), len(docs))}")


if __name__ == "__main__":
    main()
