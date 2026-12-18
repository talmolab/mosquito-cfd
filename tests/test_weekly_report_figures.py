"""Figure Lint and Reused Figure Policy tests (OpenSpec ``add-weekly-report-command``).

Figures are built with ``matplotlib.figure.Figure`` (no pyplot global state), so no figure leaks
between tests and no display is needed. Each test docstring names its spec scenario.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import pytest  # noqa: E402
from _git_fakes import commit_all, git, make_repo, write_file  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from mosquito_cfd import weekly_report as wr  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
GOOD_CAPTION = "Lift over one beat, normalized by F_ref."


@pytest.fixture(autouse=True)
def _report_style(request, monkeypatch):
    """Run each test inside the report figure style with the stand-in text font (Figure Lint).

    Calibri is hidden in every weekly-report test (``tests/conftest.py``), so the bundled DejaVu
    Serif stands in for it. Tests marked ``no_report_style`` opt out of both: they check what
    happens outside the style.
    """
    if request.node.get_closest_marker("no_report_style"):
        yield
        return
    from _weekly_report_fonts import apply_stand_in

    apply_stand_in(monkeypatch)
    with wr.report_style():
        yield


def _fig(
    ylabel="Speed (m/s)",
    xlabel="Time (wingbeats)",
    *,
    title="Speed over one beat",
    width=6.0,
    lines=1,
    legend=False,
):
    fig = Figure(figsize=(width, 3.0))
    ax = fig.add_subplot()
    for i in range(lines):
        ax.plot([0, 1], [i, i + 1], label=f"series {i}")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    if legend:
        ax.legend()
    return fig, ax


def _problems(fig, caption=GOOD_CAPTION):
    """Lint as ``save_report_figure`` does: tick formatters first, then the lint."""
    wr.apply_report_ticks(fig)
    return wr.lint_figure(fig, caption)


def _has(problems, word):
    return any(word in p for p in problems)


def _label_problems(label, caption=GOOD_CAPTION):
    fig, _ = _fig(ylabel=label)
    return _problems(fig, caption)


# ---------------------------------------------------------------------------
# baseline
# ---------------------------------------------------------------------------


def test_compliant_figure_has_no_problems():
    """A plain, well-labelled figure passes (the baseline every negative test departs from)."""
    fig, _ = _fig()
    assert _problems(fig) == []


def test_report_units_pinned():
    """REPORT_UNITS is the spec's exact list."""
    assert wr.REPORT_UNITS == frozenset(
        {
            "–",
            "wingbeats",
            "chords",
            "deg",
            "deg/s",
            "rad",
            "rad/s",
            "%",
            "s",
            "ms",
            "Hz",
            "1/s",
            "m/s",
            "mm/s",
            "mm",
            "mm²",
            "mm$^4$",
            "m²/s",
            "mg",
            "N",
            "mN",
            "μN",
            "N·m",
            "Pa",
            "°C",
            "GPU-h",
            "h",
            "cells",
            "steps",
        }
    )
    assert wr.REPORT_DPI == 200


# ---------------------------------------------------------------------------
# units
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("label", ["Force", "CFD (true)", "()", "[N]", "   "])
def test_unitless_and_unknown_unit_labels_rejected(label):
    """Scenario: Unitless and unknown-unit labels rejected (whitespace label too)."""
    problems = _label_problems(label)
    assert _has(problems, "unit") or _has(problems, "y-label"), problems
    if label.strip():
        assert any(repr(label) in p for p in problems), problems


def test_unit_must_end_the_label():
    """Scenario: Unit must end the label."""
    assert _has(_label_problems("Force (N) per wing"), "unit")


@pytest.mark.parametrize(
    ("label", "hint"),
    [
        ("lab-frame C_F,z on wing (-)", "use (–)"),
        ("lab-frame C_F,z on wing (−)", "use (–)"),
        ("lab-frame C_F,z on wing (—)", "use (–)"),
        ("lab-frame force (µN)", "use μN (U+03BC)"),
        ("lab-frame moment (N⋅m)", "use N·m"),
    ],
)
def test_lookalike_units_rejected_with_hint(label, hint):
    """Scenario: Lookalike dash rejected with hint (and the µ / ⋅ lookalikes)."""
    problems = _label_problems(
        label, caption="x, normalized by F_ref, about the hinge."
    )
    assert _has(problems, hint), problems


@pytest.mark.parametrize(
    "label", ["R² (cycle-mean) (–)", "Speed (m/s)", "Span (chords)"]
)
def test_note_before_the_unit_accepted(label):
    """Scenario: Note before the unit accepted."""
    assert not _has(_label_problems(label), "unit")


def test_mathtext_unit_accepted():
    """A mathtext quantity with a plain final unit is fine."""
    assert not _has(_label_problems("$v_{tip}$ (m/s)"), "unit")


# ---------------------------------------------------------------------------
# time axes
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "xlabel", ["Time (–)", "t (–)", "Solver time (–)", "Time to wall contact (–)"]
)
def test_unscaled_time_rejected(xlabel):
    """Scenarios: Unscaled time rejected; Wall contact is still a time axis."""
    fig, _ = _fig(xlabel=xlabel)
    assert _has(_problems(fig), "unscaled time"), _problems(fig)


