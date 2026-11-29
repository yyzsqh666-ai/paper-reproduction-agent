"""Read-only audit of the original case, with an isolated replay."""

from collections import Counter
import csv
from datetime import datetime, timezone
from decimal import Decimal as D, getcontext
import hashlib
import io
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import traceback


AUDIT = Path(__file__).resolve().parent
REL_CASE = Path("cases/joglekar2009-fig1")
CASE = AUDIT.parents[1] / REL_CASE
HISTORY = CASE / "evidence/20261129-full"
PROBES = {D("-10"): D("0.275"), D("-4.5"): D("0.375"), D("-4.1"): D("0.475")}
NEGATIVE = "negative_state"
ABSENT = "no_negative_state"
FAILED = "solver_failed"
getcontext().prec = 60


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(root):
    return {p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob("*")) if p.is_file()}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


def require(condition, detail):
    if not condition:
        raise RuntimeError(detail)


def expected_state(g, p):
    return NEGATIVE if g * p * (1 - p) > 1 else ABSENT


def positive_root(g, p):
    def coth(z):
        expm = (-2 * z).exp()
        return (1 + expm) / (1 - expm)

    def mismatch(v):
        return v * (coth(p * v) + coth((1 - p) * v)) - g

    lo, hi = D(0), g / 2
    require(expected_state(g, p) == NEGATIVE and mismatch(hi) > 0, f"root bracket at {g}, {p}")
    while hi - lo > D("1e-45"):
        mid = (lo + hi) / 2
        if mismatch(mid) > 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def numerical_audit():
    rows = list(csv.DictReader(io.StringIO((HISTORY / "curves.csv").read_text(encoding="utf8"))))
    history = json.loads((HISTORY / "checks.json").read_text(encoding="utf8"), parse_float=D)
    require({D(row["lambda"]) for row in rows} == PROBES.keys(), "unexpected strengths")
    results = {}
    for lam, sample in PROBES.items():
        g = -lam
        width = (D(1) - 4 / g).sqrt()
        theory = [(1 - width) / 2, (1 + width) / 2]
        group = [row for row in rows if D(row["lambda"]) == lam]
        grid = [row for row in group if row["sample"] == "grid"]
        require(len(grid) == 2001 and len(group) == 2003, f"row count for {lam}")
        require(all(abs(D(row["p"]) - D(i) / 2000) <= D("1e-15") for i, row in enumerate(grid)),
                f"grid for {lam}")
        for row in group:
            p = D(row["p"])
            require(row["state"] == expected_state(g, p) and not row["error"], f"state mismatch: {row}")
            if row["state"] == NEGATIVE:
                v, energy = D(row["kappa_a"]), D(row["energy_over_e0"])
                require(v > 0 and energy < 0 and abs(energy + v*v) <= D("1e-14") * abs(energy),
                        f"invalid energy or root: {row}")
            else:
                require(not any(row[key] for key in ("kappa_a", "energy_over_e0", "relative_residual")),
                        f"nonempty absent row: {row}")
        active = [i for i, row in enumerate(grid) if row["state"] == NEGATIVE]
        i, j = active[0], active[-1]
        require(active == list(range(i, j + 1)), f"disjoint support: {lam}")
        fine = next(item["endpoints"] for item in history["groups"] if item["lambda"] == lam)
        endpoints = {}
        for side, exact, (lo, hi) in zip(("left", "right"), theory, ((i - 1, i), (j, j + 1))):
            grid_lo, grid_hi = D(grid[lo]["p"]), D(grid[hi]["p"])
            mid = (grid_lo + grid_hi) / 2
            require(grid_lo < exact < grid_hi and abs(mid - exact) <= D("0.00025"), f"grid edge: {lam} {side}")
            edge = fine[side]
            outside, inside = edge["curve_outside_p"], edge["curve_inside_p"]
            fine_mid = edge["curve_p"]
            require(expected_state(g, outside) == ABSENT and expected_state(g, inside) == NEGATIVE,
                    f"refined bracket state: {lam} {side}")
            require(abs(inside - outside) <= D("1e-11") and abs(fine_mid - (inside + outside) / 2) <= D("1e-15")
                    and abs(fine_mid - exact) <= D("1e-9"), f"refined edge: {lam} {side}")
            endpoints[side] = dict(
                theory=str(exact), grid_bracket=[str(grid_lo), str(grid_hi)],
                grid_midpoint=str(mid), grid_abs_error=str(abs(mid - exact)),
                archived_refined_midpoint=str(fine_mid), refined_abs_error=str(abs(fine_mid - exact)),
                refined_bracket=[str(outside), str(inside)], refined_bracket_width=str(abs(inside - outside)),
            )
        sample_row = next(row for row in grid if D(row["p"]) == sample)
        root = positive_root(g, sample)
        saved = D(sample_row["kappa_a"])
        error = abs(root - saved)
        require(error <= D("1e-10"), f"root error for {lam}: {error}")
        results[str(lam)] = {
            "counts": dict(Counter(row["state"] for row in group)),
            "endpoints": endpoints, "interior": {
                "p": str(sample), "independent_v": str(root), "archived_v": str(saved), "abs_error": str(error),
            },
        }
    return results


