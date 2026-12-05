"""Diagonalize the bulk SSH model, check the exported bands, and plot Fig. 7(c)."""

import csv
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def maxabs(array):
    return float(np.max(np.abs(array)))


def metric(name, kind, value, limit, unit, reference):
    return {"name": name, "kind": kind, "status": "pass" if value <= limit else "fail",
            "value": value, "threshold": limit, "unit": unit, "evidence": reference}


def plot(path, data):
    image = Image.new("RGB", (960, 620), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=24)
    title = ImageFont.load_default(size=32)
    left, top, width, height = 130, 100, 750, 420

    def point(q, energy):
        return left + (q + 1) * width / 2, top + (2.1 - energy) * height / 4.2

    draw.text((480, 36), "SSH bulk dispersion | Fig. 7(c), w = v", fill="#172737",
              font=title, anchor="mt")
    for level in range(-2, 3):
        _, y = point(0, level)
        draw.line((left, y, left + width, y), fill="#98a5af" if level == 0 else "#e3e8ec")
        draw.text((left - 15, y), str(level), fill="#172737", font=font, anchor="rm")
    for q in (-1, -0.5, 0, 0.5, 1):
        x, _ = point(q, 0)
        draw.line((x, top, x, top + height), fill="#e3e8ec")
        draw.text((x, top + height + 12), f"{q:g}", fill="#172737", font=font, anchor="mt")
    for column in (1, 2):
        draw.line([point(row[0], row[column]) for row in data], fill="#006fa3", width=4)
    draw.rectangle((left, top, left + width, top + height), outline="#334758", width=2)
    draw.text((505, 580), "k/pi", fill="#172737", font=font, anchor="mt")
    draw.text((25, 305), "E/v", fill="#172737", font=font, anchor="lm")
    image.save(path)


def figure_samples(crop, data, config, output):
    pixels = np.asarray(Image.open(crop).convert("RGB"), dtype=np.int16)
    rows = []
    for q in config["q"]:
        x = round(config["x_center"] + config["pixels_per_q"] * q)
        red, green, blue = pixels[:, x, :].T
        blue_rows = np.flatnonzero((blue - red >= 60) & (green - red >= 35) & (blue >= 95))
        for column, mask in [(1, blue_rows > config["y_zero"]), (2, blue_rows < config["y_zero"])]:
            stroke = blue_rows[mask]
            if not (3 <= stroke.size <= 24 and stroke[-1] - stroke[0] == stroke.size - 1):
                raise ValueError(f"Ambiguous curve pixels at x={x}, branch={column}: {stroke}")
            y = float(np.median(stroke))
            reference = (config["y_zero"] - y) / config["pixels_per_energy"]
            actual = float(np.interp(q, data[:, 0], data[:, column]))
            rows.append((q, x, y, int(stroke.size), "lower" if column == 1 else "upper",
                         reference, actual, abs(reference - actual)))
    write_csv(output / "figure-samples.csv", ("k_over_pi", "x_pixel", "y_center_pixel",
              "stroke_width_pixels", "branch", "figure_energy", "computed_energy_over_v",
              "absolute_difference"), rows)
    return max(row[-1] for row in rows)


