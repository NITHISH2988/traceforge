from traceforge.eval.metrics import percentile
from traceforge.eval.report import render_markdown
from traceforge.eval.runner import run_eval
from traceforge.llm.mock import ScriptedMockLLM
from traceforge.sdk.exporter import InMemoryExporter
from traceforge.sdk.tracer import Tracer


def test_percentile_p95():
    values = [float(n) for n in range(1, 101)]
    assert percentile(values, 0.95) == 95.05


def test_eval_compares_variants(chaos_server):
    exporter = InMemoryExporter()
    tracer = Tracer(service_name="eval-test", exporter=exporter)
    report = run_eval(
        chaos_url=chaos_server,
        n_per_profile=3,
        seed=11,
        profiles=["healthy", "http_5xx"],
        llm=ScriptedMockLLM(),
        tracer=tracer,
    )
    tracer.shutdown()
    assert report["summary"]["resilient"]["correct_answer_rate"] >= report["summary"]["naive"]["correct_answer_rate"]
    markdown = render_markdown(report)
    assert "naive" in markdown
    assert "resilient" in markdown
    assert exporter.traces
    healthy = report["by_profile"]["healthy"]["naive"]
    assert healthy["recovery"] is None
    assert "ci95" in healthy["task_success"]
