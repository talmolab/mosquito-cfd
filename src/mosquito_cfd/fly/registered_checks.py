"""The ids of the fly checks that ``checks.main`` runs and records (add-fly-data-loaders).

A defined check need not be registered. ``checks.main`` imports this module by name at run time,
never statically, so registering a family changes no record's ``code_sha256``.
"""

REGISTERED: tuple[str, ...] = ()