@pytest.mark.parametrize(
    "xlabel",
    [
        "Time (wingbeats)",
        "Time t/T (–)",
        "τ (–)",
        "Time t·f* (–)",
        "time tU/c (–)",
        "per-step wall time (s)",
        "Time-averaged speed (m/s)",
        "time-stepping error (%)",
        "Run time (GPU-h)",
    ],
)
def test_scaled_or_exempt_time_accepted(xlabel):
    """Scenarios: Scaled time accepted; Compute cost / Time-averaged are not time axes."""
    fig, _ = _fig(xlabel=xlabel)
    assert not _has(_problems(fig), "time"), _problems(fig)


def test_time_averaged_force_is_not_a_time_axis():
    """Scenario: Time-averaged quantity is not a time axis."""
    problems = _label_problems("Time-averaged lab-frame C_L (–)")
    assert not _has(problems, "time"), problems


def test_seconds_need_flight_scale_caption():
    """A time axis in seconds needs the flight-scale mapping named in the caption."""
    fig, _ = _fig(xlabel="Time (s)")
    assert _has(_problems(fig), "flight-scale")
    fig, _ = _fig(xlabel="Time (s)")
    assert not _has(_problems(fig, "Speed, via the flight-scale mapping."), "time")


# ---------------------------------------------------------------------------
# frames, normalization, moments
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("label", ["C_F,z on wing (–)", "$C_{F,z}$ (–)"])
def test_sign_wording_is_not_a_frame(label):
    """Scenario: Sign wording is not a frame."""
    assert _has(_label_problems(label), "frame")


@pytest.mark.parametrize(
    "label",
    [
        "$C_{F_z}$ (–)",
        "CFz (–)",
        r"$\mathbf{F}_z$ (N)",
        "C_L (–)",
        r"$\bar{C}_L$ (–)",
        r"$C_{\rm L}$ (–)",
        r"$U^2\cdot C_L$ (–)",
        r"$\frac{F_z}{F_{ref}}$ (–)",
        "lift (–)",
        "Moment of lift about the hinge (N·m)",
        r"$|\mathbf{F}|$ (N)",
        r"$\tau_y$ (N·m)",
    ],
)
def test_other_force_notations_are_frame_checked(label):
    """Scenario: Other force notations are frame-checked."""
    caption = "x, normalized by F_ref and M_ref, about the hinge."
    assert _has(_label_problems(label, caption), "frame"), label


def test_non_force_labels_are_not_frame_checked():
    """Scenario: Non-force labels are not frame-checked (labels and legend entries)."""
    fig = Figure(figsize=(6.0, 3.0))
    ax = fig.add_subplot()
    ax.plot([0, 1], [0, 1], label="my run")
    ax.plot([0, 1], [1, 0], label="cf. van Veen")
    ax.set_xlabel("CFL (–)")
    ax.set_ylabel("c_max (chords)")
    ax.set_title("Stability")
    ax.legend()
    assert not _has(_problems(fig, "CFL against chord."), "frame")
    assert not _has(_label_problems("Second moment of area (mm$^4$)"), "frame")
    assert not _has(_label_problems("Moment arm (mm)"), "frame")
    assert not _has(_label_problems("moment-arm length (mm)"), "frame")


def test_frame_phrase_must_be_whole():
    """Scenario: Frame phrase must be whole."""
    fig, ax = _fig()
    ax.lines[0].set_label("lab framework force")
    ax.legend()
    assert _has(_problems(fig), "frame")


@pytest.mark.parametrize(
    "label",
    [
        r"$\text{lab-frame}\ C_{F,z}$ (–)",  # control space after a command
        r"$\mathrm{lab\ frame}\ C_L$ (–)",  # control space inside the phrase
        r"$\text{lab-frame}F_z$ (N)",  # glued form joins words; spaced form keeps it
    ],
)
def test_latex_frame_phrase_accepted(label):
    """A frame phrase written in LaTeX is still found (both normalizations)."""
    kind = wr._force_kind(label)
    assert kind[0], (
        f"{label} must be detected as a force for this test to mean anything"
    )
    assert not _has(_label_problems(label), "frame"), _label_problems(label)


def test_micro_sign_unit_triggers_the_force_backstop():
    """``(µN)`` with the micro sign is still a force unit (and gets the μ hint)."""
    problems = _label_problems("$F$ (µN)")
    assert _has(problems, "frame"), problems
    assert _has(problems, "use μN (U+03BC)"), problems


def test_framed_force_accepted():
    """Scenario: Framed force accepted."""
    problems = _label_problems(
        r"wing-frame $C_{F,\mathrm{normal}}$ on wing (–)",
        "Normal force, normalized by F_ref.",
    )
    assert not _has(problems, "frame") and not _has(problems, "normaliz"), problems


def test_force_coefficient_needs_normalization_caption():
    """A (–) force label needs 'normalized by F_ref' in the caption."""
    problems = _label_problems("lab-frame C_F,z (–)", "Lift over one beat.")
    assert _has(problems, "normaliz") and _has(problems, "F_ref"), problems


def test_dimensional_force_needs_no_normalization():
    """A force in newtons has no normalization requirement."""
    problems = _label_problems("lab-frame force (N)", "Lift over one beat.")
    assert not _has(problems, "normaliz"), problems


def test_moment_normalized_by_m_ref_accepted():
    """Scenario: Moment normalized by M_ref accepted."""
    problems = _label_problems(
        r"lab-frame $C_{M,y}$ (–)",
        "Pitch moment, normalized by M_ref, about the hinge.",
    )
    assert problems == [], problems


def test_moment_normalized_by_the_wrong_reference():
    """Scenario: Moment normalized by the wrong reference."""
    problems = _label_problems(
        "lab-frame CF_my (–)", "Pitch moment, normalized by F_ref, about the hinge."
    )
    assert _has(problems, "M_ref"), problems


