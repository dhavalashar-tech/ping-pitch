"""Offline smoke and regression tests for diagnosis-only changes."""
import datetime as dt
import unittest
from unittest.mock import patch
import pandas as pd
import diagnosis_data as dd
import diagnosis_report as dr
import report

START=dt.date(2026,11,17);END=dt.date(2026,12,14)

def videos(kind,n=10):
    return pd.DataFrame([dict(video=f"abc{i:08d}",creatorContentType=kind,views=1000-i*10,
        engagedViews=800,estimatedMinutesWatched=300,averageViewPercentage=52-i,
        likes=10,comments=2,shares=3,subscribersGained=2,videosAddedToPlaylists=5)
        for i in range(n)])

def demo_fixture():
    lf=dd.classify(videos("VIDEO_ON_DEMAND"))
    sh=dd.classify(videos("SHORTS"))
    for df, label in [(lf,"Long"),(sh,"Short")]:
        df["title"]=[f"{label} video {i} with a longer descriptive name" for i in range(10)]
        df["published"]="2026-10-01"
        df["thumbnail"]=""
        df["processing"]=False
    return dict(info={"id":"UC-example","snippet":{"title":"Sample Channel"},"statistics":{"subscriberCount":"12345","viewCount":"7654321","videoCount":"321"}},
       totals=pd.DataFrame([{"views":100000,"estimatedMinutesWatched":12345,"likes":9000,"comments":200,"shares":1000,"averageViewDuration":13,"subscribersGained":100,"subscribersLost":30}]),
       engaged=pd.DataFrame([{"engagedViews":45000,"views":100000}]),
       subs_split=pd.DataFrame([{"subscribedStatus":"SUBSCRIBED","views":2000,"estimatedMinutesWatched":500,"averageViewDuration":62},{"subscribedStatus":"UNSUBSCRIBED","views":98000,"estimatedMinutesWatched":4500,"averageViewDuration":47}]),
       formats=pd.DataFrame([{"creatorContentType":"SHORTS","views":80000,"estimatedMinutesWatched":200000},{"creatorContentType":"VIDEO_ON_DEMAND","views":20000,"estimatedMinutesWatched":86980}]),
       lifetime={"formats":pd.DataFrame([{"creatorContentType":"SHORTS","views":3456789},{"creatorContentType":"VIDEO_ON_DEMAND","views":4567890}])},
       daily=pd.DataFrame([{"day":d.strftime("%Y-%m-%d"),"views":1000+i*100,"estimatedMinutesWatched":300+i*20,"subscribersGained":3,"subscribersLost":1} for i,d in enumerate(pd.date_range(START,END))]),
       yearly=pd.DataFrame([{"month":f"2026-{i:02d}","watch_hours":1000+i*100,"views":10000+i*100} for i in range(1,12)]),
       traffic=pd.DataFrame([{"insightTrafficSourceType":"ADVERTISING","views":55000,"estimatedMinutesWatched":4321},{"insightTrafficSourceType":"YT_SEARCH","views":25000,"estimatedMinutesWatched":2345}]),
       geo=pd.DataFrame([{"country":"IN","views":70000,"estimatedMinutesWatched":200000}]),
       cities=pd.DataFrame([{"country":"IN","city":"Delhi","views":10000,"estimatedMinutesWatched":2000}]),
       demo=pd.DataFrame([{"ageGroup":"age25-34","gender":"female","viewerPercentage":65},{"ageGroup":"age25-34","gender":"male","viewerPercentage":35}]),
       diagnosis={"top":{"lifetime":{"Long-form":lf,"Shorts":sh},"period":{"Long-form":lf,"Shorts":sh}},"recent":{"Long-form":lf,"Shorts":sh}})
class TestDiagnosis(unittest.TestCase):
    def test_content_type_not_duration(self):
        raw=pd.concat([videos("VIDEO_ON_DEMAND",2),videos("SHORTS",2),videos("LIVE_STREAM",2),videos("UNSPECIFIED",2)])
        out=dd.classify(raw)
        self.assertEqual(set(out.kind),{"Long-form","Shorts"})
        self.assertEqual(len(out),4)
    def test_ratio_missing_not_zero(self):
        self.assertIsNone(dr.ratio(4,0))
        self.assertEqual(dr.num(float("nan")),"N/A")
    def test_top_explicit_channel(self):
        raw=pd.concat([videos("VIDEO_ON_DEMAND"),videos("SHORTS").assign(video=lambda f:"s"+f.video)])
        with patch.object(dd.yd,"run_report",return_value=raw) as q,patch.object(dd.yd,"video_details",return_value={}):
            out, limited=dd.top_by_format(None,"UC-example","2020-01-01","2026-12-14")
        self.assertEqual(q.call_args.kwargs["channel_id"],"UC-example")
        self.assertEqual(len(out["Long-form"]),10)
        self.assertEqual(len(out["Shorts"]),10)
        self.assertFalse(limited)
    def test_render_empty(self):
        self.assertTrue(dr.build({},START,END).startswith(b"%PDF"))
    def test_render_full(self):
        self.assertTrue(dr.build(demo_fixture(),START,END).startswith(b"%PDF"))
    def test_brand_pitch_still_renders(self):
        self.assertTrue(report.build_pdf({},START,END,mode="pitch",sections=[]).startswith(b"%PDF"))
if __name__=="__main__": unittest.main()
