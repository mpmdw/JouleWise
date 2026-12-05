# Appendix L. The registered rules on simulated sessions

Simulated sessions test the rules’ arithmetic under the stated assumptions and say nothing about whether the timing bound is right.

## Assumptions

Each draw generated two floor packs and one contrast pack. Each floor pack had a decode half and a 2,048-token prefill half, each with ten repeats followed by ten null quads of four runs on the same model. Each half of the contrast pack had ten quads in 1.7B, 8B, 8B, 1.7B order. We drew the same number of kept units in every stratum and half. We sampled positions uniformly without replacement independently of the run values. A quad was always kept or dropped whole.

The four floor-cell means are the Table 2 means. The printed floor inputs and reference kept counts come from Table 3. The interval components come from Table S5.

| Model | Phase | Mean (J) | Printed absolute floor (J) | Printed comparative floor (J) | Printed gate (J) | Whole drift allowance A (J) | Reference n (repeat / quad) | Printed h (J) | First-kind bound E₁ (J) | Interpolation (J) | Drift term in B (J) | Run σ (J) | Total null-quad half-width (J) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1.7B | decode | 51.21 | 5.77 | 2.97 | 5.77 | 0.973 | 10 / 8 | 0.098 | 1.69 | 0.00 | 0.486 | 0.2675 | 0.38754 |
| 1.7B | prefill | 26.25 | 8.22 | 3.41 | 8.22 | 0.973 | 9 / 8 | 0.132 | 2.31 | 0.00 | 0.486 | 0.3570 | 0.46017 |
| 8B | decode | 198.36 | 10.18 | 3.80 | 10.18 | 1.17 | 7 / 7 | 0.153 | 2.39 | 0.00 | 0.581 | 0.3699 | 0.40687 |
| 8B | prefill | 128.28 | 8.84 | 4.39 | 8.84 | 1.17 | 9 / 6 | 0.102 | 2.41 | 0.00 | 0.581 | 0.2250 | 0.57452 |

**Noise.** We assumed normal run noise. The independent-run variance of the stratified mean is σ² × (0.04/n_r + 0.16/n_b). The term 0.16 includes averaging four runs in a quad. We chose σ in each cell to reproduce the printed h at the reference counts. The Student t multiplier uses min(n_r, n_b) − 1 degrees of freedom. Each pack used its own noise stream. We used independent standardized errors or a stationary AR(1) stream with lag-one correlation 0.5. The stream continued through both halves of a pack. We scaled each run by its model and phase σ.

**Drift.** We spaced member runs equally across each pack on a time coordinate t from 0 to 1. The three additive drifts were zero, A × (t − 0.5), and A × (0.5 − 4(t − 0.5)²). The linear and curved profiles both have range A. Each floor pack used its own printed A. The contrast pack used the larger allowance, 1.17 J. The recorded allowances stayed fixed in all three drift settings. The reported-cell intervals used the separately rounded Table S5 drift term.

**Timing.** We modelled one common timing offset per pack. We used 0, E₁/2 or E₁ as the resulting per-run energy shift. E₁ is the cell's first-kind average in Table S5. The absolute floor used E₁ as each run's timing half-width. The two sides of each null quad received the same injected shift. Their difference therefore cancels the shift. The contrast's recorded timing allowance was the sum of the two sides' E₁ values. Its recorded drift allowance was 1.17 J.

**Null-quad widths.** Each target was the printed Table 3 comparative floor. We bisected the total half-width to match the median frozen guarded floor plus A to that target. Each calibration used the Table 3 quad count. We used 512 draws of independent normal null differences with standard deviation σ in each cell. The cell seeds were 24641–24644 in table order. We held the draws fixed during bisection. The frozen medians matched the printed floors within 0.002 J on those draws.

On the independent, no-drift grid at the Table 3 quad counts, the comparative medians were 2.95, 3.42, 3.78 and 4.40 J in table order. In a separate check with 4,000 fresh draws per cell, the medians differed from the printed floors by −0.027, +0.017, −0.012 and −0.001 J. That check used seeds 99001–99004 in table order. For 1.7B decode, the approximate 95% interval for the median was 2.935–2.952 J. It excludes the 2.97 J target. For 1.7B prefill, the interval was 3.417–3.437 J. It excludes the 3.41 J target.

The printed tables give no shared/local split. The branch rates show the range across all shared, half local and all local. The split leaves the floor gates, outcome words and coverage unchanged.

**True differences.** We centred each pair of contrast means on the midpoint of its two Table 2 means. The true 8B minus 1.7B difference was the stated multiple of the larger printed Table 3 gate for that phase, 10.18 J in decode and 8.84 J in prefill. Each contrast decision used the gate estimated from that draw's simulated floor packs. The two phases always formed one Holm family of directional contrasts at α = 0.05. Section 4.8 specifies four outcome words for this family. The family has no equivalence margin.

**Arithmetic.** We used the frozen reported-cell, absolute and comparative floor, guard, paired estimator, Holm, claim and dominance-ratio functions. The primary common-mode replay requires an authenticated calibration bracket. We used the second implementation of the core arithmetic for that replay. We checked the equal-width corner calculation against its full enumeration on the first draw of every noise, drift and kept-count setting for all four cells and all three splits. The outcome words agreed with the second implementation in every draw.

**Draws.** We used 2,000 independent draws in each of the 36 noise, drift and kept-count settings. The base seed was 24604. Each setting reused its draws across its 18 offset and true-difference worlds. Within a world, consecutive disjoint pairs of draws estimated how often the dominance branch changed. Branch A required all eight independently widened ratios and all four common-mode ratios to reach two. Branch B covered the other draws.

Monte Carlo standard errors are at most 1.12 percentage points for rates from 2,000 draws and 1.59 points for branch-change rates from 1,000 pairs. The standard error of a difference between two independent 2,000-draw rates is at most 1.59 points. The bound is 2.24 points when the rates share draws.

## Sensitivity to assumptions

We probed each assumption with eight kept units and no drift. Each noise and selection probe used 2,000 draws at zero offset. The independent-noise probes used seed 54605 for Student-t innovations and 54606 for screening. The AR(1) probes used seed 54607 for Student-t innovations and 54608 for screening. Variance-matched Student-t innovations with five degrees of freedom changed m ± h coverage by at most 0.90 percentage points across the four cells and both correlation settings. Those innovations changed the cell gate medians by at most 0.07 J. The value-dependent screen dropped the two repeats farthest from their stratum median in energy. It also dropped the two quads farthest from their stratum median in quad difference. The screen changed m ± h coverage by −2.80 to −0.70 points. It changed the cell gate medians by −0.27 to −0.14 J. With independent noise and no drift at the Table 3 repeat counts, the simulated absolute-floor medians were 0.92–1.01 times the printed gates. At a true difference equal to the printed gate, the registered rule compares the estimated difference with a simulated gate that varies across draws. At that difference with independent noise, prefill gave *direction supported* in 11.95% of the normal, uniform-selection draws. With independent noise, the prefill rate was 19.20% under Student-t innovations. With independent noise, the prefill rate was 47.85% under the value-dependent screen. With independent noise, the screen changed all-local Branch A from 46.00% to 92.75%. With independent noise, moving from all shared to all local changed Branch A from 0.00% to 46.00%. At that difference with AR(1) noise, prefill gave *direction supported* in 19.05% of the normal, uniform-selection draws. With AR(1) noise, the prefill rate was 27.60% under Student-t innovations. With AR(1) noise, the prefill rate was 56.75% under the value-dependent screen. With AR(1) noise, the screen changed all-local Branch A from 93.30% to 99.85%. With AR(1) noise, moving from all shared to all local changed Branch A from 0.05% to 93.30%. At zero energy shift, m ± h coverage was 90.35–96.40% across these cells and settings. At either E₁/2 or E₁, m ± h coverage was 0.00%. The E₁ shift assumes a common timing displacement attains the first-kind energy bound. A real common timing displacement may shift energy by much less than E₁.

## Spread of the simulated floors

Each entry gives the 5th, 50th and 95th percentiles. The floors include the small-sample guard and whole drift allowance. The gate is the larger of the two forms in each draw. The distributions apply to every offset and true difference at the same noise, drift and kept count.

### Absolute floor