@pytest.mark.parametrize("label", ["lab-frame C_M,y (–)", "lab-frame CF_my (–)"])
def test_moment_caption_needs_the_hinge(label):
    """Scenario: Moment caption needs the hinge."""
    problems = _label_problems(label, "Pitch moment, normalized by M_ref.")
    assert _has(problems, "about the hinge"), problems


def test_old_normalization_rejected():
    """Scenario: Old normalization rejected."""
    fig, _ = _fig()
    assert _has(_problems(fig, "Lift, F_ref = 624.79."), "624.79")


def test_legend_entry_is_frame_checked():
    """Scenario: Legend entry is frame-checked."""
    fig, ax = _fig()
    ax.lines[0].set_label("CF_x (chord / streamwise)")
    ax.legend()
    assert _has(_problems(fig), "frame")


# ---------------------------------------------------------------------------
# legend, axes, colorbars, titles
# ---------------------------------------------------------------------------


def test_legend_required_for_several_series():
    """Scenario: Legend required for several series."""
    fig, _ = _fig(lines=2)
    assert _has(_problems(fig), "legend")


def test_legend_required_for_scatter_and_bar_series():
    """Scatter and bar series count as labelled series."""
    fig, ax = _fig()
    ax.lines[0].remove()
    ax.scatter([0, 1], [0, 1], label="scatter")
    ax.bar([0, 1], [1, 2], label="bars")
    assert _has(_problems(fig), "legend")


def test_legend_not_required():
    """Scenario: Legend not required (one series, or a figure legend)."""
    fig, _ = _fig(lines=1)
    assert not _has(_problems(fig), "legend")
    fig, _ = _fig(lines=2)
    fig.legend()
    assert not _has(_problems(fig), "legend")
    fig, ax = _fig(lines=1)
    ax.plot([0, 1], [1, 1])  # default _child label: not a labelled series
    assert not _has(_problems(fig), "legend")


def test_twin_and_shared_axes():
    """Scenario: Twin and shared axes."""
    fig, ax = _fig()
    twin = ax.twinx()
    twin.plot([0, 1], [3, 4], color="C1")
    twin.set_ylabel("Height (mm)")
    assert not _has(_problems(fig), "x-label")
    # A twin is not a second panel: the main axes title still suffices.
    assert not _has(_problems(fig), "title"), _problems(fig)
    twin.set_ylabel("Height")
    assert _has(_problems(fig), "Height")

    fig = Figure(figsize=(6.0, 5.0))
    axes = fig.subplots(2, 1, sharex=True)
    for a in axes:
        a.plot([0, 1], [0, 1])
        a.set_xlabel("Time (wingbeats)")
        a.set_ylabel("Speed (m/s)")
        a.label_outer()
    fig.suptitle("Two panels")
    assert not _has(_problems(fig), "x-label"), _problems(fig)


def test_3d_axes_need_a_z_label():
    """Scenario: 3-D axes need a z-label."""
    fig = Figure(figsize=(6.0, 4.0))
    ax = fig.add_subplot(projection="3d")
    ax.plot([0, 1], [0, 1], [0, 1])
    ax.set_xlabel("x (chords)")
    ax.set_ylabel("y (chords)")
    ax.set_title("Path")
    assert _has(_problems(fig), "z-label")
    ax.set_zlabel("z (chords)")
    assert not _has(_problems(fig), "z-label")


def test_axis_off_and_empty_axes():
    """Scenario: Axis off and empty axes."""
    fig = Figure(figsize=(6.0, 3.0))
    off, empty = fig.subplots(1, 2)
    off.imshow([[0, 1], [1, 0]])
    off.axis("off")
    empty.set_xlabel("x (chords)")
    empty.set_ylabel("y (chords)")
    fig.suptitle("Panels")
    problems = _problems(fig)
    assert [p for p in problems if "empty" in p] and all(
        "axes 0" not in p for p in problems
    )


@pytest.mark.parametrize("orientation", ["vertical", "horizontal"])
def test_colorbar_label(orientation):
    """Scenario: Colorbar label."""
    fig = Figure(figsize=(6.0, 4.0))
    ax = fig.add_subplot()
    image = ax.imshow([[0, 1], [1, 0]])
    ax.set_xlabel("x (chords)")
    ax.set_ylabel("y (chords)")
    ax.set_title("Field")
    cbar = fig.colorbar(image, ax=ax, orientation=orientation)
    assert _has(_problems(fig), "colorbar is unlabeled")
    cbar.set_label("Vorticity (1/s)")
    assert _problems(fig) == [], _problems(fig)


def test_single_axes_title():
    """Scenario: Single-axes title (plus a colorbar, no suptitle)."""
    fig = Figure(figsize=(6.0, 4.0))
    ax = fig.add_subplot()
    image = ax.imshow([[0, 1], [1, 0]])
    ax.set_xlabel("x (chords)")
    ax.set_ylabel("y (chords)")
    ax.set_title("Field")
    fig.colorbar(image, ax=ax).set_label("Vorticity (1/s)")
    assert not _has(_problems(fig), "title")


def test_multi_axes_title():
    """Scenario: Multi-axes title."""
    fig = Figure(figsize=(6.0, 3.0))
    for a in fig.subplots(1, 2):
        a.plot([0, 1], [0, 1])
        a.set_xlabel("Time (wingbeats)")
        a.set_ylabel("Speed (m/s)")
        a.set_title("panel")
    assert _has(_problems(fig), "title")
    fig.suptitle("Both panels")
    assert not _has(_problems(fig), "title")


