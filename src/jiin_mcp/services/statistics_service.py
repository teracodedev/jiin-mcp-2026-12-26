"""門徒・過去帳・墓地の統計。個人情報は返さない。"""

from __future__ import annotations

from collections import Counter
from datetime import date
from statistics import median
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.exceptions import DatabaseError
from jiin_mcp.database.mapping_check import verify_cemetery_mapping, verify_statistics_mapping
from jiin_mcp.database.schema_mapping import FAMILY_CLASS_DECEASED, FAMILY_CLASS_LIVING
from jiin_mcp.errors import AppError, app_error, from_database_error
from jiin_mcp.repositories import statistics_repository
from jiin_mcp.services.validation import (
    optional_date,
    optional_int_id,
    optional_text,
    require_statistics,
)
from jiin_mcp.utils.dates import today_in_timezone
from jiin_mcp.utils.fiscal_year import moving_average

MEMBER_METRICS = {
    "household_count",
    "member_household_count",
    "registered_people",
    "living_family_count",
    "deceased_count",
    "households_by_district",
    "households_by_region",
    "households_by_ledger",
    "new_households",
    "left_households",
    "household_size_distribution",
    "average_household_size",
    "age_bands",
}
DECEASED_METRICS = {
    "record_count",
    "deaths_by_year",
    "deaths_by_fiscal_year",
    "deaths_by_month",
    "average_age",
    "median_age",
    "age_distribution",
    "age_bands",
    "year_over_year",
    "moving_average",
}
CEMETERY_METRICS = {
    "plot_count",
    "assigned_plot_count",
    "returned_plot_count",
    "unused_plot_count",
    "household_count",
    "average_plots_per_household",
    "multi_plot_households",
    "plots_by_location",
    "plots_by_fee",
    "fee_setting_total",
    "area_total",
    "average_area",
}


