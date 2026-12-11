# Clip Prefix Similarity Review

## Purpose

Compare the aligned opening portions of two candidate clips before editing or concatenating variants of the same shot. This is useful when multiple generations may share an opening, when a shorter render and a longer render may be alternate versions, or when an edit list may accidentally repeat an opening segment.

## Run

```bash
python -m tools.clip_prefix_similarity \
  --clip-a path/to/short-candidate.mp4 \
  --clip-b path/to/long-candidate.mp4 \
  --output path/to/clip-prefix-similarity-report.json \
  --threshold 0.99 \
  --sample-fps 6
```

The default comparison window is the shorter clip's full duration. You can limit it with `--window-seconds`. Both videos are normalized to 320×180 and sampled at the configured frame rate before FFmpeg SSIM comparison. The report includes source SHA-256 hashes, input metadata, frame count, mean/min/max SSIM, threshold, and a recommendation.

## Result handling

- Exit 0 / `PASS`: no high-similarity aligned prefix was detected at the configured threshold and sample rate.
- Exit 1 / `REVIEW_REQUIRED`: the clips have a highly similar aligned opening. Inspect both clips and the proposed edit timeline before using both.
- Exit 2 / `ERROR`: inputs, FFmpeg/FFprobe, or report validation failed.

A `REVIEW_REQUIRED` result is advisory. It does not decide which clip to keep, delete, trim, or place first. Record that decision in the EDL and preserve the chosen source asset's version and hash.

## Scope and limitations

This analyzer compares only frames at matching timestamps from the beginning of each clip. It does not detect:
- An overlap that begins at different time offsets.
- Repeated content later in either clip.
- Semantic duplicates with different framing, color, or timing.
- Audio-only duplication.
- Whether repeated footage is intentional or a creative defect.

A PASS therefore means only that this specific aligned-prefix comparison did not cross the configured threshold. It is not a complete duplicate-media audit or a visual-quality PASS.

## Real-media interpretation example

When two clips have highly similar opening frames, a longer clip may already contain the shorter clip's opening. Appending both without review can repeat the same action. Always compare the actual edit order and inspect the boundary; do not infer that a shorter file is automatically the continuation of a longer file.