| Noise | Drift | Kept | 1.7B decode (J) | 1.7B prefill (J) | 8B decode (J) | 8B prefill (J) |
| --- | --- | --- | --- | --- | --- | --- |
| Independent | none | 5 | 9.85 / 10.40 / 11.10 | 13.09 / 13.81 / 14.72 | 13.71 / 14.47 / 15.48 | 13.59 / 14.03 / 14.60 |
| Independent | none | 6 | 8.25 / 8.63 / 9.15 | 10.89 / 11.43 / 12.13 | 11.45 / 11.99 / 12.69 | 11.33 / 11.65 / 12.06 |
| Independent | none | 7 | 7.13 / 7.45 / 7.84 | 9.38 / 9.80 / 10.31 | 9.86 / 10.30 / 10.87 | 9.73 / 9.99 / 10.33 |
| Independent | none | 8 | 6.46 / 6.71 / 7.01 | 8.44 / 8.79 / 9.22 | 8.89 / 9.26 / 9.70 | 8.78 / 9.00 / 9.25 |
| Independent | none | 9 | 5.90 / 6.13 / 6.39 | 7.70 / 7.99 / 8.35 | 8.12 / 8.43 / 8.82 | 7.99 / 8.17 / 8.41 |
| Independent | none | 10 | 5.51 / 5.70 / 5.93 | 7.16 / 7.42 / 7.73 | 7.58 / 7.84 / 8.16 | 7.45 / 7.61 / 7.81 |
| Independent | linear | 5 | 9.86 / 10.41 / 11.11 | 13.08 / 13.82 / 14.77 | 13.72 / 14.47 / 15.48 | 13.57 / 14.03 / 14.64 |
| Independent | linear | 6 | 8.25 / 8.65 / 9.16 | 10.90 / 11.43 / 12.06 | 11.45 / 11.99 / 12.71 | 11.34 / 11.65 / 12.05 |
| Independent | linear | 7 | 7.13 / 7.46 / 7.85 | 9.39 / 9.81 / 10.35 | 9.87 / 10.30 / 10.86 | 9.74 / 10.01 / 10.34 |
| Independent | linear | 8 | 6.45 / 6.71 / 7.03 | 8.45 / 8.79 / 9.24 | 8.90 / 9.27 / 9.72 | 8.78 / 9.00 / 9.27 |
| Independent | linear | 9 | 5.90 / 6.13 / 6.40 | 7.70 / 7.99 / 8.35 | 8.13 / 8.43 / 8.80 | 8.00 / 8.19 / 8.41 |
| Independent | linear | 10 | 5.52 / 5.71 / 5.93 | 7.17 / 7.42 / 7.74 | 7.57 / 7.84 / 8.16 | 7.44 / 7.61 / 7.81 |
| Independent | curved | 5 | 9.91 / 10.48 / 11.27 | 13.12 / 13.81 / 14.74 | 13.76 / 14.54 / 15.58 | 13.58 / 14.04 / 14.65 |
| Independent | curved | 6 | 8.30 / 8.70 / 9.23 | 10.91 / 11.44 / 12.14 | 11.48 / 12.06 / 12.79 | 11.32 / 11.64 / 12.05 |
| Independent | curved | 7 | 7.16 / 7.50 / 7.92 | 9.39 / 9.80 / 10.34 | 9.92 / 10.37 / 10.97 | 9.73 / 9.99 / 10.32 |
| Independent | curved | 8 | 6.46 / 6.75 / 7.10 | 8.45 / 8.79 / 9.22 | 8.93 / 9.32 / 9.78 | 8.78 / 9.01 / 9.26 |
| Independent | curved | 9 | 5.92 / 6.16 / 6.46 | 7.69 / 8.00 / 8.37 | 8.17 / 8.49 / 8.86 | 7.99 / 8.18 / 8.40 |
| Independent | curved | 10 | 5.54 / 5.74 / 5.99 | 7.17 / 7.42 / 7.74 | 7.60 / 7.88 / 8.21 | 7.46 / 7.62 / 7.80 |
| AR(1), ρ = 0.5 | none | 5 | 9.79 / 10.28 / 10.95 | 13.02 / 13.67 / 14.64 | 13.64 / 14.31 / 15.29 | 13.53 / 13.95 / 14.55 |
| AR(1), ρ = 0.5 | none | 6 | 8.20 / 8.55 / 9.11 | 10.85 / 11.31 / 11.99 | 11.38 / 11.85 / 12.56 | 11.28 / 11.56 / 11.99 |
| AR(1), ρ = 0.5 | none | 7 | 7.07 / 7.37 / 7.82 | 9.30 / 9.69 / 10.25 | 9.80 / 10.20 / 10.76 | 9.70 / 9.94 / 10.27 |
| AR(1), ρ = 0.5 | none | 8 | 6.39 / 6.64 / 6.97 | 8.37 / 8.71 / 9.17 | 8.84 / 9.17 / 9.64 | 8.73 / 8.94 / 9.22 |
| AR(1), ρ = 0.5 | none | 9 | 5.84 / 6.06 / 6.37 | 7.62 / 7.92 / 8.30 | 8.05 / 8.34 / 8.75 | 7.96 / 8.13 / 8.38 |
| AR(1), ρ = 0.5 | none | 10 | 5.46 / 5.64 / 5.92 | 7.10 / 7.34 / 7.69 | 7.51 / 7.77 / 8.11 | 7.41 / 7.56 / 7.78 |
| AR(1), ρ = 0.5 | linear | 5 | 9.81 / 10.31 / 11.04 | 13.04 / 13.69 / 14.65 | 13.64 / 14.32 / 15.35 | 13.55 / 13.95 / 14.56 |
| AR(1), ρ = 0.5 | linear | 6 | 8.20 / 8.56 / 9.09 | 10.84 / 11.31 / 11.95 | 11.39 / 11.87 / 12.61 | 11.28 / 11.57 / 12.02 |
| AR(1), ρ = 0.5 | linear | 7 | 7.08 / 7.37 / 7.79 | 9.30 / 9.69 / 10.26 | 9.79 / 10.20 / 10.79 | 9.69 / 9.94 / 10.30 |
| AR(1), ρ = 0.5 | linear | 8 | 6.40 / 6.65 / 6.99 | 8.39 / 8.71 / 9.15 | 8.84 / 9.18 / 9.67 | 8.75 / 8.94 / 9.24 |
| AR(1), ρ = 0.5 | linear | 9 | 5.85 / 6.06 / 6.37 | 7.63 / 7.91 / 8.29 | 8.05 / 8.35 / 8.78 | 7.95 / 8.14 / 8.38 |
| AR(1), ρ = 0.5 | linear | 10 | 5.46 / 5.65 / 5.91 | 7.10 / 7.34 / 7.68 | 7.51 / 7.77 / 8.11 | 7.42 / 7.57 / 7.80 |
| AR(1), ρ = 0.5 | curved | 5 | 9.86 / 10.37 / 11.17 | 12.99 / 13.67 / 14.57 | 13.66 / 14.42 / 15.51 | 13.55 / 13.95 / 14.53 |
| AR(1), ρ = 0.5 | curved | 6 | 8.22 / 8.62 / 9.25 | 10.86 / 11.33 / 11.97 | 11.41 / 11.92 / 12.71 | 11.28 / 11.58 / 11.99 |
| AR(1), ρ = 0.5 | curved | 7 | 7.11 / 7.43 / 7.92 | 9.32 / 9.69 / 10.27 | 9.81 / 10.24 / 10.94 | 9.70 / 9.93 / 10.28 |
| AR(1), ρ = 0.5 | curved | 8 | 6.43 / 6.69 / 7.12 | 8.39 / 8.70 / 9.16 | 8.86 / 9.23 / 9.80 | 8.74 / 8.94 / 9.22 |
| AR(1), ρ = 0.5 | curved | 9 | 5.86 / 6.10 / 6.47 | 7.63 / 7.91 / 8.31 | 8.07 / 8.39 / 8.87 | 7.95 / 8.12 / 8.38 |
| AR(1), ρ = 0.5 | curved | 10 | 5.48 / 5.69 / 5.99 | 7.10 / 7.34 / 7.68 | 7.53 / 7.80 / 8.23 | 7.41 / 7.57 / 7.80 |

### Comparative floor

