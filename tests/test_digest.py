from types import SimpleNamespace

from wt import digest


class FakeClient:
    def __init__(self, stop_reason="end_turn"):
        self.calls = []
        self.stop_reason = stop_reason
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            stop_reason=self.stop_reason,
            content=[
                SimpleNamespace(type="thinking", thinking=""),
                SimpleNamespace(type="text", text="Headline: All quiet.\n"),
            ],
            usage=SimpleNamespace(input_tokens=10_000, output_tokens=800),
        )


def test_summarize_one_call_no_tools_and_cost():
    client = FakeClient()
    note = digest.summarize(client, "claude-haiku-5-5", {"availability": []}, today="Wed")
    assert note.text == "Headline: All quiet."
    assert round(note.cost_usd, 4) == 0.0014
    (call,) = client.calls
    assert "tools" not in call
    assert call["model"] == "claude-haiku-5-5"
    assert "<telemetry>" in call["messages"][0]["content"]


def test_refusal_gives_fallback_text():
    note = digest.summarize(FakeClient("refusal"), "claude-haiku-5-5", {}, today="Wed")
    assert "could not write" in note.text


def test_queries_exist():
    for name in digest.DIGEST_QUERIES + ["claude_spend_month"]:
        assert digest.load_query(name).strip()


def test_rows_of():
    table = SimpleNamespace(columns=["name", "value"], rows=[["a", 1], ["b", 2]])
    assert digest.rows_of(SimpleNamespace(tables=[table])) == [
        {"name": "a", "value": 1},
        {"name": "b", "value": 2},
    ]
    assert digest.rows_of(SimpleNamespace(tables=[])) == []


CLASSIC_TABLES = ("availabilityResults", "pageViews", "exceptions", "requests", "customMetrics")


def test_queries_use_workspace_table_names():
    # The digest queries the Log Analytics workspace, where App Insights data lives in App* tables.
    # Classic names fail there with HttpResponseError (the 2026-12-19 "degraded" digest).
    for name in digest.DIGEST_QUERIES + ["claude_spend_month"]:
        lines = digest.load_query(name).splitlines()
        first = next(line for line in lines if line.strip() and not line.startswith("//"))
        assert first.startswith("union isfuzzy=true App"), name
        assert not any(first.strip().endswith(t) for t in CLASSIC_TABLES), name


def test_error_detail_is_short_and_single_line():
    exc = RuntimeError("Failed to resolve table\n 'pageViews'" + "x" * 500)
    detail = digest.error_detail(exc)
    assert "\n" not in detail and len(detail) <= 300
