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

## Versioned source and derivative assets

A single shot can have multiple media files without overwriting or confusing the original. `tools.media_archive` now accepts:
- `--asset-id` (default `source`): unique identifier within the shot.
- `--asset-role source|derivative|render`.
- `--parent-asset-id`: required for a derivative; the parent must already be archived for the same project and shot.

The default `source` keeps the established archive path `<archive>/<project>/<shot>/source.mp4`, preserving existing release-gate integration. Additional assets are stored under `<archive>/<project>/<shot>/assets/<asset-id>/` with their own `source.<ext>`, `media-manifest.json`, and (when created by the task worker) `shot-acceptance.json`.

Before accepting a derivative, the archiver reads the parent's manifest, verifies project/shot/asset identity, recomputes the parent's SHA-256 from the archived bytes, and requires it to match the parent manifest. The derivative manifest records both `parent_asset_id` and the verified `parent_asset_sha256`; its own file gets an independent SHA-256. The manifest conforms to `contracts/media-archive-manifest.schema.json`.

Example: archive a 10-second Muse original as the default source, then archive a separately edited 5-second cut as a derivative:

```bash
python -m tools.media_archive --video muse-original-10s.mp4 --archive-root project-archive \
  --project-id project-1 --shot-id shot-01 --platform muse

python -m tools.media_archive --video edited-cut-5s.mp4 --archive-root project-archive \
  --project-id project-1 --shot-id shot-01 --platform muse \
  --asset-id cut-5s --asset-role derivative --parent-asset-id source
```

These records establish byte identity and declared lineage, not that the edit actually contains the intended five seconds. Duration and frame-accurate trim boundaries still require measured media metadata and timeline/frame review. Archiving does not infer or fabricate timestamps.

## Explicit asset versions and timeline source verification

Archive manifests now include an explicit `asset_version` (default `1`, override with `--asset-version`). This is distinct from the stable `asset_id`; M06 clips must reference both. For example:

```bash
python -m tools.media_archive --video generated.mp4 --archive-root runs/archive \
  --project-id project-1 --shot-id shot-01 --platform muse \
  --asset-id source --asset-version 1 --asset-role source
```

Run `python -m tools.timeline_asset_provenance --timeline edit-timeline.json --archive-root runs/archive --output provenance.json` to verify all video clip references. The checker matches project, shot, asset ID, and version; verifies archived file size and SHA-256; probes the actual file duration; and checks the source trim interval against measured duration and timeline clip length. The current timeline contract does not declare speed changes, so non-1x source-to-timeline duration mappings are blocked rather than silently accepted.

Older archive manifests created before `asset_version` became required must be re-archived or migrated with a reviewed version value before they can be used for this provenance check. Do not infer a version from a filename.
## Final render receipt and release-time revalidation

Use `tools.render_provenance` after export to create a receipt bound to the final MP4, the exact M06 timeline file, and the current hash-verified source assets. The receipt carries the full timeline snapshot (video/audio tracks, transition declarations, cue references and delivery settings), final file hash/size/measured duration, renderer name/version, and per-clip source asset hashes. The final measured duration must agree with the timeline's final video endpoint within 50 ms.

The M07 release gate rechecks the receipt against the current final MP4, timeline and source archive. Replacing the MP4, editing the timeline, changing a referenced source asset, or changing the measured duration invalidates the receipt.

This is a post-render operator attestation, not independent proof of render causality. It cannot prove that a particular editor consumed the declared timeline or that output pixels/audio implement each clip, transition or cue. Renderer-native signed logs and decoded frame/audio comparison would be needed for that stronger claim.

## Post-render receipt and delivery conformance

Before a final render can receive a release-grade receipt, the M06 timeline must declare its expected output profile:

```json
{
  "delivery": {
    "container": "mp4",
    "video_codec": "h264",
    "resolution": "1280x720",
    "frame_rate_fps": 24,
    "audio_codec": "aac",
    "audio_sample_rate_hz": 48000,
    "channel_count": 2
  }
}
```

After export, run:

```bash
python -m tools.render_provenance \
  --video final.mp4 --timeline edit-timeline.json --archive-root runs/archive \
  --renderer "Editor or renderer name" --renderer-version "version" \
  --output render-provenance-receipt.json
```

The tool probes the actual MP4 with ffprobe and compares container, video codec, dimensions, average frame rate, and every optional audio property declared in the timeline. It also binds final bytes, timeline bytes, and all current source clip hashes/trim intervals. Missing required delivery declarations or any mismatch blocks receipt creation. At M07 release, pass `--render-receipt render-provenance-receipt.json`; the gate repeats the hash and metadata checks.

This is post-render operator-recorded evidence. Renderer identity is not cryptographically authenticated, and the receipt does not prove the renderer actually followed every edit decision or that transitions/audio content are semantically correct. Visual review and A/V event checks remain separate requirements.

The approved M06 timeline must include a `delivery` profile declaring at least container, video codec, resolution, and frame rate. The receipt probes the final MP4 and checks these fields against actual ffprobe metadata; optional declared audio codec, sample rate, and channel count are also enforced. Missing or mismatched delivery specifications block receipt creation.
## Paired source/render frame evidence

For each M06 video clip, `tools.source_render_frame_compare` extracts source and final-output frames at 5%, 50%, and 95% of the respective clip intervals. It produces a hash-bound JSON manifest and a side-by-side HTML review artifact. M07 can deterministically regenerate the pairs at release time and rejects changed frame bytes, changed HTML, altered timeline/video hashes, or source-asset drift. Reproducibility is evidence integrity, not a visual-quality verdict; a human reviewer must still judge the actual paired images.
