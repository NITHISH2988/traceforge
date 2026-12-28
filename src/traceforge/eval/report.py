"""Write eval results as JSON and Markdown."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def write_reports(report: dict[str, Any], output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "recovery-eval.json"
    md_path = output_dir / "recovery-eval.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    return json_path, md_path


def render_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        "# TraceForge recovery eval",
        "",
        f"Scenarios per profile: {report['config']['n_per_profile']}",
        f"Seed base: {report['config']['seed']}",
        f"Profiles: {', '.join(report['config']['profiles'])}",
        "",
        "## Overall",
        "",
        "| Variant | Task success | Correct answer | Recovery rate | p95 latency (ms) | Mean retries |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for variant in ("naive", "resilient"):
        row = summary[variant]
        lines.append(_row(variant, row))
    lines.extend(["", "## By fault profile", ""])
    for profile in report["config"]["profiles"]:
        lines.append(f"### {profile}")
        lines.append("")
        lines.append("| Variant | Task success | Correct answer | Recovery rate | p95 latency (ms) | Mean retries |")
        lines.append("|---|---:|---:|---:|---:|---:|")
        for variant in ("naive", "resilient"):
            row = report["by_profile"][profile][variant]
            lines.append(_row(variant, row))
        lines.append("")
    lines.extend(
        [
            "## Notes",
            "",
            report.get("notes", ""),
            "",
        ]
    )
    return "\n".join(lines)


def _row(variant: str, row: dict[str, Any]) -> str:
    recovery = row["recovery_rate"]
    recovery_text = "n/a" if recovery is None else f"{recovery:.1%}"
    return (
        f"| {variant} | {row['task_success']:.1%} | {row['correct_answer_rate']:.1%} | "
        f"{recovery_text} | {row['p95_latency_ms']:.1f} | {row['mean_retries']:.2f} |"
    )
