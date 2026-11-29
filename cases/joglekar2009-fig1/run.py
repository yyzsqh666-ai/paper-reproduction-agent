"""Recompute Joglekar Fig. 1 and verify its thresholds by ODE shooting."""

import argparse
import csv
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import time
import traceback
from typing import NamedTuple


CASE = Path(__file__).resolve().parent
NEGATIVE = "negative_state"
ABSENT = "no_negative_state"
FAILED = "solver_failed"


class Point(NamedTuple):
    p: float
    state: str
    kappa_a: float | None = None
    energy_over_e0: float | None = None
    relative_residual: float | None = None
    error: str = ""


def sinhc(x):
    return math.sinh(x) / x if x else 1.0


def curve_point(g, p, cfg, brentq):
    weight = g * p * (1 - p)
    if weight <= 1:
        return Point(p, ABSENT)

    def residual(q):
        v = math.sqrt(q)
        return sinhc(v) - weight * sinhc(p * v) * sinhc((1 - p) * v)

    try:
        q = brentq(residual, 0, g**2 / 4, xtol=cfg["root_xtol"], maxiter=cfg["root_maxiter"])
        v = math.sqrt(q)
        error = abs(residual(q)) / sinhc(v)
        if not (math.isfinite(q) and q > 0 and math.isfinite(error)):
            raise ValueError(f"Invalid negative-energy root q={q}, residual={error}")
    except (ValueError, RuntimeError, OverflowError) as exc:
        return Point(p, FAILED, error=f"{type(exc).__name__}: {exc}")
    return Point(p, NEGATIVE, v, -q, error)


def transition(g, outside, inside, cfg, brentq):
    for p, expected in ((outside, ABSENT), (inside, NEGATIVE)):
        point = curve_point(g, p, cfg, brentq)
        if point.state != expected:
            raise RuntimeError(f"Invalid transition bracket: g={g}, {point}")
    while abs(outside - inside) > cfg["transition_bracket_max"]:
        point = curve_point(g, (outside + inside) / 2, cfg, brentq)
        if point.state == FAILED:
            raise RuntimeError(f"Transition evaluation failed: g={g}, {point}")
        if point.state == NEGATIVE:
            inside = point.p
        else:
            outside = point.p
    return outside, inside


def wall_value(g, p, energy, cfg, solve_ivp):
    def free_equation(_y, state):
        psi, slope = state
        return (slope, -energy * psi)

    def propagate(left, right, state):
        if left == right:
            return state
        solution = solve_ivp(
            free_equation, (left, right), state, method="DOP853",
            rtol=cfg["shooting_rtol"], atol=cfg["shooting_atol"],
        )
        if not solution.success:
            raise RuntimeError(f"Shooting failed at g={g}, p={p}, E/E0={energy}: {solution.message}")
        return solution.y[:, -1]

    psi, slope = propagate(0, p, (0, 1))
    return float(propagate(p, 1, (psi, slope - g * psi))[0])


