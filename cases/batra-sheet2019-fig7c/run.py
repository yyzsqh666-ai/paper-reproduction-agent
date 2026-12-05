"""Run the frozen case locally with bounded, separately logged child calculations."""

import argparse
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time


CASE = Path(__file__).resolve().parent


def utc():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def run_child(root, mode, snapshot, env, deadline):
    output = root / mode
    output.mkdir()
    argv = [sys.executable, "-B", "-I", "-X", "utf8", str(snapshot / "compute.py"), str(output),
            mode, str(snapshot / "config.json"), str(snapshot / "fig7c-5.png")]
    started = time.monotonic()
    record = {"argv": argv, "cwd": str(output), "started_utc": utc(), "exit_code": None,
              "timeout_seconds": max(0, deadline - started), "status": "running"}
    try:
        with (output / "stdout.txt").open("wb") as stdout, (output / "stderr.txt").open("wb") as stderr:
            proc = subprocess.Popen(argv, cwd=output, env=env, stdout=stdout, stderr=stderr)
            try:
                record["exit_code"] = proc.wait(timeout=record["timeout_seconds"])
                record["status"] = "completed" if record["exit_code"] == 0 else "failed"
            except subprocess.TimeoutExpired:
                proc.kill()
                record["exit_code"] = proc.wait()
                record["status"] = "timed_out"
    except OSError as error:
        record["error"] = str(error)
        record["status"] = "failed"
    finally:
        record.update(ended_utc=utc(), wall_seconds=time.monotonic() - started)
        save(output / "process.json", record)
    return record["status"] == "completed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--attempt", required=True, type=Path, help="directory containing validated payload and crop")
    parser.add_argument("--out", required=True, type=Path, help="new directory for this computation")
    args = parser.parse_args()
    started = time.monotonic()
    start_utc = utc()
    attempt = args.attempt.resolve(strict=True)
    out = args.out.resolve()
    if not out.is_relative_to(attempt):
        raise ValueError("Output must be inside the isolated attempt directory")
    task_path = attempt / "payload/task.json"
    task = json.loads(task_path.read_text(encoding="utf-8"))
    preflight = json.loads((attempt / "records/preflight.json").read_text(encoding="utf-8-sig"))
    pdf_info = task["paper"]["pdf"]
    pdf = attempt / "payload" / pdf_info["path"]
    if not (preflight["passed"] and sha(task_path) == preflight["task_sha256"]
            and sha(pdf) == pdf_info["sha256"] == preflight["materials"][0]["sha256"]):
        raise ValueError("Input no longer matches the accepted handoff")
    out.mkdir()
    snapshot = out / "snapshot"
    snapshot.mkdir()
    inputs = [CASE / name for name in ("run.py", "compute.py", "config.json", "plan.md", "extraction.md", "task-card.md")]
    crop = attempt / "records/fig7c-5.png"
    for path in [*inputs, crop, task_path]:
        shutil.copyfile(path, snapshot / path.name)
    settings = {key: "1" for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS")}
    env = os.environ.copy()
    env.update(settings)
    for key in ("PYTHONHOME", "PYTHONPATH"):
        env.pop(key, None)
    limit = min(120, task["limits"]["wall_seconds"])
    record = {
        "argv": [sys.executable, *sys.orig_argv[1:]], "cwd": str(Path.cwd()), "started_utc": start_utc,
        "environment": {"python": sys.version, "platform": platform.platform(),
                        "packages": {name: version(name) for name in ("numpy", "pillow")}, "thread_env": settings},
        "parameters": "snapshot/config.json", "random_seed": None, "randomness_used": False,
        "scope": "interactive fallback: timeout controls calculation child processes only",
        "local_budget_seconds": limit, "pdf_sha256": sha(pdf),
        "snapshot_sha256": {path.name: sha(path) for path in sorted(snapshot.iterdir())},
    }
    passed = False
    try:
        print(f"Starting smoke then full at {start_utc}", flush=True)
        deadline = started + limit
        passed = run_child(out, "smoke", snapshot, env, deadline) and run_child(out, "full", snapshot, env, deadline)
        print(f"Calculation checks passed: {passed}", flush=True)
    finally:
        record.update(ended_utc=utc(), wall_seconds=time.monotonic() - started, exit_code=0 if passed else 1)
        save(out / "run.json", record)
    return record["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