| Noise | Drift | Kept | 1.7B decode (J) | 1.7B prefill (J) | 8B decode (J) | 8B prefill (J) |
| --- | --- | --- | --- | --- | --- | --- |
| Independent | none | 5 | 3.57 / 4.15 / 4.94 | 4.15 / 4.91 / 5.96 | 4.09 / 4.86 / 5.94 | 4.67 / 5.13 / 5.73 |
| Independent | none | 6 | 3.14 / 3.58 / 4.12 | 3.59 / 4.18 / 4.93 | 3.61 / 4.22 / 5.00 | 4.05 / 4.40 / 4.84 |
| Independent | none | 7 | 2.83 / 3.20 / 3.64 | 3.23 / 3.74 / 4.33 | 3.29 / 3.78 / 4.42 | 3.64 / 3.92 / 4.26 |
| Independent | none | 8 | 2.63 / 2.95 / 3.29 | 3.03 / 3.42 / 3.90 | 3.09 / 3.49 / 4.00 | 3.37 / 3.61 / 3.90 |
| Independent | none | 9 | 2.49 / 2.76 / 3.08 | 2.86 / 3.19 / 3.58 | 2.92 / 3.27 / 3.68 | 3.17 / 3.38 / 3.63 |
| Independent | none | 10 | 2.39 / 2.61 / 2.89 | 2.71 / 3.00 / 3.38 | 2.80 / 3.10 / 3.46 | 3.02 / 3.20 / 3.42 |
| Independent | linear | 5 | 3.58 / 4.16 / 4.91 | 4.15 / 4.92 / 5.87 | 4.10 / 4.90 / 5.95 | 4.65 / 5.13 / 5.74 |
| Independent | linear | 6 | 3.14 / 3.56 / 4.13 | 3.60 / 4.20 / 4.95 | 3.60 / 4.22 / 4.99 | 4.03 / 4.39 / 4.85 |
| Independent | linear | 7 | 2.84 / 3.19 / 3.62 | 3.27 / 3.74 / 4.34 | 3.29 / 3.81 / 4.40 | 3.64 / 3.93 / 4.29 |
| Independent | linear | 8 | 2.63 / 2.94 / 3.31 | 3.04 / 3.42 / 3.90 | 3.08 / 3.50 / 4.01 | 3.36 / 3.61 / 3.91 |
| Independent | linear | 9 | 2.50 / 2.76 / 3.06 | 2.86 / 3.20 / 3.61 | 2.91 / 3.26 / 3.70 | 3.18 / 3.38 / 3.62 |
| Independent | linear | 10 | 2.39 / 2.61 / 2.87 | 2.70 / 3.02 / 3.36 | 2.78 / 3.11 / 3.47 | 3.03 / 3.20 / 3.42 |
| Independent | curved | 5 | 3.59 / 4.18 / 4.93 | 4.15 / 4.93 / 5.97 | 4.07 / 4.88 / 5.90 | 4.67 / 5.15 / 5.76 |
| Independent | curved | 6 | 3.12 / 3.58 / 4.15 | 3.62 / 4.19 / 4.91 | 3.62 / 4.22 / 4.96 | 4.03 / 4.40 / 4.84 |
| Independent | curved | 7 | 2.85 / 3.20 / 3.64 | 3.28 / 3.75 / 4.31 | 3.30 / 3.80 / 4.42 | 3.63 / 3.93 / 4.28 |
| Independent | curved | 8 | 2.64 / 2.95 / 3.29 | 3.05 / 3.43 / 3.90 | 3.07 / 3.49 / 3.98 | 3.37 / 3.62 / 3.91 |
| Independent | curved | 9 | 2.49 / 2.76 / 3.07 | 2.86 / 3.20 / 3.61 | 2.92 / 3.26 / 3.69 | 3.18 / 3.38 / 3.63 |
| Independent | curved | 10 | 2.40 / 2.61 / 2.87 | 2.71 / 3.01 / 3.38 | 2.79 / 3.10 / 3.47 | 3.03 / 3.20 / 3.41 |
| AR(1), ρ = 0.5 | none | 5 | 3.46 / 3.87 / 4.42 | 3.95 / 4.53 / 5.28 | 3.89 / 4.49 / 5.27 | 4.54 / 4.89 / 5.36 |
| AR(1), ρ = 0.5 | none | 6 | 3.00 / 3.32 / 3.73 | 3.43 / 3.88 / 4.44 | 3.42 / 3.88 / 4.46 | 3.94 / 4.20 / 4.53 |
| AR(1), ρ = 0.5 | none | 7 | 2.72 / 2.98 / 3.30 | 3.10 / 3.45 / 3.87 | 3.12 / 3.49 / 3.93 | 3.54 / 3.75 / 4.02 |
| AR(1), ρ = 0.5 | none | 8 | 2.54 / 2.76 / 3.02 | 2.88 / 3.17 / 3.54 | 2.93 / 3.23 / 3.58 | 3.28 / 3.46 / 3.68 |
| AR(1), ρ = 0.5 | none | 9 | 2.40 / 2.59 / 2.82 | 2.71 / 2.96 / 3.26 | 2.78 / 3.05 / 3.34 | 3.09 / 3.25 / 3.42 |
| AR(1), ρ = 0.5 | none | 10 | 2.29 / 2.46 / 2.65 | 2.59 / 2.80 / 3.08 | 2.66 / 2.88 / 3.15 | 2.94 / 3.07 / 3.24 |
| AR(1), ρ = 0.5 | linear | 5 | 3.42 / 3.86 / 4.42 | 3.95 / 4.54 / 5.27 | 3.89 / 4.48 / 5.28 | 4.55 / 4.89 / 5.34 |
| AR(1), ρ = 0.5 | linear | 6 | 3.00 / 3.31 / 3.72 | 3.42 / 3.87 / 4.40 | 3.42 / 3.87 / 4.44 | 3.93 / 4.20 / 4.55 |
| AR(1), ρ = 0.5 | linear | 7 | 2.72 / 2.98 / 3.30 | 3.10 / 3.44 / 3.89 | 3.14 / 3.49 / 3.94 | 3.55 / 3.75 / 4.02 |
| AR(1), ρ = 0.5 | linear | 8 | 2.54 / 2.76 / 3.04 | 2.88 / 3.17 / 3.52 | 2.93 / 3.23 / 3.59 | 3.28 / 3.46 / 3.68 |
| AR(1), ρ = 0.5 | linear | 9 | 2.39 / 2.58 / 2.81 | 2.71 / 2.97 / 3.27 | 2.77 / 3.04 / 3.34 | 3.09 / 3.25 / 3.43 |
| AR(1), ρ = 0.5 | linear | 10 | 2.30 / 2.45 / 2.65 | 2.58 / 2.79 / 3.05 | 2.64 / 2.88 / 3.14 | 2.94 / 3.08 / 3.23 |
| AR(1), ρ = 0.5 | curved | 5 | 3.44 / 3.85 / 4.44 | 3.95 / 4.54 / 5.31 | 3.89 / 4.51 / 5.31 | 4.55 / 4.90 / 5.35 |
| AR(1), ρ = 0.5 | curved | 6 | 3.00 / 3.33 / 3.72 | 3.43 / 3.86 / 4.38 | 3.40 / 3.85 / 4.43 | 3.93 / 4.20 / 4.54 |
| AR(1), ρ = 0.5 | curved | 7 | 2.72 / 2.98 / 3.28 | 3.12 / 3.47 / 3.89 | 3.12 / 3.49 / 3.93 | 3.54 / 3.75 / 4.03 |
| AR(1), ρ = 0.5 | curved | 8 | 2.54 / 2.75 / 3.03 | 2.88 / 3.17 / 3.52 | 2.91 / 3.22 / 3.58 | 3.28 / 3.46 / 3.68 |
| AR(1), ρ = 0.5 | curved | 9 | 2.40 / 2.59 / 2.82 | 2.71 / 2.97 / 3.27 | 2.77 / 3.03 / 3.36 | 3.09 / 3.25 / 3.44 |
| AR(1), ρ = 0.5 | curved | 10 | 2.29 / 2.45 / 2.65 | 2.59 / 2.81 / 3.07 | 2.65 / 2.88 / 3.14 | 2.94 / 3.07 / 3.23 |

### Floor gate

