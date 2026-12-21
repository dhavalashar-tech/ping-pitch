"""Diagnosis-only data adapters. Never infer a Short from video duration.

All new Analytics calls are explicitly scoped to the connected channel.
Bounded pagination limits quota consumption; incomplete lists are labelled.
"""
import datetime as dt
import pandas as pd
import youtube_data as yd

METRICS = ("views,engagedViews,estimatedMinutesWatched,averageViewPercentage,"
           "likes,comments,shares,subscribersGained,videosAddedToPlaylists")
KINDS = {"VIDEOONDEMAND": "Long-form", "SHORTS": "Shorts"}
MAX_TOP_PAGES = 5
MAX_UPLOAD_PAGES = 5


def classify(df):
    if df.empty or "creatorContentType" not in df:
        return pd.DataFrame()
    df = df.copy()
    df["kind"] = df["creatorContentType"].astype(str).str.upper().str.replace("_", "").map(KINDS)
    df = df[df["kind"].notna()].copy()
    if not df.empty:
        df["engagement"] = ((df["likes"].clip(lower=0) + df["comments"] + df["shares"]) /
                            df["views"].where(df["views"] > 0) * 100)
    return df


def enrich(creds, df):
    if df.empty:
        return df
    df = df.copy()
    details = yd.video_details(creds, df["video"].unique())
    df["title"] = df["video"].map(lambda v: details.get(v, {}).get("title", v))
    df["published"] = df["video"].map(lambda v: details.get(v, {}).get("published", ""))
    df["thumbnail"] = df["video"].map(lambda v: details.get(v, {}).get("thumbnail", ""))
    return df


def top_by_format(creds, cid, start, end):
    frames = []
    limited = False
    for page in range(MAX_TOP_PAGES):
        raw = yd.run_report(creds, start, end, METRICS, dimensions="video,creatorContentType",
                            sort="-views", max_results=200, start_index=page * 200 + 1,
                            channel_id=cid)
        frames.append(classify(raw))
        all_rows = pd.concat(frames, ignore_index=True)
        if not all_rows.empty:
            all_rows = all_rows.drop_duplicates(["video", "kind"])
        if len(raw) < 200 or (not all_rows.empty and all(
                (all_rows["kind"] == kind).sum() >= 10 for kind in KINDS.values())):
            break
    else:
        limited = True
    if all_rows.empty:
        return {k: pd.DataFrame() for k in KINDS.values()}, limited
    selected = pd.concat([all_rows[all_rows["kind"] == k].head(10) for k in KINDS.values()])
    selected = enrich(creds, selected)
    return {k: selected[selected["kind"] == k].reset_index(drop=True) for k in KINDS.values()}, limited


