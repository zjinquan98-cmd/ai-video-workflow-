# Objective Technical Media QC

## Checks

`tools/media_qc_analyzer.py` uses ffprobe and FFmpeg filters on the actual rendered video/audio streams to identify:

- Black intervals using `blackdetect`.
- Frozen-frame intervals using `freezedetect`.
- Silence intervals using `silencedetect`.
- Mean volume and sample peak using `volumedetect`.

## Run

```bash
python -m tools.media_qc_analyzer \\
  --video path/to/rendered-video.mp4 \\
  --output path/to/media-technical-qc-report.json
python -m tools.validate_artifact --schema media_technical_qc_report --input path/to/media-technical-qc-report.json
```

Thresholds are configurable with `--black-min-seconds`, `--freeze-min-seconds`, `--silence-min-seconds`, and `--silence-threshold-db`. The report records its parameters and detected intervals.

## Interpretation

No detections yields `PASS` for this narrow technical scan. Any black/freeze/silence detection yields `REVIEW_REQUIRED`; these intervals may be intentional, so the tool does not automatically call them defects. Sample peak is not true peak, integrated loudness, or standards compliance. The scan does not assess character identity, props, narrative, camera continuity, speech intelligibility, or lip synchronization.
