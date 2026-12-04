r"""Build ``domain_report.json`` (add-settling-domain-check, #204).

Checks study precedence (``require_complete=True``) and the probe records first; either failing
exits 1 and writes nothing. Then recomputes every force-derived number from the committed
datasets, applies the pre-registered rule, and writes the report (LF, infinities as ``null``).

Field values (wake front, near-wing difference) need the raw plotfiles: with ``--field-root``
(``Z:\users\eberrigan\mosquito-cfd\examples\settling_check_domain_2026-12``) they are
recomputed; without it they are carried byte for byte from the committed report, every frame
with its plotfile ``Header`` SHA-256.

Exits 0 only when the report status is ``complete``.

Usage, from the repository root::

    uv run --group viz python scripts/check_domain_settling.py --git-commit <sha> \
        [--field-root <Z: path>]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from mosquito_cfd.force_surrogate.settling_domain_report import (
    DomainReportError,
    build_domain_report,
    check_inputs,
    compute_field_sections,
)


def main(argv: Sequence[str] | None = None) -> int:
    """Write the domain report; return 0 only when it is complete."""
    parser = argparse.ArgumentParser(description="Build the domain-study report.")
    parser.add_argument(
        "--study-dir", type=Path, default=Path("examples/settling_check_domain")
    )
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--git-commit", required=True)
    parser.add_argument("--field-root", type=Path, default=None)
    args = parser.parse_args(argv)
    out = args.study_dir / "domain_report.json"
    try:
        # Precedence and every record first: no plotfile is read for a study that cannot report.
        problems = check_inputs(args.study_dir, repo_root=args.repo_root)
        if problems:
            raise DomainReportError("; ".join(problems))
        committed = (
            json.loads(out.read_text(encoding="utf-8")) if out.exists() else None
        )
        fields = (
            compute_field_sections(args.study_dir, args.field_root)
            if args.field_root is not None
            else None
        )
        report = build_domain_report(
            args.study_dir,
            repo_root=args.repo_root,
            git_commit=args.git_commit,
            fields=fields,
            committed=committed,
        )
        text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    except (
        DomainReportError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
    ) as exc:
        print(f"report not written: {' '.join(str(exc).split())}")
        return 1
    out.write_text(text, encoding="utf-8", newline="\n")
    outcome = report["outcome"]
    print(f"domain report: {report['status']} -> {out}")
    print(f"outcome: {outcome['action']} (row {outcome['row']}, n = {outcome['n']})")
    print(f"  {outcome['reason']}")
    return 0 if report["status"] == "complete" else 1


if __name__ == "__main__":
    sys.exit(main())
