# Objective Technical Media QC

## Checks

`tools/media_qc_analyzer.py` uses ffprobe and FFmpeg filters on the actual rendered video/audio streams to identify:

- Black intervals using `blackdetect`.
- Frozen-frame intervals using `freezedetect`.
- Silence intervals using `silencedetect`.
- Mean volume and sample peak using `volumedetect` when an audio stream exists.
- Stream metadata includes nominal/average frame rate, decoded frame count when reported by ffprobe, pixel format, profile, codec, dimensions, duration, and audio stream details.
- Full decode is exercised by FFmpeg while applying the diagnostic filters.

## Run

```bash
python -m tools.media_qc_analyzer \\
  --video path/to/rendered-video.mp4 \\
  --output path/to/media-technical-qc-report.json
python -m tools.validate_artifact --schema media_technical_qc_report --input path/to/media-technical-qc-report.json
```

Thresholds are configurable with `--black-min-seconds`, `--freeze-min-seconds`, `--silence-min-seconds`, and `--silence-threshold-db`. The report records its parameters and detected intervals. Inputs without an audio stream are accepted for video-only technical scans; audio/silence checks are not applicable and are not run.

## Per-shot request-to-media metadata acceptance

After a provider download or a user-supplied Muse/LibTV file is archived, `tools/video_task_worker.py` writes `shot-acceptance.json` beside the media manifest. The report is validated by the dedicated `shot_media_acceptance` logic and described by `contracts/shot-media-acceptance.schema.json`.

The check compares only facts that can be read from ffprobe metadata:
- Requested aspect ratio: PASS when the relative ratio deviation is at most 2%; otherwise REVIEW_REQUIRED.
- Requested resolution: checks the observed frame height against the requested 480p/720p/1080p/4k minimum.
- Requested audio: if `generate_audio=true`, a missing audio stream is REVIEW_REQUIRED.
- Requested duration: records the measured duration and delta as INFO; it is not automatically rejected because generation systems may return approximate durations.

The queue's SUCCEEDED state means the actual video was probed, archived, and hash-addressed. It does not mean the metadata acceptance report passed: a shot can be SUCCEEDED (archived) while its separate acceptance status is REVIEW_REQUIRED. This report does not judge visual fidelity, story, character identity, wardrobe, props, spatial continuity, camera execution, speech quality, or lip sync; those remain visual/editorial review gates.

## Interpretation

No detections yields `PASS` for this narrow technical scan. Any black/freeze/silence detection yields `REVIEW_REQUIRED`; these intervals may be intentional, so the tool does not automatically call them defects. If there is no audio stream, audio checks are not applicable. Sample peak is not true peak, integrated loudness, or standards compliance. The scan does not assess character identity, props, narrative, camera continuity, speech intelligibility, or lip synchronization.
