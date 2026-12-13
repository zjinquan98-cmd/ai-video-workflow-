# Two-clip media acceptance record — 2026-12-11

## Source interpretation

The uploaded `12473.mp4` is a 15.000-second container split at 10.000 seconds for separate duration checks:

- **Sample A:** source interval 00:00–00:10, normalized as `sample_10s.mp4`
- **Sample B:** source interval 00:10–00:15, normalized as `sample_5s.mp4`

The split point is intentional for the duration/sample workflow and is excluded from a continuity score. **Important provenance limitation:** the media files alone do not prove that the two intervals came from separate generation jobs. They should be treated as two separate sample intervals, not as verified independent generations.

## Technical file validation

The original container is HEVC video + AAC audio, 1280×720, 30 fps, 44.1 kHz stereo, duration 15.000 s. The normalized outputs are H.264/AAC at 1280×720, 30 fps, 44.1 kHz stereo.

| Property | Sample A | Sample B |
|---|---:|---:|
| Duration | 10.000 s | 5.000 s |
| Video frames | 300 | 150 |
| Video/audio streams | Present | Present |
| Full FFmpeg decode | PASS | PASS |
| FFmpeg mean volume | -21.2 dB | -21.5 dB |
| FFmpeg max volume | -6.2 dB | -6.3 dB |
| EBU integrated loudness | -18.3 LUFS | -16.4 LUFS |
| EBU true peak | -6.2 dBFS | -6.3 dBFS |

The EBU integrated loudness differs by approximately 1.9 LU between the two samples. The earlier mean-volume figures are FFmpeg `volumedetect` measurements; they are not LUFS and should not be compared interchangeably with EBU integrated loudness.

## Full-frame visual and cross-sample similarity audit

All 450 decoded output frames were extracted (300 from Sample A and 150 from Sample B) and reviewed in sequential contact sheets.

- Both intervals show a red-and-blue locomotive approaching along a railway through dense green, mountainous forest.
- The train grows in frame in both intervals; the sampled progression is visually coherent within each interval.
- A direct same-index comparison of Sample B against the first 150 frames of Sample A found very high visual similarity: mean grayscale absolute difference approximately 3.45/255 and mean per-frame image correlation approximately 0.9956.
- Comparing the original container's first 5 seconds against its final 5 seconds also found very high similarity: mean grayscale absolute difference approximately 3.02/255 and mean per-frame image correlation approximately 0.9925.

These measurements indicate that the two intervals are **near-duplicate in visual composition and progression**. They do not prove byte-identical footage or establish whether the content was generated in one job or two. The previous description of them as clearly distinct independent generations was too strong and is withdrawn pending generation-side provenance.

## Audio similarity and scope

- Both samples contain decodable stereo AAC audio.
- Decoded PCM audio from the original first 5 seconds and final 5 seconds has approximately 0.9951 correlation in each channel, with very similar RMS levels (0.08518 vs 0.08480).
- This is additional evidence of strong cross-interval similarity; it does not establish whether the same audio asset was reused or independently recreated.
- No full human listening review or reliable speech transcript has been completed. No dialogue content or lip-sync quality is claimed.

## Acceptance status

| Check | Result |
|---|---|
| Original file readable | PASS |
| 10 s / 5 s intervals extracted at exact durations | PASS |
| Video/audio streams present in both outputs | PASS |
| Full FFmpeg decode of both outputs | PASS |
| All 450 output frames extracted and sequentially reviewed | PASS — contact-sheet review |
| Within-interval visual progression | PASS — no obvious discontinuity in reviewed frames |
| Cross-interval visual distinctness | **FLAG — near-duplicate visual progression** |
| Cross-interval audio distinctness | **FLAG — highly correlated audio** |
| Separate generation-job provenance | NOT VERIFIED |
| Full human listening / speech transcription | NOT RUN |
| Lip-sync / dialogue synchronization | NOT APPLICABLE TO THIS TRAIN SCENE / NOT ASSESSED |
| Live Muse / Kling / 即梦 provider execution | NOT RUN |

**Conclusion:** The 10-second and 5-second files are technically valid duration samples, but the available audiovisual evidence shows unusually high similarity between them. Do not claim that they are distinct independent generations without provider-side job records or other provenance evidence. The intentional 10-second splice is not itself a continuity defect. This is a technical and frame-contact-sheet review, not complete audiovisual quality approval.