| Noise | Drift | Kept | 1.7B decode (J) | 1.7B prefill (J) | 8B decode (J) | 8B prefill (J) |
| --- | --- | --- | --- | --- | --- | --- |
| Independent | none | 5 | 9.85 / 10.40 / 11.10 | 13.09 / 13.81 / 14.72 | 13.71 / 14.47 / 15.48 | 13.59 / 14.03 / 14.60 |
| Independent | none | 6 | 8.25 / 8.63 / 9.15 | 10.89 / 11.43 / 12.13 | 11.45 / 11.99 / 12.69 | 11.33 / 11.65 / 12.06 |
| Independent | none | 7 | 7.13 / 7.45 / 7.84 | 9.38 / 9.80 / 10.31 | 9.86 / 10.30 / 10.87 | 9.73 / 9.99 / 10.33 |
| Independent | none | 8 | 6.46 / 6.71 / 7.01 | 8.44 / 8.79 / 9.22 | 8.89 / 9.26 / 9.70 | 8.78 / 9.00 / 9.25 |
| Independent | none | 9 | 5.90 / 6.13 / 6.39 | 7.70 / 7.99 / 8.35 | 8.12 / 8.43 / 8.82 | 7.99 / 8.17 / 8.41 |
| Independent | none | 10 | 5.51 / 5.70 / 5.93 | 7.16 / 7.42 / 7.73 | 7.58 / 7.84 / 8.16 | 7.45 / 7.61 / 7.81 |
| Independent | linear | 5 | 9.86 / 10.41 / 11.11 | 13.08 / 13.82 / 14.77 | 13.72 / 14.47 / 15.48 | 13.57 / 14.03 / 14.64 |
| Independent | linear | 6 | 8.25 / 8.65 / 9.16 | 10.90 / 11.43 / 12.06 | 11.45 / 11.99 / 12.71 | 11.34 / 11.65 / 12.05 |
| Independent | linear | 7 | 7.13 / 7.46 / 7.85 | 9.39 / 9.81 / 10.35 | 9.87 / 10.30 / 10.86 | 9.74 / 10.01 / 10.34 |
| Independent | linear | 8 | 6.45 / 6.71 / 7.03 | 8.45 / 8.79 / 9.24 | 8.90 / 9.27 / 9.72 | 8.78 / 9.00 / 9.27 |
| Independent | linear | 9 | 5.90 / 6.13 / 6.40 | 7.70 / 7.99 / 8.35 | 8.13 / 8.43 / 8.80 | 8.00 / 8.19 / 8.41 |
| Independent | linear | 10 | 5.52 / 5.71 / 5.93 | 7.17 / 7.42 / 7.74 | 7.57 / 7.84 / 8.16 | 7.44 / 7.61 / 7.81 |
| Independent | curved | 5 | 9.91 / 10.48 / 11.27 | 13.12 / 13.81 / 14.74 | 13.76 / 14.54 / 15.58 | 13.58 / 14.04 / 14.65 |
| Independent | curved | 6 | 8.30 / 8.70 / 9.23 | 10.91 / 11.44 / 12.14 | 11.48 / 12.06 / 12.79 | 11.32 / 11.64 / 12.05 |
| Independent | curved | 7 | 7.16 / 7.50 / 7.92 | 9.39 / 9.80 / 10.34 | 9.92 / 10.37 / 10.97 | 9.73 / 9.99 / 10.32 |
| Independent | curved | 8 | 6.46 / 6.75 / 7.10 | 8.45 / 8.79 / 9.22 | 8.93 / 9.32 / 9.78 | 8.78 / 9.01 / 9.26 |
| Independent | curved | 9 | 5.92 / 6.16 / 6.46 | 7.69 / 8.00 / 8.37 | 8.17 / 8.49 / 8.86 | 7.99 / 8.18 / 8.40 |
| Independent | curved | 10 | 5.54 / 5.74 / 5.99 | 7.17 / 7.42 / 7.74 | 7.60 / 7.88 / 8.21 | 7.46 / 7.62 / 7.80 |
| AR(1), ρ = 0.5 | none | 5 | 9.79 / 10.28 / 10.95 | 13.02 / 13.67 / 14.64 | 13.64 / 14.31 / 15.29 | 13.53 / 13.95 / 14.55 |
| AR(1), ρ = 0.5 | none | 6 | 8.20 / 8.55 / 9.11 | 10.85 / 11.31 / 11.99 | 11.38 / 11.85 / 12.56 | 11.28 / 11.56 / 11.99 |
| AR(1), ρ = 0.5 | none | 7 | 7.07 / 7.37 / 7.82 | 9.30 / 9.69 / 10.25 | 9.80 / 10.20 / 10.76 | 9.70 / 9.94 / 10.27 |
| AR(1), ρ = 0.5 | none | 8 | 6.39 / 6.64 / 6.97 | 8.37 / 8.71 / 9.17 | 8.84 / 9.17 / 9.64 | 8.73 / 8.94 / 9.22 |
| AR(1), ρ = 0.5 | none | 9 | 5.84 / 6.06 / 6.37 | 7.62 / 7.92 / 8.30 | 8.05 / 8.34 / 8.75 | 7.96 / 8.13 / 8.38 |
| AR(1), ρ = 0.5 | none | 10 | 5.46 / 5.64 / 5.92 | 7.10 / 7.34 / 7.69 | 7.51 / 7.77 / 8.11 | 7.41 / 7.56 / 7.78 |
| AR(1), ρ = 0.5 | linear | 5 | 9.81 / 10.31 / 11.04 | 13.04 / 13.69 / 14.65 | 13.64 / 14.32 / 15.35 | 13.55 / 13.95 / 14.56 |
| AR(1), ρ = 0.5 | linear | 6 | 8.20 / 8.56 / 9.09 | 10.84 / 11.31 / 11.95 | 11.39 / 11.87 / 12.61 | 11.28 / 11.57 / 12.02 |
| AR(1), ρ = 0.5 | linear | 7 | 7.08 / 7.37 / 7.79 | 9.30 / 9.69 / 10.26 | 9.79 / 10.20 / 10.79 | 9.69 / 9.94 / 10.30 |
| AR(1), ρ = 0.5 | linear | 8 | 6.40 / 6.65 / 6.99 | 8.39 / 8.71 / 9.15 | 8.84 / 9.18 / 9.67 | 8.75 / 8.94 / 9.24 |
| AR(1), ρ = 0.5 | linear | 9 | 5.85 / 6.06 / 6.37 | 7.63 / 7.91 / 8.29 | 8.05 / 8.35 / 8.78 | 7.95 / 8.14 / 8.38 |
| AR(1), ρ = 0.5 | linear | 10 | 5.46 / 5.65 / 5.91 | 7.10 / 7.34 / 7.68 | 7.51 / 7.77 / 8.11 | 7.42 / 7.57 / 7.80 |
| AR(1), ρ = 0.5 | curved | 5 | 9.86 / 10.37 / 11.17 | 12.99 / 13.67 / 14.57 | 13.66 / 14.42 / 15.51 | 13.55 / 13.95 / 14.53 |
| AR(1), ρ = 0.5 | curved | 6 | 8.22 / 8.62 / 9.25 | 10.86 / 11.33 / 11.97 | 11.41 / 11.92 / 12.71 | 11.28 / 11.58 / 11.99 |
| AR(1), ρ = 0.5 | curved | 7 | 7.11 / 7.43 / 7.92 | 9.32 / 9.69 / 10.27 | 9.81 / 10.24 / 10.94 | 9.70 / 9.93 / 10.28 |
| AR(1), ρ = 0.5 | curved | 8 | 6.43 / 6.69 / 7.12 | 8.39 / 8.70 / 9.16 | 8.86 / 9.23 / 9.80 | 8.74 / 8.94 / 9.22 |
| AR(1), ρ = 0.5 | curved | 9 | 5.86 / 6.10 / 6.47 | 7.63 / 7.91 / 8.31 | 8.07 / 8.39 / 8.87 | 7.95 / 8.12 / 8.38 |
| AR(1), ρ = 0.5 | curved | 10 | 5.48 / 5.69 / 5.99 | 7.10 / 7.34 / 7.68 | 7.53 / 7.80 / 8.23 | 7.41 / 7.57 / 7.80 |

## Dominance branches

The Branch A column gives the share of draws in branch A. Branch change gives the share of disjoint draw pairs with different branches. The rates apply to every offset and true difference at the same noise, drift and kept count. The branch-change range covers only the three tested splits, and under AR(1) Branch A crosses 50% between the half-local and all-local splits.

