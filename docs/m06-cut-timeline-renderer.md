# M06 FFmpeg Timeline Renderer

`tools.render_timeline` renders a deliberately constrained subset of the M06 edit timeline. It is a real FFmpeg render path, not a simulated export or a provider-generated video.

## Supported scope

- Exactly one contiguous video track beginning at timeline zero.
- Sequential video and audio clips joined by hard cuts; no gaps, overlaps, dissolves, wipes, or other transitions.
- Local video/audio assets resolved beneath an explicit asset root and verified against SHA-256 values in the render asset map.
- Source asset IDs and versions must match the timeline; source in/out points must fit the selected stream duration. An explicitly supplied video continuity status must be PASS.
- Simple unity-gain audio overlays, positioned on the output sample grid. Multiple audio clips are mixed without per-stem gain, pan, automation, crossfades, bus processing, or loudness normalization.
- MP4 output using H.264 video and AAC audio, with even-pixel resolution, explicit frame rate, sample rate, and mono/stereo channel count.

Unsupported editing features fail closed. This renderer does not interpret advanced EDL transitions, speed changes, nested sequences, multi-camera tracks, effects, color grades, keyframes, or full audio-mix specifications.

## Inputs

- An `edit_timeline` JSON artifact with a delivery profile.
- A `render_asset_map` JSON artifact mapping source asset IDs and versions to safe relative file paths and SHA-256 digests.
- An asset root directory containing the mapped media.

All source paths are resolved under the asset root. Absolute paths, parent traversal, missing files, hash mismatches, missing required streams, invalid source ranges, and output destinations that collide with source or other output files are rejected.

## Run

```bash
python -m tools.render_timeline \
  --timeline path/to/edit-timeline.json \
  --asset-map path/to/render-asset-map.json \
  --asset-root path/to/source-assets \
  --output path/to/final.mp4 \
  --manifest-out path/to/export-manifest.json \
  --evidence-out path/to/render-evidence.json
```

The renderer invokes FFmpeg and then probes the resulting MP4 with FFprobe. A PASS manifest records the measured codec, dimensions, frame rate, duration, frame count, audio sample rate, channel layout, file size, and SHA-256. The evidence file records the FFmpeg command, source asset identities, timeline and asset-map hashes, output probe, and output hash.

## Acceptance and limitations

A PASS means the requested constrained render completed and its measured output metadata matched the requested profile. It does not establish creative quality, visual continuity, semantic correctness, speech intelligibility, or lip-sync accuracy. Those remain separate review and measurement gates.

The integration suite generates synthetic source video/audio with FFmpeg, executes a real render, validates the export manifest, checks sample-grid audio placement, and verifies fail-closed behavior for source-range overflow, hash substitution, and destination collisions. These synthetic tests do not certify output from a live generative provider.