def checked_history():
    baseline = CASE / "records/baseline"
    for name, expected in read(baseline / "record.json")["sha256"].items():
        require(sha(baseline / Path(name).name) == expected, f"baseline hash: {name}")
    prereg = read(CASE / "records/pre-run.json")
    for name, expected in prereg["sha256"].items():
        require(sha(CASE / name) == expected, f"preregistration hash: {name}")
    times = {}
    for mode in ("smoke", "full"):
        output = CASE / "evidence" / f"20261129-{mode}"
        run = read(output / "run.json")
        require(run["exit_code"] == 0 and read(output / "checks.json")["passed"], f"archived {mode}")
        require(datetime.fromisoformat(prereg["registered_utc"]) < datetime.fromisoformat(run["started_utc"]),
                f"late preregistration for {mode}")
        for root, manifest in ((CASE, run["inputs"]), (output, run["outputs"])):
            for name, expected in manifest.items():
                require(sha(root / name) == expected["sha256"] and (root / name).stat().st_size == expected["bytes"],
                        f"archived {mode} manifest mismatch: {name}")
        require(sha(CASE / "source/paper.pdf") == run["local_source_pdf"]["sha256"], f"PDF hash in {mode}")
        times[mode] = run["started_utc"]
    return {"preregistered_utc": prereg["registered_utc"], "run_starts_utc": times,
            "baseline_preregistered_and_run_hashes_verified": True}


def classification_probes(copy):
    original = runpy.run_path(str(copy / "run.py"))
    from scipy.optimize import brentq

    cfg = read(copy / "config.json")
    classify = original["curve_point"]
    tests = [
        ("zero_energy_at_critical_strength", classify(4, 0.5, cfg, brentq), ABSENT),
        ("below_threshold", classify(4.1, 0.4, cfg, brentq), ABSENT),
        ("forced_iteration_failure", classify(10, 0.5, {**cfg, "root_maxiter": 1}, brentq), FAILED),
        ("solver_returns_spurious_zero", classify(10, 0.5, cfg, lambda *a, **kw: 0.0), FAILED),
    ]
    result = {}
    for name, point, expected in tests:
        require(point.state == expected and point.kappa_a is None and point.energy_over_e0 is None
                and bool(point.error) == (expected == FAILED), f"probe {name}: {point}")
        result[name] = point._asdict()
    return result


def replay(result):
    historical = read(HISTORY / "run.json")
    sandbox = AUDIT / "sandbox"
    copy = sandbox / REL_CASE
    for name in [*historical["inputs"], "source/paper.pdf"]:
        dst = copy / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(CASE / name, dst)
        require(sha(dst) == sha(CASE / name), f"replay input copy: {name}")

    argv = [sys.executable, *historical["argv"][1:-2], "--out", "rerun"]
    result.update(cwd=str(sandbox), argv=argv, command=subprocess.list2cmdline(argv))
    proc = subprocess.run(argv, cwd=sandbox, capture_output=True, timeout=60)
    result["exit_code"] = proc.returncode
    (AUDIT / "launcher-stdout.txt").write_bytes(proc.stdout)
    (AUDIT / "launcher-stderr.txt").write_bytes(proc.stderr)
    require(proc.returncode == 0, "isolated replay failed")
    rerun = sandbox / "rerun"
    run = read(rerun / "run.json")
    require(run["parameters"] == historical["parameters"] and run["dependencies"] == historical["dependencies"]
            and run["inputs"] == historical["inputs"] and run["exit_code"] == 0,
            "isolated replay inputs, parameters, dependencies or exit differed")
    require(run["local_source_pdf"] == historical["local_source_pdf"], "isolated replay PDF differed")
    result["product_hashes"] = {name: sha(rerun / name) for name in historical["outputs"]}
    result["matches"] = {name: actual == historical["outputs"][name]["sha256"]
                         for name, actual in result["product_hashes"].items()}
    result["rows"] = len((rerun / "curves.csv").read_bytes().splitlines()) - 1
    result["elapsed_seconds"] = run["elapsed_seconds"]
    require(all(result["matches"].values()) and result["rows"] == 6009, "replay output changed")
    return copy


def main():
    started = datetime.now(timezone.utc)
    before = inventory(CASE)
    result = {"started_utc": started.isoformat(), "cwd": str(Path.cwd()), "argv": sys.orig_argv,
              "python_version": sys.version, "seed": None, "criteria_sha256": sha(AUDIT / "criteria.md"),
              "audit_script_sha256": sha(Path(__file__)), "replay": {}, "exit_code": 1}
    try:
        result["archived_evidence"] = checked_history()
        result["numerical"] = numerical_audit()
        copy = replay(result["replay"])
        result["classification_probes"] = classification_probes(copy)
        result["exit_code"] = 0
    except Exception:
        result["error"] = traceback.format_exc()
    finally:
        after = inventory(CASE)
        write(AUDIT / "original-file-hashes.json", {"before": before, "after": after})
        result["original_files_unchanged"] = before == after
        if before != after:
            result["exit_code"] = 1
        result["ended_utc"] = datetime.now(timezone.utc).isoformat()
        write(AUDIT / "audit.json", result)
    if "error" in result:
        print(result["error"], file=sys.stderr)
    print(f"Audit exit {result['exit_code']}")
    return result["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
