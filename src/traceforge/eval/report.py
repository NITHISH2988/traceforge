"""Write eval results as JSON and Markdown."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def write_reports(report: dict[str, Any], output_dir: Path, *, publish_v1: bool = False) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "recovery-eval.json"
    md_path = output_dir / "recovery-eval.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    if publish_v1:
        versioned = output_dir / "v1"
        versioned.mkdir(parents=True, exist_ok=True)
        (versioned / "recovery-eval.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        (versioned / "recovery-eval.md").write_text(render_markdown(report), encoding="utf-8")
    return json_path, md_path


def render_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        "# TraceForge recovery eval",
        "",
        f"Artifact version: {report['config'].get('artifact_version', 'v1')}",
        f"Scenarios per profile: {report['config']['n_per_profile']}",
        f"Seed base: {report['config']['seed']}",
        f"SLA: {report['config'].get('sla_ms', 2000)} ms",
        f"Profiles: {', '.join(report['config']['profiles'])}",
        "",
        "Task success means a correct ground-truth status, within the SLA, with no invented or stale fallback data.",
        "Answered means the agent returned a non-empty string. Correct answer ignores the SLA.",
        "Recovery is the share of first-attempt failures that still reached task success.",
        "Rate intervals are Wilson 95% CIs. p95 intervals are bootstrap 95% CIs.",
        "",
        "## Overall",
        "",
        "| Variant | Answered | Task success | Correct answer | Recovery | p95 latency (ms) | Mean retries |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for variant in ("naive", "resilient"):
        lines.append(_row(variant, summary[variant]))
    lines.extend(["", "## By fault profile", ""])
    for profile in report["config"]["profiles"]:
        lines.append(f"### {profile}")
        lines.append("")
        lines.append(
            "| Variant | Answered | Task success | Correct answer | Recovery | p95 latency (ms) | Mean retries |"
        )
        lines.append("|---|---:|---:|---:|---:|---:|---:|")
        for variant in ("naive", "resilient"):
            lines.append(_row(variant, report["by_profile"][profile][variant]))
        lines.append("")
    lines.extend(["## Notes", "", report.get("notes", ""), ""])
    return "\n".join(lines)


def _row(variant: str, row: dict[str, Any]) -> str:
    return (
        f"| {variant} | {_rate(row['answered'])} | {_rate(row['task_success'])} | "
        f"{_rate(row['correct_answer'])} | {_recovery(row.get('recovery'))} | "
        f"{_p95(row)} | {row['mean_retries']:.2f} |"
    )


def _rate(block: dict[str, Any]) -> str:
    ci = block["ci95"]
    return f"{block['rate']:.1%} ({ci['low']:.1%}-{ci['high']:.1%})"


def _recovery(block: dict[str, Any] | None) -> str:
    if not block:
        return "n/a"
    return _rate(block)


def _p95(row: dict[str, Any]) -> str:
    ci = row["p95_ci95"]
    return f"{row['p95_latency_ms']:.1f} ({ci['low']:.1f}-{ci['high']:.1f})"
