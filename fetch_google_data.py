#!/usr/bin/env python3
"""
Витягує дані з GA4 і зберігає в google_data.json
Запускається автоматично через GitHub Actions щодня.
"""
import json
import os
from datetime import datetime, timedelta
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google.analytics.data_v1beta import BetaAnalyticsDataClient
from google.analytics.data_v1beta.types import (
    RunReportRequest, DateRange, Dimension, Metric,
    FilterExpression, Filter, OrderBy
)

PROPERTY_ID = "309925981"
TOKEN_FILE = "google_token.json"

def get_credentials():
    token_json = os.environ.get("GOOGLE_TOKEN_JSON")
    if token_json:
        data = json.loads(token_json)
    else:
        with open(TOKEN_FILE) as f:
            data = json.load(f)

    creds = Credentials(
        token=None,
        refresh_token=data["refresh_token"],
        client_id=data["client_id"],
        client_secret=data["client_secret"],
        token_uri="https://oauth2.googleapis.com/token",
        scopes=["https://www.googleapis.com/auth/analytics.readonly"]
    )
    creds.refresh(Request())
    return creds

def fetch_data(creds, start_date, end_date):
    client = BetaAnalyticsDataClient(credentials=creds)

    request = RunReportRequest(
        property=f"properties/{PROPERTY_ID}",
        date_ranges=[DateRange(start_date=start_date, end_date=end_date)],
        dimensions=[
            Dimension(name="sessionCampaignName"),
            Dimension(name="sessionDefaultChannelGroup"),
        ],
        metrics=[
            Metric(name="sessions"),
            Metric(name="screenPageViews"),
            Metric(name="conversions"),
            Metric(name="totalUsers"),
            Metric(name="advertiserAdCost"),
            Metric(name="advertiserAdClicks"),
            Metric(name="advertiserAdImpressions"),
        ],
        dimension_filter=FilterExpression(
            filter=Filter(
                field_name="sessionDefaultChannelGroup",
                string_filter=Filter.StringFilter(
                    match_type=Filter.StringFilter.MatchType.CONTAINS,
                    value="Paid Search"
                )
            )
        ),
        limit=100
    )
    response = client.run_report(request)

    rows = []
    for row in response.rows:
        campaign = row.dimension_values[0].value
        channel  = row.dimension_values[1].value
        if campaign in ("(not set)", "(direct)", ""):
            continue
        sessions = int(row.metric_values[0].value or 0)
        views    = int(row.metric_values[1].value or 0)
        conv     = int(float(row.metric_values[2].value or 0))
        users    = int(row.metric_values[3].value or 0)
        cost     = round(float(row.metric_values[4].value or 0), 2)
        clicks   = int(row.metric_values[5].value or 0)
        impr     = int(row.metric_values[6].value or 0)
        rows.append({
            "name": campaign, "channel": channel,
            "sessions": sessions, "views": views,
            "conversions": conv, "users": users,
            "cost": cost, "clicks": clicks, "impressions": impr,
            "adgroups": []
        })
    rows.sort(key=lambda x: x["cost"], reverse=True)
    return rows

def fetch_daily(creds, start_date, end_date):
    """Dane dzienne per kampania — do własnych zakresów dat na dashboardzie."""
    client = BetaAnalyticsDataClient(credentials=creds)
    request = RunReportRequest(
        property=f"properties/{PROPERTY_ID}",
        date_ranges=[DateRange(start_date=start_date, end_date=end_date)],
        dimensions=[
            Dimension(name="date"),
            Dimension(name="sessionCampaignName"),
            Dimension(name="sessionDefaultChannelGroup"),
        ],
        metrics=[
            Metric(name="sessions"),
            Metric(name="screenPageViews"),
            Metric(name="conversions"),
            Metric(name="totalUsers"),
            Metric(name="advertiserAdCost"),
            Metric(name="advertiserAdClicks"),
            Metric(name="advertiserAdImpressions"),
        ],
        dimension_filter=FilterExpression(
            filter=Filter(
                field_name="sessionDefaultChannelGroup",
                string_filter=Filter.StringFilter(
                    match_type=Filter.StringFilter.MatchType.CONTAINS,
                    value="Paid Search"
                )
            )
        ),
        limit=100000
    )
    response = client.run_report(request)

    rows = []
    for row in response.rows:
        date     = row.dimension_values[0].value  # YYYYMMDD
        campaign = row.dimension_values[1].value
        channel  = row.dimension_values[2].value
        if campaign in ("(not set)", "(direct)", ""):
            continue
        rows.append({
            "date": f"{date[:4]}-{date[4:6]}-{date[6:]}",
            "name": campaign, "channel": channel,
            "sessions": int(row.metric_values[0].value or 0),
            "views": int(row.metric_values[1].value or 0),
            "conversions": int(float(row.metric_values[2].value or 0)),
            "users": int(row.metric_values[3].value or 0),
            "cost": round(float(row.metric_values[4].value or 0), 2),
            "clicks": int(row.metric_values[5].value or 0),
            "impressions": int(row.metric_values[6].value or 0),
        })
    return rows