# ---------------------------------------------------------------------------
# size and caption
# ---------------------------------------------------------------------------


def test_size_within_bounds():
    """Scenario: Size within bounds (exactly 6.5 in, exactly 9 pt)."""
    fig, ax = _fig(width=6.5)
    ax.tick_params(labelsize=9)
    ax.xaxis.label.set_fontsize(9)
    assert not _has(_problems(fig), "size")


@pytest.mark.parametrize(
    "case", ["wide", "ticks", "legend", "z-ticks", "colorbar-ticks"]
)
def test_size_out_of_bounds(case):
    """Scenario: Size out of bounds (no caller draw)."""
    if case == "wide":
        fig, _ = _fig(width=6.51)
    elif case == "ticks":
        fig, ax = _fig()
        ax.tick_params(labelsize=8)
    elif case == "legend":
        fig, ax = _fig(lines=2)
        ax.legend(fontsize=8.9)
    elif case == "z-ticks":
        fig = Figure(figsize=(6.0, 4.0))
        ax = fig.add_subplot(projection="3d")
        ax.plot([0, 1], [0, 1], [0, 1])
        ax.set_xlabel("x (chords)")
        ax.set_ylabel("y (chords)")
        ax.set_zlabel("z (chords)")
        ax.set_title("Path")
        ax.zaxis.set_tick_params(labelsize=8)
    else:
        fig = Figure(figsize=(6.0, 4.0))
        ax = fig.add_subplot()
        image = ax.imshow([[0, 1], [1, 0]])
        ax.set_xlabel("x (chords)")
        ax.set_ylabel("y (chords)")
        ax.set_title("Field")
        cbar = fig.colorbar(image, ax=ax)
        cbar.set_label("Vorticity (1/s)")
        cbar.ax.tick_params(labelsize=8)
    assert _has(_problems(fig), "size"), _problems(fig)


@pytest.mark.parametrize("caption", ["", "   ", "Line one.\nLine two.", "x" * 201])
def test_caption_rules(caption):
    """Scenario: Caption rules."""
    fig, _ = _fig()
    assert _has(_problems(fig, caption), "caption")


def test_caption_of_200_characters_accepted():
    """The 200-character bound is inclusive."""
    fig, _ = _fig()
    assert not _has(_problems(fig, "x" * 200), "caption")


def test_all_problems_at_once():
    """Scenario: All problems at once."""
    fig, _ = _fig(xlabel="", title="")
    problems = _problems(fig)
    assert _has(problems, "x-label") and _has(problems, "title"), problems


def test_lint_works_on_a_non_agg_canvas():
    """The lint draws without rendering, whatever canvas the figure has."""
    from matplotlib.backends.backend_svg import FigureCanvasSVG

    fig, ax = _fig()
    FigureCanvasSVG(fig)
    ax.tick_params(labelsize=8)
    assert _has(_problems(fig), "size")


# ---------------------------------------------------------------------------
# save_report_figure
# ---------------------------------------------------------------------------


def test_failed_save_leaves_the_old_file(tmp_path):
    """Scenario: Failed save leaves the old file."""
    path = tmp_path / "fig.png"
    path.write_bytes(b"old bytes")
    fig, _ = _fig(title="")
    with pytest.raises(ValueError, match="title"):
        wr.save_report_figure(fig, path, GOOD_CAPTION)
    assert path.read_bytes() == b"old bytes"


def test_bad_target_path(tmp_path):
    """Scenario: Bad target path."""
    fig, _ = _fig()
    with pytest.raises(ValueError, match=re.escape(".jpg")):
        wr.save_report_figure(fig, tmp_path / "fig.jpg", GOOD_CAPTION)
    with pytest.raises(FileNotFoundError, match="folder for the figure is missing"):
        wr.save_report_figure(fig, tmp_path / "missing" / "fig.png", GOOD_CAPTION)


def test_compliant_figure_saved(tmp_path):
    """Scenario: Compliant figure saved (pHYs 200 dpi, no Software chunk)."""
    from PIL import Image

    path = tmp_path / "fig.png"
    fig, _ = _fig()
    assert wr.save_report_figure(fig, path, GOOD_CAPTION) == GOOD_CAPTION
    with Image.open(path) as image:
        assert [round(v) for v in image.info["dpi"]] == [200, 200]
        assert "Software" not in image.info
        assert image.size[0] == round(6.0 * 200)


# ---------------------------------------------------------------------------
# font, ticks and glyphs (house-style revision)
# ---------------------------------------------------------------------------

_BUNDLED_TTF = Path(matplotlib.get_data_path()) / "fonts" / "ttf"


def _drop_math_fonts(monkeypatch):
    """Simulate a stale shared font cache that lists no ``cm*`` or STIX font (Stale font cache)."""
    from matplotlib import font_manager

    manager = font_manager.fontManager
    monkeypatch.setattr(
        manager,
        "ttflist",
        [
            f
            for f in manager.ttflist
            if not Path(f.fname).name.startswith(("cm", "STIX"))
        ],
    )
    manager._findfont_cached.cache_clear()
    return manager


@pytest.fixture
def _clear_font_cache_after():
    from matplotlib import font_manager

    yield
    font_manager.fontManager._findfont_cached.cache_clear()


