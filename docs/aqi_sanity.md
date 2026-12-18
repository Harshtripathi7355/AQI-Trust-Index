# Does our AQI match the published one?

Our daily National AQI (recomputed from all readings) against the source's published
hourly AQI aggregated per station-day. The published series is *instantaneous* hour-
ending AQI, so it is a tracking check, not an equality check. Days with at least 16
published hours only.

- Station-days compared: **2,592**
- Correlation with the day's mean published AQI: **0.924**; with the day's max: **0.7**
- Median difference (ours − published mean): **1.0**; vs published max: **-149.0**
- Same AQI category as the published daily mean: **72.3%**

A high correlation with a positive median difference against the mean, and a negative
one against the max, is what a 24-hour average should look like beside an
instantaneous series.