def write_csv(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def compute(output, mode, config_path, crop):
    config = json.loads(config_path.read_text(encoding="utf-8"))
    intervals = config["intervals"][mode]
    n = config["ring_cells"]
    if intervals % n or n % 2:
        raise ValueError("The grid must include each ring momentum and the band center")
    q = np.linspace(-1, 1, intervals + 1)
    k = np.pi * q
    h = np.zeros((q.size, 2, 2), dtype=complex)
    h[:, 0, 1] = 1 + np.exp(1j * k)
    h[:, 1, 0] = h[:, 0, 1].conj()
    energy, states = np.linalg.eigh(h)
    csv_path = output / "bands.csv"
    header = ("k_over_pi", "k_radians", "lower_energy_over_v", "upper_energy_over_v")
    write_csv(csv_path, header, np.column_stack((q, k, energy)))
    with csv_path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        if next(reader) != list(header):
            raise ValueError("Unexpected CSV schema")
        stored = np.array([list(map(float, row)) for row in reader])
    if (stored.shape != (q.size, 4) or not np.isfinite(stored).all()
            or not np.all(np.diff(stored[:, 0]) > 0) or not np.all(stored[:, 2] <= stored[:, 3])):
        raise ValueError("CSV shape, ordering, or finiteness check failed")
    levels = stored[:, 2:]
    cosine = 2 * np.cos(stored[:, 1] / 2)

    # Eq. (20) implemented independently as bonds between 2*n physical sites.
    ring = np.zeros((2 * n, 2 * n))
    for site in range(2 * n):
        neighbor = (site + 1) % (2 * n)
        ring[site, neighbor] = ring[neighbor, site] = 1
    ring_levels = np.linalg.eigvalsh(ring)
    bloch_levels = np.sort(levels[:-1:intervals // n].ravel())
    write_csv(output / "ring-spectrum.csv", ("rank", "ring_energy_over_v", "bloch_energy_over_v"),
              zip(range(1, 2 * n + 1), ring_levels, bloch_levels, strict=True))

    limit = config["energy_tolerance"]
    numeric = "internal_numerical"
    analytic = "published_values"
    checks = [
        metric("CSV grid", numeric, max(maxabs(stored[:, 0] - q), maxabs(stored[:, 1] - k)),
               config["coordinate_tolerance"], "dimensionless/radians", "bands.csv; fixed grid"),
        metric("Eigenpair residual", numeric, maxabs(h @ states - states * levels[:, None, :]),
               limit, "E/v", "Eq. (24) and bands.csv"),
        metric("Eigenvector orthogonality", numeric, maxabs(states.conj().swapaxes(1, 2) @ states - np.eye(2)),
               limit, "dimensionless", "Eq. (24) eigenvectors"),
        metric("Energy and momentum reflection", numeric, max(maxabs(levels.sum(axis=1)), maxabs(levels - levels[::-1])),
               limit, "E/v", "bands.csv"),
        metric("Published dispersion equation", analytic, maxabs(levels - np.column_stack((-cosine, cosine))),
               limit, "E/v", "PDF p.5 / printed p.5, Eq. (25) evaluated in half-angle form"),
        metric("Zone center extrema", analytic, maxabs(levels[intervals // 2] - [-2, 2]),
               limit, "E/v", "PDF p.5 / printed p.5, Eq. (25), k=0"),
        metric("Zone edge closure", analytic, maxabs(np.diff(levels[[0, -1]], axis=1)),
               limit, "E/v", "PDF p.5 / printed p.5, Eq. (25), k=±π"),
        metric("Periodic real-space ring", "independent_physics", maxabs(ring_levels - bloch_levels),
               limit, "E/v", "ring-spectrum.csv, 32 cells from Eq. (20)"),
    ]
    if mode == "full":
        data = stored[:, [0, 2, 3]]
        figure_error = figure_samples(crop, data, config["figure"], output)
        checks.append(metric("Digitized Fig. 7(c) samples", "digitized_figure", figure_error,
                             config["figure"]["energy_tolerance"], "E/v", "figure-samples.csv and original crop"))
        plot(output / "fig7c.png", data)

    passed = all(check["status"] == "pass" for check in checks)
    result = {"mode": mode, "rows": len(levels), "zone_center": levels[intervals // 2].tolist(),
              "zone_edges": levels[[0, -1]].tolist(), "passed": passed, "checks": checks}
    output.joinpath("checks.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if passed else 1


if __name__ == "__main__":
    output, mode, config, crop = sys.argv[1:]
    raise SystemExit(compute(Path(output), mode, Path(config), Path(crop)))
