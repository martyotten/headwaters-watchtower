import json
from pathlib import Path

WORKBOOK = Path(__file__).resolve().parents[1] / "infra" / "workbook.json"


def test_workbook_is_valid_and_queries_use_time_range():
    wb = json.loads(WORKBOOK.read_text())
    assert wb["version"] == "Notebook/1.0"
    names = [item["name"] for item in wb["items"]]
    assert len(names) == len(set(names)), "workbook item names must be unique"
    queries = [i["content"] for i in wb["items"] if i["type"] == 3]
    assert queries
    assert all(q["timeContextFromParameter"] == "TimeRange" for q in queries)
