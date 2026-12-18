"""Make figures/lift.png for the weekly-report golden fixture (add-weekly-report-command).

Synthetic data: a smooth lift-like curve over one beat. The text font is the tests' stand-in,
the bundled DejaVu Serif, not Calibri, so the figure can be regenerated anywhere and matches
what CI draws. Run from the repository root:

    uv run python tests/fixtures/weekly_report/good/scripts/lift.py
"""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import numpy as np  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[3]))  # tests/, for the stand-in helper

from _weekly_report_fonts import apply_stand_in  # noqa: E402

from mosquito_cfd.weekly_report import report_style, save_report_figure  # noqa: E402

apply_stand_in()

phase = np.linspace(0.0, 1.0, 101)
lift = 1.2 * np.sin(2 * np.pi * phase) ** 2

with report_style():
    fig = Figure(figsize=(3.0, 2.0))
    ax = fig.add_subplot()
    ax.plot(phase, lift)
    ax.set_xlabel("Time (wingbeats)")
    ax.set_ylabel(r"lab-frame $C_L$ (–)")
    ax.set_title("Lift over one beat")
    fig.tight_layout()
save_report_figure(
    fig,
    HERE.parent / "figures" / "lift.png",
    "Lab-frame lift over one beat, normalized by F_ref.",
)
