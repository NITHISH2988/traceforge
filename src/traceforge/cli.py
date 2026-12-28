"""Command-line entry points for the collector, chaos service, evals, and demo."""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Literal

import httpx
import uvicorn

from traceforge.agent.runtime import run_agent
from traceforge.chaos.app import create_chaos_app
from traceforge.collector.app import create_app
from traceforge.config import load_settings
from traceforge.eval.report import write_reports
from traceforge.eval.runner import run_eval
from traceforge.llm.factory import build_llm
from traceforge.sdk.tracer import Tracer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="traceforge")
    sub = parser.add_subparsers(dest="command", required=True)

    collector = sub.add_parser("collector", help="Run the collector and dashboard host")
    collector.add_argument("--host", default=None)
    collector.add_argument("--port", type=int, default=None)

    chaos = sub.add_parser("chaos", help="Run the mock order-status service")
    chaos.add_argument("--host", default=None)
    chaos.add_argument("--port", type=int, default=None)
    chaos.add_argument("--profile", default="healthy")
    chaos.add_argument("--seed", type=int, default=42)

    ask = sub.add_parser("ask", help="Ask the demo agent a question")
    ask.add_argument("question")
    ask.add_argument("--variant", choices=["naive", "resilient"], default="resilient")

    eval_cmd = sub.add_parser("eval", help="Run the recovery eval")
    eval_cmd.add_argument("--n", type=int, default=100)
    eval_cmd.add_argument("--seed", type=int, default=42)
    eval_cmd.add_argument("--out", default="reports")

    demo = sub.add_parser("demo", help="Run the full local demo flow")
    demo.add_argument(
        "--keep",
        action="store_true",
        help="Seed the reference traces and leave the collector and chaos service running",
    )
    sub.add_parser("seed-demo", help="Load the PASSED, RECOVERED, and FAILED reference traces")

    args = parser.parse_args(argv)
    if args.command == "collector":
        return _run_collector(args.host, args.port)
    if args.command == "chaos":
        return _run_chaos(args.host, args.port, args.profile, args.seed)
    if args.command == "ask":
        variant: Literal["naive", "resilient"] = args.variant
        return _ask(args.question, variant)
    if args.command == "eval":
        return _eval(args.n, args.seed, Path(args.out))
    if args.command == "demo":
        return _demo(keep=args.keep)
    if args.command == "seed-demo":
        return _seed_demo()
    return 1


def _run_collector(host: str | None, port: int | None) -> int:
    settings = load_settings()
    uvicorn.run(
        create_app(settings),
        host=host or settings.collector_host,
        port=port or settings.collector_port,
        log_level="info",
    )
    return 0


def _run_chaos(host: str | None, port: int | None, profile: str, seed: int) -> int:
    settings = load_settings()
    uvicorn.run(
        create_chaos_app(profile=profile, seed=seed),
        host=host or settings.chaos_host,
        port=port or settings.chaos_port,
        log_level="info",
    )
    return 0


def _ask(question: str, variant: Literal["naive", "resilient"]) -> int:
    settings = load_settings()
    tracer = Tracer(service_name="order-status-agent", collector_url=settings.collector_url)
    result = run_agent(
        question,
        variant=variant,
        tracer=tracer,
        llm=build_llm(settings),
        chaos_url=settings.chaos_url,
    )
    tracer.shutdown()
    print(result.answer)
    if result.trace_id:
        print(f"trace: {settings.collector_url}/v1/traces/{result.trace_id}")
    return 0 if result.success else 1


def _eval(n: int, seed: int, out: Path) -> int:
    settings = load_settings()
    report = run_eval(
        chaos_url=settings.chaos_url,
        collector_url=settings.collector_url,
        n_per_profile=n,
        seed=seed,
    )
    json_path, md_path = write_reports(report, out)
    _print_summary(report)
    print(f"wrote {json_path} and {md_path}")
    return 0


def _seed_demo() -> int:
    from traceforge.collector.demo_seed import seed_collector

    settings = load_settings()
    collector_url = settings.collector_url
    if settings.collector_host in {"0.0.0.0", "::"}:
        collector_url = f"http://127.0.0.1:{settings.collector_port}"
    posted = seed_collector(collector_url, settings.api_key)
    for item in posted:
        print(f"{item['outcome']}: {item['trace_id']}")
    print(f"seeded {len(posted)} reference traces")
    return 0


def _demo(*, keep: bool = False) -> int:
    if keep:
        return _demo_keep()
    return _demo_eval()


