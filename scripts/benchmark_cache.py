import argparse
import csv
import json
import statistics
import time
from pathlib import Path

import httpx2
import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt


def benchmark(url, event_id, runs):
    rows = []
    with httpx2.Client(base_url=url, timeout=10, trust_env=False) as client:
        path = f"/events/{event_id}"

        def request(mode):
            headers = {"X-Demo-Cache-Bypass": "1"} if mode == "uncached" else {}
            start = time.perf_counter_ns()
            response = client.get(path, headers=headers)
            elapsed = (time.perf_counter_ns() - start) / 1_000_000
            response.raise_for_status()
            cache_status = response.headers.get("X-Cache")
            expected = "BYPASS" if mode == "uncached" else "HIT"
            if cache_status != expected:
                raise RuntimeError(f"Expected {expected}, got {cache_status}. Check demo mode, Redis, and TTL.")
            return elapsed, cache_status

        for _ in range(4):
            request("uncached")
        client.get(path).raise_for_status()  # Populate the cache if needed.
        request("cached")

        for run in range(1, runs + 1):
            conditions = ("uncached", "cached") if run % 2 else ("cached", "uncached")
            for mode in conditions:
                duration, status = request(mode)
                rows.append({"mode": mode, "run": run, "duration_ms": duration, "cache_status": status})
    return rows


def save_results(rows, directory, event_id, label):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "cache_benchmark.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=["mode", "run", "duration_ms", "cache_status"])
        writer.writeheader()
        writer.writerows(rows)
    groups = {mode: [row["duration_ms"] for row in rows if row["mode"] == mode]
              for mode in ("uncached", "cached")}
    summary = {
        "event_id": event_id,
        "environment": label,
        "measurements": {
            mode: {"count": len(group), "min_ms": min(group), "max_ms": max(group),
                   "mean_ms": statistics.mean(group), "median_ms": statistics.median(group)}
            for mode, group in groups.items()
        },
    }
    (directory / "cache_benchmark_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))

    fig, axes = plt.subplots(figsize=(7, 4.5), layout="constrained")
    labels = ["Without caching", "Redis cache hit"]
    axes.boxplot(list(groups.values()), tick_labels=labels, showmeans=True, widths=0.45)
    axes.set_title("Event detail request latency")
    axes.set_ylabel("End-to-end latency (ms)")
    axes.grid(axis="y", alpha=0.25)
    for i, group in enumerate(groups.values(), 1):
        axes.scatter([i] * len(group), group, color="#174ac1", alpha=0.65, s=15, zorder=3)
    fig.savefig(directory / "cache_benchmark.png", dpi=180)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description="Compare uncached event detail reads with Redis hits.")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--event-id", type=int, default=1_010_001)
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--output", type=Path, default=Path("results"))
    parser.add_argument("--label", default="Local HTTP")
    args = parser.parse_args()
    if args.runs < 10:
        parser.error("At least 10 runs per condition are required.")
    save_results(benchmark(args.url, args.event_id, args.runs), args.output, args.event_id, args.label)


if __name__ == "__main__":
    main()
