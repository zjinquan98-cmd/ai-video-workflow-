# Additional Two-Clip Media Acceptance — 12449.mp4 and 12450.mp4

**Inspection date:** 2026-12-11  
**Scope:** Source-file integrity, stream metadata, full decode, sampled visual review, and first-five-second A/V similarity.  
**Important:** This report applies only to these two files. It does not reuse measurements from the separate 12473.mp4 audit.

## Source identity

| File | Bytes | SHA-256 | Duration |
|---|---:|---|---:|
| 12449.mp4 | 2,220,536 | `20d530b6774329308fba191edbbe225e9072546f84abedaa575219a42d233f65` | 5.000 s |
| 12450.mp4 | 10,530,457 | `6dd416f04ef3104a470b40ea3eb3f209acff6b7c63a236d6cdc6563ea022234a` | 10.000 s |

## Technical metadata

Both files contain H.264 High Profile video at 1280×720, 24 fps, yuv420p, plus AAC-LC mono audio at 24 kHz.

- 12449: 120 video frames; 5.000-second video and audio streams.
- 12450: 240 video frames; 10.000-second video and audio streams.
- Full FFmpeg decode of both video and audio streams: **PASS** (no decode error with `-xerror`).

## Visual review and overlap

A 1-frame-per-second contact sheet was inspected for each file.

Both clips show the same red passenger train approaching along a railway through a lush green, mountainous forest. The 10-second file's first five seconds closely reproduce the five-second clip's visual progression. Its second five seconds continue the train's approach, with the train substantially closer and occupying more of the frame.

For a quantitative comparison, the first 120 grayscale frames of 12450 were aligned frame-by-frame with all 120 frames of 12449 after decoding both to 1280×720 grayscale:

- Exact pixel-identical frame pairs: 0/120.
- Mean per-frame Pearson image correlation: **0.998153**.
- Minimum per-frame correlation: **0.996025**.
- Mean absolute grayscale difference: **2.254 / 255**.

These are very strong near-duplicate measurements, not evidence of byte-identical frames. Differences can arise from encoding, generation variation, or other processing; the measurements alone cannot establish the underlying generation-job relationship.

Within 12450, the first and second five-second halves are materially different:

- Mean aligned-frame correlation: **0.762069**.
- Mean absolute grayscale difference: **21.434 / 255**.

This supports that the second half contains a genuine visual progression rather than a simple repetition of the first half.

## Audio comparison

Both audio streams were decoded to mono 24 kHz signed 16-bit PCM. The first five-second spans were compared:

- Pearson waveform correlation: **0.999581**.
- Mean absolute sample difference: **74.00** (16-bit PCM units).
- RMS: 12449 **3942.67**; 12450 first five seconds **3957.54**.

The very high waveform correlation supports near-duplicate audio content over the overlapping interval, but samples are not identical. The first-versus-last five-second audio correlation within 12450 was **-0.0092**, indicating materially different waveform content in the second half.

## Acceptance conclusion

1. **File integrity:** PASS for both files (hashes recorded; full audio/video decode completed).
2. **Duration/stream metadata:** PASS; durations are 5 s and 10 s respectively.
3. **Visual/audio overlap:** Strong near-duplicate evidence for 12449 and the first five seconds of 12450.
4. **10-second clip continuation:** The second five seconds of 12450 are visually and acoustically distinct from its first five seconds.
5. **Independent generation provenance:** **UNVERIFIED**. No provider task IDs, generation timestamps, account-side job records, or original download provenance were available to establish whether these were separate jobs, a 5-second crop plus an extension, or outputs derived from a shared source.
6. **Human audio listening, speech transcription, dialogue correctness, lip-sync, and provider-side generation verification:** **NOT RUN**.

**Bottom line:** The two files are not two wholly independent audiovisual samples over their full durations. Their first five seconds are near-duplicates by both visual and waveform measurements. The 10-second file then continues with a distinct second five-second segment. Do not claim independent generation without provider-side provenance.


## Repository regression run

The initial media-report commit `182488652e4adc3d17ca8b48c8a09aac9c893aa1` was validated by GitHub Actions Run 940 (`48626095484`), which completed with conclusion **SUCCESS**. The later documentation-only addendum in commit `9da9ced608e43524b57c25545ae83c16e6af8912` was not rerun by CI because its path is outside the workflow trigger filters:

- Manual import concurrency regression: 4 tests passed.
- Unit and artifact validation: 516 tests passed.
- Media synchronization integration: 11 tests passed.
- Continuity stress test: PASS for 200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, and 140 transition events; zero errors.

The stress test uses synthetic structured data and is not a live provider or real-media test. This run validates the PR #2 source at the initial report commit only; it does not validate the later documentation-only addendum or the separate PR #1 conditional-audio router changes.


## Audio metric correction (2026-12-11)

The audio comparison was independently recomputed from the materialized decoded PCM files after rechecking the source files. The corrected first-five-second metrics supersede the earlier values in this report: Pearson correlation **0.999581**, mean absolute sample difference **74.00**, and RMS **3942.67** (12449) versus **3957.54** (12450 first five seconds). The corrected first-versus-last five-second audio correlation within 12450 is **-0.0064**. Video frame metrics and file hashes are unchanged. Both source files were re-probed individually and full FFmpeg decode with `-xerror` passed.
