## Weekly report, 2026-12-07 (window 2026-11-30 to 2026-12-07)

### Mosquito-anchor claims corrected ([#242](https://github.com/talmolab/mosquito-cfd/pull/242))

**Why:** Two quoted flight numbers mixed species and stroke definitions.

**Result:** The stroke amplitude is φ₀ = 19.5 deg, half of the 39 deg peak-to-peak value for *Anopheles coluzzii*.

**Conclusion:** The configuration grid now brackets the measured amplitude for the right species.

### Lift over one beat ([#231](https://github.com/talmolab/mosquito-cfd/pull/231))

**Why:** To compare the corpus Reynolds number with the real insect's.

**Result:** Re = 120 at f* = 1.0 on the medium grid; grid uncertainty unknown.

![Lift over one beat](figures/lift.png)

**Conclusion:** The corpus matches the insect's Re, but the reduced frequency k is not matched.

**In plain terms:** Re weighs inertia against viscosity; near 100, both shape the flow, so a value far below 100 would flip this conclusion.

**Also:** The IAMReX upstream survey was filed (<https://github.com/talmolab/mosquito-cfd/pull/240>).

## Next

- Decide the boundary model (y-periodic span or far-field box).
- Start the settling-domain check.
