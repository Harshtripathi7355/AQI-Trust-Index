"""Daily pollutant averages for the CPCB AQI, in Spark.

Per station × pollutant × day (IST):
* hourly mean of the 15-min readings (hour = floor of ts_ist);
* PM2.5, PM10, NO2, SO2, NH3: mean of the hourly means;
* O3, CO: maximum over the day of the 8-hour rolling mean of hourly means, counting only
  windows with ≥ 6 hours of data;
* hours = hourly means in the day (the 16-hour rule is applied by the calculator).
"""

from __future__ import annotations

from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

AQI_POLLUTANTS = ["PM2.5", "PM10", "NO2", "SO2", "NH3", "O3", "CO"]
EIGHT_HOUR = {"O3", "CO"}
DAY = ["station_id", "parameter", "service_date_ist"]


def trusted(readings: DataFrame, flags: DataFrame, drift: DataFrame) -> DataFrame:
    """Drop readings with a critical or warning flag, and whole station-days with R07 drift.
    R09 (a station-month flag) and R01 (info) do not remove readings."""
    bad = (flags.where(F.col("severity").isin("critical", "warning")
                       & (F.col("rule_id") != "R09_diurnal"))
           .select("station_id", "ts_ist", "parameter").distinct())
    drift_days = drift.select("station_id", "parameter",
                              F.to_date("ts_ist").alias("service_date_ist")).distinct()
    return (readings.join(bad, ["station_id", "ts_ist", "parameter"], "left_anti")
            .join(drift_days, DAY, "left_anti"))


def daily_concentrations(readings: DataFrame) -> DataFrame:
    """→ station_id, parameter, service_date_ist, conc, hours."""
    r = readings.where(F.col("parameter").isin(AQI_POLLUTANTS))
    hourly = (r.withColumn("hour", F.hour("ts_ist"))
              .groupBy(*DAY, "hour").agg(F.avg("value").alias("hv")))
    w8 = Window.partitionBy(*DAY).orderBy("hour").rangeBetween(-7, 0)
    hourly = (hourly.withColumn("m8", F.avg("hv").over(w8))
              .withColumn("n8", F.count("hv").over(w8)))
    return (hourly.groupBy(*DAY).agg(
        F.avg("hv").alias("mean24"),
        F.max(F.when(F.col("n8") >= 6, F.col("m8"))).alias("max8"),
        F.count("*").alias("hours"))
        .withColumn("conc", F.when(F.col("parameter").isin(*EIGHT_HOUR), F.col("max8"))
                    .otherwise(F.col("mean24")))
        .select(*DAY, "conc", "hours"))