def _demo_keep() -> int:
    settings = load_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    _ensure_service(
        f"{settings.chaos_url}/health",
        [
            sys.executable,
            "-m",
            "traceforge",
            "chaos",
            "--host",
            settings.chaos_host,
            "--port",
            str(settings.chaos_port),
            "--profile",
            "mixed",
            "--seed",
            "42",
        ],
        settings.data_dir / "demo-chaos.log",
    )
    _ensure_service(
        f"{settings.collector_url}/health",
        [
            sys.executable,
            "-m",
            "traceforge",
            "collector",
            "--host",
            settings.collector_host,
            "--port",
            str(settings.collector_port),
        ],
        settings.data_dir / "demo-collector.log",
    )
    _seed_demo()
    print(f"dashboard: {settings.collector_url}/")
    return 0


def _ensure_service(health_url: str, command: list[str], log_path: Path) -> None:
    try:
        response = httpx.get(health_url, timeout=0.5)
        if response.status_code == 200:
            return
    except httpx.HTTPError:
        pass
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_file = log_path.open("ab")
    subprocess.Popen(
        command,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    _wait_for(health_url)


def _demo_eval() -> int:
    settings = load_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    if settings.database_url.startswith("sqlite") and settings.sqlite_path.exists():
        settings.sqlite_path.unlink()
    env = os.environ.copy()
    env.setdefault("TRACEFORGE_DATABASE_URL", settings.database_url)
    procs: list[subprocess.Popen[bytes]] = []
    try:
        procs.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "traceforge",
                    "chaos",
                    "--host",
                    settings.chaos_host,
                    "--port",
                    str(settings.chaos_port),
                ],
                env=env,
            )
        )
        procs.append(
            subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "traceforge",
                    "collector",
                    "--host",
                    settings.collector_host,
                    "--port",
                    str(settings.collector_port),
                ],
                env=env,
            )
        )
        _wait_for(f"{settings.chaos_url}/health")
        _wait_for(f"{settings.collector_url}/health")

        tracer = Tracer(service_name="order-status-agent", collector_url=settings.collector_url)
        llm = build_llm(settings)
        with httpx.Client(timeout=5.0) as client:
            client.post(
                f"{settings.chaos_url}/admin/reset",
                params={"profile": "mixed", "seed": 7},
            )
            variants: tuple[Literal["naive", "resilient"], Literal["naive", "resilient"]] = (
                "naive",
                "resilient",
            )
            for variant in variants:
                result = run_agent(
                    "What is the status of order ORD-1001?",
                    variant=variant,
                    tracer=tracer,
                    llm=llm,
                    chaos_url=settings.chaos_url,
                    chaos_profile="mixed",
                    chaos_seed=7,
                    http_client=client,
                )
                print(f"{variant}: {result.answer} ({result.latency_ms:.1f} ms)")
        tracer.shutdown()

        report = run_eval(
            chaos_url=settings.chaos_url,
            collector_url=settings.collector_url,
            n_per_profile=100,
            seed=42,
        )
        write_reports(report, Path("reports/demo"))
        _print_summary(report)

        traces = httpx.get(f"{settings.collector_url}/v1/traces", params={"limit": 200}, timeout=5.0)
        traces.raise_for_status()
        count = len(traces.json()["traces"])
        latest = httpx.get(f"{settings.collector_url}/v1/evals/latest", timeout=5.0)
        latest.raise_for_status()
        print(f"collector stored {count} traces")
        print(f"dashboard: {settings.collector_url}/")
        if settings.dashboard_dir.joinpath("index.html").is_file():
            page = httpx.get(settings.collector_url + "/", timeout=5.0)
            page.raise_for_status()
            print("dashboard responded")
        return 0
    finally:
        for proc in procs:
            proc.send_signal(signal.SIGTERM)
        for proc in procs:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


def _wait_for(url: str, timeout_s: float = 15.0) -> None:
    deadline = time.time() + timeout_s
    last_error = "not started"
    while time.time() < deadline:
        try:
            response = httpx.get(url, timeout=0.5)
            if response.status_code == 200:
                return
            last_error = f"status {response.status_code}"
        except httpx.HTTPError as exc:
            last_error = str(exc)
        time.sleep(0.1)
    raise RuntimeError(f"timed out waiting for {url}: {last_error}")


def _print_summary(report: dict[str, object]) -> None:
    summary = report["summary"]
    assert isinstance(summary, dict)
    print("variant     task_success   correct   recovery   p95_ms   retries")
    for variant in ("naive", "resilient"):
        row = summary[variant]
        assert isinstance(row, dict)
        task = row["task_success"]
        correct = row["correct_answer"]
        recovery = row["recovery"]
        assert isinstance(task, dict) and isinstance(correct, dict)
        recovery_text = "n/a" if not recovery else f"{recovery['rate']:.1%}"
        print(
            f"{variant:<10}  {task['rate']:.1%}         {correct['rate']:.1%}    "
            f"{recovery_text}     {row['p95_latency_ms']:.1f}    {row['mean_retries']:.2f}"
        )


if __name__ == "__main__":
    raise SystemExit(main())
