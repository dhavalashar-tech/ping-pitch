# Revised Channel Diagnosis report (review branch)

This branch implements the ten-section diagnosis architecture requested in the Dec 21 developer brief, independently of Brand Pitch. Run `python -m unittest -v test_diagnosis` (install requirements first). Tests use synthetic data, not actual channel credentials.

## Implementation
- New `diagnosis_data.py`: explicitly scoped Analytics queries, content-type classification, separate lifetime/period/recent lists, bounded pagination, upload markers, peak-day traffic and top videos.
- New `diagnosis_report.py`: burgundy/sky-blue snapshot, USP, separate format analysis, loyalty, trends, traffic quality, geography, takeaways and paid consultation link. Long-form video rows use linked titles and optional YouTube CDN thumbnails. Brand Pitch keeps its existing report renderer.
- Diagnosis is generated on demand. Existing optional USP, Audience Voice and recent comments analysis is reused when selected. Numerical observations and experimental action targets are programmatic, not fabricated AI claims.

## API / design limitations to validate in staging
- Studio's stayed-to-watch rate isn't listed as a public Analytics API metric. Show N/A, not engagedViews/views. Playlist additions are labelled separately rather than called unique saves.
- Video types require confirmed creatorContentType; old or still-processing uploads may be unavailable or unclassified. Never infer from duration. Pagination is bounded to 1,000 ranking rows and 250 recent uploads per query workflow; disclose incomplete lists. Older analytics availability can also limit rankings.
- New metrics/query combinations must be exercised on real authorized test channels. No live OAuth/API credentials or private creator data were used in these tests.
- PDF is static, so graph upload markers and captions replace hover interactions. Thumbnail fetching is best-effort and bounded; no external image is required for the report to render.
- The core diagnosis structure is fixed; optional AI comment sections are retained before the final recap. The recap reuses observed section evidence and suggested tasks; it is not an empirically ranked growth prediction. The report does not assume that ads, seasons, or uploads caused spikes without matching evidence.
- Existing security audit remediation remains separate. Main and deployment should not be changed until review and staging validation.
