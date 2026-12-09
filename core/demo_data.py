"""Synthetic demonstration datasets (fixed random seed, fully reproducible).

ALL DATA PRODUCED HERE IS SYNTHETIC. Users, countries and products are fictional.
The generator deliberately plants *known* patterns so that the analysis can be
checked against ground truth:

E-commerce store (``generate_ecommerce_demo``)
  * checkout → purchase is the weakest step, and much weaker on mobile;
  * from day 50 (2026-08-20) a simulated payment problem lowers mobile purchase
    completion further and emits ``payment_error`` events with an ``error_code``
    (day 50 leaves several *complete* weeks after the change, so the trend test
    has enough data; recent weeks still inside the conversion window are
    excluded by design);
  * ``paid_ads`` traffic adds to cart less often;
  * experiment group B has a higher add_to_cart → checkout rate;
  * checkout → purchase takes much longer than other steps;
  * some purchases skip the checkout event ("buy now"), some products are
    viewed repeatedly, and some users switch device between sessions;
  * a small number of duplicate rows, invalid timestamps and missing device
    values are injected to exercise data validation.

Online learning platform (``generate_education_demo``)
  * landing_page → registration is the largest drop-off;
  * experiment group B improves registration → activation;
  * later cohorts return less often (declining retention);
  * ``return_visit`` events are logged on later days, giving cohort data.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

DEMO_SEED = 42
DEMO_START = pd.Timestamp("2026-07-01")
DEMO_DAYS = 90
PAYMENT_BUG_DAY = 50

COUNTRIES = ["Northland", "Southmere", "Eastvale", "Westoria", "Centralia"]
COUNTRY_P = [0.32, 0.24, 0.18, 0.16, 0.10]


def _arrival_days(rng: np.random.Generator, n: int, days: int) -> np.ndarray:
    d = np.arange(days)
    weights = (1 + 0.006 * d) * np.where(pd.DatetimeIndex(DEMO_START + pd.to_timedelta(d, "D")).day_of_week >= 5, 1.15, 1.0)
    weights = weights / weights.sum()
    return rng.choice(d, size=n, p=weights)


def _session_start(rng: np.random.Generator, day: int) -> pd.Timestamp:
    hour = int(np.clip(rng.normal(15, 4), 0, 23))
    return DEMO_START + pd.Timedelta(days=int(day), hours=hour, minutes=int(rng.integers(0, 60)),
                                     seconds=int(rng.integers(0, 60)))


def _secs(rng: np.random.Generator, mean: float, minimum: float = 3) -> pd.Timedelta:
    return pd.Timedelta(seconds=float(minimum + rng.exponential(mean)))


def _inject_quality_issues(df: pd.DataFrame, rng: np.random.Generator, n_dup: int, n_bad_ts: int,
                           n_missing_device: int) -> pd.DataFrame:
    df = df.copy()
    df["timestamp"] = df["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S").astype(object)
    bad_values = ["not_a_date", "2026-13-45 25:61:00", "", "N/A", "31/31/2026"]
    bad_idx = rng.choice(df.index, size=n_bad_ts, replace=False)
    df.loc[bad_idx, "timestamp"] = [bad_values[i % len(bad_values)] for i in range(n_bad_ts)]
    miss_idx = rng.choice(df.index, size=n_missing_device, replace=False)
    df.loc[miss_idx, "device_type"] = None
    dup_idx = rng.choice(df.index, size=n_dup, replace=False)
    df = pd.concat([df, df.loc[dup_idx]], ignore_index=True)
    return df


def generate_ecommerce_demo(n_users: int = 8000, seed: int = DEMO_SEED, days: int = DEMO_DAYS,
                            with_quality_issues: bool = True) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    devices = rng.choice(["mobile", "desktop", "tablet"], size=n_users, p=[0.55, 0.37, 0.08])
    countries = rng.choice(COUNTRIES, size=n_users, p=COUNTRY_P)
    sources = rng.choice(["organic_search", "paid_ads", "social", "email", "referral", "direct"],
                         size=n_users, p=[0.30, 0.22, 0.16, 0.10, 0.08, 0.14])
    groups = rng.choice(["A", "B"], size=n_users)
    arrivals = _arrival_days(rng, n_users, days)
    rows: list[tuple] = []

    def add(uid, ts, name, sid, device, country, source, group, product=None, url=None, revenue=None, error=None):
        rows.append((uid, ts, name, sid, device, country, source, group, product, url, revenue, error))

    for u in range(n_users):
        uid = f"U{u + 1:05d}"
        device, country, source, group = devices[u], countries[u], sources[u], groups[u]
        n_sessions = 1 + rng.poisson({"email": 1.3, "direct": 1.1}.get(source, 0.7))
        day = float(arrivals[u])
        switch_device = rng.random() < 0.05
        for s in range(n_sessions):
            if s > 0:
                day += 1 + rng.exponential(7)
            if day >= days:
                break
            sid = f"{uid}-S{s + 1}"
            dev = ("desktop" if device != "desktop" else "mobile") if (switch_device and s > 0) else device
            ts = _session_start(rng, int(day))
            add(uid, ts, "visit", sid, dev, country, source, group, url="/")
            if rng.random() < 0.35:
                ts += _secs(rng, 25)
                add(uid, ts, "search", sid, dev, country, source, group, url="/search")
            p_view = 0.72 if source == "paid_ads" else 0.78
            if rng.random() >= p_view:
                continue
            product = f"P{rng.integers(100, 400)}"
            for _ in range(1 + rng.poisson(0.8)):  # repeated product views
                ts += _secs(rng, 40)
                add(uid, ts, "product_view", sid, dev, country, source, group, product, f"/product/{product}")
            p_cart = {"paid_ads": 0.26, "social": 0.34, "email": 0.50}.get(source, 0.42)
            if s > 0:
                p_cart *= 1.15
            if rng.random() >= p_cart:
                continue
            ts += _secs(rng, 90)
            add(uid, ts, "add_to_cart", sid, dev, country, source, group, product, "/cart")
            # Planted pattern: "buy now" purchases without a checkout event.
            if rng.random() < 0.03:
                ts += _secs(rng, 60)
                add(uid, ts, "purchase", sid, dev, country, source, group, product, "/checkout/complete",
                    round(float(rng.lognormal(3.9, 0.5)), 2))
                continue
            p_checkout = 0.62 if group == "B" else 0.54
            if rng.random() >= p_checkout:
                continue
            ts += _secs(rng, 120)
            add(uid, ts, "checkout", sid, dev, country, source, group, product, "/checkout")
            p_purchase = {"desktop": 0.44, "tablet": 0.36, "mobile": 0.25}[dev]
            payment_bug = dev == "mobile" and day >= PAYMENT_BUG_DAY
            if payment_bug:
                p_purchase = 0.12
            if rng.random() < p_purchase:
                delay = pd.Timedelta(seconds=float(rng.lognormal(np.log(420), 0.6)))
                if rng.random() < 0.05:  # some purchases complete days later
                    delay = pd.Timedelta(days=float(rng.uniform(1, 3)))
                add(uid, ts + delay, "purchase", sid, dev, country, source, group, product, "/checkout/complete",
                    round(float(rng.lognormal(3.9, 0.5)), 2))
            else:
                p_err = 0.65 if payment_bug else 0.10
                if rng.random() < p_err:
                    code = "PAY_TIMEOUT" if payment_bug else rng.choice(["CARD_DECLINED", "ADDRESS_INVALID"])
                    add(uid, ts + _secs(rng, 60, 10), "payment_error", sid, dev, country, source, group,
                        product, "/checkout", None, code)

    df = pd.DataFrame(rows, columns=["user_id", "timestamp", "event_name", "session_id", "device_type", "country",
                                     "traffic_source", "experiment_group", "product_id", "page_url", "revenue",
                                     "error_code"])
    df = df.sort_values(["timestamp", "user_id"], kind="mergesort").reset_index(drop=True)
    df.insert(0, "event_id", [f"E{i + 1:07d}" for i in range(len(df))])
    if with_quality_issues:
        df = _inject_quality_issues(df, rng, n_dup=40, n_bad_ts=15, n_missing_device=25)
    return df


def generate_education_demo(n_users: int = 8500, seed: int = DEMO_SEED + 1, days: int = DEMO_DAYS,
                            with_quality_issues: bool = True) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    devices = rng.choice(["mobile", "desktop", "tablet"], size=n_users, p=[0.48, 0.44, 0.08])
    countries = rng.choice(COUNTRIES, size=n_users, p=COUNTRY_P)
    sources = rng.choice(["organic_search", "social", "paid_ads", "partner_school", "email"],
                         size=n_users, p=[0.32, 0.24, 0.20, 0.12, 0.12])
    groups = rng.choice(["A", "B"], size=n_users)
    arrivals = _arrival_days(rng, n_users, days)
    rows: list[tuple] = []

    def add(uid, ts, name, sid, device, country, source, group, url=None, revenue=None):
        rows.append((uid, ts, name, sid, device, country, source, group, url, revenue))

    for u in range(n_users):
        uid = f"L{u + 1:05d}"
        device, country, source, group = devices[u], countries[u], sources[u], groups[u]
        day0 = int(arrivals[u])
        sid = f"{uid}-S1"
        ts = _session_start(rng, day0)
        add(uid, ts, "landing_page", sid, device, country, source, group, "/")
        for _ in range(rng.poisson(1.2)):
            ts += _secs(rng, 45)
            add(uid, ts, "course_page_view", sid, device, country, source, group, "/courses")
        p_reg = {"social": 0.28, "partner_school": 0.55, "paid_ads": 0.30}.get(source, 0.40)
        if rng.random() >= p_reg:
            continue
        ts += _secs(rng, 150)
        add(uid, ts, "registration", sid, device, country, source, group, "/signup")
        if rng.random() >= (0.86 if group == "B" else 0.76):
            continue
        ts += _secs(rng, 200)
        add(uid, ts, "activation", sid, device, country, source, group, "/onboarding/done")
        if rng.random() >= (0.56 if device == "mobile" else 0.66):
            continue
        ts += _secs(rng, 240)
        add(uid, ts, "first_lesson", sid, device, country, source, group, "/lesson/1")
        if rng.random() >= 0.62:
            continue
        ts += pd.Timedelta(minutes=float(10 + rng.exponential(15)))
        add(uid, ts, "lesson_completed", sid, device, country, source, group, "/lesson/1/done")
        # Return visits on later days; later cohorts return less (planted decline).
        engagement = max(0.15, 1.0 - 0.009 * day0)
        lesson_no = 1
        for d in range(1, days - day0):
            p_return = engagement * (0.28 * np.exp(-d / 10) + 0.025)
            if rng.random() >= p_return:
                continue
            s_ts = _session_start(rng, day0 + d)
            rsid = f"{uid}-D{d}"
            add(uid, s_ts, "return_visit", rsid, device, country, source, group, "/dashboard")
            lesson_no += 1
            s_ts += _secs(rng, 60)
            add(uid, s_ts, "lesson_started", rsid, device, country, source, group, f"/lesson/{lesson_no}")
            if rng.random() < 0.7:
                s_ts += pd.Timedelta(minutes=float(10 + rng.exponential(15)))
                add(uid, s_ts, "lesson_completed", rsid, device, country, source, group, f"/lesson/{lesson_no}/done")
            if lesson_no == 3 and rng.random() < 0.18:
                s_ts += _secs(rng, 120)
                add(uid, s_ts, "subscription", rsid, device, country, source, group, "/billing", 19.0)

    df = pd.DataFrame(rows, columns=["user_id", "timestamp", "event_name", "session_id", "device_type", "country",
                                     "traffic_source", "experiment_group", "page_url", "revenue"])
    df = df.sort_values(["timestamp", "user_id"], kind="mergesort").reset_index(drop=True)
    df.insert(0, "event_id", [f"V{i + 1:07d}" for i in range(len(df))])
    if with_quality_issues:
        df = _inject_quality_issues(df, rng, n_dup=30, n_bad_ts=10, n_missing_device=20)
    return df
