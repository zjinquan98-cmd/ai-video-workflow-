# External Video Review Sources

## Purpose

This procedure records how to handle a hosted review link when the actual media bytes are not available to the acceptance runner. A URL is a locator, not media evidence: it does not establish codec, dimensions, frame rate, audio stream properties, frame hashes, or visual acceptance.

## Current Muse compilation

The user identifies the YouTube compilation as two consecutive Muse outputs:
- first segment: 10-second source video;
- second segment: 5-second edited version.

The user reconfirmed that the first work in the compilation is ordered as the 10-second source first, followed by the 5-second edited version. This confirms the intended editorial order, not the exact encoded cut timestamp; inspect timestamps/frames from the actual media before asserting a frame-accurate boundary.

Treat those segment boundaries as user-provided editorial metadata until verified against an actual local media file. Do not infer that the YouTube upload preserves the original Muse files' codecs, resolution, frame rate, audio, or exact frame boundaries. A hosted platform may provide a transcoded playback rendition.

The compilation link is a review locator only. Do not store private or expiring download URLs, account credentials, cookies, or access tokens in the public repository.

## Evidence hierarchy

1. **Canonical source:** the original MP4 downloaded directly from the generation platform, with its original bytes preserved.
2. **Local review copy:** a user-authorized export/download of the hosted compilation. It can support visual discussion and rough segment review, but must be labeled as a derivative.
3. **Hosted URL only:** useful as a locator, but not sufficient for FFmpeg/ffprobe analysis or hash-bound acceptance unless the media bytes can actually be retrieved and preserved.

Never substitute a hosted/transcoded review copy for the canonical source when asserting original generation metadata or technical compliance.

## Ingest procedure when a local copy becomes available

1. Preserve the downloaded file unchanged in a new, dedicated evidence directory. Do not overwrite the original.
2. Record the source URL separately in a private project note if needed; do not commit signed URLs or private sharing tokens.
3. Record file size and SHA-256. Run ffprobe against the exact local bytes and retain the JSON output.
4. Confirm actual duration and inspect the boundary around the user-reported 10-second cut. Do not split at 10.000 seconds unless the decoded timestamps confirm that boundary.
5. Create separate derivative clips only after verifying the boundary. Preserve the combined file and record each derivative's parent SHA-256, start/end timestamps, and transformation command.
6. Run the media acceptance pipeline against each canonical original separately when the original files are available. A combined compilation is not a substitute for per-shot/per-asset evidence.
7. Keep visual review, technical QC, audio-event sync, and final M07 release decision as separate evidence stages.

## Acceptance boundary

- A successful link open or playable web preview is not proof that the underlying media bytes were downloaded or inspected.
- A user-reported segment duration is useful metadata but is not a measured duration.
- A YouTube or other hosted playback copy may be transcoded; its metadata describes that copy, not necessarily the Muse source.
- No video is marked visually reviewed unless actual frames are inspected and reviewer decisions are recorded against their hashes.
- No media is marked M07 PASS solely because the link exists or the file decodes.
- If the runtime cannot retrieve the media bytes, record NOT VERIFIED and continue with non-media-dependent engineering work. Do not ask the user to re-upload media into chat when that path is unavailable.