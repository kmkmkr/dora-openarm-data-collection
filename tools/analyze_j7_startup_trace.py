"""Summarize OpenArm J7 bilateral-control startup traces."""

import argparse
import csv
import statistics
import sys
from pathlib import Path


COMPONENTS = {
    "P": "motor_tau_p_estimate",
    "D": "motor_tau_d_estimate",
    "gravity": "gravity",
    "friction": "friction_total",
    "feedforward": "motor_tau_feedforward",
    "total_estimate": "motor_tau_total_estimate",
}


def number(row, field):
    return float(row[field])


def optional_number(row, field, default):
    value = row.get(field)
    if value in (None, ""):
        return default
    return float(value)


def sample_number(row):
    return int(row["sample"])


def sample_details(row, initial_q):
    values = {
        "P": number(row, "motor_tau_p_estimate"),
        "D": number(row, "motor_tau_d_estimate"),
        "gravity": number(row, "gravity"),
        "friction": number(row, "friction_total"),
    }
    gravity_raw = optional_number(row, "gravity_raw", values["gravity"])
    gravity_scale = optional_number(row, "gravity_scale", 1.0)
    dominant = max(values, key=lambda name: abs(values[name]))
    return (
        f"sample={sample_number(row)} "
        f"t={number(row, 'elapsed_us') / 1000.0:.3f}ms "
        f"ref_updates={int(row['reference_updates'])}\n"
        f"    q={number(row, 'joint_q'):+.6f} "
        f"dq={number(row, 'joint_dq'):+.6f} "
        f"delta_q={number(row, 'joint_q') - initial_q:+.6f} "
        f"q_ref={number(row, 'joint_q_ref'):+.6f}\n"
        f"    P={values['P']:+.6f} D={values['D']:+.6f} "
        f"G_raw={gravity_raw:+.6f} G_scale={gravity_scale:g} "
        f"G={values['gravity']:+.6f} F={values['friction']:+.6f} "
        f"tau_ff={number(row, 'motor_tau_feedforward'):+.6f} "
        f"tau_total_est={number(row, 'motor_tau_total_estimate'):+.6f}\n"
        f"    dominant={dominant}({values[dominant]:+.6f} Nm)"
    )


def summarize(path, position_threshold, velocity_threshold):
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise ValueError(f"{path}: no samples")

    initial_q = number(rows[0], "joint_q")
    intervals = [
        (number(current, "monotonic_ns") - number(previous, "monotonic_ns")) / 1000.0
        for previous, current in zip(rows, rows[1:])
    ]
    first_valid_reference = next(
        (row for row in rows if int(row["reference_updates"]) > 0), None
    )
    onset = next(
        (
            row
            for row in rows
            if abs(number(row, "joint_q") - initial_q) >= position_threshold
            or abs(number(row, "joint_dq")) >= velocity_threshold
        ),
        None,
    )
    peak_velocity = max(rows, key=lambda row: abs(number(row, "joint_dq")))
    peak_total = max(
        rows, key=lambda row: abs(number(row, "motor_tau_total_estimate"))
    )

    print(f"\n=== {rows[0]['role']}: {path} ===")
    period = f" median_period={statistics.median(intervals):.1f}us" if intervals else ""
    print(
        f"samples={len(rows)} "
        f"duration={number(rows[-1], 'elapsed_us') / 1000.0:.3f}ms{period}"
    )
    print(
        f"Kp={number(rows[0], 'kp'):g} Kd={number(rows[0], 'kd'):g} "
        f"Fc={number(rows[0], 'fc'):g} k={number(rows[0], 'k'):g} "
        f"Fv={number(rows[0], 'fv'):g} Fo={number(rows[0], 'fo'):g} "
        f"G_scale={optional_number(rows[0], 'gravity_scale', 1.0):g}"
    )
    zero_refs = sum(int(row["reference_updates"]) == 0 for row in rows)
    print(f"reference_updates=0 samples: {zero_refs}")
    if first_valid_reference:
        print(
            "first valid reference: "
            f"sample={sample_number(first_valid_reference)} "
            f"t={number(first_valid_reference, 'elapsed_us') / 1000.0:.3f}ms"
        )
    else:
        print("first valid reference: not captured")

    print("first command:")
    print("  " + sample_details(rows[0], initial_q).replace("\n", "\n  "))
    if onset:
        print("movement onset:")
        print("  " + sample_details(onset, initial_q).replace("\n", "\n  "))
    else:
        print("movement onset: not detected at configured thresholds")
    print("peak absolute velocity:")
    print("  " + sample_details(peak_velocity, initial_q).replace("\n", "\n  "))
    print("peak absolute estimated MIT torque:")
    print("  " + sample_details(peak_total, initial_q).replace("\n", "\n  "))

    maxima = []
    for label, field in COMPONENTS.items():
        peak = max(rows, key=lambda row: abs(number(row, field)))
        maxima.append(
            f"{label}={number(peak, field):+.6f}@sample{sample_number(peak)}"
        )
    print("max absolute components: " + ", ".join(maxima))
    return rows[0]["role"], int(rows[0]["monotonic_ns"])


def discover(paths):
    files = []
    for path in paths:
        if path.is_dir():
            files.extend(sorted(path.glob("*_j7_startup.csv")))
        elif path.is_file():
            files.append(path)
        else:
            raise FileNotFoundError(path)
    files = list(dict.fromkeys(path.resolve() for path in files))
    if not files:
        raise ValueError("No *_j7_startup.csv files found")
    return files


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--position-threshold", type=float, default=0.002)
    parser.add_argument("--velocity-threshold", type=float, default=0.02)
    args = parser.parse_args()
    if args.position_threshold < 0 or args.velocity_threshold < 0:
        raise ValueError("thresholds must be non-negative")

    starts = [
        summarize(path, args.position_threshold, args.velocity_threshold)
        for path in discover(args.paths)
    ]
    if len(starts) > 1:
        first_timestamp = starts[0][1]
        print("\nTrace start offsets:")
        for role, timestamp in starts:
            print(f"  {role}: {(timestamp - first_timestamp) / 1_000_000:+.3f}ms")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        raise SystemExit(1)