def latest_by_format(creds, cid, asof):
    svc = yd._yt(creds)
    ch = svc.channels().list(part="contentDetails", id=cid).execute().get("items", [])
    if not ch:
        return {k: pd.DataFrame() for k in KINDS.values()}, [], False
    playlist = ch[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    rows, unknown, token = [], [], None
    cutoff = (asof - dt.timedelta(days=3)).isoformat()
    found = {k: [] for k in KINDS.values()}
    for page in range(MAX_UPLOAD_PAGES):
        args = dict(part="contentDetails", playlistId=playlist, maxResults=50)
        if token:
            args["pageToken"] = token
        resp = svc.playlistItems().list(**args).execute()
        ups = [{"video": x["contentDetails"]["videoId"],
                "published": x["contentDetails"].get("videoPublishedAt", "")[:10]}
               for x in resp.get("items", [])]
        if not ups:
            break
        dates = [x["published"] for x in ups if x["published"]]
        if not dates:
            break
        metrics = yd.run_report(creds, min(dates), asof.isoformat(), METRICS,
                                dimensions="video,creatorContentType", sort="-views",
                                filters="video==" + ",".join(x["video"] for x in ups),
                                max_results=200, channel_id=cid)
        typed = classify(metrics)
        lookup = {v: g for v, g in typed.groupby("video")} if not typed.empty else {}
        for item in ups:
            g = lookup.get(item["video"])
            if g is None or len(g) != 1:
                if item["published"] >= cutoff:
                    unknown.append(item)
                continue
            row = g.iloc[0].to_dict()
            row["published"] = item["published"]
            row["processing"] = item["published"] >= cutoff
            if len(found[row["kind"]]) < 10:
                found[row["kind"]].append(row)
        token = resp.get("nextPageToken")
        if not token or all(len(v) >= 10 for v in found.values()):
            break
    limited = bool(token) and not all(len(v) >= 10 for v in found.values())
    valid = {}
    for kind, vals in found.items():
        d = enrich(creds, pd.DataFrame(vals))
        if not d.empty:
            d = d.sort_values("published", ascending=False)
        valid[kind] = d
    if unknown:
        details = yd.video_details(creds, [x["video"] for x in unknown])
        for x in unknown:
            x["title"] = details.get(x["video"], {}).get("title", x["video"])
    return valid, unknown, limited


def collect(creds, cid, start, end, created, daily=None, yearly=None, asof=None):
    asof = asof or dt.date.today()
    result = {"asof": asof.isoformat(), "errors": {}, "top": {}, "recent": {},
              "unclassified": [], "annotations": {}, "monthly": {}}
    def safe(key, fn, fallback):
        try:
            return fn()
        except Exception:
            result["errors"][key] = "Unavailable from YouTube for this report."
            return fallback
    for label, s, e in [("lifetime", created, asof.isoformat()), ("period", start.isoformat(), end.isoformat())]:
        result["top"][label], result[label + "_limited"] = safe(
            label, lambda: top_by_format(creds, cid, s, e), ({}, False))
    result["recent"], result["unclassified"], result["recent_limited"] = safe(
        "recent", lambda: latest_by_format(creds, cid, asof), ({}, [], False))
    # Only query the selected period's most significant dates and the peak months.
    if daily is not None and not daily.empty:
        days = set()
        for metric in ("views", "estimatedMinutesWatched"):
            if metric in daily:
                days.update(daily.nlargest(2, metric)["day"].astype(str))
                days.update(daily.nsmallest(2, metric)["day"].astype(str))
        for day in sorted(days):
            def events():
                top = yd.run_report(creds, day, day, "views,estimatedMinutesWatched",
                                    dimensions="video", sort="-views", max_results=3, channel_id=cid)
                top = enrich(creds, top)
                traffic = yd.run_report(creds, day, day, "views", dimensions="insightTrafficSourceType",
                                        sort="-views", channel_id=cid)
                return {"videos": top.to_dict("records"), "traffic": traffic.to_dict("records")}
            result["annotations"][day] = safe("day:" + day, events, {})
    if yearly is not None and not yearly.empty and "watch_hours" in yearly:
        for month in yearly.nlargest(3, "watch_hours")["month"].astype(str):
            first = dt.date.fromisoformat(month[:7] + "-01")
            last = (first.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
            def peaks():
                top = yd.run_report(creds, first.isoformat(), last.isoformat(), "estimatedMinutesWatched,views",
                                    dimensions="video", sort="-estimatedMinutesWatched",
                                    max_results=3, channel_id=cid)
                return enrich(creds, top).to_dict("records")
            result["monthly"][month] = safe("month:" + month, peaks, [])
    result["uploads"], result["uploads_limited"] = safe("uploads", lambda: upload_markers(creds, cid, start, end), ({}, True))
    return result


def upload_markers(creds, cid, start, end):
    """Published uploads within selected dates; bounded to 1,000 playlist entries."""
    svc = yd._yt(creds)
    channels = svc.channels().list(part="contentDetails", id=cid).execute().get("items", [])
    if not channels:
        return {}, False
    playlist = channels[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    token, result = None, {}
    for _ in range(20):
        args = dict(part="snippet,contentDetails", playlistId=playlist, maxResults=50)
        if token:
            args["pageToken"] = token
        resp = svc.playlistItems().list(**args).execute()
        dates = []
        for item in resp.get("items", []):
            d = item["contentDetails"].get("videoPublishedAt", "")[:10]
            if d:
                dates.append(d)
            if start.isoformat() <= d <= end.isoformat():
                result.setdefault(d, []).append(item["snippet"].get("title", item["contentDetails"]["videoId"]))
        token = resp.get("nextPageToken")
        if not token or (dates and min(dates) < start.isoformat()):
            return result, False
    return result, bool(token)
