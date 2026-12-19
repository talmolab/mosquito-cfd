"""The ids of the fly checks that ``checks.main`` runs and records (add-fly-data-loaders).

A defined check need not be registered. ``checks.main`` imports this module by name at run time,
never statically, so registering a family changes no record's ``code_sha256``.
"""

REGISTERED: tuple[str, ...] = (
    # Database S1 (muijres_2014_s1)
    "s1_settings_vs_print",
    "s1_robot_steady_force_weight",
    "s1_robot_kinematics_table_s1",
    "s1_robot_frequency",
    "s1_fly_wing_angles",
    "s1_body_pitch",
    "s1_robot_constant_offset",
    "s1_robot_torque_slopes",
    "s1_robot_reynolds_reproduction",
    "s1_robot_operating_point",
)
