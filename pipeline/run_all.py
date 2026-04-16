"""Orchestrator — runs all pipeline scripts in order."""
import subprocess
import sys
import time
from pathlib import Path

PIPELINE_DIR = Path(__file__).parent

STEPS = [
    'seed_peptides.py',
    'fetch_clinical_trials.py',
    'fetch_pubmed.py',
    'fetch_fda_data.py',
    'fetch_clinics.py',
    'fetch_vendors.py',
    'compute_trust_scores.py',
    'enrich_with_llm.py',
    'enrich_deep_content.py',
]


def run_step(script: str) -> float:
    """Run a pipeline script via subprocess. Returns elapsed seconds. Exits on failure."""
    path = PIPELINE_DIR / script
    print(f"\n{'─'*60}")
    print(f"  Running: {script}")
    print(f"{'─'*60}")

    start = time.monotonic()
    result = subprocess.run(
        [sys.executable, str(path)],
        cwd=str(PIPELINE_DIR),
    )
    elapsed = time.monotonic() - start

    if result.returncode != 0:
        print(f"\n  FAILED: {script} exited with code {result.returncode}")
        sys.exit(result.returncode)

    return elapsed


def main():
    print(f"\n{'='*60}")
    print("  CheckPeptides Pipeline")
    print(f"{'='*60}")

    timings: list[tuple[str, float]] = []

    for script in STEPS:
        elapsed = run_step(script)
        timings.append((script, elapsed))
        print(f"  Completed {script} in {elapsed:.1f}s")

    print(f"\n{'='*60}")
    print("  Pipeline Complete — Timing Summary")
    print(f"{'='*60}")
    total = 0.0
    for script, elapsed in timings:
        print(f"  {script:<35} {elapsed:>6.1f}s")
        total += elapsed
    print(f"  {'TOTAL':<35} {total:>6.1f}s")
    print()


if __name__ == '__main__':
    main()