| Noise | Drift | Kept | Branch A range (%) | Branch change range (%) |
| --- | --- | --- | --- | --- |
| Independent | none | 5 | 0.00–49.00 | 0.00–51.20 |
| Independent | none | 6 | 0.00–45.90 | 0.00–48.20 |
| Independent | none | 7 | 0.00–46.55 | 0.00–48.50 |
| Independent | none | 8 | 0.00–46.00 | 0.00–48.60 |
| Independent | none | 9 | 0.00–48.85 | 0.00–50.50 |
| Independent | none | 10 | 0.00–44.70 | 0.00–51.00 |
| Independent | linear | 5 | 0.00–49.25 | 0.00–49.90 |
| Independent | linear | 6 | 0.00–45.05 | 0.00–51.70 |
| Independent | linear | 7 | 0.00–43.30 | 0.00–50.20 |
| Independent | linear | 8 | 0.00–45.25 | 0.00–52.10 |
| Independent | linear | 9 | 0.00–46.90 | 0.00–51.40 |
| Independent | linear | 10 | 0.00–46.55 | 0.00–48.90 |
| Independent | curved | 5 | 0.00–46.80 | 0.00–47.20 |
| Independent | curved | 6 | 0.00–43.70 | 0.00–48.60 |
| Independent | curved | 7 | 0.00–46.10 | 0.00–48.60 |
| Independent | curved | 8 | 0.00–45.90 | 0.00–48.00 |
| Independent | curved | 9 | 0.00–45.80 | 0.00–49.60 |
| Independent | curved | 10 | 0.00–46.85 | 0.00–50.90 |
| AR(1), ρ = 0.5 | none | 5 | 0.00–88.50 | 0.00–38.00 |
| AR(1), ρ = 0.5 | none | 6 | 0.00–89.05 | 0.00–39.90 |
| AR(1), ρ = 0.5 | none | 7 | 0.05–91.75 | 0.10–39.90 |
| AR(1), ρ = 0.5 | none | 8 | 0.05–93.30 | 0.10–41.80 |
| AR(1), ρ = 0.5 | none | 9 | 0.00–93.10 | 0.00–38.80 |
| AR(1), ρ = 0.5 | none | 10 | 0.00–94.55 | 0.00–43.00 |
| AR(1), ρ = 0.5 | linear | 5 | 0.00–88.60 | 0.00–37.90 |
| AR(1), ρ = 0.5 | linear | 6 | 0.05–90.25 | 0.10–38.20 |
| AR(1), ρ = 0.5 | linear | 7 | 0.05–91.10 | 0.10–39.70 |
| AR(1), ρ = 0.5 | linear | 8 | 0.00–92.65 | 0.00–39.20 |
| AR(1), ρ = 0.5 | linear | 9 | 0.00–93.60 | 0.00–38.60 |
| AR(1), ρ = 0.5 | linear | 10 | 0.05–94.85 | 0.10–41.20 |
| AR(1), ρ = 0.5 | curved | 5 | 0.05–87.40 | 0.10–37.70 |
| AR(1), ρ = 0.5 | curved | 6 | 0.05–91.30 | 0.10–41.30 |
| AR(1), ρ = 0.5 | curved | 7 | 0.00–91.05 | 0.00–39.10 |
| AR(1), ρ = 0.5 | curved | 8 | 0.05–92.65 | 0.10–44.40 |
| AR(1), ρ = 0.5 | curved | 9 | 0.00–92.55 | 0.00–42.90 |
| AR(1), ρ = 0.5 | curved | 10 | 0.05–94.70 | 0.10–43.80 |

## Coverage and outcome words

Each coverage entry gives coverage of m ± h and m ± (h + B), in that order, against the corresponding assumed floor-cell mean. Each contrast entry gives the rates of *not estimable*, *not resolvable*, *unresolved* and *direction supported*, in that order. The true difference column is a multiple of the printed gate for each phase.

The grid gave only *not resolvable* and *direction supported*.

### Independent, no drift, energy shift 0

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 97.20 / 100.00 | 96.75 / 100.00 | 97.05 / 100.00 | 96.90 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 97.20 / 100.00 | 96.75 / 100.00 | 97.05 / 100.00 | 96.90 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 97.20 / 100.00 | 96.75 / 100.00 | 97.05 / 100.00 | 96.90 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 97.20 / 100.00 | 96.75 / 100.00 | 97.05 / 100.00 | 96.90 / 100.00 | 0.00 / 11.00 / 0.00 / 89.00 | 0.00 / 99.90 / 0.00 / 0.10 |
| 5 | 2 | 97.20 / 100.00 | 96.75 / 100.00 | 97.05 / 100.00 | 96.90 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 97.20 / 100.00 | 96.75 / 100.00 | 97.05 / 100.00 | 96.90 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 96.35 / 100.00 | 96.65 / 100.00 | 97.25 / 100.00 | 97.15 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 96.35 / 100.00 | 96.65 / 100.00 | 97.25 / 100.00 | 97.15 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 96.35 / 100.00 | 96.65 / 100.00 | 97.25 / 100.00 | 97.15 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 96.35 / 100.00 | 96.65 / 100.00 | 97.25 / 100.00 | 97.15 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.05 / 0.00 / 99.95 |
| 6 | 2 | 96.35 / 100.00 | 96.65 / 100.00 | 97.25 / 100.00 | 97.15 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 96.35 / 100.00 | 96.65 / 100.00 | 97.25 / 100.00 | 97.15 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 95.95 / 100.00 | 96.25 / 100.00 | 96.55 / 100.00 | 97.40 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 95.95 / 100.00 | 96.25 / 100.00 | 96.55 / 100.00 | 97.40 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 95.95 / 100.00 | 96.25 / 100.00 | 96.55 / 100.00 | 97.40 / 100.00 | 0.00 / 64.55 / 0.00 / 35.45 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 95.95 / 100.00 | 96.25 / 100.00 | 96.55 / 100.00 | 97.40 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 95.95 / 100.00 | 96.25 / 100.00 | 96.55 / 100.00 | 97.40 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 95.95 / 100.00 | 96.25 / 100.00 | 96.55 / 100.00 | 97.40 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 96.15 / 100.00 | 96.40 / 100.00 | 96.15 / 100.00 | 96.10 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 96.15 / 100.00 | 96.40 / 100.00 | 96.15 / 100.00 | 96.10 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 96.15 / 100.00 | 96.40 / 100.00 | 96.15 / 100.00 | 96.10 / 100.00 | 0.00 / 0.15 / 0.00 / 99.85 | 0.00 / 88.05 / 0.00 / 11.95 |
| 8 | 1.5 | 96.15 / 100.00 | 96.40 / 100.00 | 96.15 / 100.00 | 96.10 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 96.15 / 100.00 | 96.40 / 100.00 | 96.15 / 100.00 | 96.10 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 96.15 / 100.00 | 96.40 / 100.00 | 96.15 / 100.00 | 96.10 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 96.10 / 100.00 | 96.45 / 100.00 | 96.15 / 100.00 | 95.90 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 96.10 / 100.00 | 96.45 / 100.00 | 96.15 / 100.00 | 95.90 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 96.10 / 100.00 | 96.45 / 100.00 | 96.15 / 100.00 | 95.90 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 96.10 / 100.00 | 96.45 / 100.00 | 96.15 / 100.00 | 95.90 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 96.10 / 100.00 | 96.45 / 100.00 | 96.15 / 100.00 | 95.90 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 96.10 / 100.00 | 96.45 / 100.00 | 96.15 / 100.00 | 95.90 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 95.95 / 100.00 | 95.40 / 100.00 | 95.00 / 100.00 | 96.25 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 95.95 / 100.00 | 95.40 / 100.00 | 95.00 / 100.00 | 96.25 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 95.95 / 100.00 | 95.40 / 100.00 | 95.00 / 100.00 | 96.25 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 95.95 / 100.00 | 95.40 / 100.00 | 95.00 / 100.00 | 96.25 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 95.95 / 100.00 | 95.40 / 100.00 | 95.00 / 100.00 | 96.25 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 95.95 / 100.00 | 95.40 / 100.00 | 95.00 / 100.00 | 96.25 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

### Independent, no drift, energy shift E₁/2

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 3.20 / 0.00 / 96.80 | 0.00 / 99.80 / 0.00 / 0.20 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.05 / 0.00 / 99.95 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 25.45 / 0.00 / 74.55 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.05 / 0.00 / 99.95 | 0.00 / 80.60 / 0.00 / 19.40 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