@pytest.fixture
def math_fonts_used(monkeypatch):
    """Record the font file of every mathtext glyph drawn (a spy on ``_get_font``)."""
    import matplotlib._mathtext as mathtext_internals
    from matplotlib.mathtext import MathTextParser

    seen: list[str] = []
    original = mathtext_internals.TruetypeFonts._get_font

    def spy(self, font):
        result = original(self, font)
        seen.append(Path(result.fname).name)
        return result

    monkeypatch.setattr(mathtext_internals.TruetypeFonts, "_get_font", spy)
    # A parse cached by an earlier test would draw without asking for any font.
    cached = getattr(MathTextParser, "_parse_cached", None)
    if cached is not None and hasattr(cached, "cache_clear"):
        cached.cache_clear()
    return seen


@pytest.mark.no_report_style
def test_report_rc_pinned():
    """report_rc() is the spec's figure style, built from the module constants."""
    rc = wr.report_rc()
    assert wr.REPORT_TEXT_FONT == "Calibri"
    assert wr.REPORT_TEXT_FONT_FILE == "calibri"
    assert rc["font.family"] == ["Calibri"]
    assert rc["mathtext.fontset"] == "cm"
    assert rc["axes.formatter.use_mathtext"] is True
    assert rc["axes.unicode_minus"] is False
    assert rc["font.size"] == 10
    assert rc["axes.spines.top"] is False and rc["axes.spines.right"] is False
    assert rc["axes.grid"] is True and rc["axes.axisbelow"] is True
    assert rc["grid.color"] == "#E2E8F0" and rc["grid.linewidth"] == 0.8
    assert rc["axes.edgecolor"] == "#64748B"
    assert rc["text.color"] == rc["axes.labelcolor"] == "#1E293B"
    assert rc["xtick.color"] == rc["ytick.color"] == "#1E293B"
    assert rc["legend.frameon"] is False
    assert rc["axes.titleweight"] == "bold" and rc["axes.titlelocation"] == "left"
    assert rc["figure.facecolor"] == rc["axes.facecolor"] == "white"
    assert [c.upper() for c in rc["axes.prop_cycle"].by_key()["color"]] == [
        "#0E7490",
        "#334155",
        "#B45309",
        "#C53030",
        "#38BDF8",
        "#7C2D12",
    ]


def test_report_rc_reads_the_constants_when_entered():
    """report_rc() follows a monkeypatched REPORT_TEXT_FONT (the stand-in is applied here)."""
    assert wr.report_rc()["font.family"] == ["DejaVu Serif"]
    assert matplotlib.rcParams["font.family"] == ["DejaVu Serif"]


def test_stand_in_resolves_on_a_stale_cache(monkeypatch, _clear_font_cache_after):
    """Scenario: Stand-in resolves on a stale cache."""
    from _weekly_report_fonts import apply_stand_in
    from matplotlib import font_manager

    manager = font_manager.fontManager
    monkeypatch.setattr(
        manager,
        "ttflist",
        [
            f
            for f in manager.ttflist
            if not Path(f.fname).name.startswith("DejaVuSerif")
        ],
    )
    manager._findfont_cached.cache_clear()
    apply_stand_in(monkeypatch)
    resolved = font_manager.findfont(
        font_manager.FontProperties(family="DejaVu Serif"), fallback_to_default=False
    )
    assert Path(resolved).name.lower().startswith("dejavuserif"), resolved


@pytest.mark.no_report_style
@pytest.mark.parametrize("use_stand_in", [False, True])
def test_default_font_rejected(use_stand_in, monkeypatch):
    """Scenario: Default font rejected (outside report_style(), with and without the stand-in)."""
    if use_stand_in:
        from _weekly_report_fonts import apply_stand_in

        apply_stand_in(monkeypatch)
    fig, _ = _fig(ylabel="Speed (m/s)")
    problems = wr.lint_figure(fig, GOOD_CAPTION)
    assert _has(problems, "font") and _has(problems, "DejaVuSans.ttf"), problems
    assert _has(problems, "'Speed (m/s)'")


def test_resolved_file_not_family_name(monkeypatch, _clear_font_cache_after):
    """Scenario: Resolved file, not family name (a 'Calibri' entry that is really DejaVu Sans)."""
    from matplotlib import font_manager

    monkeypatch.setattr(wr, "REPORT_TEXT_FONT", "Calibri")
    monkeypatch.setattr(wr, "REPORT_TEXT_FONT_FILE", "calibri")
    manager = font_manager.fontManager
    impostor = font_manager.FontEntry(
        fname=str(_BUNDLED_TTF / "DejaVuSans.ttf"), name="Calibri"
    )
    monkeypatch.setattr(manager, "ttflist", [*manager.ttflist, impostor])
    manager._findfont_cached.cache_clear()
    with wr.report_style():
        fig, _ = _fig()
        problems = _problems(fig)
    assert _has(problems, "font") and _has(problems, "DejaVuSans.ttf"), problems


def test_unknown_family_is_rejected():
    """Scenario: Unknown family is rejected (reported, not raised)."""
    fig, ax = _fig()
    ax.yaxis.label.set_family("NoSuchFont")
    problems = _problems(fig)
    assert _has(problems, "NoSuchFont")


