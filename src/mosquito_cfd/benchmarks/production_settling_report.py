"""Launch, records, pins and (PR 1d) the report of the production-box settling study.

OpenSpec change ``add-production-box-settling`` (advances #204, #192), capability
``production-box-settling``, requirements "Study launch" and "Study records and pins". This
module is **not gated**: it holds the plumbing around the gated rules of
:mod:`mosquito_cfd.benchmarks.production_settling`, whose pin tuples it hashes into every record.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from mosquito_cfd.benchmarks import boundary_pilot_report as bpr
from mosquito_cfd.benchmarks.boundary_pilot_report import LaunchRefused as LaunchRefused
from mosquito_cfd.benchmarks.boundary_pilot_report import Runner

# --------------------------------------------------------------------------- launch
# Spec requirement "Study launch".


def launch(
    repo_root: Path | str, records_dir: Path | str, *, runner: Runner = subprocess.run
) -> dict:
    """Check the launch checkout and write ``<records_dir>/launch.json``.

    Refuses when ``git fetch origin main`` fails, the tree is dirty, HEAD is not an ancestor of
    ``origin/main``, or ``records_dir`` is inside the repository. Otherwise writes
    ``start_commit``, the porcelain status and ``launched_at``. The pilot's launch
    (``boundary_pilot_report.launch``, a protected file) does exactly this, so it is reused.

    Raises:
        LaunchRefused: Naming the reason; nothing is written.
    """
    return bpr.launch(repo_root, records_dir, runner=runner)