### Independent, no drift, energy shift E₁

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 1.10 / 0.00 / 98.90 | 0.00 / 99.75 / 0.00 / 0.25 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 99.95 / 0.00 / 0.05 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 5.45 / 0.00 / 94.55 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 71.00 / 0.00 / 29.00 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

### Independent, linear drift, energy shift 0

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 22.65 / 100.00 | 39.70 / 100.00 | 29.70 / 100.00 | 6.65 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 22.65 / 100.00 | 39.70 / 100.00 | 29.70 / 100.00 | 6.65 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 22.65 / 100.00 | 39.70 / 100.00 | 29.70 / 100.00 | 6.65 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 22.65 / 100.00 | 39.70 / 100.00 | 29.70 / 100.00 | 6.65 / 100.00 | 0.00 / 10.30 / 0.00 / 89.70 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 2 | 22.65 / 100.00 | 39.70 / 100.00 | 29.70 / 100.00 | 6.65 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 22.65 / 100.00 | 39.70 / 100.00 | 29.70 / 100.00 | 6.65 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 8.50 / 100.00 | 24.55 / 100.00 | 18.10 / 100.00 | 1.40 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 8.50 / 100.00 | 24.55 / 100.00 | 18.10 / 100.00 | 1.40 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 8.50 / 100.00 | 24.55 / 100.00 | 18.10 / 100.00 | 1.40 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 8.50 / 100.00 | 24.55 / 100.00 | 18.10 / 100.00 | 1.40 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 8.50 / 100.00 | 24.55 / 100.00 | 18.10 / 100.00 | 1.40 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 8.50 / 100.00 | 24.55 / 100.00 | 18.10 / 100.00 | 1.40 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 3.95 / 100.00 | 15.05 / 100.00 | 7.10 / 100.00 | 0.15 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 3.95 / 100.00 | 15.05 / 100.00 | 7.10 / 100.00 | 0.15 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 3.95 / 100.00 | 15.05 / 100.00 | 7.10 / 100.00 | 0.15 / 100.00 | 0.00 / 65.10 / 0.00 / 34.90 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 3.95 / 100.00 | 15.05 / 100.00 | 7.10 / 100.00 | 0.15 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 3.95 / 100.00 | 15.05 / 100.00 | 7.10 / 100.00 | 0.15 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 3.95 / 100.00 | 15.05 / 100.00 | 7.10 / 100.00 | 0.15 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 1.30 / 100.00 | 8.75 / 100.00 | 3.05 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 1.30 / 100.00 | 8.75 / 100.00 | 3.05 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 1.30 / 100.00 | 8.75 / 100.00 | 3.05 / 100.00 | 0.00 / 100.00 | 0.00 / 0.20 / 0.00 / 99.80 | 0.00 / 87.45 / 0.00 / 12.55 |
| 8 | 1.5 | 1.30 / 100.00 | 8.75 / 100.00 | 3.05 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 1.30 / 100.00 | 8.75 / 100.00 | 3.05 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 1.30 / 100.00 | 8.75 / 100.00 | 3.05 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.40 / 100.00 | 3.55 / 100.00 | 1.45 / 100.00 | 0.05 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.40 / 100.00 | 3.55 / 100.00 | 1.45 / 100.00 | 0.05 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.40 / 100.00 | 3.55 / 100.00 | 1.45 / 100.00 | 0.05 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.05 / 0.00 / 99.95 |
| 9 | 1.5 | 0.40 / 100.00 | 3.55 / 100.00 | 1.45 / 100.00 | 0.05 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.40 / 100.00 | 3.55 / 100.00 | 1.45 / 100.00 | 0.05 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.40 / 100.00 | 3.55 / 100.00 | 1.45 / 100.00 | 0.05 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.05 / 100.00 | 1.65 / 100.00 | 0.60 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.05 / 100.00 | 1.65 / 100.00 | 0.60 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.05 / 100.00 | 1.65 / 100.00 | 0.60 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.05 / 100.00 | 1.65 / 100.00 | 0.60 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.05 / 100.00 | 1.65 / 100.00 | 0.60 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.05 / 100.00 | 1.65 / 100.00 | 0.60 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

### Independent, linear drift, energy shift E₁/2

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 3.25 / 0.00 / 96.75 | 0.00 / 99.95 / 0.00 / 0.05 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 26.65 / 0.00 / 73.35 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 80.35 / 0.00 / 19.65 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

### Independent, linear drift, energy shift E₁

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.65 / 0.00 / 99.35 | 0.00 / 99.90 / 0.00 / 0.10 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 5.80 / 0.00 / 94.20 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 71.05 / 0.00 / 28.95 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

### Independent, curved drift, energy shift 0

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 77.95 / 100.00 | 88.00 / 100.00 | 78.10 / 100.00 | 85.50 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 77.95 / 100.00 | 88.00 / 100.00 | 78.10 / 100.00 | 85.50 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 77.95 / 100.00 | 88.00 / 100.00 | 78.10 / 100.00 | 85.50 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 77.95 / 100.00 | 88.00 / 100.00 | 78.10 / 100.00 | 85.50 / 100.00 | 0.00 / 11.20 / 0.00 / 88.80 | 0.00 / 99.90 / 0.00 / 0.10 |
| 5 | 2 | 77.95 / 100.00 | 88.00 / 100.00 | 78.10 / 100.00 | 85.50 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 77.95 / 100.00 | 88.00 / 100.00 | 78.10 / 100.00 | 85.50 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 70.70 / 100.00 | 86.65 / 100.00 | 73.20 / 100.00 | 83.45 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 70.70 / 100.00 | 86.65 / 100.00 | 73.20 / 100.00 | 83.45 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 70.70 / 100.00 | 86.65 / 100.00 | 73.20 / 100.00 | 83.45 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 70.70 / 100.00 | 86.65 / 100.00 | 73.20 / 100.00 | 83.45 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 70.70 / 100.00 | 86.65 / 100.00 | 73.20 / 100.00 | 83.45 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 70.70 / 100.00 | 86.65 / 100.00 | 73.20 / 100.00 | 83.45 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 65.00 / 100.00 | 84.25 / 100.00 | 65.75 / 100.00 | 82.35 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 65.00 / 100.00 | 84.25 / 100.00 | 65.75 / 100.00 | 82.35 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 65.00 / 100.00 | 84.25 / 100.00 | 65.75 / 100.00 | 82.35 / 100.00 | 0.00 / 72.80 / 0.00 / 27.20 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 65.00 / 100.00 | 84.25 / 100.00 | 65.75 / 100.00 | 82.35 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 65.00 / 100.00 | 84.25 / 100.00 | 65.75 / 100.00 | 82.35 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 65.00 / 100.00 | 84.25 / 100.00 | 65.75 / 100.00 | 82.35 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 57.05 / 100.00 | 81.90 / 100.00 | 58.60 / 100.00 | 80.05 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 57.05 / 100.00 | 81.90 / 100.00 | 58.60 / 100.00 | 80.05 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 57.05 / 100.00 | 81.90 / 100.00 | 58.60 / 100.00 | 80.05 / 100.00 | 0.00 / 0.25 / 0.00 / 99.75 | 0.00 / 87.60 / 0.00 / 12.40 |
| 8 | 1.5 | 57.05 / 100.00 | 81.90 / 100.00 | 58.60 / 100.00 | 80.05 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 57.05 / 100.00 | 81.90 / 100.00 | 58.60 / 100.00 | 80.05 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 57.05 / 100.00 | 81.90 / 100.00 | 58.60 / 100.00 | 80.05 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 46.70 / 100.00 | 79.90 / 100.00 | 52.65 / 100.00 | 78.45 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 46.70 / 100.00 | 79.90 / 100.00 | 52.65 / 100.00 | 78.45 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 46.70 / 100.00 | 79.90 / 100.00 | 52.65 / 100.00 | 78.45 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.10 / 0.00 / 99.90 |
| 9 | 1.5 | 46.70 / 100.00 | 79.90 / 100.00 | 52.65 / 100.00 | 78.45 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 46.70 / 100.00 | 79.90 / 100.00 | 52.65 / 100.00 | 78.45 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 46.70 / 100.00 | 79.90 / 100.00 | 52.65 / 100.00 | 78.45 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 37.85 / 100.00 | 76.20 / 100.00 | 43.70 / 100.00 | 74.75 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 37.85 / 100.00 | 76.20 / 100.00 | 43.70 / 100.00 | 74.75 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 37.85 / 100.00 | 76.20 / 100.00 | 43.70 / 100.00 | 74.75 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 37.85 / 100.00 | 76.20 / 100.00 | 43.70 / 100.00 | 74.75 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 37.85 / 100.00 | 76.20 / 100.00 | 43.70 / 100.00 | 74.75 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 37.85 / 100.00 | 76.20 / 100.00 | 43.70 / 100.00 | 74.75 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

