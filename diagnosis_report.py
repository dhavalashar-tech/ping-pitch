"""Action-oriented diagnosis PDF. Deliberately separate from the brand pitch renderer.

Observations use measured facts, recommendations are experiments with targets, not causal claims.
"""
import datetime as dt
import io
import math
from urllib.parse import urlencode, urlparse
from PIL import Image
import requests
import pandas as pd
import matplotlib.pyplot as plt
import report as r

BURGUNDY = (119, 25, 41)
RED = (211, 37, 54)
SKY = (235, 245, 252)
PINK = (251, 234, 237)
NA = "N/A"


def value(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (ValueError, TypeError):
        return None


def num(v):
    return r._n(v) if value(v) is not None else NA


def pct(v):
    return f"{float(v):.1f}%" if value(v) is not None else NA


def ratio(a, b):
    a, b = value(a), value(b)
    return a / b if a is not None and b is not None and b > 0 else None


def frame(data, key):
    v = data.get(key)
    return v if isinstance(v, pd.DataFrame) else pd.DataFrame()


def first(data, key):
    d = frame(data, key)
    return d.iloc[0].to_dict() if not d.empty else {}


def text(pdf, message, size=9, bold=False, color=None):
    pdf.set_font("Noto", "B" if bold else "", size)
    pdf.set_text_color(*(color or (50, 48, 52)))
    pdf.multi_cell(0, max(4.8,size*.43), str(message), new_x="LMARGIN", new_y="NEXT")


def heading(pdf, no, title, new=True):
    if new or pdf.get_y() > 230:
        pdf.add_page()
    pdf.ln(3)
    text(pdf, f"{no:02}  {title}", 17, True, BURGUNDY)
    pdf.ln(2)


def tiles(pdf, items, n=3):
    w = (pdf.epw - (n - 1) * 3) / n
    for i in range(0, len(items), n):
        y = pdf.get_y()
        if y > 248:
            pdf.add_page()
            y = pdf.get_y()
        for j, (label, val) in enumerate(items[i:i+n]):
            x = pdf.l_margin + j * (w+3)
            pdf.set_fill_color(*SKY)
            pdf.rect(x, y, w, 19, "F")
            pdf.set_xy(x+2, y+2)
            pdf.set_font("Noto", "", 7)
            pdf.set_text_color(75, 75, 85)
            pdf.cell(w-4, 4, r._fit(pdf, label, w-4))
            pdf.set_xy(x+2, y+8)
            pdf.set_font("Noto", "B", 12)
            pdf.set_text_color(*BURGUNDY)
            pdf.cell(w-4, 7, r._fit(pdf, str(val), w-4))
        pdf.set_xy(pdf.l_margin, y+22)


def insight(pdf, observations, actions, recap, section):
    for title, items, color in [("What this tells us", observations, BURGUNDY),
                                ("Action points", actions, RED)]:
        if pdf.get_y() > 235:
            pdf.add_page()
        text(pdf, title, 10, True, color)
        for item in items:
            text(pdf, "• " + item)
        pdf.ln(2)
    recap.append((section, observations, actions))


def table(pdf, headers, rows, weights):
    if pdf.get_y()>230:
        pdf.add_page()
    if not rows:
        text(pdf, "No data available for this section.")
        return
    r._table(pdf, headers, rows, [pdf.epw * w for w in weights],
             ["L"] * len(headers), wrap=(1,))


def table_head(pdf, headers, widths):
    pdf.set_fill_color(*BURGUNDY)
    pdf.set_text_color(255,255,255)
    pdf.set_font("Noto","B",7)
    for label,w in zip(headers,widths):
        pdf.cell(w,7,r._fit(pdf,label,w-1),fill=True)
    pdf.ln()

def thumbnail(pdf, url, x, y, cache):
    """Only fetch bounded YouTube CDN images; no redirects or arbitrary URLs."""
    if not url:
        return
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in {
            "i.ytimg.com", "i1.ytimg.com", "i2.ytimg.com", "i3.ytimg.com", "i4.ytimg.com", "i9.ytimg.com"}:
        return
    if url not in cache:
        try:
            with requests.get(url, timeout=(2, 3), stream=True, allow_redirects=False) as resp:
                if resp.status_code != 200:
                    return
                raw = bytearray()
                for chunk in resp.iter_content(8192):
                    raw.extend(chunk)
                    if len(raw) > 256_000:
                        return
            im = Image.open(io.BytesIO(raw))
            if im.width * im.height > 2_000_000:
                return
            im.thumbnail((120, 90))
            buf = io.BytesIO()
            im.convert("RGB").save(buf, format="JPEG")
            cache[url] = buf.getvalue()
        except Exception:
            cache[url] = None
    if cache.get(url):
        pdf.image(io.BytesIO(cache[url]), x=x, y=y, w=12, h=8)

def fmt_rows(pdf, df, others, short=False):
    if df.empty:
        text(pdf, "No verified videos returned for this list.")
        return
    headers = ["#", "Video / link", "Posted", "Views", "% viewed", "Engage."]
    if short:
        headers += ["Stayed", "Playlist adds", "Shares"]
        weights = [.04,.29,.10,.12,.09,.09,.09,.09,.09]
    else:
        headers += ["Subs gained"]
        weights = [.04,.41,.11,.13,.10,.10,.11]
    widths = [pdf.epw*w for w in weights]
    table_head(pdf, headers, widths)
    cache = getattr(pdf, "_diagnosis_thumbnails", {})
    pdf._diagnosis_thumbnails = cache
    for i, (_, v) in enumerate(df.iterrows(), 1):
        tag = " [also in another list]" if v["video"] in others else ""
        title = str(v.get("title", v["video"])) + tag
        processing = bool(v.get("processing", False))
        vals = [str(i), title, str(v.get("published", ""))[:10],
                "Processing" if processing else num(v.get("views")),
                NA if processing else pct(v.get("averageViewPercentage")),
                NA if processing else pct(v.get("engagement"))]
        vals += ([NA, NA if processing else num(v.get("videosAddedToPlaylists")),
                  NA if processing else num(v.get("shares"))] if short else
                 [NA if processing else num(v.get("subscribersGained"))])
        pdf.set_font("Noto", "", 7.5)
        title_width = widths[1] - (15 if v.get("thumbnail") and not short else 2)
        lines = pdf.multi_cell(title_width, 3.5, title, dry_run=True, output="LINES")
        h = max(11, len(lines)*3.5 + 2)
        if pdf.get_y() + h > 273:
            pdf.add_page()
            table_head(pdf, headers, widths)
        y = pdf.get_y()
        if i % 2 == 0:
            pdf.set_fill_color(*SKY)
            pdf.rect(pdf.l_margin,y,pdf.epw,h,"F")
        pdf.set_font("Noto", "", 7.5)
        for col,(val,w) in enumerate(zip(vals,widths)):
            x = pdf.l_margin + sum(widths[:col])
            pdf.set_xy(x,y+1)
            pdf.set_text_color(*(BURGUNDY if col==1 else (50,50,50)))
            if col==1:
                shift = 14 if v.get("thumbnail") and not short else 0
                if shift:
                    thumbnail(pdf,str(v.get("thumbnail","")),x+1,y+1,cache)
                pdf.set_xy(x+shift,y+1)
                pdf.multi_cell(w-shift-1,3.5,title,link="https://www.youtube.com/watch?v="+str(v["video"]),
                               new_x="RIGHT",new_y="TOP")
            else:
                pdf.cell(w,7,r._fit(pdf,val,w-1))
        pdf.set_xy(pdf.l_margin,y+h)
    if len(df) < 10:
        text(pdf, f"Only {len(df)} verified matching videos returned; unavailable rows are not padded.",8)


def format_section(pdf, no, kind, d, recap):
    heading(pdf,no,kind+" performance")
    short = kind=="Shorts"
    if short:
        text(pdf,"Stayed to watch: not exposed in the documented Analytics API. Playlist adds are not unique saves. Shares count sharing actions.",8)
    lists = [d.get("top",{}).get("lifetime",{}).get(kind,pd.DataFrame()),
             d.get("top",{}).get("period",{}).get(kind,pd.DataFrame()),
             d.get("recent",{}).get(kind,pd.DataFrame())]
    labels = ["Top 10 of all time", "Top 10 in this period", "Last 10 classified uploads (lifetime-to-date)"]
    for i,(label,df) in enumerate(zip(labels,lists)):
        if pdf.get_y()>228:
            pdf.add_page()
        text(pdf,label,11,True,BURGUNDY)
        ids = set().union(*(set(x.get("video",[])) for j,x in enumerate(lists) if j!=i))
        fmt_rows(pdf,df,ids,short)
        pdf.ln(2)
    if any(d.get(k+"_limited") for k in ("lifetime","period","recent")):
        text(pdf,"Search is quota-bounded. Some eligible older videos may not have been scanned.",8)
    if d.get("unclassified"):
        text(pdf,"Recent uploads still processing with no confirmed format: " +
             ", ".join(str(x.get("title",x["video"])) for x in d["unclassified"][:8]) +
             ". Excluded from both lists until YouTube returns their format.",8)
    life, period, recent = lists
    obs, acts = [], []
    if not period.empty:
        best=period.iloc[0]
        title=best.get("title",best["video"])
        obs.append(f"{title} leads the selected period with {num(best.get('views'))} views. This is a measured ranking, not proof of why it performed.")
        if value(best.get("averageViewPercentage")) is not None:
            obs.append(f"Its average percentage viewed is {pct(best['averageViewPercentage'])}; compare this with the recent uploads before changing the format.")
        acts.append(f"Over the next 30 days, test 2 follow-up {kind.lower()} uploads inspired by {title}. Keep the topic comparable. Check 7-day views and average percentage viewed against these tests; aim to improve on the recent median.")
    if not life.empty and not period.empty:
        overlap=set(life.video)&set(period.video)
        if overlap:
            evergreen=period[period.video.isin(overlap)].iloc[0]
            obs.append(f"{evergreen.get('title',evergreen['video'])} appears in both rankings, showing continued demand.")
            acts.append(f"Within 14 days, test one related upload and add a related-video or description link from {evergreen.get('title',evergreen['video'])}. Compare related traffic after 30 days.")
    if not recent.empty:
        ready=recent[~recent["processing"].fillna(True)] if "processing" in recent else recent
        if not ready.empty and "averageViewPercentage" in ready:
            measured=ready.dropna(subset=["averageViewPercentage"])
            if not measured.empty:
                low=measured.nsmallest(1,"averageViewPercentage").iloc[0]
                median=measured.averageViewPercentage.median()
                obs.append(f"Recent settled uploads have a median {pct(median)} viewed. {low.get('title',low['video'])} is lowest at {pct(low['averageViewPercentage'])}. The retention curve is needed to locate drop-off.")
                acts.append(f"For the next 3 {kind.lower()} videos, test a clear payoff in the opening and shorten the setup. Compare 7-day average percentage viewed to the {pct(median)} recent median; target a 5-point lift as an experiment.")
    if short and not period.empty and "shares" in period:
        share_best=period.nlargest(1,"shares").iloc[0]
        obs.append(f"{share_best.get('title',share_best['video'])} has {num(share_best['shares'])} sharing actions, the most among the returned Shorts.")
        acts.append(f"Within 2 weeks, test one follow-up Short to {share_best.get('title',share_best['video'])}. Include a useful takeaway worth sharing. Compare shares per 1,000 views after 7 days.")
    insight(pdf,obs or ["Insufficient classified performance data to compare videos."],
            acts or ["Reconnect and refresh once video-level analytics are available; no content recommendation is justified yet."],recap,no)


def chart(pdf, df, x, y, title, marks=None):
    if pdf.get_y() > 150:
        pdf.add_page()
    if df.empty or y not in df:
        text(pdf,"Data unavailable.")
        return
    fig, ax=plt.subplots(figsize=(9,2.8),dpi=140)
    dates=pd.to_datetime(df[x])
    ax.plot(dates,df[y],color="#771929",linewidth=1.8)
    ax.grid(axis="y",alpha=.2)
    ax.set_title(title,loc="left",fontsize=10)
    if marks:
        for i,(day,_) in enumerate(zip(dates,df[y])):
            if str(df.iloc[i][x]) in marks:
                ax.scatter(day,df.iloc[i][y],color="#3498db",s=13)
    for index in set(df.nlargest(2,y).index)|set(df.nsmallest(2,y).index):
        row=df.loc[index]
        ax.annotate(f"{str(row[x])[-5:]}: {row[y]:,.0f}",(pd.to_datetime(row[x]),row[y]),
                    xytext=(0,9),textcoords="offset points",fontsize=7,ha="center")
    fig.autofmt_xdate()
    fig.tight_layout()
    b=io.BytesIO()
    fig.savefig(b,format="png")
    plt.close(fig)
    b.seek(0)
    pdf.image(b,w=pdf.epw)
    pdf.ln(2)


def build(data,start,end,prepared_by="Ping Network",voice=None,sections=None):
    pdf=r._setup()
    pdf.alias_nb_pages()
    info=data.get("info") or {}
    title=info.get("snippet",{}).get("title","YouTube channel")
    stats=info.get("statistics",{})
    pdf.footer_text="Ping Network | "+title
    pdf.add_page()
    pdf.set_fill_color(*BURGUNDY)
    pdf.rect(0,0,pdf.w,39,"F")
    pdf.set_xy(15,8)
    text(pdf,"PING NETWORK | CHANNEL DIAGNOSIS",10,True,(255,255,255))
    pdf.set_font("Noto","B",19)
    text(pdf,r._fit(pdf,title,pdf.epw),19,True,(255,255,255))
    text(pdf,f"{start:%d %b %Y} – {end:%d %b %Y} | Prepared by {prepared_by}",8,False,(255,255,255))
    pdf.set_y(43)
    d=data.get("diagnosis") or {}
    recap=[]
    t=first(data,"totals")
    e=first(data,"engaged")
    geo=frame(data,"geo");cities=frame(data,"cities");demo=frame(data,"demo");formats=frame(data,"formats")
    engaged=ratio(e.get("engagedViews"),e.get("views"))
    eng=ratio(sum(t.get(k,0) or 0 for k in ("likes","comments","shares")),t.get("views")) if t else None
    women=demo.loc[demo.gender=="female","viewerPercentage"].sum() if not demo.empty and (demo.gender=="female").any() else None
    shorts=ratio(formats.loc[formats.iloc[:,0].astype(str).str.upper()=="SHORTS","views"].sum(),formats.views.sum()) if not formats.empty else None
    heading(pdf,1,"Channel snapshot",False)
    text(pdf,"Selected period",9,True,BURGUNDY)
    tiles(pdf,[("Views",num(t.get("views"))),("Watch hours",num(ratio(t.get("estimatedMinutesWatched"),60))),
               ("Engaged views",num(e.get("engagedViews"))),("Interactions / 100 views",pct(eng*100 if eng is not None else None)),
               ("Women (global demographics)",pct(women)),("Top reported city",str(cities.iloc[0]["city"]) if not cities.empty else NA),
               ("Views from Shorts",pct(shorts*100 if shorts is not None else None))],4)
    text(pdf,"Lifetime",9,True,BURGUNDY)
    tiles(pdf,[("Subscribers",num(stats.get("subscriberCount"))),("Total views",num(stats.get("viewCount"))),("Videos",num(stats.get("videoCount")))])
    heading(pdf,2,"Creator USP",False)
    usp=data.get("usp") or {}
    life=d.get("top",{}).get("lifetime",{})
    examples=[str(x.iloc[0].get("title",x.iloc[0]["video"])) for x in life.values() if not x.empty]
    text(pdf,usp.get("usp") or ("Lifetime leaders include " + "; ".join(examples)+". These are the strongest measured examples of the channel's established content." if examples else "Not enough classified lifetime data to establish a reliable positioning."))
    fm=frame(data.get("lifetime") or {},"formats")
    if not fm.empty:
        tiles(pdf,[(r._format_name(v.iloc[0]),num(v["views"])) for _,v in fm.iterrows()])
    for no,kind in [(3,"Long-form"),(4,"Shorts")]:
        format_section(pdf,no,kind,d,recap)
    heading(pdf,5,"Do viewers stay, and do subscribers watch?")
    lo=r.loyalty(data)
    tiles(pdf,[("Engaged views",num(e.get("engagedViews"))),("Engaged / counted views",pct(engaged*100 if engaged is not None else None)),
               ("Views from subscribers",pct(lo["sub_views"]*100) if "sub_views" in lo else NA),
               ("Watch time from subscribers",pct(lo["sub_watch"]*100) if "sub_watch" in lo else NA),
               ("Avg watch: subs / others",r._dur(lo["sub_avd"])+" / "+r._dur(lo["non_avd"]) if "sub_avd" in lo else NA)])
    obs=["Engaged-view counts and subscriber shares are different measures; neither identifies unique loyal viewers."]
    acts=[]
    if "sub_views" in lo:
        obs.append(f"Subscribers account for {lo['sub_views']:.1%} of measured views. The data does not establish whether they saw upload notifications.")
        acts.append(f"For 4 weeks, publish one Community post on every upload day. Check subscriber-view share against {lo['sub_views']:.1%}; aim for a 2-point increase as a test.")
    insight(pdf,obs,acts or ["Collect subscriber-status analytics before setting a loyalty target."],recap,5)
    heading(pdf,6,"Trends")
    daily=frame(data,"daily").copy();yearly=frame(data,"yearly")
    if not daily.empty: daily["watch_hours"]=daily.estimatedMinutesWatched/60
    for label,f,x,y in [("Daily views",daily,"day","views"),("Daily watch hours",daily,"day","watch_hours"),("Monthly watch hours",yearly,"month","watch_hours")]:
        chart(pdf,f,x,y,label,d.get("uploads") if x=="day" else None)
        if not f.empty and y in f:
            peak=f.nlargest(1,y).iloc[0]; dip=f.nsmallest(1,y).iloc[0]
            obs=[f"Highest: {peak[x]} ({num(peak[y])}). Lowest: {dip[x]} ({num(dip[y])}). These are measured outcomes, not proof of a cause."]
            for date in [str(peak[x]),str(dip[x])]:
                ev=d.get("annotations",{}).get(date,{})
                names=[v.get("title",v.get("video")) for v in ev.get("videos",[])] if x=="day" else [v.get("title",v.get("video")) for v in d.get("monthly",{}).get(date,[])]
                uploads=d.get("uploads",{}).get(date,[]) if x=="day" else []
                traffic=ev.get("traffic",[])
                obs.append(f"{date}: "+("Leading videos: "+", ".join(names)+". " if names else "")+
                           ("Uploads: "+", ".join(uploads[:4])+". " if uploads else "")+
                           ("Leading source: "+r.TRAFFIC_NAMES.get(traffic[0].get("insightTrafficSourceType"),str(traffic[0].get("insightTrafficSourceType")))+". " if traffic else "")+
                           "No causal attribution is established.")
            insight(pdf,obs,[f"Over the next 30 days, review the leading content and traffic on {peak[x]}. Test 2 comparable uploads and compare 7-day views against the recent baseline."],recap,6)
        else:
            insight(pdf,["No usable data for this trend."],["Refresh once the reporting period is available."],recap,6)
    heading(pdf,7,"Where viewers come from")
    traffic=frame(data,"traffic")
    rows=[]
    for _,v in traffic.iterrows():
        key=v["insightTrafficSourceType"]; share=ratio(v["views"],t.get("views")); sec=ratio(v.get("estimatedMinutesWatched"),v["views"])
        group=("Paid" if key=="ADVERTISING" else "Search" if key=="YT_SEARCH" else "Recommendations" if key in {"SHORTS","SUBSCRIBER","RELATED_VIDEO"} else "External" if key=="EXT_URL" else "Other")
        rows.append([group,r.TRAFFIC_NAMES.get(key,key),num(v["views"]),pct(share*100 if share is not None else None),num(ratio(v.get("estimatedMinutesWatched"),60)),r._dur(sec*60) if sec is not None else NA])
    table(pdf,["Group","Source","Views","Share","Watch hrs","Avg / view"],rows,[.15,.31,.16,.12,.13,.13])
    if rows:
        best=rows[0]
        obs=[f"{best[1]} is the leading reported source: {best[2]} views ({best[3]} of channel views). Average time per view is {best[5]}."]
        acts=[f"Over 30 days, test 3 new videos using descriptive titles and related links. Compare traffic source views and average watch time to this report; aim for a 10% lift in search or suggested views without sacrificing watch time."]
        ads=traffic[traffic.insightTrafficSourceType=="ADVERTISING"]
        if not ads.empty:
            ad=ads.iloc[0]; sec=ratio(ad.get("estimatedMinutesWatched"),ad["views"])
            if sec is not None:
                obs.append(f"Advertising accounts for {num(ad.views)} recorded views at {r._dur(sec*60)} average watch per view. Ad targeting or creative cannot be diagnosed from this alone.")
                acts.append(f"Within 7 days, review targeting and creative for the current ads. Test one controlled change; compare watch time per paid view to {r._dur(sec*60)} after the next 7 days.")
        search=traffic[traffic.insightTrafficSourceType=="YT_SEARCH"]
        if not search.empty:
            sv=search.iloc[0]
            obs.append(f"Search supplied {num(sv.views)} views. Search traffic does not prove that a specific title change will grow reach.")

    else: obs,acts=["Traffic sources unavailable."],["Refresh when source data is available."]
    insight(pdf,obs,acts,recap,7)
    heading(pdf,8,"Who is watching")
    table(pdf,["#","Country","Views","Share of total"],[[i+1,r._country(v.country),num(v.views),pct(ratio(v.views,t.get("views"))*100) if ratio(v.views,t.get("views")) is not None else NA] for i,(_,v) in enumerate(geo.head(5).iterrows())],[.06,.44,.25,.25])
    if not cities.empty:
        names=cities.city.astype(str).str.lower()
        for region,members in [("Delhi NCR",["delhi","new delhi","gurugram","gurgaon","ghaziabad","noida","faridabad"]),("Mumbai region",["mumbai","thane","navi mumbai"])]:
            part=cities[names.isin(members)&(cities.country=="IN")]
            share=ratio(part.views.sum(),cities.views.sum())
            if not part.empty:text(pdf,f"{region}: {pct(share*100)} of returned city views.",9,True)
    table(pdf,["#","City","Views","Share of total"],[[i+1,str(v.city),num(v.views),pct(ratio(v.views,t.get("views"))*100) if ratio(v.views,t.get("views")) is not None else NA] for i,(_,v) in enumerate(cities.head(10).iterrows())],[.06,.44,.25,.25])
    def demo_rows(df):
        if df.empty:return []
        p=df.pivot_table(index="ageGroup",columns="gender",values="viewerPercentage",aggfunc="sum")
        return [[r._age(age),pct(row.get("female")),pct(row.get("male")),pct(row.sum())] for age,row in p.iterrows()]
    table(pdf,["Age","Women","Men","Total"],demo_rows(demo),[.25,.25,.25,.25])
    india=frame(data,"demo_in")
    if not india.empty and not demo.empty:
        a=demo.groupby(["ageGroup","gender"]).viewerPercentage.sum(); b=india.groupby(["ageGroup","gender"]).viewerPercentage.sum()
        if (a.subtract(b).abs()>5).any():
            text(pdf,"India-only demographics (difference exceeds five percentage points)",9,True)
            table(pdf,["Age","Women","Men","Total"],demo_rows(india),[.25,.25,.25,.25])
    text(pdf,"Demographic percentages refer to reported viewer demographics, not all views. City shares use returned city rows or total views as explicitly labelled.",8)
    if not geo.empty:
        country=r._country(geo.iloc[0].country)
        obs=[f"{country} is the leading reported country. Geography alone does not establish language preference or purchasing intent."]
        acts=[f"For the next 5 uploads, test captions or titles appropriate to {country} only if comment language supports it. Compare 7-day views from that market and average watch time."]
    else:obs,acts=["Audience geographic data unavailable."],["Refresh when YouTube returns audience data."]
    insight(pdf,obs,acts,recap,8)
    # Preserve the existing optional comment analysis without duplicating its performance table.
    dec=data.get("recent_decode") or {}
    if dec:
        heading(pdf,8,"Recent uploads: viewer feedback")
        recent=frame(data,"recent")
        names=dict(zip(recent.get("video",[]),recent.get("title",[])))
        for v in dec.get("videos",[]):
            text(pdf,names.get(v.get("video"),str(v.get("video",""))),9,True)
            text(pdf,v.get("summary",""))
            for k in ("themes","questions"):
                if v.get(k):text(pdf,k.title()+": "+"; ".join(map(str,v[k])))
        for item in dec.get("takeaways",[]):text(pdf,"• "+str(item))
    if voice:
        if "summary" in voice:r._voice(pdf,voice,pitch=False)
        else:
            for label,v in voice.items(): r._voice(pdf,v,label,pitch=False)
    heading(pdf,9,"Key takeaways")
    text(pdf,"What’s working",11,True,BURGUNDY)
    for no,obs,acts in [x for x in recap if x[0] in (3,4,7)][:3]:
        if obs:text(pdf,f"Section {no}: {obs[0]}")
    text(pdf,"What needs attention",11,True,BURGUNDY)
    for no,obs,acts in [x for x in recap if x[0] in (5,6,8)][:3]:
        if obs:text(pdf,f"Section {no}: {obs[-1]}")
    text(pdf,"Your next 5 actions",11,True,BURGUNDY)
    # Prefer format, loyalty, traffic and audience actions in that order; no invented score.
    ranked=sorted(recap,key=lambda x: [3,4,5,7,8,6].index(x[0]) if x[0] in [3,4,5,7,8,6] else 9)
    for i,(no,acts) in enumerate([(no,acts) for no,_,acts in ranked if acts][:5],1):
        text(pdf,f"{i}. {acts[0]} (Section {no})")
    text(pdf,"Priority order is a suggested starting point, not a forecast of impact.",8)
    if d.get("errors"):
        text(pdf,"Unavailable data: "+", ".join(sorted(d["errors"])),8)
    text(pdf,"Source: YouTube Analytics / Data APIs. N/A means unavailable, not zero. Ping calculations and recommendations are not official YouTube metrics or promises of results.",8)
    if pdf.get_y()>218:pdf.add_page()
    heading(pdf,10,"Talk to an expert",False)
    text(pdf,"Ready to turn this report into a growth plan?",13,True,BURGUNDY)
    text(pdf,"Ping Network’s channel strategy team can help you prioritize the actions and build a 90-day plan. This is a paid consultation.")
    url="mailto:contact@pingnetwork.in?"+urlencode({"subject":"Channel review call: "+title,"body":f"Channel: {title}\nReport period: {start} to {end}\nI would like to discuss a paid channel review."})
    pdf.set_fill_color(*RED);pdf.set_text_color(255,255,255);pdf.set_font("Noto","B",10)
    pdf.cell(70,10,"Book a channel review call",fill=True,link=url,new_x="LMARGIN",new_y="NEXT")
    text(pdf,"contact@pingnetwork.in | +91 022 6637 0274 | mcn.pingnetwork.in",8)
    return bytes(pdf.output())
