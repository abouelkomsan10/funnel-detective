"""Analytical SQL queries executed with DuckDB (in-process, no server).

DuckDB queries pandas DataFrames directly. These queries power the overview
dashboard and provide an *independent* SQL implementation of the sequential
funnel that is used in tests to cross-check the Python engine.
"""

from __future__ import annotations

import duckdb
import pandas as pd

from core.schema import ROW_ORDER_COLUMN


def _connect(events: pd.DataFrame) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(database=":memory:")
    con.register("events", events)
    return con


def kpi_summary(events: pd.DataFrame, active_days: int = 7) -> dict:
    """Headline KPIs for the overview dashboard.

    * ``active_users``: users with at least one event in the last
      ``active_days`` days of the data (relative to the latest event).
    * ``returning_users``: users active on two or more distinct calendar days.
    """
    if events.empty:
        return {"total_users": 0, "total_events": 0, "active_users": 0, "returning_users": 0,
                "returning_rate": float("nan"), "first_event": None, "last_event": None,
                "event_types": 0, "days_covered": 0}
    con = _connect(events)
    row = con.execute(
        f"""
        WITH bounds AS (SELECT MAX(timestamp) AS last_ts FROM events),
        user_days AS (
            SELECT user_id, COUNT(DISTINCT CAST(timestamp AS DATE)) AS n_days FROM events GROUP BY user_id
        )
        SELECT
            (SELECT COUNT(DISTINCT user_id) FROM events)                                   AS total_users,
            (SELECT COUNT(*) FROM events)                                                  AS total_events,
            (SELECT COUNT(DISTINCT user_id) FROM events, bounds
                 WHERE timestamp > bounds.last_ts - INTERVAL {int(active_days)} DAY)       AS active_users,
            (SELECT COUNT(*) FROM user_days WHERE n_days >= 2)                             AS returning_users,
            (SELECT MIN(timestamp) FROM events)                                            AS first_event,
            (SELECT MAX(timestamp) FROM events)                                            AS last_event,
            (SELECT COUNT(DISTINCT event_name) FROM events)                                AS event_types,
            (SELECT COUNT(DISTINCT CAST(timestamp AS DATE)) FROM events)                   AS days_covered
        """
    ).fetchone()
    con.close()
    keys = ["total_users", "total_events", "active_users", "returning_users", "first_event", "last_event",
            "event_types", "days_covered"]
    result = dict(zip(keys, row))
    result["returning_rate"] = result["returning_users"] / result["total_users"] if result["total_users"] else float("nan")
    return result


def daily_activity(events: pd.DataFrame) -> pd.DataFrame:
    """Daily active users and event counts."""
    if events.empty:
        return pd.DataFrame(columns=["day", "active_users", "events"])
    con = _connect(events)
    df = con.execute(
        """
        SELECT CAST(timestamp AS DATE) AS day,
               COUNT(DISTINCT user_id) AS active_users,
               COUNT(*)                AS events
        FROM events
        GROUP BY 1
        ORDER BY 1
        """
    ).df()
    con.close()
    df["day"] = pd.to_datetime(df["day"])
    return df


def event_breakdown(events: pd.DataFrame) -> pd.DataFrame:
    """Events and unique users per event name."""
    if events.empty:
        return pd.DataFrame(columns=["event_name", "events", "unique_users"])
    con = _connect(events)
    df = con.execute(
        """
        SELECT event_name, COUNT(*) AS events, COUNT(DISTINCT user_id) AS unique_users
        FROM events GROUP BY event_name ORDER BY events DESC
        """
    ).df()
    con.close()
    return df


def sequential_funnel_sql(events: pd.DataFrame, stages: list[str]) -> list[int]:
    """Unique users reaching each stage in order, computed purely in SQL.

    Greedy matching from each user's first stage-1 event without a time window.
    Without a window this yields exactly the same counts as the Python engine
    (starting from the earliest start can never reach fewer stages).
    Events are ordered by ``(timestamp, _row)`` like in the Python engine.
    """
    if events.empty:
        return [0] * len(stages)
    con = _connect(events)
    params: list[str] = []
    ctes = [
        f"""ordered AS (
              SELECT user_id, event_name,
                     ROW_NUMBER() OVER (ORDER BY timestamp, {ROW_ORDER_COLUMN}) AS ord
              FROM events)""",
        """s1 AS (SELECT user_id, MIN(ord) AS ord FROM ordered WHERE event_name = ? GROUP BY user_id)""",
    ]
    params.append(stages[0])
    for i in range(1, len(stages)):
        ctes.append(
            f"""s{i + 1} AS (
                  SELECT p.user_id, MIN(o.ord) AS ord
                  FROM s{i} p JOIN ordered o ON o.user_id = p.user_id AND o.ord > p.ord AND o.event_name = ?
                  GROUP BY p.user_id)"""
        )
        params.append(stages[i])
    selects = ", ".join(f"(SELECT COUNT(*) FROM s{i + 1})" for i in range(len(stages)))
    query = "WITH " + ",\n".join(ctes) + f"\nSELECT {selects}"
    row = con.execute(query, params).fetchone()
    con.close()
    return [int(v) for v in row]


def naive_unique_users_sql(events: pd.DataFrame, stages: list[str]) -> list[int]:
    """Unique users per stage event, ignoring order (the naive approach)."""
    if events.empty:
        return [0] * len(stages)
    con = _connect(events)
    out = []
    for stage in stages:
        out.append(int(con.execute("SELECT COUNT(DISTINCT user_id) FROM events WHERE event_name = ?", [stage]).fetchone()[0]))
    con.close()
    return out