### Independent, curved drift, energy shift E₁/2

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 4.50 / 0.00 / 95.50 | 0.00 / 99.85 / 0.00 / 0.15 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 32.60 / 0.00 / 67.40 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 80.30 / 0.00 / 19.70 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.10 / 0.00 / 99.90 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

### Independent, curved drift, energy shift E₁

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 2.00 / 0.00 / 98.00 | 0.00 / 99.70 / 0.00 / 0.30 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 8.75 / 0.00 / 91.25 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 71.60 / 0.00 / 28.40 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.05 / 0.00 / 99.95 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

### AR(1), ρ = 0.5, no drift, energy shift 0

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 94.50 / 100.00 | 93.10 / 100.00 | 94.60 / 100.00 | 93.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 94.50 / 100.00 | 93.10 / 100.00 | 94.60 / 100.00 | 93.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 94.50 / 100.00 | 93.10 / 100.00 | 94.60 / 100.00 | 93.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 94.50 / 100.00 | 93.10 / 100.00 | 94.60 / 100.00 | 93.60 / 100.00 | 0.00 / 5.70 / 0.00 / 94.30 | 0.00 / 99.95 / 0.00 / 0.05 |
| 5 | 2 | 94.50 / 100.00 | 93.10 / 100.00 | 94.60 / 100.00 | 93.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 94.50 / 100.00 | 93.10 / 100.00 | 94.60 / 100.00 | 93.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 92.85 / 100.00 | 92.15 / 100.00 | 92.80 / 100.00 | 92.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 92.85 / 100.00 | 92.15 / 100.00 | 92.80 / 100.00 | 92.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 92.85 / 100.00 | 92.15 / 100.00 | 92.80 / 100.00 | 92.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 92.85 / 100.00 | 92.15 / 100.00 | 92.80 / 100.00 | 92.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 92.85 / 100.00 | 92.15 / 100.00 | 92.80 / 100.00 | 92.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 92.85 / 100.00 | 92.15 / 100.00 | 92.80 / 100.00 | 92.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 92.10 / 100.00 | 91.25 / 100.00 | 91.35 / 100.00 | 91.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 92.10 / 100.00 | 91.25 / 100.00 | 91.35 / 100.00 | 91.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 92.10 / 100.00 | 91.25 / 100.00 | 91.35 / 100.00 | 91.60 / 100.00 | 0.00 / 53.35 / 0.00 / 46.65 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 92.10 / 100.00 | 91.25 / 100.00 | 91.35 / 100.00 | 91.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 92.10 / 100.00 | 91.25 / 100.00 | 91.35 / 100.00 | 91.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 92.10 / 100.00 | 91.25 / 100.00 | 91.35 / 100.00 | 91.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 90.55 / 100.00 | 90.35 / 100.00 | 90.60 / 100.00 | 91.20 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 90.55 / 100.00 | 90.35 / 100.00 | 90.60 / 100.00 | 91.20 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 90.55 / 100.00 | 90.35 / 100.00 | 90.60 / 100.00 | 91.20 / 100.00 | 0.00 / 0.30 / 0.00 / 99.70 | 0.00 / 80.95 / 0.00 / 19.05 |
| 8 | 1.5 | 90.55 / 100.00 | 90.35 / 100.00 | 90.60 / 100.00 | 91.20 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 90.55 / 100.00 | 90.35 / 100.00 | 90.60 / 100.00 | 91.20 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 90.55 / 100.00 | 90.35 / 100.00 | 90.60 / 100.00 | 91.20 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 89.60 / 100.00 | 88.80 / 100.00 | 89.50 / 100.00 | 89.75 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 89.60 / 100.00 | 88.80 / 100.00 | 89.50 / 100.00 | 89.75 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 89.60 / 100.00 | 88.80 / 100.00 | 89.50 / 100.00 | 89.75 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.10 / 0.00 / 99.90 |
| 9 | 1.5 | 89.60 / 100.00 | 88.80 / 100.00 | 89.50 / 100.00 | 89.75 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 89.60 / 100.00 | 88.80 / 100.00 | 89.50 / 100.00 | 89.75 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 89.60 / 100.00 | 88.80 / 100.00 | 89.50 / 100.00 | 89.75 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 89.05 / 100.00 | 88.30 / 100.00 | 88.60 / 100.00 | 89.30 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 89.05 / 100.00 | 88.30 / 100.00 | 88.60 / 100.00 | 89.30 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 89.05 / 100.00 | 88.30 / 100.00 | 88.60 / 100.00 | 89.30 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 89.05 / 100.00 | 88.30 / 100.00 | 88.60 / 100.00 | 89.30 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 89.05 / 100.00 | 88.30 / 100.00 | 88.60 / 100.00 | 89.30 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 89.05 / 100.00 | 88.30 / 100.00 | 88.60 / 100.00 | 89.30 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

### AR(1), ρ = 0.5, no drift, energy shift E₁/2

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 1.85 / 0.00 / 98.15 | 0.00 / 99.90 / 0.00 / 0.10 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 16.90 / 0.00 / 83.10 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 70.00 / 0.00 / 30.00 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.05 / 0.00 / 99.95 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

### AR(1), ρ = 0.5, no drift, energy shift E₁

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.75 / 0.00 / 99.25 | 0.00 / 99.70 / 0.00 / 0.30 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 99.95 / 0.00 / 0.05 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 2.85 / 0.00 / 97.15 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 59.10 / 0.00 / 40.90 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

### AR(1), ρ = 0.5, linear drift, energy shift 0

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 37.80 / 100.00 | 57.50 / 100.00 | 50.20 / 100.00 | 19.85 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 37.80 / 100.00 | 57.50 / 100.00 | 50.20 / 100.00 | 19.85 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 37.80 / 100.00 | 57.50 / 100.00 | 50.20 / 100.00 | 19.85 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 37.80 / 100.00 | 57.50 / 100.00 | 50.20 / 100.00 | 19.85 / 100.00 | 0.00 / 6.50 / 0.00 / 93.50 | 0.00 / 99.95 / 0.00 / 0.05 |
| 5 | 2 | 37.80 / 100.00 | 57.50 / 100.00 | 50.20 / 100.00 | 19.85 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 37.80 / 100.00 | 57.50 / 100.00 | 50.20 / 100.00 | 19.85 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 25.80 / 100.00 | 45.90 / 100.00 | 34.00 / 100.00 | 8.80 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 25.80 / 100.00 | 45.90 / 100.00 | 34.00 / 100.00 | 8.80 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 25.80 / 100.00 | 45.90 / 100.00 | 34.00 / 100.00 | 8.80 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 25.80 / 100.00 | 45.90 / 100.00 | 34.00 / 100.00 | 8.80 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 25.80 / 100.00 | 45.90 / 100.00 | 34.00 / 100.00 | 8.80 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 25.80 / 100.00 | 45.90 / 100.00 | 34.00 / 100.00 | 8.80 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 17.60 / 100.00 | 35.95 / 100.00 | 26.25 / 100.00 | 3.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 17.60 / 100.00 | 35.95 / 100.00 | 26.25 / 100.00 | 3.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 17.60 / 100.00 | 35.95 / 100.00 | 26.25 / 100.00 | 3.60 / 100.00 | 0.00 / 53.25 / 0.00 / 46.75 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 17.60 / 100.00 | 35.95 / 100.00 | 26.25 / 100.00 | 3.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 17.60 / 100.00 | 35.95 / 100.00 | 26.25 / 100.00 | 3.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 17.60 / 100.00 | 35.95 / 100.00 | 26.25 / 100.00 | 3.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 12.00 / 100.00 | 27.40 / 100.00 | 19.40 / 100.00 | 1.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 12.00 / 100.00 | 27.40 / 100.00 | 19.40 / 100.00 | 1.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 12.00 / 100.00 | 27.40 / 100.00 | 19.40 / 100.00 | 1.60 / 100.00 | 0.00 / 0.30 / 0.00 / 99.70 | 0.00 / 80.90 / 0.00 / 19.10 |
| 8 | 1.5 | 12.00 / 100.00 | 27.40 / 100.00 | 19.40 / 100.00 | 1.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 12.00 / 100.00 | 27.40 / 100.00 | 19.40 / 100.00 | 1.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 12.00 / 100.00 | 27.40 / 100.00 | 19.40 / 100.00 | 1.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 7.05 / 100.00 | 22.15 / 100.00 | 14.65 / 100.00 | 0.55 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 7.05 / 100.00 | 22.15 / 100.00 | 14.65 / 100.00 | 0.55 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 7.05 / 100.00 | 22.15 / 100.00 | 14.65 / 100.00 | 0.55 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.05 / 0.00 / 99.95 |
| 9 | 1.5 | 7.05 / 100.00 | 22.15 / 100.00 | 14.65 / 100.00 | 0.55 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 7.05 / 100.00 | 22.15 / 100.00 | 14.65 / 100.00 | 0.55 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 7.05 / 100.00 | 22.15 / 100.00 | 14.65 / 100.00 | 0.55 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 5.10 / 100.00 | 18.20 / 100.00 | 10.05 / 100.00 | 0.25 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 5.10 / 100.00 | 18.20 / 100.00 | 10.05 / 100.00 | 0.25 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 5.10 / 100.00 | 18.20 / 100.00 | 10.05 / 100.00 | 0.25 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 5.10 / 100.00 | 18.20 / 100.00 | 10.05 / 100.00 | 0.25 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 5.10 / 100.00 | 18.20 / 100.00 | 10.05 / 100.00 | 0.25 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 5.10 / 100.00 | 18.20 / 100.00 | 10.05 / 100.00 | 0.25 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

