# Audio-Visual Event Synchronization Runbook

## Scope

`tools/media_sync_analyzer.py` measures the onset of a configured audio event against a visual event timestamp supplied by a human reviewer.

This is a narrow event-onset measurement. It is **not** speech recognition, phoneme alignment, semantic event matching, automated lip-sync analysis, or proof that dialogue matches mouth movement. Do not describe its result as a full audiovisual synchronization pass.

The analyzer is local and uses FFmpeg to extract mono PCM audio. It does not call a model provider or transmit media.

## Correct order of operations

1. Run `tools.media_acceptance_pipeline.py` to create technical QC and hash-addressed frame evidence.
2. Open the offline `human-review-workspace.html` and inspect the actual sampled frames.
3. Identify a visual event whose timestamp can be judged from the frames or a more precise local playback inspection. Record the timestamp and the evidence/reviewer note yourself.
4. Identify the corresponding audio cue in the same rendered file. Set the expected audio-to-visual offset and an appropriate tolerance based on the event and frame rate.
5. Run the sync analyzer and retain its JSON report with the original video, frame evidence, and reviewer-authored marker file.

Do not infer visual event timestamps from audio. Do not invent a marker merely to obtain a PASS. If no reliable visual timestamp or corresponding audio cue exists, do not run that marker; record the limitation for human review.

## Marker file

Create a JSON file that conforms to `contracts/sync-marker-set.schema.json`.

Illustrative example only — replace every ID, timestamp, offset, threshold, tolerance, and note with values measured or decided for the actual clip:

```json
{
  "project_id": "replace-with-project-id",
  "video_asset_id": "replace-with-rendered-video-id",
  "markers": [
    {
      "event_id": "event-001",
      "cue_id": "door-impact-001",
      "visual_event_time_seconds": 2.4,
      "expected_offset_seconds": 0.0,
      "tolerance_ms": 80,
      "threshold_dbfs": -35.0,
      "min_duration_ms": 30,
      "search_before_ms": 250,
      "search_after_ms": 500,
      "review_note": "Example only: reviewer identifies the visible door-contact frame and matching impact cue."
    }
  ]
}
```

Field semantics:

- `visual_event_time_seconds`: reviewer-authored time of the visible event, in seconds from the start of the rendered file.
- `expected_offset_seconds`: expected value of `audio_onset_seconds - visual_event_time_seconds`. Use `0.0` only when the audio onset is expected to coincide with the visible event.
- `tolerance_ms`: allowed absolute deviation from the expected offset.
- `threshold_dbfs`: RMS threshold for detecting the audio onset. Calibrate it to the cue and background noise; a threshold that is too low may detect ambience, while one that is too high may miss a quiet cue.
- `min_duration_ms`: minimum sustained threshold-crossing duration.
- `search_before_ms` / `search_after_ms`: search window around the visual timestamp. Keep it narrow enough to avoid matching a neighboring sound.

For an audio cue intentionally preceding or following the visual event, encode that known relationship in `expected_offset_seconds`; do not widen the tolerance to conceal an unexplained mismatch.

## Run

```bash
python -m tools.media_sync_analyzer \
  --video path/to/rendered.mp4 \
  --markers path/to/sync-markers.json \
  --output path/to/media-sync-report.json
python -m tools.validate_artifact \
  --schema media_sync_report \
  --input path/to/media-sync-report.json
```

The analyzer exits with code 0 when all supplied markers pass, code 1 when one or more measured markers fail, and code 2 for invalid input or an execution error. Preserve the report regardless of outcome.

## Interpretation and limitations

- `PASS` means only that every supplied audio onset fell within its configured offset tolerance.
- `FAIL` means at least one supplied marker was not detected in its search window or exceeded its configured tolerance. Inspect the waveform, marker timestamp, threshold, search window, and source edit before deciding what to change.
- The visual timestamp is supplied by a reviewer; the tool does not inspect pixels to locate the event.
- RMS threshold detection can be affected by background sound, music, compression, transient shape, and threshold selection.
- This does not evaluate dialogue content, phoneme-to-viseme alignment, mouth motion, speech intelligibility, or whether a sound semantically matches the visible action.
- A clip with no reliable measurable event remains `NOT RUN`; do not convert missing evidence into a pass.
- Keep this report separate from the main media-preparation status. A prepared review package is not a release approval, and a sync report alone is not a release decision.
