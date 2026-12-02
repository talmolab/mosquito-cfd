# Muijres et al. (2017) Dryad database S2: the mean steady wingbeat

Test fixture for `mosquito_cfd.flight_scale.mean_wingbeat_s2` and `tests/test_flight_scale.py`.
It describes the measured mean wingbeat of steadily flying, unfed female *Anopheles coluzzii*.
`docs/mosquito-flight-scale.md` uses it to compare our stroke reversal with a real one (#217,
#142).

## Source

F. T. Muijres, S. W. Chang, W. G. van Veen, J. Spitzen, B. T. Biemans, M. A. R. Koehl and
R. Dudley (2017). Escaping blood-fed malaria mosquitoes minimize tactile detection without
compromising on take-off speed. *J. Exp. Biol.* 220(20):3751–3762.
https://doi.org/10.1242/jeb.163402

Data: Dryad, https://doi.org/10.5061/dryad.1b312 (version 20170817), released under **CC0**. The
file comes from `databaseS2_FourierSeries.zip`, downloaded through the Dryad web page on
2026-11-30, and is copied here unmodified. Dryad refuses scripted downloads.

| File | SHA-256 |
|---|---|
| `databaseS2_FourierSeries.mat` | `e0e09d060ab4662ac0e122a2e5ba5f26f6d54ab10e3e35b859d5eaaabfdbbdb4` |
| the inner zip (not committed) | `440c8f7470bdfc40a0b8d4c0540015a03140b8f1cacb6de7b6502997eeb0f9f9` |

## Contents

The file holds Fourier coefficients of the mean wingbeat, fitted to the 264 wingbeats of steadily
flying unfed mosquitoes. "Steady" means the wingbeat-averaged body acceleration is below 0.25 g
(p. 3756). There are three series:

- `stroke_steadyUnfed_fourier_coeffs`, 4th order (9 values);
- `deviation_steadyUnfed_fourier_coeffs`, 6th order (13 values);
- `rotation_steadyUnfed_fourier_coeffs`, 6th order (13 values).

Each is in degrees, in Muijres's stroke-plane frame. `frequency_steadyUnfed` is 576.60 Hz. The
file also holds the blood-fed modification series (`MOD*`, Eqn 8) and the normalized forces, which
are not used here.

Eqn 7 (p. 3756) is k(τ) = a₀ + Σₙ [aₙ cos(2πnτ) + bₙ sin(2πnτ)], with τ = f·t the normalized time
(p. 3757). The series orders are also given on p. 3757.

## Coefficient order (verified 2026-11-30)

The file does not state its order. Read as **[a₀, a₁ … a_N, b₁ … b_N]** (the "blocks" order),
the evaluated series match the blue unfed traces in Fig. 4A–C (p. 3756) in shape, phase and
range:

- stroke goes from about +24° down to −15° at about 46% of the beat;
- deviation dips to about 7° near 80%;
- rotation rises from 0 to about +60° at about 25%, shows a shoulder near 40%, and falls to about
  −62° at about 72%.

The interleaved reading [a₀, a₁, b₁, a₂, b₂, …] gives a high-harmonic rotation that matches
nothing in the figure.

**Fig. 4C plots the stored rotation minus 90°.** The stored rotation runs from about 32° to 150°;
the figure's axis runs from −90° to 90°. The zero reference of the rotation angle η is not printed
in the paper, which defers to Muijres et al. 2014.

## Reading it

Use `scipy.io.loadmat(path, squeeze_me=True)` only.