def check_curve(g, points, edges, cfg, brentq, solve_ivp):
    tolerance = cfg["tolerances"]
    grid = [point for kind, point in points if kind == "grid"]
    active = [i for i, point in enumerate(grid) if point.state == NEGATIVE]
    solved = [point for _, point in points if point.state == NEGATIVE]
    residual = max(point.relative_residual for point in solved)
    reflection = max(
        abs(left.kappa_a - right.kappa_a) for left, right in zip(grid, reversed(grid))
        if left.state == right.state == NEGATIVE
    )
    counts = {state: sum(point.state == state for _, point in points)
              for state in (NEGATIVE, ABSENT, FAILED)}
    checks = {
        "curve_valid": bool(
            counts[FAILED] == 0 and active == list(range(active[0], active[-1] + 1))
            and grid[0].state == grid[-1].state == ABSENT
            and grid[len(grid) // 2].state == NEGATIVE
        ),
        "residual": residual <= tolerance["relative_residual"],
        "reflection": reflection <= tolerance["reflection_kappa_a"] and
        all(left.state == right.state for left, right in zip(grid, reversed(grid))),
    }

    endpoints = {}
    energy_offset = cfg["shooting_energy_offset"]
    for side, sign in (("left", -1), ("right", 1)):
        expected = (1 + sign * math.sqrt(1 - 4 / g)) / 2
        outside, inside = edges[side]
        numerical = (outside + inside) / 2
        interval = (0, 0.5) if side == "left" else (0.5, 1)

        def shooting_position(energy):
            return brentq(
                lambda p: wall_value(g, p, energy, cfg, solve_ivp),
                *interval, xtol=cfg["root_xtol"],
            )

        zero = shooting_position(0)
        positive = shooting_position(energy_offset)
        negative = shooting_position(-energy_offset)
        width = abs(positive - negative)
        endpoints[side] = {
            "analytic_p": expected, "curve_p": numerical,
            "curve_absolute_error": abs(numerical - expected),
            "curve_outside_p": outside, "curve_inside_p": inside,
            "curve_bracket_width": abs(inside - outside),
            "shooting_zero_p": zero, "shooting_absolute_error": abs(zero - expected),
            "shooting_positive_energy_p": positive, "shooting_negative_energy_p": negative,
            "shooting_bracket_width": width,
        }
        checks[f"{side}_transition"] = (
            abs(numerical - expected) <= tolerance["critical_position"]
            and abs(inside - outside) <= cfg["transition_bracket_max"]
        )
        checks[f"{side}_shooting"] = (
            abs(zero - expected) <= tolerance["critical_position"]
            and sign * (positive - expected) > 0 and sign * (negative - expected) < 0
            and width <= tolerance["shooting_bracket_width"]
        )

    comparisons = []
    for p in cfg["shooting_positions"]:
        root = brentq(
            lambda e: wall_value(g, p, e, cfg, solve_ivp), -g**2 / 4, math.pi**2,
            xtol=cfg["root_xtol"],
        )
        point = curve_point(g, p, cfg, brentq)
        error = abs(root - point.energy_over_e0) if point.state == NEGATIVE else None
        agree = ((point.state == NEGATIVE and root < 0) or (point.state == ABSENT and root > 0))
        comparisons.append({
            "p": p, "shooting_energy_over_e0": root, "curve_state": point.state,
            "curve_energy_over_e0": point.energy_over_e0, "absolute_error": error,
            "sign_agrees": agree,
        })
    checks["shooting_energy"] = all(
        row["sign_agrees"] and (row["absolute_error"] is None or row["absolute_error"] <= tolerance["energy"])
        for row in comparisons
    )
    return {
        "lambda": -g, "counts": counts, "peak_kappa_a": max(p.kappa_a for p in solved),
        "max_relative_residual": residual, "max_reflection_error": reflection,
        "endpoints": endpoints, "shooting_energy_comparisons": comparisons, "checks": checks,
    }


def calculate(out, cfg, mode):
    from scipy.integrate import solve_ivp
    from scipy.optimize import brentq

    intervals = cfg["intervals"][mode]
    grid = [i / intervals for i in range(intervals + 1)]
    groups = {}
    edges = {}
    with (out / "curves.csv").open("w", encoding="utf8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("lambda", "sample", *Point._fields))
        for lam in cfg["lambdas"]:
            g = -lam
            points = [("grid", curve_point(g, p, cfg, brentq)) for p in grid]
            writer.writerows((lam, kind, *point) for kind, point in points)
            edges[lam] = {side: transition(g, wall, 0.5, cfg, brentq)
                          for side, wall in (("left", 0), ("right", 1))}
            offset = cfg["edge_sample_offset"]
            near_edges = [("near_threshold", curve_point(g, p, cfg, brentq)) for p in
                          (edges[lam]["left"][1] + offset, edges[lam]["right"][1] - offset)]
            writer.writerows((lam, kind, *point) for kind, point in near_edges)
            groups[lam] = points + near_edges

    results = [check_curve(-lam, points, edges[lam], cfg, brentq, solve_ivp)
               for lam, points in groups.items()]
    critical = curve_point(4, 0.5, cfg, brentq)
    zero_wall = wall_value(4, 0.5, 0, cfg, solve_ivp)
    special = {
        "g": 4, "p": 0.5, "curve_state": critical.state, "shooting_zero_wall_amplitude": zero_wall,
        "passed": critical.state == ABSENT and abs(zero_wall) <= cfg["tolerances"]["critical_wall_amplitude"],
    }
    probe = None
    if mode == "smoke":
        forced = curve_point(10, 0.5, {**cfg, "root_maxiter": 1}, brentq)
        probe = {"g": 10, "p": 0.5, "root_maxiter": 1, **forced._asdict(),
                 "passed": forced.state == FAILED and bool(forced.error)}
    passed = (all(all(r["checks"].values()) for r in results) and special["passed"]
              and (probe is None or probe["passed"]))
    save_json(out / "checks.json", {
        "passed": passed, "groups": results, "zero_energy_special_case": special,
        "injected_failure_probe": probe,
    })
    for result in results:
        print(f"Lambda={result['lambda']:g}: {result['counts']}, "
              f"peak={result['peak_kappa_a']:.10f}, residual={result['max_relative_residual']:.3g}, "
              f"checks={'PASS' if all(result['checks'].values()) else 'FAIL'}")
    if probe:
        print(f"Injected solver failure: {probe['state']}, {probe['error']}")
    if mode == "full":
        plot(out, groups)
    return 0 if passed else 1


def plot(out, groups):
    from matplotlib import pyplot as plt

    fig, ax = plt.subplots(figsize=(7.2, 4.8), layout="constrained")
    for (lam, rows), color, style in zip(groups.items(), ("#C3321B", "#204FC0", "#202020"), ("-", "--", "-.")):
        points = sorted((point for _, point in rows), key=lambda point: point.p)
        ax.plot([p.p for p in points], [math.nan if p.kappa_a is None else p.kappa_a for p in points],
                color=color, linestyle=style, linewidth=1.8, label=rf"$\Lambda = {lam:g}$")
    ax.set(xlabel=r"$p=x_0/a$", ylabel=r"$\kappa a$", xlim=(0, 1), ylim=(0, 5))
    ax.set_axisbelow(True)
    ax.grid(color="0.87", linewidth=0.65)
    ax.legend(loc="upper right", frameon=True)
    fig.savefig(out / "figure1.png", dpi=200)
    plt.close(fig)


def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf8")


def file_info(path):
    with path.open("rb") as stream:
        return {"bytes": path.stat().st_size, "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("smoke", "full"), default="full")
    parser.add_argument("--out", type=Path, help="New output directory (refuses overwrite)")
    args = parser.parse_args()
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    out = (args.out or CASE / "outputs" / started.strftime("%Y%m%dT%H%M%S.%fZ")).resolve()
    out.mkdir(parents=True, exist_ok=False)
    status = {
        "mode": args.mode, "started_utc": started.isoformat(), "cwd": str(Path.cwd()),
        "argv": sys.orig_argv, "command": subprocess.list2cmdline(sys.orig_argv),
        "python_executable": sys.executable, "python_version": sys.version,
        "platform": platform.platform(), "random_seed": None,
    }
    code = 1
    with ((out / "stdout.txt").open("w", encoding="utf8") as stdout,
          (out / "stderr.txt").open("w", encoding="utf8") as stderr,
          redirect_stdout(stdout), redirect_stderr(stderr)):
        try:
            inputs = [
                "run.py", "config.json", "requirements-lock.txt", "extraction.md", "plan.md",
                "verification.md", "records/pre-run.json", "records/source.md",
                "records/baseline/record.json",
            ]
            status["inputs"] = {name: file_info(CASE / name) for name in inputs}
            pdf = CASE / "source/paper.pdf"
            status["local_source_pdf"] = file_info(pdf) if pdf.is_file() else None
            cfg = json.loads((CASE / "config.json").read_text(encoding="utf8"))
            status["parameters"] = cfg
            packages = (CASE / "requirements-lock.txt").read_text(encoding="utf8").splitlines()
            status["dependencies"] = {line.split("==")[0]: version(line.split("==")[0]) for line in packages}
            os.environ["MPLBACKEND"] = "Agg"
            os.environ["MPLCONFIGDIR"] = str(CASE / "outputs/.mplconfig")
            code = calculate(out, cfg, args.mode)
        except Exception:
            traceback.print_exc()
    status["exit_code"] = code
    status["ended_utc"] = datetime.now(timezone.utc).isoformat()
    status["elapsed_seconds"] = time.perf_counter() - clock
    status["outputs"] = {path.name: file_info(path) for path in sorted(out.iterdir()) if path.is_file()}
    save_json(out / "run.json", status)
    print(f"{out} (exit {code})")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