def test_report_style_accepted():
    """Scenario: Report style accepted (mathtext φ₀, en dash, calligraphic, delimiters)."""
    fig, ax = _fig(ylabel=r"Stroke $\phi_0$ (deg)", xlabel="Time (wingbeats)")
    ax.plot([0, 1], [1, 0])
    fig2, _ = _fig(ylabel=r"$\mathcal{L}$ (–)")
    fig3, _ = _fig(ylabel=r"$\left(\frac{a}{b}\right)$ (–)")
    for f in (fig, fig2, fig3):
        problems = _problems(f)
        assert not _has(problems, "font"), problems
        assert not _has(problems, "glyph"), problems


@pytest.mark.keep_calibri
@pytest.mark.no_report_style
def test_calibri_accepted_where_installed():
    """Scenario: Calibri accepted where installed (skipped where Calibri does not resolve)."""
    from matplotlib import font_manager

    try:
        font_manager.findfont(
            font_manager.FontProperties(family="Calibri"), fallback_to_default=False
        )
    except ValueError:
        pytest.skip("Calibri is not installed here")
    with wr.report_style():
        figures = [_fig()[0]]
        for unit in sorted(wr.REPORT_UNITS):
            figures.append(_fig(ylabel=f"Speed ({unit})")[0])
        for fig in figures:
            problems = _problems(fig)
            assert not _has(problems, "font") and not _has(problems, "glyph"), problems
        resolved = font_manager.findfont(
            figures[0].axes[0].yaxis.label.get_fontproperties(),
            fallback_to_default=False,
        )
    assert Path(resolved).name.lower().startswith("calibri")


def test_stale_font_cache(monkeypatch, _clear_font_cache_after, math_fonts_used):
    """Scenario: Stale font cache (no cm or STIX listed; math still drawn from the bundled files)."""
    _drop_math_fonts(monkeypatch)
    with wr.report_style():
        fig, _ = _fig(ylabel=r"$\mathcal{L}$ (–)")
        problems = _problems(fig)
        fig2, _ = _fig(ylabel=r"$\nexists$ (–)")
        problems2 = _problems(fig2)
    assert not _has(problems, "font") and not _has(problems, "glyph"), problems
    assert not _has(problems2, "glyph"), problems2
    assert math_fonts_used, "the spy saw no mathtext glyph"
    # The words outside $...$ in a mixed label are drawn in the text font (the DejaVu Serif
    # stand-in); the silent fallback this guards against is DejaVu Sans.
    assert not [f for f in math_fonts_used if f.startswith("DejaVuSans")], (
        math_fonts_used
    )
    assert any(f.startswith("cm") for f in math_fonts_used), math_fonts_used
    assert "STIXGeneral.ttf" in math_fonts_used, math_fonts_used


def test_registration_does_not_grow():
    """Scenario: Registration does not grow (paths already registered are skipped)."""
    from matplotlib import font_manager

    with wr.report_style():
        first = len(font_manager.fontManager.ttflist)
    with wr.report_style():
        second = len(font_manager.fontManager.ttflist)
    assert second == first


def test_every_unit_draws():
    """Scenario: Every unit draws (no REPORT_UNITS member lacks a glyph)."""
    for unit in sorted(wr.REPORT_UNITS):
        problems = _label_problems(f"Speed ({unit})")
        assert not _has(problems, "glyph"), (unit, problems)


def test_mathtext_set_enforced():
    """Scenario: Mathtext set enforced."""
    fig, _ = _fig(ylabel=r"$x$ (–)")
    with matplotlib.rc_context({"mathtext.fontset": "stix"}):
        problems = _problems(fig)
    assert _has(problems, "mathtext.fontset")


def test_missing_glyph_fails(tmp_path):
    """Scenario: Missing glyph fails (mathtext log, cmr10 en dash; never a box)."""
    import warnings

    from matplotlib.font_manager import FontProperties

    fig, _ = _fig(ylabel=r"$x₀$ (–)")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        first = _problems(fig)
    assert _has(first, "missing glyph") and _has(first, "U+2080"), first
    again = _problems(fig)
    assert _has(again, "missing glyph") and _has(again, "U+2080"), again

    fig3, ax3 = _fig()
    ax3.set_ylabel(
        "Speed (–)", fontproperties=FontProperties(fname=_BUNDLED_TTF / "cmr10.ttf")
    )
    problems3 = _problems(fig3)
    assert _has(problems3, "U+2013"), problems3
    assert _has(problems3, "cmr10.ttf"), problems3

    path = tmp_path / "fig.png"
    with pytest.raises(ValueError, match=re.escape("U+2080")):
        wr.save_report_figure(fig, path, GOOD_CAPTION)
    assert not path.exists()


@pytest.mark.parametrize(
    ("label", "codepoint", "hint"),
    [
        (r"$\theta = 45°$ (deg)", "U+00B0", r"^\circ"),
        (r"$x²$ (mm)", "U+00B2", "^2"),
    ],
)
def test_non_ascii_inside_figure_math(label, codepoint, hint):
    """Scenario: Non-ASCII inside figure math (drawn as a wrong glyph with no warning)."""
    problems = _label_problems(label)
    assert _has(problems, codepoint) and _has(problems, hint), problems
    assert not _has(problems, "missing glyph"), problems


@pytest.mark.parametrize(
    "label", ["lab-frame C_L (–)", "Speed v_tip (m/s)", "Area x^2 (mm)"]
)
def test_underscore_or_caret_as_text_rejected(label):
    """Figure Lint: '_' or '^' outside math shows as text (write the symbol in $…$)."""
    problems = _label_problems(label, "x, normalized by F_ref.")
    assert _has(problems, "'_' or '^'") and _has(problems, label), problems