def get_member_statistics(
    settings: Settings,
    *,
    metric: str,
    year_from: int | None = None,
    year_to: int | None = None,
    group_by: str | None = None,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    require_statistics(settings)
    metric_v = optional_text(metric, "metric")
    if metric_v not in MEMBER_METRICS:
        raise app_error("INVALID_STATISTICS_METRIC")
    as_of = optional_date(as_of_date) or today_in_timezone(settings.timezone)
    _ready_members(settings)
    try:
        data = _member_metric(settings, metric_v, year_from, year_to, as_of)
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    return {
        "metric": metric_v,
        "group_by": group_by,
        "as_of_date": as_of.isoformat() if isinstance(as_of, date) else None,
        "data": data,
        "data_completeness": data.get("data_completeness", "complete"),
        "note": data.get("note"),
        "retrieved_on": today_in_timezone(settings.timezone).isoformat(),
    }


def get_deceased_statistics(
    settings: Settings,
    *,
    metric: str,
    year_from: int | None = None,
    year_to: int | None = None,
    group_by: str | None = None,
    district_id: int | None = None,
) -> dict[str, Any]:
    require_statistics(settings)
    metric_v = optional_text(metric, "metric")
    if metric_v not in DECEASED_METRICS:
        raise app_error("INVALID_STATISTICS_METRIC")
    if district_id is not None:
        optional_int_id(district_id, "district_id")
    _ready_members(settings)
    today = today_in_timezone(settings.timezone)
    try:
        rows = statistics_repository.deceased_rows_for_stats(settings)
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    data = _deceased_metric(rows, metric_v, year_from, year_to, today, settings)
    return {
        "metric": metric_v,
        "group_by": group_by,
        "district_id": district_id,
        "data": data,
        "data_completeness": data.get("data_completeness", "partial"),
        "note": (
            "過去帳登録件数であり、葬儀施行件数ではありません。平均享年は平均寿命ではありません。"
        ),
        "retrieved_on": today.isoformat(),
    }


def get_cemetery_statistics(
    settings: Settings,
    *,
    metric: str,
    location_id: int | None = None,
    group_by: str | None = None,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    require_statistics(settings)
    if not settings.cemetery_enabled:
        raise app_error("CEMETERY_DISABLED")
    metric_v = optional_text(metric, "metric")
    if metric_v not in CEMETERY_METRICS:
        raise app_error("INVALID_STATISTICS_METRIC")
    _ready_cemetery(settings)
    try:
        overview = statistics_repository.cemetery_overview(settings)
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    data = _cemetery_metric(overview, metric_v, location_id)
    return {
        "metric": metric_v,
        "location_id": location_id,
        "group_by": group_by,
        "as_of_date": (
            optional_date(as_of_date) or today_in_timezone(settings.timezone)
        ).isoformat(),
        "data": data,
        "data_completeness": data.get("data_completeness", "partial"),
        "note": "登録区画数であり、物理的な空き区画数や使用率は推測していません。",
        "retrieved_on": today_in_timezone(settings.timezone).isoformat(),
    }


def _member_metric(
    settings: Settings,
    metric: str,
    year_from: int | None,
    year_to: int | None,
    as_of: object,
) -> dict[str, Any]:
    if metric == "household_count":
        return {
            "household_count": statistics_repository.household_count(settings),
            "unit": "households",
        }
    if metric == "member_household_count":
        return {
            "member_household_count": statistics_repository.household_count(settings, 1),
            "ledger_class": 1,
            "unit": "households",
        }
    if metric == "registered_people":
        return {
            "registered_people": statistics_repository.registered_people_count(settings),
            "household_count": statistics_repository.household_count(settings),
            "living_family_count": statistics_repository.family_count(
                settings, FAMILY_CLASS_LIVING
            ),
            "note": "戸主数と生存家族数の合計です。",
        }
    if metric == "living_family_count":
        return {
            "living_family_count": statistics_repository.family_count(settings, FAMILY_CLASS_LIVING)
        }
    if metric == "deceased_count":
        return {
            "deceased_count": statistics_repository.family_count(settings, FAMILY_CLASS_DECEASED)
        }
    if metric == "households_by_district":
        rows = statistics_repository.households_by_district(settings)
        if rows is None:
            return {
                "series": None,
                "data_completeness": "unavailable",
                "note": "地区項目がありません。",
            }
        return {"series": rows, "unit": "households"}
    if metric == "households_by_region":
        rows = statistics_repository.households_by_region(settings)
        if rows is None:
            return {
                "series": None,
                "data_completeness": "unavailable",
                "note": "地域項目がありません。",
            }
        return {"series": rows, "unit": "households"}
    if metric == "households_by_ledger":
        return {
            "series": statistics_repository.households_by_ledger(settings),
            "unit": "households",
        }
    if metric == "new_households":
        if year_from is None or year_to is None:
            raise app_error("INVALID_YEAR", "year_from と year_to を指定してください。")
        _check_year_span(settings, year_from, year_to)
        rows = statistics_repository.new_households_by_year(settings, year_from, year_to)
        if rows is None:
            return {
                "series": None,
                "data_completeness": "unavailable",
                "note": "新規登録日が確認できないため、加入日としては扱いません。",
            }
        return {
            "series": rows,
            "note": "新規登録日による集計です。実際の入寺日・加入日とは限りません。",
        }
    if metric == "left_households":
        return {
            "left_households": statistics_repository.household_count(settings, 3),
            "note": "現在の台帳区分が離檀門徒の世帯数です。過去時点の離檀数ではありません。",
        }
    if metric == "household_size_distribution":
        return {
            "series": statistics_repository.household_size_distribution(settings),
            "note": "登録人数が1人であることと、実際の一人暮らしは同一ではありません。",
        }
    if metric == "average_household_size":
        return {"average_household_size": statistics_repository.average_household_size(settings)}
    if metric == "age_bands":
        births = statistics_repository.living_birth_dates(settings)
        if births is None:
            return {"series": None, "data_completeness": "unavailable"}
        if not isinstance(as_of, date):
            as_of = today_in_timezone(settings.timezone)
        bands = Counter()
        unknown = 0
        for born in births:
            if born > as_of:
                unknown += 1
                continue
            age = as_of.year - born.year - ((as_of.month, as_of.day) < (born.month, born.day))
            bands[f"{(age // 10) * 10}s"] += 1
        return {
            "series": [{"band": key, "people": bands[key]} for key in sorted(bands)],
            "unknown_or_future": unknown,
            "note": "生年月日から算出した年齢階級です。個人の生年月日は返しません。",
        }
    raise app_error("INVALID_STATISTICS_METRIC")


def _deceased_metric(
    rows: list[dict[str, Any]],
    metric: str,
    year_from: int | None,
    year_to: int | None,
    today: date,
    settings: Settings,
) -> dict[str, Any]:
    included = []
    excluded_future = 0
    excluded_incomplete = 0
    unknown_age = 0
    for row in rows:
        death_year = row.get("death_year")
        death_date = row.get("death_date")
        if death_date:
            parsed = date.fromisoformat(str(death_date))
            if parsed > today:
                excluded_future += 1
                continue
        if year_from is not None and (death_year is None or death_year < year_from):
            if death_year is None:
                excluded_incomplete += 1
            continue
        if year_to is not None and (death_year is None or death_year > year_to):
            if death_year is None:
                excluded_incomplete += 1
            continue
        included.append(row)
        if row.get("age_at_death") is None:
            unknown_age += 1
    base = {
        "source_count": len(rows),
        "included_count": len(included),
        "excluded_future": excluded_future,
        "excluded_incomplete_year": excluded_incomplete,
        "unknown_age_count": unknown_age,
    }
    if metric == "record_count":
        return {**base, "record_count": len(rows), "note": "過去帳の登録件数です。"}
    if metric in {"deaths_by_year", "year_over_year", "moving_average"}:
        counts: dict[int, int] = {}
        for row in included:
            year = row.get("death_year")
            if year is None:
                continue
            counts[int(year)] = counts.get(int(year), 0) + 1
        series = [{"year": year, "count": counts[year]} for year in sorted(counts)]
        if metric == "deaths_by_year":
            return {**base, "series": series, "basis": "death_year"}
        if metric == "year_over_year":
            yoy = []
            for index, item in enumerate(series):
                prev = series[index - 1]["count"] if index else None
                from jiin_mcp.utils.money import json_ratio, year_over_year_ratio

                ratio = json_ratio(year_over_year_ratio(item["count"], prev)) if prev else None
                yoy.append(
                    {
                        "year": item["year"],
                        "count": item["count"],
                        "difference": None if prev is None else item["count"] - prev,
                        "ratio": ratio,
                    }
                )
            return {**base, "series": yoy}
        values = [item["count"] for item in series]
        averages = moving_average(values, 5)
        return {
            **base,
            "series": [
                {
                    "year": series[i]["year"],
                    "count": series[i]["count"],
                    "moving_average_5": averages[i],
                }
                for i in range(len(series))
            ],
        }
    if metric == "deaths_by_fiscal_year":
        if settings.fiscal_year_start_month is None:
            raise app_error("FISCAL_YEAR_NOT_CONFIGURED")
        from jiin_mcp.utils.fiscal_year import fiscal_year_for

        counts = {}
        skipped = 0
        for row in included:
            if not row.get("death_date"):
                skipped += 1
                continue
            fy = fiscal_year_for(
                date.fromisoformat(str(row["death_date"])), settings.fiscal_year_start_month
            )
            counts[fy] = counts.get(fy, 0) + 1
        return {
            **base,
            "excluded_incomplete_date": skipped,
            "series": [{"fiscal_year": year, "count": counts[year]} for year in sorted(counts)],
        }
    if metric == "deaths_by_month":
        counts = {month: 0 for month in range(1, 13)}
        skipped = 0
        for row in included:
            month = row.get("death_month")
            if not month:
                skipped += 1
                continue
            counts[int(month)] += 1
        return {
            **base,
            "excluded_incomplete_month": skipped,
            "series": [{"month": month, "count": counts[month]} for month in range(1, 13)],
        }
    ages = [int(row["age_at_death"]) for row in included if row.get("age_at_death") is not None]
    if metric == "average_age":
        return {
            **base,
            "average_age_at_death": (sum(ages) / len(ages)) if ages else None,
            "sample_size": len(ages),
        }
    if metric == "median_age":
        return {
            **base,
            "median_age_at_death": median(ages) if ages else None,
            "sample_size": len(ages),
        }
    if metric in {"age_distribution", "age_bands"}:
        bands: dict[str, int] = {}
        for age in ages:
            key = f"{(age // 10) * 10}s" if metric == "age_bands" else str(age)
            bands[key] = bands.get(key, 0) + 1
        series = [
            {"key": key, "count": bands[key]}
            for key in sorted(bands, key=lambda item: (len(item), item))
        ]
        return {**base, "series": series, "sample_size": len(ages)}
    raise app_error("INVALID_STATISTICS_METRIC")


def _cemetery_metric(
    overview: dict[str, Any], metric: str, location_id: int | None
) -> dict[str, Any]:
    if metric == "plot_count":
        return {"plot_count": overview["plot_count"], "unit": "plots"}
    if metric == "assigned_plot_count":
        return {
            "assigned_plot_count": overview["assigned_count"],
            "note": "台帳IDが設定されている登録区画数です。使用中であることの確定ではありません。",
        }
    if metric in {"returned_plot_count", "unused_plot_count"}:
        return {
            metric: None,
            "data_completeness": "unavailable",
            "note": "返還済み・未使用を区別する項目が確認できないため算出していません。",
        }
    if metric == "household_count":
        return {"household_count": overview["household_count"], "unit": "households"}
    if metric == "average_plots_per_household":
        hh = overview["household_count"]
        avg = (overview["assigned_count"] / hh) if hh else None
        return {
            "average_plots_per_household": avg,
            "plot_count": overview["assigned_count"],
            "household_count": hh,
        }
    if metric == "multi_plot_households":
        return {"multi_plot_households": overview["multi_plot_households"]}
    if metric == "plots_by_location":
        series = overview["by_location"]
        if location_id is not None:
            series = [row for row in series if row.get("location_id") == location_id]
        return {"series": series}
    if metric == "plots_by_fee":
        return {
            "series": overview["by_fee"],
            "note": (
                "現在の管理費設定額による区分です。実際の収入ではありません。NULL は金額不明です。"
            ),
        }
    if metric == "fee_setting_total":
        return {
            "fee_setting_total": overview["fee_total_known"],
            "unknown_fee_plots": overview["fee_unknown_count"],
            "currency": "JPY",
            "note": "管理費設定総額であり、実際の管理費収入ではありません。",
        }
    if metric in {"area_total", "average_area"}:
        return {
            metric: None,
            "unknown_area_plots": overview["area_unknown_count"],
            "data_completeness": "unavailable",
            "note": "面積または単位が確認できないため算出していません。",
        }
    raise app_error("INVALID_STATISTICS_METRIC")


def _check_year_span(settings: Settings, year_from: int, year_to: int) -> None:
    if year_from > year_to:
        raise app_error("INVALID_DATE_RANGE")
    if year_to - year_from + 1 > settings.statistics_max_years:
        raise app_error("INVALID_DATE_RANGE", "統計の対象年数が上限を超えています。")


def _ready_members(settings: Settings) -> None:
    try:
        verify_statistics_mapping(settings)
    except AppError:
        raise
    except DatabaseError as exc:
        raise from_database_error(exc) from None


def _ready_cemetery(settings: Settings) -> None:
    try:
        verify_cemetery_mapping(settings)
    except AppError:
        raise
    except DatabaseError as exc:
        raise from_database_error(exc) from None
