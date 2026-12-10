# M06 MP4 export evidence builder

## Purpose

`tools.m06_export_evidence` creates the two machine-readable M06 handoff payloads required by the `edited_video` and `export_manifest` artifact contracts. It inspects the actual MP4 bytes; it does not render, re-encode, edit, or publish video.

## Command

Run from the repository root:

```bash
python -m tools.m06_export_evidence \
  --video runs/project-1/rendered/final.mp4 \
  --workspace-root runs/project-1 \
  --project-id project-1 \
  --video-asset-id final-cut-v1 \
  --edited-video-artifact-id artifact-edited-video-final \
  --edited-video-output runs/project-1/evidence/edited-video.json \
  --export-manifest-output runs/project-1/evidence/export-manifest.json
```

The video must be a regular MP4 file located inside the declared workspace. The builder rejects symlink traversal, empty/unprobeable files, non-positive duration/dimensions/frame rate, and output paths that already exist. It runs FFprobe through the repository's media probe helper and computes SHA-256 before and after probing; a changed file blocks evidence generation.

Both payloads bind the same project ID, video asset ID, filename, byte size, and SHA-256. The `edited_video` payload records the workspace-relative video path. The `export_manifest` records the exact `edited_video` artifact ID plus measured container, video/audio codec, dimensions, frame rate, and duration. A missing audio stream is represented as `audio_codec: "none"`; this is metadata, not an audio-quality PASS.

## Acceptance boundary

- The tool generates evidence payloads only; it does not submit a module envelope or claim that M06 has passed.
- The M06 executor remains authoritative: it independently resolves the workspace path, validates both schemas and artifact identity, and recomputes file size and SHA-256.
- FFprobe metadata does not prove visual quality, continuity, audio quality, or editorial correctness.
- The builder does not create an edit timeline, shot-level archive, source-to-derivative lineage, sync report, or human review.
- Use `tools.media_archive` separately to preserve original source media and derivative lineage before final M06 handoff where that provenance is required.
