"""Evaluate the published SSH4 model and compare it with Fig. 1(b)."""

import csv
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont, __version__ as pillow_version


def spectrum(x, diagnostic=False):
    one = np.ones_like(x)
    cell = np.column_stack((x, x, x, one) if diagnostic else (x, one, one, one))
    hopping = np.tile(cell, (1, 6))[:, :23]
    h = np.zeros((len(x), 24, 24))
    idx = np.arange(23)
    h[:, idx, idx + 1] = h[:, idx + 1, idx] = hopping
    energies, states = np.linalg.eigh(h)
    return h, energies, states


def read_figure(crop, config):
    pixels = np.asarray(Image.open(crop).convert("RGB"), dtype=np.int16)
    rows = []
    for r in config["samples"]:
        column = round(config["x_zero"] + r * (config["x_two"] - config["x_zero"]) / 2)
        red, green, blue = pixels[:, column, :].T
        points = np.flatnonzero((blue - red > 25) & (blue - green > 25))
        strokes = np.split(points, np.flatnonzero(np.diff(points) > 1) + 1)
        if len(strokes) < 2 or not (2 <= len(strokes[0]) <= 18 and 2 <= len(strokes[-1]) <= 18):
            raise ValueError(f"Ambiguous outer blue traces at r={r}")
        values = [(config["y_zero"] - np.median(stroke)) / config["pixels_per_energy"]
                  for stroke in (strokes[-1], strokes[0])]
        rows.append((r, *values))
    return np.array(rows)


def save_csv(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def plot(path, x, energies, alternative, samples):
    image = Image.new("RGB", (1400, 660), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=20)
    bold = ImageFont.load_default(size=28)
    draw.text((700, 25), "SSH4 open chain | Xie et al. Fig. 1(b)", font=bold, fill="#182c3a", anchor="mt")
    for left, levels, label in ((86, energies, "Published parameters"),
                                 (778, alternative, "Diagnostic parameters")):
        width, top, height = 550, 120, 420

        def point(r, energy):
            return (left + r * width / 2, top + (4 - energy) * height / 8)

        draw.text((left + width / 2, 78), label, font=bold, fill="#182c3a", anchor="mt")
        for r in (0, 0.5, 1, 1.5, 2):
            px, _ = point(r, 0)
            draw.line((px, top, px, top + height), fill="#e2e8ef")
            draw.text((px, top + height + 12), f"{r:g}", font=font, fill="#182c3a", anchor="mt")
        for energy in (-4, -2, 0, 2, 4):
            _, py = point(0, energy)
            draw.line((left, py, left + width, py), fill="#e2e8ef")
            draw.text((left - 10, py), f"{energy:g}", font=font, fill="#182c3a", anchor="rm")
        for index, branch in enumerate(levels.T):
            color = "#b24536" if index in (11, 12) else "#176192"
            draw.line([point(r, e) for r, e in zip(x, branch, strict=True)], fill=color, width=2)
        for r, lower, upper in samples:
            for energy in (lower, upper):
                px, py = point(r, energy)
                draw.ellipse((px - 4, py - 4, px + 4, py + 4), fill="#1a1b1c")
        draw.rectangle((left, top, left + width, top + height), outline="#425767", width=2)
        draw.text((left + width / 2, 595), "1/gamma", font=font, fill="#182c3a", anchor="mt")
    draw.text((15, 98), "E/(hbar t0)", font=font, fill="#182c3a")
    draw.text((700, 630), "Black points: outer branches digitized from the published figure", font=font,
              fill="#182c3a", anchor="mt")
    image.save(path)


def compute(output, config, crop):
    if config["cells"] != 6:
        raise ValueError("this figure uses six complete unit cells")
    x = np.linspace(0, 2, config["intervals"] + 1)
    h, levels, states = spectrum(x)
    _, alternative, _ = spectrum(x, diagnostic=True)
    output.mkdir()
    csv_path = output / "spectrum.csv"
    save_csv(csv_path, ("inverse_gamma", *(f"level_{i:02d}" for i in range(1, 25))), np.column_stack((x, levels)))
    stored = np.loadtxt(csv_path, delimiter=",", skiprows=1)
    expected_uniform = np.sort(2 * np.cos(np.pi * np.arange(1, 25) / 25))
    four_sites = 2 * np.cos(np.pi * np.arange(1, 5) / 5)
    expected_zero = np.sort(np.r_[np.tile(four_sites, 5), [-np.sqrt(2), 0, 0, np.sqrt(2)]])
    singular = np.linalg.svd(h[:, ::2, 1::2], compute_uv=False)
    independent = np.sort(np.column_stack((-singular, singular)), axis=1)
    sampled = read_figure(crop, config["figure"])
    idx = np.array([int(np.argmin(np.abs(x - r))) for r in sampled[:, 0]])
    if not np.allclose(x[idx], sampled[:, 0], rtol=0, atol=1e-14):
        raise ValueError("calculation grid must contain the selected figure coordinates")
    published_outer, alternative_outer = levels[idx][:, [0, -1]], alternative[idx][:, [0, -1]]
    save_csv(output / "figure-samples.csv", ("inverse_gamma", "figure_lower", "figure_upper", "published_lower",
             "published_upper", "diagnostic_lower", "diagnostic_upper"),
             np.column_stack((sampled, published_outer, alternative_outer)))
    save_csv(output / "diagnostic-spectrum.csv", ("inverse_gamma", *(f"level_{i:02d}" for i in range(1, 25))),
             np.column_stack((x, alternative)))

    def metric(name, value, threshold, kind="internal_numerical"):
        value = float(np.max(np.abs(value)))
        return {"name": name, "kind": kind, "value": value, "threshold": threshold, "unit": "E/(hbar t0)",
                "status": "pass" if value <= threshold else "fail"}

    checks = [metric("CSV round trip", stored - np.column_stack((x, levels)), 1e-12),
              metric("Eigenpair residual", h @ states - states * levels[:, None, :], 1e-12),
              metric("Chiral pairing", levels + levels[:, ::-1], 1e-12),
              metric("Independent sublattice SVD", levels - independent, 1e-12, "independent_physics"),
              metric("Uniform open chain at 1/gamma=1", levels[len(x) // 2] - expected_uniform, 1e-12, "independent_physics"),
              metric("Disconnected segments at 1/gamma=0", levels[0] - expected_zero, 1e-12, "independent_physics"),
              metric("Published parameters vs Fig. 1(b)", published_outer - sampled[:, 1:],
                     config["figure"]["tolerance"], "digitized_figure")]
    half = int(np.argmin(np.abs(x - 0.5)))
    edge = states[half][:, 11:13]
    result = {"grid_points": len(x), "levels_per_point": 24, "checks": checks,
              "passed": all(check["status"] == "pass" for check in checks),
              "near_zero_at_half": levels[half, 11:13].tolist(),
              "near_zero_splitting_at_half": float(levels[half, 12] - levels[half, 11]),
              "first_and_last_cell_weight_at_half": np.sum(edge[np.r_[0:4, 20:24], :] ** 2, axis=0).tolist(),
              "diagnostic_max_outer_error": float(np.max(np.abs(alternative_outer - sampled[:, 1:]))),
              "environment": {"python": sys.version, "numpy": np.__version__, "pillow": pillow_version},
              "randomness_used": False}
    plot(output / "fig1b.png", x, levels, alternative, sampled)
    (output / "checks.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    output, config, crop = map(Path, sys.argv[1:])
    raise SystemExit(compute(output, json.loads(config.read_text(encoding="utf-8")), crop))