def test_underscore_inside_math_accepted():
    """Figure Lint: subscripts written in math draw as math, not as text."""
    problems = _label_problems(r"lab-frame $C_L$ (–)", "x, normalized by F_ref.")
    assert not _has(problems, "'_' or '^'"), problems
    assert not _has(_label_problems("Second moment (mm$^4$)"), "'_' or '^'")


def test_ascii_math_and_unicode_text_accepted():
    """Non-ASCII outside math (the unit, an en dash) is not an ASCII-in-math problem."""
    problems = _label_problems(r"Stroke $\phi_0 = 45^\circ$ (deg)")
    assert not _has(problems, "inside math"), problems
    problems = _label_problems("Temperature (°C)")
    assert not _has(problems, "inside math"), problems


def _tick_figure():
    from matplotlib.ticker import PercentFormatter

    fig = Figure(figsize=(6.0, 6.0))
    linear, log, percent = fig.subplots(3, 1)
    linear.plot([0, 1], [1.00001, 1.00003])
    linear.set_xlabel("Time (wingbeats)")
    linear.set_ylabel("Speed (m/s)")
    log.plot([1e-4, 1e-1], [1, 2])
    log.set_xscale("log")
    log.set_xlabel("Speed (m/s)")
    log.set_ylabel("Height (mm)")
    image = percent.imshow([[0, 1], [1, 0]], aspect="auto")
    percent.yaxis.set_major_formatter(PercentFormatter(xmax=1))
    percent.set_xlabel("x (chords)")
    percent.set_ylabel("Share (%)")
    fig.colorbar(image, ax=percent).set_label("Vorticity (1/s)")
    fig.suptitle("Ticks")
    return fig


def _numeric_tick_texts(fig):
    from matplotlib.text import Text

    texts = []
    for ax in fig.axes:
        axes = [ax.xaxis, ax.yaxis] + ([ax.zaxis] if ax.name == "3d" else [])
        for axis in axes:
            for label in axis.get_ticklabels(which="both"):
                if label.get_visible() and label.get_text().strip():
                    texts.append(label.get_text())
            offset = axis.get_offset_text()
            if isinstance(offset, Text) and offset.get_visible() and offset.get_text():
                texts.append(offset.get_text())
    return texts


def test_tick_numbers_in_computer_modern(tmp_path, math_fonts_used):
    """Scenario: Tick numbers in Computer Modern (linear with offset, log, percent, colorbar)."""
    fig = _tick_figure()
    power_limits = (
        fig.axes[0].yaxis.get_major_formatter().get_powerlimits()
        if hasattr(fig.axes[0].yaxis.get_major_formatter(), "get_powerlimits")
        else None
    )
    wr.save_report_figure(fig, tmp_path / "ticks.png", GOOD_CAPTION)
    texts = _numeric_tick_texts(fig)
    assert texts, "no tick text was drawn"
    for text in texts:
        assert text.startswith("$") and text.endswith("$"), text
        assert r"\mathdefault" not in text, text
    assert any(r"\times" in t or "10^" in t for t in texts), (
        texts
    )  # offset or log ticks
    assert math_fonts_used and all(f.startswith("cm") for f in math_fonts_used), (
        math_fonts_used
    )
    assert "cmmi10.ttf" in math_fonts_used, math_fonts_used  # the decimal point
    if power_limits is not None:
        assert fig.axes[0].yaxis.get_major_formatter().get_powerlimits() == power_limits


def test_tick_rule_rejects_other_number_formatters():
    """Scenario: Tick numbers in Computer Modern (FuncFormatter and LogitFormatter fail)."""
    from matplotlib.ticker import FuncFormatter, LogitFormatter

    fig, ax = _fig()
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: "0.5"))
    problems = _problems(fig)
    assert _has(problems, "'0.5'") and _has(problems, r"$\mathrm{…}$"), problems

    fig, ax = _fig()
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: r"$10^{-2}$"))
    assert not _has(_problems(fig), "tick"), _problems(fig)

    fig = Figure(figsize=(6.0, 3.0))
    ax = fig.add_subplot()
    ax.plot([0.01, 0.99], [0.01, 0.99])
    ax.set_yscale("logit")
    ax.yaxis.set_major_formatter(LogitFormatter())
    ax.set_xlabel("x (chords)")
    ax.set_ylabel("Share (–)")
    ax.set_title("Logit")
    problems = _problems(fig)
    assert _has(problems, "tick") and _has(problems, r"$\mathrm{…}$"), problems


def test_category_tick_labels_are_not_numbers():
    """Scenario: Tick numbers in Computer Modern (category labels stay in the text font)."""
    fig = Figure(figsize=(6.0, 3.0))
    ax = fig.add_subplot()
    ax.bar(["lab", "wing", "beat 3"], [1, 2, 3])
    ax.set_xlabel("Frame (–)")
    ax.set_ylabel("Count (cells)")
    ax.set_title("Categories")
    assert not _has(_problems(fig), "tick"), _problems(fig)


def test_style_restored():
    """Scenario: Style restored (rcParams come back, even after an exception)."""
    before = dict(matplotlib.rcParams)
    with pytest.raises(RuntimeError):
        with wr.report_style():
            matplotlib.rcParams["font.size"] = 33
            raise RuntimeError("boom")
    assert dict(matplotlib.rcParams) == before