### AR(1), ρ = 0.5, linear drift, energy shift E₁/2

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.05 / 100.00 | 0.00 / 100.00 | 0.05 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.05 / 100.00 | 0.00 / 100.00 | 0.05 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.05 / 100.00 | 0.00 / 100.00 | 0.05 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.05 / 100.00 | 0.00 / 100.00 | 0.05 / 100.00 | 0.00 / 100.00 | 0.00 / 2.35 / 0.00 / 97.65 | 0.00 / 99.85 / 0.00 / 0.15 |
| 5 | 2 | 0.05 / 100.00 | 0.00 / 100.00 | 0.05 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.05 / 100.00 | 0.00 / 100.00 | 0.05 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 16.60 / 0.00 / 83.40 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 71.65 / 0.00 / 28.35 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

### AR(1), ρ = 0.5, linear drift, energy shift E₁

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.90 / 0.00 / 99.10 | 0.00 / 99.70 / 0.00 / 0.30 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 3.95 / 0.00 / 96.05 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 59.85 / 0.00 / 40.15 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

### AR(1), ρ = 0.5, curved drift, energy shift 0

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 78.80 / 100.00 | 86.85 / 100.00 | 79.75 / 100.00 | 85.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 78.80 / 100.00 | 86.85 / 100.00 | 79.75 / 100.00 | 85.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 78.80 / 100.00 | 86.85 / 100.00 | 79.75 / 100.00 | 85.60 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 78.80 / 100.00 | 86.85 / 100.00 | 79.75 / 100.00 | 85.60 / 100.00 | 0.00 / 10.10 / 0.00 / 89.90 | 0.00 / 99.90 / 0.00 / 0.10 |
| 5 | 2 | 78.80 / 100.00 | 86.85 / 100.00 | 79.75 / 100.00 | 85.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 78.80 / 100.00 | 86.85 / 100.00 | 79.75 / 100.00 | 85.60 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 71.65 / 100.00 | 85.00 / 100.00 | 76.45 / 100.00 | 83.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 71.65 / 100.00 | 85.00 / 100.00 | 76.45 / 100.00 | 83.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 71.65 / 100.00 | 85.00 / 100.00 | 76.45 / 100.00 | 83.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 71.65 / 100.00 | 85.00 / 100.00 | 76.45 / 100.00 | 83.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 71.65 / 100.00 | 85.00 / 100.00 | 76.45 / 100.00 | 83.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 71.65 / 100.00 | 85.00 / 100.00 | 76.45 / 100.00 | 83.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 67.60 / 100.00 | 84.90 / 100.00 | 70.40 / 100.00 | 81.30 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 67.60 / 100.00 | 84.90 / 100.00 | 70.40 / 100.00 | 81.30 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 67.60 / 100.00 | 84.90 / 100.00 | 70.40 / 100.00 | 81.30 / 100.00 | 0.00 / 58.50 / 0.00 / 41.50 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 67.60 / 100.00 | 84.90 / 100.00 | 70.40 / 100.00 | 81.30 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 67.60 / 100.00 | 84.90 / 100.00 | 70.40 / 100.00 | 81.30 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 67.60 / 100.00 | 84.90 / 100.00 | 70.40 / 100.00 | 81.30 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 63.45 / 100.00 | 78.35 / 100.00 | 65.85 / 100.00 | 76.65 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 63.45 / 100.00 | 78.35 / 100.00 | 65.85 / 100.00 | 76.65 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 63.45 / 100.00 | 78.35 / 100.00 | 65.85 / 100.00 | 76.65 / 100.00 | 0.00 / 0.35 / 0.00 / 99.65 | 0.00 / 80.50 / 0.00 / 19.50 |
| 8 | 1.5 | 63.45 / 100.00 | 78.35 / 100.00 | 65.85 / 100.00 | 76.65 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 63.45 / 100.00 | 78.35 / 100.00 | 65.85 / 100.00 | 76.65 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 63.45 / 100.00 | 78.35 / 100.00 | 65.85 / 100.00 | 76.65 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 57.20 / 100.00 | 78.05 / 100.00 | 61.85 / 100.00 | 75.20 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 57.20 / 100.00 | 78.05 / 100.00 | 61.85 / 100.00 | 75.20 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 57.20 / 100.00 | 78.05 / 100.00 | 61.85 / 100.00 | 75.20 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.05 / 0.00 / 99.95 |
| 9 | 1.5 | 57.20 / 100.00 | 78.05 / 100.00 | 61.85 / 100.00 | 75.20 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 57.20 / 100.00 | 78.05 / 100.00 | 61.85 / 100.00 | 75.20 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 57.20 / 100.00 | 78.05 / 100.00 | 61.85 / 100.00 | 75.20 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 48.55 / 100.00 | 74.50 / 100.00 | 55.10 / 100.00 | 70.10 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 48.55 / 100.00 | 74.50 / 100.00 | 55.10 / 100.00 | 70.10 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 48.55 / 100.00 | 74.50 / 100.00 | 55.10 / 100.00 | 70.10 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 48.55 / 100.00 | 74.50 / 100.00 | 55.10 / 100.00 | 70.10 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 48.55 / 100.00 | 74.50 / 100.00 | 55.10 / 100.00 | 70.10 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 48.55 / 100.00 | 74.50 / 100.00 | 55.10 / 100.00 | 70.10 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

### AR(1), ρ = 0.5, curved drift, energy shift E₁/2

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 4.10 / 0.00 / 95.90 | 0.00 / 99.80 / 0.00 / 0.20 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 23.50 / 0.00 / 76.50 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.15 / 0.00 / 99.85 | 0.00 / 71.25 / 0.00 / 28.75 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |

### AR(1), ρ = 0.5, curved drift, energy shift E₁

| Kept | True difference | 1.7B decode coverage (%) | 1.7B prefill coverage (%) | 8B decode coverage (%) | 8B prefill coverage (%) | Decode words (%) | Prefill words (%) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 5 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 1.45 / 0.00 / 98.55 | 0.00 / 99.65 / 0.00 / 0.35 |
| 5 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 5 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 6 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 6 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 6.30 / 0.00 / 93.70 | 0.00 / 100.00 / 0.00 / 0.00 |
| 7 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 7 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 8 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 59.80 / 0.00 / 40.20 |
| 8 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 8 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 9 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 9 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 0 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 0.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 / 0.00 / 0.00 | 0.00 / 100.00 / 0.00 / 0.00 |
| 10 | 1 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 1.5 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 2 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
| 10 | 4 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 | 0.00 / 0.00 / 0.00 / 100.00 |
