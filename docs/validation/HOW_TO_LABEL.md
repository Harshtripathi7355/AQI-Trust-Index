# How to label the validation sample

116 plots, maybe an hour. This is the one step the pipeline cannot do for itself: it is what
turns "the rules fire" into "the rules are right".

## What you are deciding

For each plot, one question only: **does this station's data look broken on this day?**

Not "is the air unusual" — Delhi's air is genuinely extreme. The question is whether the
*instrument* looks wrong.

## The files

- Plots: `docs/validation/plots/v000.png` … `v115.png`
- Your answers: `docs/validation/labels.csv` — three columns, `id,label,note`
- **Do not open `docs/validation/sample.csv` until you are finished.** It names the rule that
  picked each day. The sample is deliberately blind so your judgement is independent evidence;
  reading it first makes the whole exercise worthless. 30 of the 116 days have no flag at all,
  and you should not be able to tell which.

## What each plot shows

- **Blue line** — the station's own readings, over 3 days, with the sampled day in the middle.
- **Grey line** — the median of its neighbouring stations, i.e. what the area was doing.
- **Red dots** — readings some rule flagged. Some days carry a verdict about the day as a
  whole rather than about particular readings; those have no red dots, so a plot without them
  is not automatically one of the unflagged days.
- For PM2.5 days, PM10 is drawn too (gold), since PM2.5 can never exceed PM10 physically.
- **A broken line means missing data, not a flat reading.** Gaps are left open rather than
  joined, so an outage looks like an outage. A gap is not itself an instrument fault — judge
  the readings that exist. (`R01` already counts missing data separately.)
- Some stations have no neighbours to compare against; the plot says so in grey. There the
  only evidence is the station's own trace, so `unsure` is often the honest answer.

## How to label

Put one of three words in the `label` column:

| Label | Use when |
|---|---|
| `fault` | The instrument looks broken: a flat line while neighbours move, a value that cannot be true, a lone spike nobody else sees, a long run of zeros, a value pinned at a ceiling. |
| `ok` | The data looks believable, even if dramatic. If the station and its neighbours rise together, that is real pollution, not a fault. |
| `unsure` | You genuinely cannot tell. Use it freely — a wrong confident label is worse than an honest `unsure`, and I can exclude them. |

The `note` column is optional, for anything you want to flag in words.

## Rules of thumb

- **Moves with the grey line → `ok`.** A region-wide event is not a sensor fault. Diwali nights
  and stubble-burning peaks are real.
- **Flat while grey moves → `fault`.** A real sensor is noisy; perfectly constant is suspicious.
- **Damped, not flat, also counts.** A line that still wiggles but barely — the station drifts
  between 6 and 9 while its neighbours swing from 10 to 50 — is the same failure as a flat line
  and is easy to pass over. Judge the *amplitude* against the grey line, not just flatness.
- **PM2.5 above PM10 → `fault`**, unless they are nearly equal and both low, where noise can
  invert them harmlessly.
- **A spike alone, neighbours calm → `fault`.** A spike shared with neighbours → `ok`.
- **A long run of exact zeros → `fault`.** Pollution does not reach exactly zero in Delhi.
- **A steady offset is not a day-level fault.** A station that sits 5x above or below its
  neighbours every day, with the same shape, is a siting or calibration question, not a broken
  day: label it `ok` and say so in the note. A station whose offset *changes* is a different
  matter.
- Don't try to be consistent with what you think the rules want. Disagreement is the useful
  signal — it tells me where a rule is wrong.

## When you are done

Save `labels.csv` and tell me. I will run `scripts/validation_score.py`, which joins your labels
to the rules and reports, per rule:

- **precision** — of the days a rule flagged, how many you called a fault,
- **the miss rate** — of the days you called a fault, how many no rule caught.

Those two numbers are what make the trust score defensible. Without them, the index has never
been checked against a human eye.