@pytest.mark.no_report_style
def test_save_draws_mathtext_with_cm(tmp_path, monkeypatch, stand_in):
    """save_report_figure lints and saves inside report_style(), even when called outside it."""
    with wr.report_style():
        fig, _ = _fig(ylabel=r"$v$ (m/s)")
    seen = []
    original = Figure.savefig

    def spy(self, *args, **kwargs):
        seen.append(matplotlib.rcParams["mathtext.fontset"])
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Figure, "savefig", spy)
    wr.save_report_figure(fig, tmp_path / "fig.png", GOOD_CAPTION)
    assert seen == ["cm"]


# ---------------------------------------------------------------------------
# Reused Figure Policy
# ---------------------------------------------------------------------------


def _head(repo):
    return git(repo, "rev-parse", "HEAD").decode().strip()


@pytest.fixture
def history(tmp_path, monkeypatch):
    """A repo with a figure, then a fix commit; returns (repo, fix_sha)."""
    repo = make_repo(tmp_path, monkeypatch, {"fig.png": b"old figure"})
    write_file(repo, "fix.txt", b"convention fix\n")
    fix = commit_all(repo, "fix")
    return repo, fix


def test_figure_older_than_a_fix_is_not_current(history):
    """Scenario: Figure older than a fix is not current."""
    repo, fix = history
    assert (
        wr.reused_figure_is_current(repo, "fig.png", _head(repo), fixes=(fix,)) is False
    )


def test_regenerated_figure_is_current(history):
    """A figure regenerated after the fix is current."""
    repo, fix = history
    write_file(repo, "fig.png", b"new figure")
    commit_all(repo, "regenerate")
    assert (
        wr.reused_figure_is_current(repo, "fig.png", _head(repo), fixes=(fix,)) is True
    )


def test_figure_changed_by_the_fix_commit_itself_is_current(tmp_path, monkeypatch):
    """Scenario: Figure changed by the fix commit itself is current."""
    repo = make_repo(tmp_path, monkeypatch, {"fig.png": b"old figure"})
    write_file(repo, "fig.png", b"fixed figure")
    fix = commit_all(repo, "fix with figure")
    assert wr.reused_figure_is_current(repo, "fig.png", fix, fixes=(fix,)) is True


def test_renamed_old_figure_is_not_current(tmp_path, monkeypatch):
    """Scenario: Renamed old figure is not current."""
    repo = make_repo(tmp_path, monkeypatch, {"old.png": b"old figure"})
    write_file(repo, "fix.txt", b"fix\n")
    fix = commit_all(repo, "fix")
    git(repo, "mv", "old.png", "fig.png")
    commit_all(repo, "rename")
    assert (
        wr.reused_figure_is_current(repo, "fig.png", _head(repo), fixes=(fix,)) is False
    )


def test_reverted_regeneration_is_not_current(history):
    """Scenario: Reverted regeneration is not current."""
    repo, fix = history
    write_file(repo, "fig.png", b"new figure")
    commit_all(repo, "regenerate")
    git(repo, "revert", "--no-edit", "HEAD")
    assert (
        wr.reused_figure_is_current(repo, "fig.png", _head(repo), fixes=(fix,)) is False
    )


def test_byte_mismatch_is_not_current(history):
    """Scenario: Byte mismatch is not current."""
    repo, fix = history
    write_file(repo, "fig.png", b"new figure")
    commit_all(repo, "regenerate")
    write_file(repo, "fig.png", b"edited locally")
    assert (
        wr.reused_figure_is_current(repo, "fig.png", _head(repo), fixes=(fix,)) is False
    )


def test_figure_absent_at_commit_is_not_current(history):
    """A path that does not exist at the commit is not current."""
    repo, fix = history
    assert (
        wr.reused_figure_is_current(repo, "nope.png", _head(repo), fixes=(fix,))
        is False
    )


def test_missing_fix_commit_fails_closed(history):
    """Scenario: Missing fix commit fails closed."""
    repo, _ = history
    missing = "0123456789abcdef0123456789abcdef01234567"
    with pytest.raises(ValueError, match=missing):
        wr.reused_figure_is_current(repo, "fig.png", _head(repo), fixes=(missing,))


def test_convention_fix_list_is_pinned():
    """Scenario: Convention-fix list is pinned (first-parent subjects of this repo's HEAD)."""
    assert len(wr.CONVENTION_FIXES) == 4
    assert len(set(wr.CONVENTION_FIXES)) == 4
    assert all(re.fullmatch(r"[0-9a-f]{40}", sha) for sha in wr.CONVENTION_FIXES)

    in_ci = os.environ.get("GITHUB_ACTIONS") == "true"
    git_dir = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "--git-dir"],
        capture_output=True,
        text=True,
    )
    shallow = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "rev-parse", "--is-shallow-repository"],
        capture_output=True,
        text=True,
    )
    if git_dir.returncode != 0 or shallow.stdout.strip() == "true":
        reason = "no git directory" if git_dir.returncode != 0 else "shallow clone"
        if in_ci:
            pytest.fail(
                f"{reason}: the ci.yml test job needs `fetch-depth: 0` for this pin"
            )
        pytest.skip(reason)

    log = subprocess.run(
        [
            "git",
            "-C",
            str(REPO_ROOT),
            "log",
            "--first-parent",
            "--format=%H %s",
            "HEAD",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert log.returncode == 0, (
        f"git log failed (shallow clone or lazy blob fetch?): {log.stderr}"
    )
    found = set()
    for line in log.stdout.splitlines():
        sha, _, subject = line.partition(" ")
        if re.search(r"\(#(126|147|168|209)\)$", subject):
            found.add(sha)
    assert found == set(wr.CONVENTION_FIXES)
