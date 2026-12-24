# Does the load fluctuate or does its configuration change?

An inference server can look noisy over an hour even if it stays nearly
flat at each setting. A return to the original setting might also draw
different power. Use the same electrical boundary and averaging interval
for the whole hour, and record the visits before comparing them.

## A return to the same allocation

In this invented example, two machines serve six one-second windows. Both
stay on the meters. A handles complete requests, then prefill and decode
are split between the two, then A handles complete requests again. Label
idle, transitions and queued work explicitly in a real schedule.

```python
from joulewise.power_reference import PowerInterval
from joulewise.power_stages import PowerStage, summarize_power_stages

second = 1_000_000_000

def load(values):
    return (PowerInterval(i * second, (i + 1) * second, w)
            for i, w in enumerate(values))

report = summarize_power_stages(
    load([8, 12, 9, 14, 16, 18]),
    load([2, 2, 13, 2, 2, 2]),
    start_ns=0, window_ns=second,
    stages=[PowerStage("A", 2 * second), PowerStage("split", 3 * second),
            PowerStage("A", 6 * second)],
)
for visit in report.visits:
    print(visit.label, visit.windows, visit.mean_w, visit.variance_w2)
print(report.total.energy_j, report.total.variance_w2)
print(report.within_visit_w2, report.between_visits_w2, report.between_configurations_w2)
```

The simultaneous sums are 10, 14, 22, 16, 18 and 20 W. Total energy is
100 J. Mean power in A's two visits rises from 12 W to 18 W. Pooling its
five windows gives 15.6 W. Giving the two visits equal weight would give
15 W and misrepresent the time spent at each level.

| Part of population variance | W² | Computation |
|---|---:|---|
| Within visits | 8/3 | Each window's squared difference from its visit mean |
| Between visits to the same configuration | 36/5 | Each visit mean's squared difference from its pooled configuration mean |
| Between configurations | 256/45 | Each configuration mean's squared difference from the overall mean |
| **All windows** | **140/9** | Each window's squared difference from the overall mean |

Each row averages over the six windows. Equivalently, multiply a visit's
or configuration's contribution by its window count before dividing by
the total count. The first three rows add exactly to the fourth. In each
group the centered deviations sum to zero, so the cross terms vanish.
The visits of A account for all variation between repeat visits here.
The split lasted only one window. Its within-visit variance is zero by
construction. Any configuration visited only once also contributes zero
to the between-visit term. Neither zero demonstrates repeatability or stability.

## Choose the span, grid and labels first

- Supply one or more **simultaneous, disjoint** loads. The diagnostic sums
  their means before computing variance, preserving covariance. Never sum
  an upstream reading with the devices it already measures. Keep each
  load in every window, including any unused but powered equipment.
- Use the [reference comparison's interval and unit rules](power_reference.md).
  Every channel must tile every window exactly. Different native partitions
  can meet at a window boundary. No interpolation, cropping or gap filling
  is performed. Use distinct iterators for different channels.
- Supply at least two visits. A visit starts at the preceding exclusive end,
  or at `start_ns` for the first. All ends are strictly increasing integer
  nanoseconds on the grid. The last end fixes the required span. Labels
  must be nonempty built-in strings without surrounding whitespace.
  Case matters. Convert a string enumeration to its string value first.
  Adjacent identical labels still define separate visits. Summaries in
  `configurations` appear in order of first occurrence.
- A transition inside a window makes it a mixed window. Predeclare its
  own label, or choose another independently supported grid. Keep the
  transition cost visible. The between-configuration term then includes
  differences involving idle or transition labels as well as the serving
  allocations. Subdividing visits after inspecting power can
  move variation between terms at will.
- A change in mean between visits could come from demand, queueing, drift,
  temperature, sampling or the assignment itself. Pair the report with
  throughput, lost or late requests, output quality, beginning and ending
  backlog, first-token wait and token spacing. Compare configurations
  across randomized, repeated runs with the same service requirements.

The [implementation](../../joulewise/power_stages.py) uses exact rational
arithmetic on the supplied interval means. It returns the peak **window
mean**, energy and variance for the total, visits and pooled configurations.
It cannot recover faster fluctuations, certify service, estimate a causal
effect or infer a physical calibration. See the [scale comparison](power_variance.md)
for timing and covariance limits.
