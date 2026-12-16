"""Silver data contract (Great Expectations Core).

Pipeline quality, not sensor truthfulness: "did the data arrive in the right shape?" A failing
contract stops the pipeline before the batch is written. Sensor faults (flatlines, PM2.5 > PM10,
...) are the rules engine's job and never fail the pipeline.

Some checks need a derived column (minute of hour, unit consistency). They run on a projection
of the batch with those helper columns added; the batch itself is not changed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import great_expectations as gx
import great_expectations.expectations as gxe
from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from engine.silver import KEY, SILVER_COLUMNS
from engine.units import PARAMETERS

EARLIEST = datetime(2017, 1, 1)   # first year in india-cpcb-aqi


def _epoch(wall_clock: datetime) -> int:
    """Seconds since epoch of a naive wall-clock time, as Spark computes it in a UTC session."""
    return int(wall_clock.replace(tzinfo=timezone.utc).timestamp())


def _describe(cfg) -> str:
    target = cfg.kwargs.get("column") or cfg.kwargs.get("column_list")
    return f"{cfg.type}({target})"


@dataclass(frozen=True)
class ContractResult:
    success: bool
    failed: list[str]
    checked: int

    def raise_if_failed(self) -> None:
        if not self.success:
            raise ContractViolation(
                f"Silver contract failed {len(self.failed)}/{self.checked}: {self.failed}")


class ContractViolation(RuntimeError):
    pass


def _with_helpers(df: DataFrame) -> DataFrame:
    unit_ok = F.lit(False)
    for p in PARAMETERS:
        unit_ok = F.when(F.col("parameter") == p.code, F.col("unit_std") == p.unit_std) \
            .otherwise(unit_ok)
    return (
        df.withColumn("_minute", F.minute("ts_ist"))
        .withColumn("_second", F.second("ts_ist"))
        .withColumn("_date_matches", F.col("service_date_ist") == F.to_date("ts_ist"))
        .withColumn("_unit_ok", unit_ok)
        # seconds since epoch of the IST wall clock: a plain number GX can range-check
        .withColumn("_ts_ist_epoch", F.unix_timestamp(F.col("ts_ist").cast("timestamp")))
    )


def silver_suite(latest_allowed: datetime) -> gx.ExpectationSuite:
    suite = gx.ExpectationSuite(name="silver_readings_long")
    suite.add_expectation(gxe.ExpectTableColumnsToMatchOrderedList(
        column_list=SILVER_COLUMNS + ["_minute", "_second", "_date_matches", "_unit_ok",
                                      "_ts_ist_epoch"]))
    suite.add_expectation(gxe.ExpectTableRowCountToBeBetween(min_value=1))
    for col in ["station_id", "ts_ist", "ts_utc", "service_date_ist", "parameter", "value",
                "unit_std", "source", "ingest_date"]:
        suite.add_expectation(gxe.ExpectColumnValuesToNotBeNull(column=col))
    suite.add_expectation(gxe.ExpectCompoundColumnsToBeUnique(column_list=KEY))
    suite.add_expectation(gxe.ExpectColumnValuesToBeInSet(
        column="parameter", value_set=sorted(p.code for p in PARAMETERS)))
    suite.add_expectation(gxe.ExpectColumnValuesToBeInSet(column="_minute",
                                                          value_set=[0, 15, 30, 45]))
    suite.add_expectation(gxe.ExpectColumnValuesToBeInSet(column="_second", value_set=[0]))
    suite.add_expectation(gxe.ExpectColumnValuesToBeInSet(column="_date_matches",
                                                          value_set=[True]))
    suite.add_expectation(gxe.ExpectColumnValuesToBeInSet(column="_unit_ok", value_set=[True]))
    # No future timestamps (R08), nothing before the dataset starts.
    suite.add_expectation(gxe.ExpectColumnValuesToBeBetween(
        column="_ts_ist_epoch", min_value=_epoch(EARLIEST), max_value=_epoch(latest_allowed)))
    return suite


def validate_silver(df: DataFrame, latest_allowed: datetime) -> ContractResult:
    """latest_allowed: newest acceptable IST wall-clock time (normally "now" in IST)."""
    ctx = gx.get_context(mode="ephemeral")
    asset = ctx.data_sources.add_spark("silver").add_dataframe_asset("readings_long")
    batch = asset.add_batch_definition_whole_dataframe("batch").get_batch(
        batch_parameters={"dataframe": _with_helpers(df)})
    result = batch.validate(silver_suite(latest_allowed))
    failed = [_describe(r.expectation_config) for r in result.results if not r.success]
    return ContractResult(bool(result.success), failed, len(result.results))