def fetch_offers(creds, start_date, end_date):
    """Formularz aplikacji per oferta (ofids=KOD): ile osób otworzyło (step=1), ile wysłało (step=3) i z jakich krajów.
    Wszystkie źródła ruchu; dane przybliżone (GA nie widzi osób bez zgody na cookies)."""
    import re
    client = BetaAnalyticsDataClient(credentials=creds)
    def run(step):
        req = RunReportRequest(
            property=f"properties/{PROPERTY_ID}",
            date_ranges=[DateRange(start_date=start_date, end_date=end_date)],
            dimensions=[Dimension(name="pagePathPlusQueryString"), Dimension(name="country")],
            metrics=[Metric(name="activeUsers")],
            dimension_filter=FilterExpression(filter=Filter(
                field_name="pagePathPlusQueryString",
                string_filter=Filter.StringFilter(match_type=Filter.StringFilter.MatchType.CONTAINS, value=f"step={step}"))),
            limit=100000)
        return client.run_report(req).rows
    offers = {}
    for step, key in ((1, "opened"), (3, "sent")):
        for row in run(step):
            path, country = row.dimension_values[0].value, row.dimension_values[1].value
            n = int(row.metric_values[0].value or 0)
            for code in set(re.findall(r"ofids=(\d{3,4})", path)):
                o = offers.setdefault(code, {"opened": 0, "sent": 0, "_c": {}})
                o[key] += n
                if key == "opened" and country and country != "(not set)":
                    o["_c"][country] = o["_c"].get(country, 0) + n
    for o in offers.values():
        o["countries"] = sorted(o.pop("_c").items(), key=lambda x: -x[1])[:5]
    return offers

def fetch_offers_daily(creds, start_date, end_date):
    """Jak fetch_offers, ale per dzień i z kodem kraju (ISO) — dashboard sumuje to pod wybrany zakres dat."""
    import re
    client = BetaAnalyticsDataClient(credentials=creds)
    out = {}
    for step, key in ((1, "o"), (3, "s")):
        req = RunReportRequest(
            property=f"properties/{PROPERTY_ID}",
            date_ranges=[DateRange(start_date=start_date, end_date=end_date)],
            dimensions=[Dimension(name="date"), Dimension(name="pagePathPlusQueryString"), Dimension(name="countryId")],
            metrics=[Metric(name="activeUsers")],
            dimension_filter=FilterExpression(filter=Filter(
                field_name="pagePathPlusQueryString",
                string_filter=Filter.StringFilter(match_type=Filter.StringFilter.MatchType.CONTAINS, value=f"step={step}"))),
            limit=250000)
        for row in client.run_report(req).rows:
            d, path, iso = (v.value for v in row.dimension_values)
            date = f"{d[:4]}-{d[4:6]}-{d[6:]}"
            n = int(row.metric_values[0].value or 0)
            for code in set(re.findall(r"ofids=(\d{3,4})", path)):
                day = out.setdefault(code, {}).setdefault(date, {"o": 0, "s": 0, "c": {}})
                day[key] += n
                if key == "o" and iso and iso not in ("(not set)", "ZZ"):
                    day["c"][iso] = day["c"].get(iso, 0) + n
    return out

def main():
    print("🔄 Pobieranie danych z GA4...")
    creds = get_credentials()

    today = datetime.today()
    first_day = today.replace(day=1).strftime("%Y-%m-%d")
    yesterday = (today - timedelta(days=1)).strftime("%Y-%m-%d")

    # poprzedni miesiąc: od 1. dnia do ostatniego dnia
    last_month_end = today.replace(day=1) - timedelta(days=1)
    last_month_start = last_month_end.replace(day=1)

    # 1. dnia miesiąca nie ma jeszcze danych za bieżący miesiąc (start > end) — pusta lista zamiast błędu
    rows_month = fetch_data(creds, first_day, yesterday) if today.day > 1 else []
    rows_last_month = fetch_data(creds, last_month_start.strftime("%Y-%m-%d"), last_month_end.strftime("%Y-%m-%d"))
    rows_30d   = fetch_data(creds, (today - timedelta(days=30)).strftime("%Y-%m-%d"), yesterday)
    rows_7d    = fetch_data(creds, (today - timedelta(days=7)).strftime("%Y-%m-%d"), yesterday)
    rows_daily = fetch_daily(creds, (today - timedelta(days=180)).strftime("%Y-%m-%d"), yesterday)
    try:
        ga_offers = fetch_offers(creds, (today - timedelta(days=30)).strftime("%Y-%m-%d"), yesterday)
    except Exception as e:
        print("⚠️ ga_offers:", e); ga_offers = {}
    try:
        ga_daily = fetch_offers_daily(creds, (today - timedelta(days=95)).strftime("%Y-%m-%d"), today.strftime("%Y-%m-%d"))
    except Exception as e:
        print("⚠️ ga_offers_daily:", e); ga_daily = {}

    output = {
        "updated": datetime.utcnow().isoformat() + "Z",
        "this_month": rows_month,
        "last_month": rows_last_month,
        "last_30d":   rows_30d,
        "last_7d":    rows_7d,
        "daily":      rows_daily,
        "ga_offers":  {"range": "last_30d", "offers": ga_offers},
        "ga_offers_daily": ga_daily
    }

    with open("google_data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    total_cost = sum(r["cost"] for r in rows_month)
    print(f"✅ Zapisano {len(rows_month)} kampanii | Łączny koszt: {total_cost:.2f} zł")

if __name__ == "__main__":
    main()
