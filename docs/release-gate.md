# M07 Evidence-aggregated Release Gate

## Required evidence

The release gate requires:

1. M04 complete structured continuity sequence.
2. M07 frame evidence manifest extracted from the target video.
3. Original reviewer-authored visual review input and its validated report, independently reconciled against the exact frame manifest and on-disk frame hashes.
4. M07 media sync report measured from the target video's audio track.
5. M07 technical QC report from the same target video.
6. For Kling-generated media, pass the M04 Kling acceptance bundle together with the original provider task result and download report; the gate checks provider task/output binding, exact video bytes, container identity, QC/frame-manifest hashes, and provider/download/FFprobe duration agreement.

## Run

```bash
python -m tools.release_gate \
  --video path/to/rendered-video.mp4 \
  --continuity-sequence path/to/cross-shot-continuity-sequence.json \
  --frame-manifest path/to/frame-evidence/frame-evidence-manifest.json \
  --visual-review-report path/to/visual-review-report.json \
  --visual-review-input path/to/visual-review-input.json \
  --media-sync-report path/to/media-sync-report.json \
  --technical-qc-report path/to/media-technical-qc-report.json \
  --kling-acceptance-bundle path/to/kling-acceptance/acceptance-bundle.json \
  --kling-task-result path/to/kling-task-result.json \
  --kling-download-report path/to/kling-download-report.json \
  --output path/to/release-gate-report.json
python -m tools.validate_artifact --schema release_gate_report --input path/to/release-gate-report.json
```

## Gate checks

- Source media identity: computes the current video SHA-256 and compares it with frame, sync, and QC reports; verifies project/video asset IDs and the exact frame-manifest hash referenced by visual review.
- Evidence provenance: the release report records SHA-256 hashes for the continuity sequence, frame manifest, original review input, validated review report, media sync report, and technical QC report, in addition to the video hash.
- Structured continuity: executes the continuity engine and requires complete shot-spec and spatial coverage.
- Visual review: independently reruns the reviewer-input validator and requires the supplied report's reviewer identity, input SHA-256, frame-manifest SHA-256, sample coverage, eight category summaries (including reasoned NOT APPLICABLE counts), failed-assessment list, and status to match the validated input.
- A/V sync: requires the media sync report's measured events to pass declared tolerances.
- Technical media QC: requires no unresolved black/freeze/silence findings. Any detected interval yields REVIEW_REQUIRED until reviewed and dispositioned outside this gate.
- Optional Kling provider output acceptance: requires the acceptance bundle, original task result, and original download report together. It revalidates provider/output identity, exact video bytes and size, probed container identity, QC/frame-manifest hashes, and provider/download/FFprobe durations. A mismatch is FAIL; unresolved technical findings remain REVIEW_REQUIRED. Omit all three Kling flags for non-Kling media.

Overall status precedence is FAIL, BLOCKED, NOT RUN, REVIEW_REQUIRED, then PASS. For non-Kling media, omit all three Kling flags; when a Kling bundle is supplied, the original task result and download report are mandatory inputs. The gate writes a report even when a check does not pass, so unresolved work remains visible.

## Acceptance boundary

The gate validates provenance and joins evidence; it does not infer visual event timestamps, judge whether human visual assessments are correct, perform phoneme alignment, or certify creative quality. A synthetic integration PASS validates the gate implementation only. When the optional Kling bundle is supplied, it validates the linkage contract using the supplied task/output evidence; it does not itself prove a live Kling submission or generation. A production release still requires actual project media and human disposition of intentional technical findings.
