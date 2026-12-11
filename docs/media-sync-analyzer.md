# Media Synchronization Analyzer

## Purpose and scope

`tools/media_sync_analyzer.py` inspects an actual video container with `ffprobe`, extracts its first audio stream to mono 16-bit PCM with `ffmpeg`, and measures sustained waveform onset around reviewer-authored visual event timestamps.

It computes:

```text
measured_offset_seconds = detected_audio_onset_seconds - visual_event_time_seconds
```

Positive means audio follows the visual event; negative means audio leads it.

## Inputs

Create a marker JSON conforming to `contracts/sync-marker-set.schema.json`. Each marker must identify a visual event and audio cue and provide:
- frame-reviewed visual event timestamp in seconds;
- expected offset and tolerance in milliseconds;
- RMS threshold in dBFS;
- minimum sustained threshold duration;
- pre-event and post-event search windows.

The visual timestamp is a human review annotation. The tool does not infer visual event timing from frames. The default mode measures the first audio stream embedded in the video. For M06 deliveries with a separate final audio mix, pass `--audio`, `--audio-asset-id`, and `--audio-offset-seconds`. The offset is explicitly defined as the position of extracted external-audio time zero on the video's timeline; it must not be inferred by subtracting independent containers' stream start timestamps. External-audio mode supports a video-only file and records the audio asset ID and SHA-256 in the report. When an M05 cue sheet is supplied with `--audio-cue-sheet`, the analyzer validates project identity, unique cue IDs, and cue-to-visual-event identity. If a cue contains synchronization values, it also compares the declared expected offset and tolerance against each M06 marker. Those values are converted from their declared measurement unit (or the cue timebase when no measurement unit is specified) into seconds/milliseconds before comparison. Frame-based values require an explicit frame rate. The separate M05 sync reference set is the authoritative source for audiovisual offset/tolerance validation; the audio cue sheet's synchronization object is optional. The authoritative M05 `sync_reference_set` can also be supplied with `--sync-reference-set`; it binds each marker's event/cue pair and expected offset/tolerance to the planned audiovisual relationship. Its report field is independent of the optional audio cue sheet check. Any supplied M05 artifact is schema-validated before media probing; omitted artifacts are explicitly marked `NOT_PROVIDED`.
The detector also checks a short pre-window guard interval and refuses to localize an onset when the configured threshold was already sustained before the search window. This prevents continuous background audio from being mistaken for a new event exactly at the window boundary.

## Run

```bash
python -m tools.validate_artifact --schema sync_marker_set --input examples/sync-marker-set.example.json
python -m tools.media_sync_analyzer \
  --video path/to/rendered-video.mp4 \
  --audio path/to/final-audio-mix.wav \
  --audio-asset-id final-audio-mix-v1 \
  --audio-offset-seconds 0.0 \
  --markers path/to/reviewed-sync-markers.json \
  --audio-cue-sheet path/to/m05-audio-cue-sheet.json \
  --sync-reference-set path/to/m05-sync-reference-set.json \
  --output path/to/media-sync-report.json \
  --edit-sync-output path/to/m06-edit-sync-report.json
python -m tools.validate_artifact --schema media_sync_report --input path/to/media-sync-report.json
```

The optional `--edit-sync-output` emits a second, schema-validated M06 edit-sync report. It requires a separately identified final audio asset and the authoritative M05 sync reference set. The emitted report binds each measured event/cue pair to its M05 reference and includes evidence references to the detailed media report, reviewed marker set, and reference set. All measured event timestamps and offsets are stored in seconds; each result's `measurement_unit` preserves the M05 unit for interpreting its expected offset and tolerance. A missing onset is represented as `BLOCKED`, not as a fabricated timestamp. Existing reports are not overwritten unless `--overwrite` is supplied. The report includes container/stream metadata, ffmpeg/ffprobe version strings, detector parameters, event-level measured offsets, tolerance deviations, and limitations. It also records each selected stream's time base, stream start PTS/time, first-packet PTS and DTS (both raw ticks and seconds), first-packet duration, stream duration, and derived audio-minus-video start and duration deltas. PTS is presentation order; DTS is decode order and may be negative for B-frame media. Missing packet time strings are reconstructed from integer ticks and the stream time base; missing stream duration seconds fall back to duration ticks. The analyzer selects the first video stream and first audio stream from the chosen audio source (v:0 and a:0); it does not mix or automatically choose among alternate audio tracks. In embedded mode, FFmpeg extraction rebases the selected audio stream to WAV time zero, and the analyzer maps detections to video time using the audio-minus-video stream start offset; missing stream start evidence fails closed. In external-audio mode, independently encoded container timestamps are not assumed to share an epoch: the explicit `--audio-offset-seconds` value maps extracted audio time zero to the video timeline.

## Interpretation

- `PASS`: every marker's measured audio onset is within its declared tolerance.
- `FAIL`: one or more audio events were not detected or exceeded tolerance.
- `ERROR` / exit 2: invalid input, unsupported media, missing tools, or processing failure.

This is an audio-onset timing measurement against reviewer timestamps. It does not identify whether a detected onset belongs to the named cue: unrelated sounds inside the search window can cross the same RMS threshold. It does not perform speech recognition, phoneme alignment, automated visual event detection, or full lip-sync verification. A PASS must not be generalized to overall audiovisual quality.
