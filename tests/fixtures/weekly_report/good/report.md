## Weekly report, 2026-12-07 (window 2026-11-30 to 2026-12-07)

### Lift peaks twice per beat in this fixture ([#231](https://github.com/talmolab/mosquito-cfd/pull/231), [#237](https://github.com/talmolab/mosquito-cfd/issues/237))

**Key:** Peak lab-frame $C_L = 1.2$, twice per beat

**Panel:** The plotted curve matches the analytic curve with an RMSE of $0.0$ (1 seed); Lift peaks twice in each beat, once in each half-stroke

**Scope:** Synthetic curve, 101 phase samples; no CFD

**Equation:** $C_L = 1.2\,\sin^2(2\pi\tau)$

**Terms:** $C_L$ lift coefficient, lift over dynamic pressure times wing area; analytic curve: the exact formula above, with no noise; $\tau$ phase in the beat, one beat long

![Lift over one beat](figures/lift.png)

**Why:** Test fixture: a synthetic lift-like curve that exercises the figure slide and the notes.

**Result:** Lab-frame C_L (–), normalized by F_ref, peaks at 1.2 twice per beat over 101 phase samples; its RMSE against the analytic curve is 0.0 (1 seed); grid uncertainty unknown.

**Conclusion:** The curve is synthetic, so it supports no physical claim.

**In plain terms:** The number is the typical gap between two curves; a gap above 0.1 would mean the plot is wrong.

**Defined:** RMSE is the root-mean-square difference between the plotted and the analytic C_L over the 101 phase samples, in units of C_L.

### The grid is a synthetic sweep, not real flight ([#242](https://github.com/talmolab/mosquito-cfd/pull/242))

**Key:** Grid is synthetic, not a sample of real flight

**Why:** Several docs tied our configuration grid to a misread published stroke amplitude.

**Result:** Bomphrey et al. 2017 measured male *Culex quinquefasciatus*: its 39 deg stroke is peak-to-peak, so the half-amplitude is about 19.5 deg, below our φ₀ of 35–55 deg.

**Conclusion:** The grid is a synthetic parameter sweep, not a sample of real mosquito flight.

**Also:** The IAMReX upstream survey was filed (<https://github.com/talmolab/mosquito-cfd/pull/240>); the boundary pilot decks were merged ([#255](https://github.com/talmolab/mosquito-cfd/pull/255)).

## Next

- Decide the boundary model (y-periodic span or far-field box).
