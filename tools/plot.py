"""Plot a simulation CSV from sim/demo.c: speed, current and duty over time.

    python tools/plot.py demo.csv docs/demo.png
"""
import csv
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def main(src, out):
    with open(src, newline="") as f:
        rows = list(csv.DictReader(f))
    t = [float(r["t_s"]) for r in rows]
    col = lambda k: [float(r[k]) for r in rows]  # noqa: E731

    fig, ax = plt.subplots(3, 1, figsize=(10, 7), sharex=True)
    ax[0].plot(t, col("target_rpm"), "--", color="0.5", lw=1, label="target")
    ax[0].plot(t, col("ref_rpm"), color="tab:blue", lw=1, label="ramp")
    ax[0].plot(t, col("true_rpm"), color="tab:orange", lw=1, label="motor")
    ax[0].set_ylabel("output speed (rpm)")
    ax[0].legend(loc="upper right")

    ax[1].plot(t, col("i_ref_a"), color="tab:blue", lw=1, label="current reference")
    ax[1].plot(t, col("i_true_a"), color="tab:orange", lw=1, label="motor current")
    ax[1].axhline(3.0, color="tab:red", lw=0.8, ls=":", label="limit")
    ax[1].axhline(-3.0, color="tab:red", lw=0.8, ls=":")
    ax[1].set_ylabel("current (A)")
    ax[1].legend(loc="upper right")

    ax[2].plot(t, col("duty"), color="tab:green", lw=1)
    ax[2].set_ylabel("PWM duty")
    ax[2].set_xlabel("time (s)")

    events = [(1.0, "load 0.5 N m"), (1.6, "load off"), (2.0, "reverse"), (3.0, "12 V -> 10 V"),
              (3.5, "rotor blocked")]
    for x, label in events:
        for a in ax:
            a.axvline(x, color="0.8", lw=0.8)
        ax[0].text(x + 0.02, ax[0].get_ylim()[1] * 0.85, label, fontsize=8)
    fig.suptitle("Simulated 12 V 30:1 gearmotor, cascaded current (20 kHz) and speed (1 kHz) control")
    fig.tight_layout()
    fig.savefig(out, dpi=110)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
