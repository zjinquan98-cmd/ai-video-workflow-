# Provisional Production Media Intake — 2026-12-11

## Scope and acceptance boundary

Ten distinct Library MP4 byte sequences have now been processed into provisional frame-evidence manifests and objective FFmpeg technical scans. The downloadable evidence archive contains 10 sample plans, 10 manifests, 209 extracted JPEG frames, 9 A/V technical QC reports, and one explicit BLOCKED report for the silent blockout asset.

This is an unassigned intake package, not a production acceptance package:
- `project_id` is explicitly `UNASSIGNED_LIBRARY_INTAKE`.
- Shot IDs are explicitly provisional/unassigned placeholders.
- No provider task-result or download provenance was supplied.
- No human visual-review input has been authored.
- The generated JSON is shaped to the repository contracts but has **not yet been run through the repository's own artifact validator**.
- No M04 acceptance, M07 evidence bundle, release decision, or release approval is claimed.

## Frame evidence generated

| Asset | Samples | Grid | SHA-256 of source video |
|---|---:|---:|---|
| IN-001 | 20 | 0.5 s | `3d0c7a110f4bc31573abaae849f5a06a0304b6c25daa19bcd7b13c76f800d194` |
| IN-002 | 5 | 1.0 s | `20d530b6774329308fba191edbbe225e9072546f84abedaa575219a42d233f65` |
| IN-003 | 10 | 1.0 s | `6dd416f04ef3104a470b40ea3eb3f209acff6b7c63a236d6cdc6563ea022234a` |
| IN-004 | 21 | 0.5 s | `71840eb77c0a13661005ab99589def7528b1a82c15c5a0454e76bf272b8eadff` |
| IN-005 | 21 | 0.25 s | `84b6e9646a2368c60de9eebbb012078cbb6ccf1a6b9cfe998a9e27d29e14b48a` |
| IN-006 | 27 | 0.5 s | `f2c411d2404da7fecaa5a171a73059caf809ffa081c63415f302a83de9ea6338` |
| IN-007 | 30 | 1.0 s | `dbb4aebe82fbea7eca36e16aed9016bd4744d32a99fa4f986d1818a5a4106ddb` |
| IN-008 | 60 | 1.0 s | `7d7dfcf105e88ea87e0f12a33fceedaf3a798b57b2c6ee1eeeaeb2aad8a3303c` |
| IN-009 | 10 | 1.0 s | `5c282ac7d7d99e6d3ffdc28d451dc202d8ce5f27c849a2f7ce3545457dd50e77` |
| IN-010 | 5 | 1.0 s | `64e0cef55c19fbb3368708e13cd6b180831badd8a7eaddc3a2c96ab52ab2b6c4` |

Total: **209 extracted frames**. Every manifest records source-video SHA-256 and each extracted frame's timestamp, dimensions, byte size and SHA-256. A separate local integrity pass recomputed all 209 frame hashes and verified each against its manifest.

## Objective technical scan

Parameters:
- black: `blackdetect=d=0.5:pix_th=0.10`
- freeze: `freezedetect=n=-60dB:d=1.0`
- silence: `silencedetect=n=-50dB:d=0.5`
- audio level: `volumedetect`

| Asset | A/V scan | Black | Freeze | Silence | Mean volume | Sample peak |
|---|---|---:|---:|---:|---:|---:|
| IN-001 | PASS | 0 | 0 | 0 | -22.4 dB | -1.4 dB |
| IN-002 | PASS | 0 | 0 | 0 | -18.4 dB | -3.4 dB |
| IN-003 | PASS | 0 | 0 | 0 | -18.2 dB | -3.3 dB |
| IN-004 | PASS | 0 | 0 | 0 | -21.3 dB | -6.2 dB |
| IN-005 | PASS | 0 | 0 | 0 | -32.6 dB | -1.1 dB |
| IN-006 | PASS | 0 | 0 | 0 | -23.6 dB | -2.1 dB |
| IN-007 | BLOCKED | — | — | — | — | — |
| IN-008 | PASS | 0 | 0 | 0 | -30.6 dB | -5.7 dB |
| IN-009 | PASS | 0 | 0 | 0 | -21.2 dB | -6.2 dB |
| IN-010 | PASS | 0 | 0 | 0 | -21.5 dB | -6.3 dB |

IN-007 has no audio stream, so the repository's combined A/V analyzer correctly treats A/V QC as BLOCKED. A separate video-only freeze diagnostic found static intervals:
- 0.0–6.1667 s
- 13.0–16.0 s
- 16.5–18.0 s
- 18.0–20.8333 s
- 20.8333 s to clip end (30.0 s)

These intervals may be intentional for a lighting/blockout visualization; a reviewer must disposition them. They are not automatically defects.

## What this does and does not establish

The nine A/V technical scans report no black/freeze/silence intervals at the stated thresholds. This does **not** establish creative continuity, dialogue intelligibility, lip-sync, true-peak/loudness-standard compliance, or release readiness. In particular, IN-004 shows a train pass followed by an empty-track interval and a similar train re-entering from the far side; this is a continuity concern only if the intended edit is one uninterrupted pass, and requires the intended shot/edit structure before defect classification. A second contact-sheet review of IN-006 shows the bus arriving, stopping with its doors open, then departing; the earlier moving-bus/open-door concern is not substantiated by the sampled frames and is downgraded to a frame-accurate review item rather than a confirmed defect.

## Next required gates

1. Confirm project IDs, shot IDs, intended edit/story structure and provider task/download records.
2. Run every plan, manifest and QC report through `tools.validate_artifact` in the repository environment.
3. Have an accountable reviewer author all eight visual categories against exact sample hashes.
4. Run `tools.visual_review_validator`, relevant A/V sync measurement, defect/retest linkage and final M07 release gate.


## Kling 4.0 local asset-preflight screening

The source of `tools/m04_asset_preflight.py` was inspected and its local byte-level constraints were independently applied to the ten assets. This was not an invocation of the repository CLI or its artifact validator; no provider upload or remote accessibility request was made.

- **8/10 locally preflighted:** IN-001 through IN-006, IN-009 and IN-010.
- **IN-007 BLOCKED:** 1000×600 violates the 700 px minimum side; 12 fps is below the 24 fps minimum.
- **IN-008 BLOCKED:** 60 seconds exceeds the 30-second maximum. Its scene structure must be mapped before any split; do not arbitrarily divide the video.

Every local preflight record retains `provider_upload_status=NOT_RUN` and `provider_accessibility_status=NOT_VERIFIED`. Local technical eligibility is not provider acceptance.


## Contract-validation correction and result

A package audit identified that the first local screening JSON had included two convenience fields (`local_preflight_status`, `local_preflight_reasons`) not permitted by the repository's strict `kling_asset_preflight` schema. These have been removed from the eight eligible canonical preflight artifacts. IN-007 and IN-008 remain in a separate `screening/` directory as blocked local screening records; they are deliberately not represented as schema-valid Kling preflight artifacts because they violate the contract's media limits.

The corrected package was checked locally against the repository's retrieved Draft 2020-12 schema definitions for:
- 8 canonical `kling_asset_preflight` artifacts;
- 10 `frame_sample_plan` artifacts;
- 10 `media_frame_evidence` manifests;
- 9 `media_technical_qc_report` artifacts.

The media technical QC semantic rule was also checked: `finding_count` equals the total black/freeze/silence segment count, and PASS/REVIEW_REQUIRED status is consistent with that count.

**Result: 37 artifacts checked, zero schema/semantic errors.** This was a local JSON Schema and matching semantic-rule validation using the retrieved repository contract definitions; it was not an invocation of the repository's `tools.validate_artifact` CLI. The actual repository CLI remains to be run in a repository checkout.

A separate cross-reference/integrity pass checked all 10 original MP4 source hashes against their manifests, plan-to-manifest sample identity/timestamp/purpose alignment, sample timestamps within media duration, all 209 extracted frame hashes, and source-hash agreement in the QC and canonical preflight reports. Result: **zero cross-reference or hash errors**.

The corrected ZIP contains 253 entries: 209 frame images, 10 frame plans, 10 frame manifests, 9 technical QC reports, 8 canonical preflight records, two blocked screening records, summaries and README. It contains no original source videos and does not contain reviewer-authored visual-review approval.


## Corrected archive integrity follow-up

A re-open of the Library ZIP found that the previously described correction had not been propagated into that archived copy: all ten preflight JSON files still carried the two non-contract convenience fields. This was a packaging/version mismatch, not a media measurement change. The archive has now been rebuilt from the extracted evidence tree:

- Eight eligible assets (IN-001–006, IN-009–010) are in `preflight/` and contain only the fields permitted by the strict preflight artifact shape.
- IN-007 and IN-008 are moved to `screening/` as blocked screening records, not canonical Kling preflight artifacts.
- The package audit rechecked all 8 canonical preflight records, 10 frame manifests, 10 plan-to-manifest sample mappings and all 209 extracted frame hashes: **zero errors**.
- The rebuilt archive contains 254 entries, including the audit report. It still excludes the original MP4 sources and reviewer-authored approval.

This correction is verified against the materialized archive and local package audit. It does **not** upgrade the earlier 37-artifact schema check into an execution of the repository CLI. `tools.validate_artifact` remains **NOT RUN** against this package; the current runtime did not have a repository checkout, and outbound GitHub cloning was unavailable. No provider upload or accessibility check was run.


The downloadable archive was rebuilt once more after the packaging audit and now includes `audit/integrity-audit.txt` plus ten contact sheets. The current ZIP contains 265 files (282 ZIP members including directory entries): 209 extracted frame images, 10 contact sheets, 10 frame plans, 10 manifests, 9 A/V QC reports, 8 canonical preflight records, two blocked screening records, summaries, README and audit note. ZIP SHA-256: `2d7d7216e31b60cb66fdac0a56814dae837d28235fda1478cf2181a0cdd2f621`.


## AI-assisted dense-frame continuity re-review (not formal visual approval)

A second pass inspected the extracted contact sheets for IN-004, IN-006 and IN-008. These observations refine earlier sparse-sampling notes; they are preliminary visual observations only, not reviewer-authored acceptance.

### IN-004 — railway pass / repeated entrance

The 0.5-second sample sequence shows a train entering and passing through the frame, clearing the frame, then a visually similar train entering again later in the same 15-second clip. This is a genuine repeated-pass pattern in the sampled sequence, not merely a single train remaining continuously visible. It is not automatically a defect: the intended edit/story may call for two separate passes or a loop. Until intent is documented, classify as `REVIEW_REQUIRED` for temporal/story continuity, not as a proven physical-continuity failure.

### IN-006 — rainy bus stop (correction to preliminary concern)

The denser 0.5-second sequence refines the earlier concern that the bus door might be open while the vehicle is still moving. The samples show the bus approaching, then holding a stable position with the door open for a boarding opportunity, and subsequently departing. The sampled evidence does **not** establish that the door is open during motion. The man remains at the stop rather than boarding; this may be an intentional narrative beat. Therefore withdraw the earlier implied door/motion defect. Keep only a story-intent question: is the man's decision not to board intentional and legible?

### IN-008 — 60-second family narrative structure

The 1-second samples support a coherent broad event chain:
1. A young woman walks along a dim street carrying a box/package and enters a building/shop.
2. The sequence moves indoors; she interacts with the package and proceeds into a family home.
3. She encounters an older woman; they share a close greeting/embrace.
4. The two prepare/approach a birthday cake and share a celebratory moment.
5. The ending shows them together with the cake and family setting.

The broad emotional arc is legible in the sampled frames. However, this does not establish stable character identity across every cut, prop/package continuity, dialogue intelligibility, lip-sync, exact scene chronology, or audio-event synchronization. Those remain unverified. Because the source is 60 seconds and exceeds the Kling 30-second intake limit, any segmentation must follow the actual narrative cut/event boundaries; no arbitrary 30+30 split is approved.

### Review status

These notes are AI-assisted triage only. They do not satisfy the repository's reviewer-authored eight-category visual-review requirement and must not be cited as human approval or a PASS release gate.


### IN-001 — elderly man / tabletop device

The 0.5-second contact sheet supports a single elderly male subject moving from standing to seated and then interacting with a small dark tabletop device. Later close samples show a light rectangular object near his hands. The sample set does not establish whether the dark device and light rectangular object are the same object, a second prop, or a cut-driven change in shot scale. No definite identity or prop-continuity failure is established from these samples alone. Mark the device identity/hand-to-prop interaction for reviewer attention.

### IN-005 — counter conversation / bottles

The 0.25-second samples show a stable two-person counter composition and a consistent arrangement of two visible blue-capped bottles across the sampled sequence. No definite bottle count/position discontinuity is apparent in the sampled frames. This does not validate dialogue, mouth articulation, lip-sync, hand-object contact at unsampled frames, or the full-resolution temporal transition between samples.

## 2026-12-11 execution-session recheck (separate evidence build)

The ten original Library MP4 files were re-materialized and their evidence rebuilt in a fresh execution workspace. This follow-up package is separate from the earlier 209-frame archive and must not be conflated with it.

- 10 frame plans were checked against the repository's exact `frame-sample-plan.schema.json` structure.
- 10 frame manifests were checked against the repository's exact `media-frame-evidence.schema.json` structure.
- 223 extracted frame files were independently re-hashed; every frame hash and byte size matched its manifest, and all ten source-video hashes matched their manifests.
- 9 audio-bearing assets produced technical QC reports with zero black/freeze/silence detections at the stated thresholds; the QC reports were checked against the retrieved `media-technical-qc-report.schema.json` structure and the corresponding `validate_artifact.py` finding-count/status semantic rules.
- IN-007 remains A/V QC BLOCKED because it has no audio stream; a separate video-only freeze diagnostic again found long still intervals requiring reviewer disposition.

This follow-up uses `UNASSIGNED_LIBRARY_INTAKE` and placeholder shot IDs. It is a **local contract-conformance recheck**, not a production mapping or reviewer approval.

Execution boundary: the repository checkout and the exact `python -m tools.validate_artifact`, `tools.media_frame_sampler`, and `tools.media_qc_analyzer` CLIs were not available in this execution environment. The repository schema definitions and relevant semantic rule were retrieved and applied locally. Most frames in this follow-up were batch-extracted with FFmpeg's `fps` filter (with individual exact-timestamp extraction for final samples where the batch filter omitted the last timestamp), not by invoking the repository sampler. Therefore the official repository CLI remains **NOT RUN**. Do not interpret the schema-conformance recheck as proof that the repository CLI executed successfully.

The follow-up archive is `official-contract-recheck-2026-12-11.zip`. It contains the ten plans, ten manifests, 223 frame images, nine technical QC reports, IN-007's blocked A/V record and video-only diagnostic, and a README documenting the execution boundary. It excludes source MP4s and reviewer-authored visual approval.


## IN-008 provisional narrative-boundary map (60 one-second samples)

This map is a **sample-supported editorial segmentation hypothesis**, not a frame-accurate hard-cut detection result. The source MP4 was not present in the current execution workspace during this pass; therefore no FFmpeg scene-change detector was run against the original stream, and the intervals below must not be treated as exact cut timecodes. The evidence basis is the existing 60-frame manifest (timestamps 0–59 seconds, 1-second cadence) and its contact sheet.

| Candidate segment | Sample-supported interval | Visible event / composition | Boundary confidence | Required confirmation |
|---|---:|---|---|---|
| IN-008-C01 | 0–9 s | Exterior night street; woman carries a box/package, approaches and enters the doorway/interior threshold. | Medium | Check whether the doorway transition is a hard cut or continuous camera movement; confirm package remains in hand. |
| IN-008-C02 | 10–14 s | Warm-lit interior; woman handles/looks at the package and moves further into the home. | Medium | Inspect exact transition around 9–11 s and package state/hand changes. |
| IN-008-C03 | 15–20 s | Wider domestic interior/kitchen; older woman is visible working at the counter while the younger woman enters the room. | Medium | Confirm whether this is a new shot or merely a change in sampled composition; map both characters and package. |
| IN-008-C04 | 21–30 s | Younger woman near a shelf of framed photographs; close views of her examining a photograph and reacting emotionally. | Medium-high | Verify photograph identity/orientation and whether the close-up sequence is contiguous. |
| IN-008-C05 | 31–40 s | Two-shot/reverse coverage of the women facing one another, followed by a close greeting and embrace. | High for event transition; exact cut unknown | Confirm contact continuity, hand placement, facial identity and whether the embrace begins before the cut. |
| IN-008-C06 | 41–50 s | Both women at the table with birthday cake; preparation/interaction around the cake and intimate close coverage. | Medium-high | Verify cake, candles, utensils and hand positions across the coverage. |
| IN-008-C07 | 51–59 s | Birthday-candle moment; older woman blows out candles, then both women share the cake/celebration. | High for event transition; exact cut unknown | Verify candle state (lit → extinguished), smoke/flame continuity, cake orientation and final action chronology. |

### Segmentation decision

Use these seven ranges only as **review buckets** for the next dense extraction pass. Do not encode them as production shot identifiers, do not use them to split the source automatically, and do not infer that each bucket equals one camera shot. The strongest provisional event transitions are the exterior-to-interior move, the photograph/reaction beat, the embrace, and the candle/blow-out sequence. The 1-second cadence can miss short cuts and transitional frames; exact boundaries require the original MP4 and frame-accurate inspection around each candidate transition.

### Continuity risks to carry into frame-accurate review

- Package/box: hand occupancy, visible wrapping/label, orientation, and whether it remains present after entering the home.
- Photograph: identity in the frame, image orientation, and continuity between insert and reaction shots.
- Character mapping: the younger woman and older woman must retain consistent wardrobe, hair, and screen direction across coverage.
- Embrace: contact onset, hand/arm placement, and body positions must not jump across edits.
- Cake/candles: cake position, candle count/state, flame extinction, and hand interaction must follow a physically coherent sequence.

Status remains REVIEW_REQUIRED. This map is AI-assisted triage, not reviewer-authored approval, not a repository CLI result, and not a release-gate PASS.


## IN-008 frame-accurate scene-cut recheck (source MP4 available)

The original IN-008 source MP4 was rematerialized and inspected directly in this pass. This supersedes the earlier seven review-bucket hypothesis where it conflicts with the source-stream evidence.

**Source identity:** \`lv_0_20261208111553.mp4\`  
**SHA-256:** \`7d7dfcf105e88ea87e0f12a33fceedaf3a798b57b2c6ee1eeeaeb2aad8a3303c\` (matches the intake manifest)  
**Container:** 60.000 s; HEVC 1280×720 at 30 fps; AAC audio 44.1 kHz; both streams start at 0.000 s and report 60.000 s duration.

FFmpeg scene-change scoring was run over the decoded source, then each candidate was inspected at the immediately preceding frame, candidate frame, and following frame. The five strongest candidate boundaries below are corroborated by a visible shot/composition change in the neighboring decoded frames:

| Cut ID | First frame of new shot | Timecode | Before → after |
|---|---:|---:|---|
| IN-008-CUT-01 | 300 | 10.000 s | Dark exterior/doorway approach → interior door close-up with the younger woman holding the package. |
| IN-008-CUT-02 | 600 | 20.000 s | Younger woman at kitchen sink → wider kitchen composition with older woman at the counter. |
| IN-008-CUT-03 | 900 | 30.000 s | Close-up of younger woman reacting to a photograph → wider interior view as she moves toward the older woman. |
| IN-008-CUT-04 | 1200 | 40.000 s | Close embrace coverage → rear two-person composition in the home. |
| IN-008-CUT-05 | 1500 | 50.000 s | Close two-person interaction → birthday-cake/candle composition. |

The detector also produced a high score at frame 827 (27.566667 s). Inspection of frames immediately before, at, and after that timestamp shows the same close-up composition and continuous subject/action; it is **not** corroborated as a hard cut and must not be used as a segmentation boundary. This is an explicit false-positive example demonstrating why detector scores alone are insufficient.

### Revised source-supported shot spans

The current evidence supports six contiguous shot spans, with boundaries at 10, 20, 30, 40 and 50 seconds:

| Shot span | Source interval | Visible content summary |
|---|---:|---|
| IN-008-S01 | [0, 10) s | Exterior night approach with the younger woman carrying a package, ending at the doorway transition. |
| IN-008-S02 | [10, 20) s | Interior entry/package handling and movement into the kitchen; ends before the wider older-woman kitchen composition. |
| IN-008-S03 | [20, 30) s | Older woman at the kitchen counter, then younger woman examining a photograph and reacting; the 27.566667 s score spike is internal movement/visual change, not a cut. |
| IN-008-S04 | [30, 40) s | Wider domestic interior and movement toward the older woman, ending at the embrace coverage change. |
| IN-008-S05 | [40, 50) s | Embrace and close two-person emotional interaction, ending at the cake/candle composition. |
| IN-008-S06 | [50, 60) s | Birthday cake and candle sequence through the ending. |

These are source-shot spans, not final editorial scene or story-act boundaries. The 10-second spans do not imply that each is a separate narrative scene. The previous seven review buckets (which split 10–20, 20–30, 30–40 and 40–50 without confirmed hard cuts) are superseded for shot segmentation. Use the six spans above for frame-accurate review planning, while retaining finer event annotations inside each shot.

### Remaining review requirements

- Confirm package state and hand occupancy at the 10-second cut and throughout the interior shot.
- Track the older woman and younger woman separately through the kitchen and later coverage; do not infer identity solely from position.
- Verify the photograph insert/reaction relationship inside S03, including image orientation and prop identity.
- Verify the embrace contact and body/hand positions across the 40-second coverage change.
- Verify cake/candle continuity at the 50-second cut, including candle count, lit/extinguished state, flame extinction and hand interaction.
- Audio stream presence and equal stream/container duration do not establish dialogue intelligibility, event-to-picture sync, or lip-sync.

Status remains REVIEW_REQUIRED pending reviewer-authored eight-category assessment. The source hash and frame-level cut observations are technical/AI-assisted evidence, not human approval or release-gate PASS.


## Frame-accurate continuity re-review — IN-001, IN-004, IN-006 (2026-12-11)

The original MP4s for IN-001, IN-004, IN-006, IN-002 and IN-005 were rematerialized from the Library. Their SHA-256 values were recomputed and match the intake inventory/manifests:

- IN-001: `3d0c7a110f4bc31573abaae849f5a06a0304b6c25daa19bcd7b13c76f800d194`
- IN-002: `20d530b6774329308fba191edbbe225e9072546f84abedaa575219a42d233f65`
- IN-004: `71840eb77c0a13661005ab99589def7528b1a82c15c5a0454e76bf272b8eadff`
- IN-005: `84b6e9646a2368c60de9eebbb012078cbb6ccf1a6b9cfe998a9e27d29e14b48a`
- IN-006: `f2c411d2404da7fecaa5a171a73059caf809ffa081c63415f302a83de9ea6338`

FFmpeg `scdet` candidate scores were used only to choose frames for inspection. Each candidate below was checked against adjacent decoded frames; detector score alone was not treated as a cut or defect.

### IN-004 — repeated train pass: continuity concern strengthened

The dense adjacent-frame sheet confirms a train moves through the shot and fully clears the visible track by approximately 10.0 s. The track is visibly empty at 10.0 s and remains empty in the 11.967 s sample, but a visually similar locomotive/train is again visible far down the same track at 12.0 s and approaches the camera by 14.0 s. The camera composition and environment remain materially unchanged across these samples.

This supports a **repeated-entry / temporal reset concern** more strongly than the earlier sparse note. It is still not automatically a defect: an intentional loop, second train, time jump or editorial reset could explain it. However, if the intended shot is one uninterrupted train pass, the reappearance is inconsistent with that action and must be resolved. Disposition: `REVIEW_REQUIRED`; request intended action/shot design and reviewer judgment. No hard cut is inferred at 10 s or 12 s from these samples.

### IN-006 — bus departure sequence

Adjacent samples around the detector candidates at 8.25 s and 9.21 s show the same stable composition: the bus is stopped with its door open and the man remains beside it. These scores do not correspond to a corroborated hard cut. Around 12.21 s the bus begins moving away; by 14.08 s it has left the visible frame and the man remains on the wet street. This is consistent with a stop-and-depart sequence in the inspected frames.

The prior concern that the door was open while the bus was moving remains withdrawn. The unresolved narrative question is whether the man's choice not to board is intentional and legible. Disposition: story-intent review only; no confirmed physical continuity defect.

### IN-001 — tabletop device handling

Adjacent samples around the strongest score clusters show the same elderly man, same living-room composition and continuous progression from leaning forward to seated interaction with a small dark device, followed by tighter framing and hand interaction with a light rectangular object. The score clusters do not establish a hard cut by themselves. The exact identity relationship between the dark device and light rectangular object remains unresolved from these frames; do not assume they are the same prop or declare a prop mismatch without the intended prop design and a full-resolution reviewer check.

Disposition: `REVIEW_REQUIRED` for prop identity/hand-contact tracking, not a confirmed continuity defect.

### Scope and limits

The dense review sheets cover selected detector candidates and neighboring frames, not every frame in each source. IN-002 and IN-005 were re-materialized and hash-verified in this session but were not given a new dense continuity disposition here. No speech transcription, phoneme-to-mouth alignment, acoustic event alignment, or human eight-category visual review was performed. These observations are AI-assisted triage only; the formal reviewer worksheet remains unfilled. They do not constitute artifact CLI validation, production acceptance, or release approval.


## IN-008 dense boundary continuity review (2026-12-12)

The source video was rechecked at five confirmed shot boundaries. For each boundary (10, 20, 30, 40 and 50 seconds), frames were extracted at 5 fps over the two-second interval beginning one second before the boundary: 10 samples per boundary, 50 samples total. This is a focused boundary review, not a full-frame review of the 60-second source.

| Boundary | Dense-frame observation | Continuity disposition |
|---|---|---|
| 10.000 s | At 9.8 s the younger woman is still carrying the package at the doorway. At 10.0 s the interior close-up shows the package still present in her hands. | No obvious package disappearance/reappearance at the cut. Hand grip/orientation and the remainder of S02 still require reviewer assessment. |
| 20.000 s | Kitchen-sink view cuts to a wider kitchen composition; the older woman remains in the kitchen and the younger woman is visible in the foreground/room. | Coverage/composition change corroborated; no identity or spatial error established from this boundary sample alone. |
| 30.000 s | Close view of the younger woman by the framed photographs cuts to a wider interior view; the older woman is visible in the doorway and the younger woman faces into the room. | New shot confirmed. The photo insert/reaction relationship and the older woman's approach remain semantic continuity review items. |
| 40.000 s | Front/close embrace coverage cuts to a rear two-person composition. | Coverage change confirmed. The sampled frames do not establish a broken embrace, but exact arm/hand contact at the cut requires reviewer inspection. |
| 50.000 s | Close two-person interaction cuts to the cake/candle composition. Across the following samples the older woman closes her eyes, brings her hands together and blows toward the candles. | Event sequence is legible in sampled frames. Candle count, flame extinction/smoke and cake/hand state after the blow remain to be checked. |

The dense contact sheets are retained as in008-dense-boundary-review-2026-12-12.zip outside the repository. ZIP SHA-256: 0af349de1d77382824ab085440bdca32d8f51585842cade03509b20b985e9db8. It contains five JPEG sheets (10/20/30/40/50 s), each showing ten 0.2-second-spaced samples. The source MP4 identity remains SHA-256 7d7dfcf105e88ea87e0f12a33fceedaf3a798b57b2c6ee1eeeaeb2aad8a3303c.

A separate audio-only threshold scan with silencedetect=noise=-50dB:d=0.25 found no silence interval meeting that threshold. A whole-file FFmpeg astats pass (reset=0) reported overall sample peak -5.67 dBFS and RMS level -30.64 dBFS. These are sample-peak/RMS measurements, not true-peak or loudness-standard measurements. This does not establish dialogue intelligibility, loudness compliance, audio-event synchronization or lip-sync; no speech recognition or phoneme-to-mouth alignment was run.

All findings above are AI-assisted triage and focused sampling only. The eight-category human visual-review worksheet remains unfilled. Status remains REVIEW_REQUIRED; no production or release gate is passed by this review.

## CI verification — Run 1795

GitHub Actions Run 1795 (48819138418) completed with SUCCESS on branch creator-first-refactor, head commit 52a04f6736bfac9f2b553a143bd17cdc74c9635d. The job log confirms:
- workflow/handoff tests: 62 passed;
- unit/artifact tests: 577 passed;
- FFmpeg/FFprobe media integration tests: 50 passed;
- continuity scale stress test: 200 shots, 20 characters, 12,000 prop snapshots, zero errors.

This CI run validates repository code and test fixtures at commit 52a04f6. It does not execute the official artifact CLI against the locally assembled intake package, validate the real source videos as production assets, or replace human visual review. PR #1 remains Draft, Open and unmerged.


## Dense continuity review — IN-002 and IN-005 (2026-12-12)

The source files were decoded at 4 samples/second (20 evenly spaced frames per asset) to create focused contact sheets. Source identities were verified against the intake inventory before review:

- IN-002 `12449.mp4`: SHA-256 `20d530b6774329308fba191edbbe225e9072546f84abedaa575219a42d233f65`; 5.000 s.
- IN-005 `12529.mp4`: SHA-256 `84b6e9646a2368c60de9eebbb012078cbb6ccf1a6b9cfe998a9e27d29e14b48a`; 5.062 s.

### IN-002 — train approach

Across the 20 samples, the train first appears small at the far left of the track, then approaches continuously and grows in frame while the camera viewpoint and surrounding landscape remain stable. The sampled progression does not show the train clearing the frame and re-entering; it is materially different from the repeated-entry concern in IN-004. No obvious discontinuity is established in this focused sample. This is not a full-frame audit and does not establish physical rail/contact realism, temporal smoothness at native frame rate, or editorial intent. Disposition: no specific continuity defect observed in the sampled sequence; retain ordinary reviewer assessment.

### IN-005 — two-person counter interaction and bottles

Across the 20 samples, the same two-person counter composition is maintained. The woman remains seated behind the counter and the man remains standing in the foreground. Initially one blue-capped bottle is visible on the counter; during the interaction the man handles another blue-capped bottle, and subsequent samples show two blue-capped bottles together on the counter. The sampled sequence does not show an obvious unexplained disappearance after both are present. The woman's gaze and hand gestures change over time, but sparse 0.25-second sampling cannot establish dialogue intent, exact hand-to-object contact, or whether every gesture is physically continuous at native frame rate. No obvious sampled prop-count discontinuity is established. Disposition: no confirmed continuity defect in this focused sample; reviewer to confirm bottle identity/placement and hand contact.

### Scope and limitations

These are AI-assisted, fixed-interval visual triage sheets, not frame-by-frame human review. The 4 fps sampling is suitable for broad continuity screening but can miss short events between samples. No dialogue transcription, phoneme alignment, lip-sync judgment, or creative approval was performed. The formal eight-category reviewer worksheet remains unfilled; both assets remain `REVIEW_REQUIRED` for production acceptance purposes.


## Dense continuity review — IN-003, IN-009 and IN-010 (2026-12-12)

The three source files were rematerialized and independently SHA-256 verified against the intake inventory:

- IN-003 `12450.mp4`: `6dd416f04ef3104a470b40ea3eb3f209acff6b7c63a236d6cdc6563ea022234a`; 10.000 s; H.264 1280×720, 24 fps.
- IN-009 `sample_10s.mp4`: `5c282ac7d7d99e6d3ffdc28d451dc202d8ce5f27c849a2f7ce3545457dd50e77`; 10.000 s; H.264 1280×720, 30 fps.
- IN-010 `sample_5s.mp4`: `64e0cef55c19fbb3368708e13cd6b180831badd8a7eaddc3a2c96ab52ab2b6c4`; 5.000 s; H.264 1280×720, 30 fps.

Each asset was sampled at 4 frames/second (40, 40 and 20 samples respectively). IN-003 and IN-009 show the same train-approach sequence and nearly identical frame content. A secondary comparison of 20 corresponding frames at 0.5-second intervals, scaled to 320×180, produced mean absolute RGB pixel differences of 2.39/255. IN-003 versus IN-010 over the first five seconds produced 2.26/255. These low differences strongly suggest visually near-duplicate source content/variants, but are not cryptographic or semantic identity proofs: the files have distinct hashes, frame rates and encoding characteristics. Do not collapse their separate intake IDs or evidence records. Investigate whether they are intentionally separate exports, alternate encodes, or duplicated submissions.

### IN-003 — train approach

The train enters from the far left in the distant background and steadily approaches, increasing in apparent size while the track, camera viewpoint and surrounding landscape remain stable. Across the 4 fps samples there is no observed clear-frame/re-entry event. No obvious sampled temporal discontinuity is established. This does not prove native-frame smoothness or physical rail/contact realism.

### IN-009 — train approach, near-duplicate of IN-003

The same train, track, landscape and approach progression are visible. The sampled frames are extremely close to IN-003 at matching timestamps, with only small image-level differences. This should be treated as a potential duplicate/alternate encode requiring provenance clarification, not as an independent creative success or a separate defect-free scene.

### IN-010 — first five seconds of the same train approach

The 20 samples show the same train-approach scene and are also near-identical to the first five seconds of IN-003 at matching timestamps. The train moves from a small distant subject toward a larger foreground subject; no clear-frame/re-entry event is sampled. This may be a five-second excerpt or alternate export of the same underlying generation. Confirm source task IDs, export lineage and intended distinctness before counting it as an independent production asset.

### Scope and disposition

All three are AI-assisted fixed-interval visual triage, not full-frame human review. Sampling can miss brief defects between frames. No speech transcription, lip-sync, physical realism, or creative approval was performed. Keep IN-003, IN-009 and IN-010 as separate hash-addressed intake records until provenance is established. Their formal status remains `REVIEW_REQUIRED`, not production-approved.

Contact sheets are retained outside the repository in `continuity-review-IN003-IN009-IN010-2026-12-12.zip` (SHA-256 `57576b952fd2f99a3eb2eef934a1a47025988e87a4cc46488d4ca9a058fd5c35`).


## Official artifact CLI spot-check — IN-001 (2026-12-12)

A repository integration test now invokes the actual CLI entry point, `python -m tools.validate_artifact`, in the GitHub Actions checkout rather than substituting an independent schema implementation. Two IN-001 intake-derived records were committed as small hash-bound fixtures:

- `tests/fixtures/production-intake/in-001-kling-asset-preflight.json` — schema `kling_asset_preflight`.
- `tests/fixtures/production-intake/in-001-media-technical-qc-report.json` — schema `media_technical_qc_report`.

The test is `tests/integration/test_production_intake_artifact_cli.py`. It executes the official CLI as a subprocess for each fixture and asserts exit code 0 plus the CLI's PASS output. Both checks passed in GitHub Actions Run #1802 (run ID `48823118164`), commit `f9ace1221415083599f01ef5c2a0a58ed22c88e1`. That run completed successfully with 62 workflow/handoff tests, 577 unit/artifact tests, 51 integration tests (including this new CLI invocation), and the 200-shot/20-character/12,000-prop-snapshot stress test (0 errors).

**Scope boundary:** this is a real official-CLI execution against two IN-001 records, not yet a batch CLI validation of every JSON file in the 10-asset intake package. Frame manifests, sample plans, the remaining seven canonical preflight records, and the remaining QC reports have not yet been run through this new test. The CLI validates JSON contract and semantic rules; it does not verify the referenced video bytes, image files, provider upload, visual continuity, or A/V synchronization.


## Intake cross-file integrity audit and expanded official CLI coverage — 2026-12-12

A fresh local audit traversed all ten frame-evidence manifests, all ten sample plans, all 209 extracted JPEGs, the eight canonical local preflight records, and the nine audio-bearing technical QC reports.

Results:
- 10/10 manifest-to-plan pairs found; asset IDs and each paired sample's `sample_id`, `shot_id`, `timestamp_seconds`, and `purpose` matched.
- 209/209 extracted frame files existed at the manifest-relative locations and matched their declared SHA-256 digests.
- 8/8 canonical preflight records and 9/9 technical QC reports carried the same source-video SHA-256 as their corresponding frame manifest.
- 0 cross-file integrity errors.

The audit deliberately does not assert that frame imagery is visually correct, that project/shot mapping is known, or that the source video is provider-accessible. The manifest's `image_file` is relative to its per-asset directory; the plan is a separate record and does not itself contain the frame-image digest. Cross-checking those structures by assuming identical path fields would be incorrect.

The repository's official CLI integration test now exercises four intake-derived artifacts across four registered schema types:
- IN-001 `kling_asset_preflight`.
- IN-001 `media_technical_qc_report`.
- IN-002 `media_frame_evidence`.
- IN-002 `frame_sample_plan`.

The two additional IN-002 records are committed under `tests/fixtures/production-intake/`; the test invokes `python -m tools.validate_artifact` separately for every fixture and requires both a zero exit code and the CLI's PASS output. GitHub Actions Run #1806 (run ID `48824286281`), commit `e25341f343d40642ce017851eec3e7adca10f80b`, completed SUCCESS: 62 workflow/handoff tests, 577 unit/artifact tests, 51 integration tests (including all four CLI cases), and the 200-shot continuity scale test with zero errors.

**Remaining scope:** official CLI execution is now proven for six intake-derived records across five schema invocations, not yet every JSON record in the complete intake package. The 10 manifests, 10 plans, 8 preflight records and 9 QC reports have all passed the independent cross-file integrity audit, but the remaining records have not all been invoked through the official CLI. No CLI check hashes the external JPEG bytes or source MP4 unless a dedicated evidence-root/file verification path is explicitly provided; no such file-evidence mode was used in these four CLI invocations.


## Quantified prefix similarity — IN-003 / IN-009 / IN-010 (2026-12-12)

The earlier RGB mean-absolute-difference triage was supplemented with actual SSIM measurements using the repository's `clip_prefix_similarity_report` contract. Source MP4s were SHA-256 verified against the intake inventory before comparison. Frames were sampled at 2 fps over aligned prefixes, converted to grayscale, and resized to 320×180 before SSIM calculation.

| Pair | Compared prefix | Samples | Mean SSIM | Min–max SSIM |
|---|---:|---:|---:|---:|
| IN-003 `12450.mp4` vs IN-009 `sample_10s.mp4` | 10 s | 20 | 0.989040 | 0.987714–0.990625 |
| IN-003 `12450.mp4` vs IN-010 `sample_5s.mp4` | 5 s | 10 | 0.988874 | 0.988166–0.990406 |

Both reports use the contract threshold 0.98 and correctly resolve to `REVIEW_REQUIRED`. They are committed as `tests/fixtures/production-intake/in-003-in-009-prefix-similarity.json` and `tests/fixtures/production-intake/in-003-in-010-prefix-similarity.json`. The integration test now invokes the official CLI for these two reports as well, so six intake-derived records across five schema invocations are covered (preflight, technical QC, frame evidence, sample plan, and two similarity reports).

GitHub Actions Run #1810 (run ID `48824878670`), commit `11e93d50b33a9fb4cb77797fb61cc1ea8f83e80a`, completed SUCCESS: 62 workflow/handoff tests, 577 unit/artifact tests, 51 integration tests, and the synthetic continuity stress test (200 shots, 20 characters, 4,000 character-state records, 12,000 prop snapshots, 140 transition events; 0 errors).

SSIM similarity is not proof of identical source, shared generation task, identical motion, or interchangeable assets. Codec, resizing, frame-rate conversion and temporal sampling can affect the score; short events between sample timestamps can be missed. Keep all three intake IDs separate until generation/export provenance is confirmed.


## Deep cross-file integrity audit — 2026-12-12

A second independent audit was run against the local production-intake evidence package. It checked all 10 frame manifests and plans, 209 extracted JPEGs, 8 canonical preflight records, 2 blocked screening records, and 9 technical QC reports.

- 209/209 frame files exist and match both declared SHA-256 and byte size.
- All 10 manifest/plan pairs match in sample ID, shot ID, timestamp, purpose, and ordering.
- Sample timestamps are finite, non-negative, monotonically ordered, and do not exceed the declared source duration.
- All image paths are relative, remain inside the package, and contain no traversal components.
- Preflight, screening, and QC source-video SHA-256 values match the corresponding frame-manifest source hash.
- QC report finding counts and black/freeze/silence category counts match the aggregate QC summary.
- Result: **PASS; 0 errors; 0 warnings.**

Machine-readable result: [production-intake-deep-integrity-audit-2026-12-12.json](production-intake-deep-integrity-audit-2026-12-12.json).

This is a local cross-file integrity audit, not official CLI validation of all 37 core records, visual/creative approval, provider upload verification, or proof of source-generation provenance. The report was committed as `ddcbe5598a9ce9392e0a4e48531ac1af11b64316`. GitHub Actions has not yet reported a workflow run for this docs-only commit; do not infer CI success from the preceding Run #1811.


## Kling eligibility and audio-level follow-up — 2026-12-12

A separate rules-based re-evaluation applied the documented local Kling limits to all eight canonical preflight records. All **8/8** records remain eligible under the checked byte-size, dimensions, pixel-count, aspect-ratio, duration, and frame-rate limits; all eight source MP4s were present and their SHA-256 values matched their preflight records.

The two blocked screening records were also revisited:
- **IN-008:** source MP4 is present and its SHA-256 matches the screening record; the 60-second duration remains outside the 3–30 second local limit.
- **IN-007:** the screening record still documents the dimensions and frame-rate blockers, but its source MP4 is not present in the current `source_videos` directory. Its screening-record SHA-256 therefore could not be independently reverified in this follow-up.

The nine audio QC reports expose descriptive FFmpeg mean-volume and sample-peak measurements. IN-005 records -32.6 dB mean volume / -1.1 dB sample peak; IN-008 records -30.6 dB / -5.7 dB. These are **listening/loudness review candidates**, not automatic failures: mean volume is not LUFS, sample peak is not true peak, and the current QC contract does not set a loudness target. No dialogue intelligibility, mix balance, true-peak ceiling, or subjective listening acceptance is established.

Machine-readable details: `docs/production-intake-eligibility-audio-review-2026-12-12.json`.

This follow-up remains local eligibility evidence only. Provider upload and account accessibility are still NOT RUN / NOT VERIFIED. The eight locally eligible records must not be described as provider-accepted.


A follow-up FFmpeg `loudnorm` first-pass measurement was run against all nine available audio-bearing source MP4s (no normalized output was rendered). Integrated loudness / true peak / LRA measurements were: IN-001 -18.98 LUFS / -1.36 dBTP / 10.9 LU; IN-002 -16.51 / -3.29 / 5.9; IN-003 -18.49 / -3.17 / 3.7; IN-004 -17.51 / -6.15 / 5.9; IN-005 -27.34 / -1.02 / 3.3; IN-006 -19.26 / -2.06 / 7.9; IN-008 -24.54 / -5.67 / 20.6; IN-009 -18.52 / -6.16 / 3.7; IN-010 -16.54 / -6.32 / 5.9.

IN-005 and IN-008 remain the strongest audio-review candidates: IN-005 is substantially quieter by integrated loudness and has a measured true peak near -1 dBTP; IN-008 is quieter and has a wide measured LRA. These are first-pass analysis results on short clips, not normalized deliverables or an approved delivery specification. The analyzer's -16 LUFS / -1.5 dBTP settings are measurement parameters only; no delivery target was authorized, and no listening, dialogue intelligibility, mix balance, or platform-compliance decision was made.


## Windowed audio loudness localization — IN-005 and IN-008 (2026-12-12)

A follow-up local FFmpeg EBU R128 pass measured short windows from the original source audio streams using `ebur128=peak=true`. IN-005 was measured in 2.5-second windows; IN-008 in 5-second windows. This local measurement is descriptive and is not a delivery loudness specification.

| Asset | Window | Integrated loudness | LRA | Window peak |
|---|---:|---:|---:|---:|
| IN-005 | 0.0–2.5 s | -26.0 LUFS | 0.0 LU | -1.0 dBFS |
| IN-005 | 2.5–5.0 s | -26.3 LUFS | 0.0 LU | -1.9 dBFS |
| IN-008 | 0–5 s | -29.5 LUFS | 1.6 LU | -14.9 dBFS |
| IN-008 | 5–10 s | -37.3 LUFS | 2.6 LU | -17.2 dBFS |
| IN-008 | 10–15 s | -36.1 LUFS | 1.5 LU | -12.8 dBFS |
| IN-008 | 15–20 s | -34.8 LUFS | 3.8 LU | -16.4 dBFS |
| IN-008 | 20–25 s | -44.3 LUFS | 2.3 LU | -24.1 dBFS |
| IN-008 | 25–30 s | -30.4 LUFS | 10.3 LU | -14.7 dBFS |
| IN-008 | 30–35 s | -26.1 LUFS | 6.6 LU | -13.1 dBFS |
| IN-008 | 35–40 s | -22.4 LUFS | 1.8 LU | -11.6 dBFS |
| IN-008 | 40–45 s | -40.6 LUFS | 1.0 LU | -21.6 dBFS |
| IN-008 | 45–50 s | -21.6 LUFS | 1.4 LU | -8.2 dBFS |
| IN-008 | 50–55 s | -25.0 LUFS | 2.6 LU | -6.5 dBFS |
| IN-008 | 55–60 s | -19.9 LUFS | 3.2 LU | -5.7 dBFS |

### Findings and disposition

- **IN-005:** both representative 2.5-second windows are consistently quiet (-26.0 and -26.3 LUFS), while their window peaks are much higher (-1.0 and -1.9 dBFS). This indicates a relatively high peak-to-average relationship in the measured material, but does not identify whether the peaks are dialogue, transient handling noise, or another sound. The final ~0.062-second fragment measures -70 LUFS and is too short to interpret.
- **IN-008:** the audio is not uniformly quiet. The 20–25 s and 40–45 s windows are markedly quieter (-44.3 and -40.6 LUFS), while 45–60 s is substantially louder (-21.6 to -19.9 LUFS). The highest window LRA values occur at 25–30 s (10.3 LU) and 30–35 s (6.6 LU), indicating that this region contributes to the clip's broad dynamic variation.
- These windows are clock-aligned, not verified narrative scene boundaries. IN-008's established cut map should guide any listening pass; the low-level windows may represent intentional pauses, ambience, or under-recorded dialogue and cannot be classified from loudness alone.

This is local source-file analysis only. No listening, speech recognition, dialogue/music separation, intelligibility judgment, clipping audition, normalization, or platform compliance check was performed. The EBU R128 window peak shown above is a filter measurement in dBFS, not a certified delivery true-peak compliance result. No normalization target has been approved.

Machine-readable window results are recorded in `docs/production-intake-eligibility-audio-review-2026-12-12.json` under `segmented_audio_analysis`.


### One-second audio localization scan

A second local FFmpeg pass measured 65 independent 1-second windows (5 for IN-005; 60 for IN-008) using `ebur128=peak=true`. This is a localization diagnostic only; short-window integrated loudness is sensitive to sparse/transient content and is not a programme loudness or delivery compliance metric.

- **IN-005:** 0–1 s measured -36.8 LUFS, 1–2 s -23.0 LUFS, 2–3 s -34.2 LUFS, 3–4 s -24.4 LUFS, and 4–5 s -36.1 LUFS. The 2.5-second averages therefore conceal substantial within-clip variation. This scan does not identify the sound sources or establish a defect.
- **IN-008:** the lowest 1-second window was 24–25 s (-49.0 LUFS); the highest was 56–57 s (-18.5 LUFS). Windows at or below -40 LUFS began at seconds 7, 11, 15, 20–25, 27, 30, 33, 38–41, 44, 48, and 52. Windows at or above -25 LUFS began at seconds 34–35, 37, 46–47, 50, 53, and 55–58.
- The densest low-level region remains around 20–30 s, with another around 38–45 s, consistent with the broader 5-second scan. Isolated low windows also occur elsewhere, so the clip should not be characterized as having only two quiet sections.

These measurements do not distinguish intentional pauses, ambience, transient sounds, or under-recorded dialogue. No voice activity detection, speech/music separation, listening, or human review was performed. Scene-aware listening remains required before any mix decision.


## IN-008 source-verified scene-cut and aligned-audio analysis

Unlike the earlier sample-supported boundary hypothesis, this pass had the original source MP4 available locally. Its SHA-256 was recomputed as `7d7dfcf105e88ea87e0f12a33fceedaf3a798b57b2c6ee1eeeaeb2aad8a3303c`, matching the recorded source hash. FFmpeg scene detection (`select='gt(scene,0.25)'` plus `showinfo`) identified candidate transitions at 10.000, 20.000, 27.566667, 30.000, 40.000 and 50.000 seconds.

The additional 27.566667-second candidate is important: the earlier coarse 10-second scan did not identify it. These are algorithmic scene-change candidates, not manually approved edit boundaries.

Audio was then measured in intervals aligned to those candidate boundaries:

| Candidate scene interval | Integrated loudness | LRA |
|---|---:|---:|
| 0–10 s | -31.5 LUFS | 10.4 LU |
| 10–20 s | -35.5 LUFS | 5.5 LU |
| 20–27.566667 s | -43.4 LUFS | 3.8 LU |
| 27.566667–30 s | -27.3 LUFS | 0.0 LU |
| 30–40 s | -23.7 LUFS | 9.7 LU |
| 40–50 s | -23.6 LUFS | 17.4 LU |
| 50–60 s | -21.5 LUFS | 9.0 LU |

### Interpretation

- The strongest scene-aligned low-level interval is **20–27.566667 s (-43.4 LUFS)**. This matches the earlier 20–25 s one-second-window trough and is now localized to a source-verified scene interval.
- The 10–20 s scene is also relatively quiet (-35.5 LUFS).
- A sharp level increase occurs after the 27.566667 s candidate transition: the 27.566667–30 s segment measures -27.3 LUFS, followed by approximately -23.7 LUFS for 30–50 s and -21.5 LUFS for 50–60 s.
- The 40–50 s scene has a wide LRA of 17.4 LU. This is a dynamic-variation flag, not evidence that the whole scene is quiet; its integrated loudness is -23.6 LUFS. The earlier 40–45 s low 5-second window may reflect an internal quiet passage followed by louder content in the same scene.

The 27.566667–30 s interval is only about 2.43 seconds, so its integrated loudness and LRA are less stable than longer programme segments. No dialogue/music separation, listening, speech intelligibility review, or subjective mix approval was performed. No normalization or delivery loudness compliance is claimed. The cut candidates require visual/editorial confirmation before being treated as authoritative edit boundaries.

Structured results are stored under `scene_aligned_audio_analysis` in `docs/production-intake-eligibility-audio-review-2026-12-12.json`.


## Source-level audio/video stream boundary cross-check

A separate local `ffprobe` pass inspected the first video and audio stream boundaries for all eight canonical preflight source MP4s present in the working source directory. SHA-256 was recomputed and matched the corresponding preflight record for **8/8 available files**. IN-007 remains unavailable locally and was excluded.

All eight inspected files report video and audio stream start times of 0.000000 seconds. Three files have audio stream durations that extend beyond the video stream duration:

| Asset | Video stream duration | Audio stream duration | Audio end beyond video |
|---|---:|---:|---:|
| IN-001 | 10.041667 s | 10.080000 s | 38.333 ms |
| IN-005 | 5.041667 s | 5.061950 s | 20.283 ms |
| IN-006 | 15.041667 s | 15.041995 s | 0.328 ms |

IN-002, IN-003, IN-004, IN-009 and IN-010 have no reported end-boundary delta at the displayed precision.

### Interpretation and limits

IN-001 and IN-005 warrant a small boundary review note; IN-006's 0.328 ms difference is negligible at this inspection precision. These are **stream-duration boundary differences**, not proof of audible sync drift or a defective mux. AAC encoder priming/padding and container timing can affect reported stream endpoints. Packet-level final audible samples, visual presentation endpoint, and subjective sync were not auditioned. No correction was applied.

Structured values and limitations are recorded under `av_stream_boundary_audit` in `docs/production-intake-eligibility-audio-review-2026-12-12.json`.


### Packet-level follow-up for the three boundary deltas

To distinguish a simple stream-duration report from packet timestamp behavior, the first and last packets of the audio and video streams were inspected with `ffprobe -show_packets` for IN-001, IN-005 and IN-006.

- **IN-001:** video's final packet spans 10.000000–10.041667 s. The first AAC packet has PTS -0.046440 s and carries `skip_samples=2048`; the final audio packet is only 2.540 ms long and ends at 10.080000 s.
- **IN-005:** video's final packet spans 5.000000–5.041667 s. Audio starts at PTS 0; its final AAC packet begins at 5.038730 s and has a nominal 23.220 ms duration, ending at 5.061950 s.
- **IN-006:** video's final packet spans 15.000000–15.041667 s. The first AAC packet has PTS -0.046440 s and carries `skip_samples=2048`; the final audio packet ends at 15.041996 s, about 0.329 ms beyond the video packet endpoint.

This supports interpreting the reported differences as packet/codec timing observations requiring decoded-sample interpretation, rather than treating them as proven audible tails or sync defects. In particular, nominal AAC packet duration is not the same as the final audible decoded sample; priming and discard-padding metadata matter. No decoded-sample endpoint comparison, listening test, remux, or timing correction was performed. Structured packet values are retained in `av_stream_boundary_audit.packet_boundary_cross_check` in the companion JSON report.


## Low-level audio speech-activity triage (IN-005 and IN-008)

A local WebRTC VAD pass was run on mono 16 kHz PCM extracted from the original MP4s, using aggressiveness mode 2 and 30 ms frames. This is a speech-activity heuristic only; it is not ASR, speaker identification, dialogue intelligibility scoring, or human listening.

| Asset | VAD-positive frames | Total frames | Positive-frame ratio | Candidate spans |
|---|---:|---:|---:|---|
| IN-005 | 54 | 168 | 32.14% | 1.41–2.25 s; 3.51–4.20 s |
| IN-008 | 1,425 | 2,000 | 71.25% | Multiple spans across the 60 s clip |

For IN-005, one-second VAD-positive frame ratios from 0–5 s are 0.09, 0.59, 0.24, 0.48 and 0.21. The detector finds speech-like activity in two main candidate spans; it cannot determine whether these are dialogue, breaths, music or other speech-like transients.

For IN-008, the low-loudness scene-aligned interval at 20.000–27.566667 s also shows relatively sparse VAD activity. The one-second ratios at 20–26 s are 0.30, 0.24, 0.24, 0.27, 0.00, 0.26 and 0.64. This independently supports prioritizing that interval for listening, but it does **not** prove silence or missing dialogue. Activity is detected in much of 30–33 s and 40–44 s despite the previously measured wide dynamics in the latter scene.

### Limits

VAD can mark music, noise, breaths and effects as speech, and can miss quiet, distant, reverberant or overlapped dialogue. Ratios are not word counts or intelligibility scores. No transcript, diarization, source separation, listening review, normalization, denoising or gating was performed. Full per-second values, method and candidate segments are in `voice_activity_diagnostic` in the companion JSON report.


### VAD aggressiveness sensitivity

The same source audio was re-run at all four WebRTC VAD aggressiveness modes (0 = least aggressive, 3 = most aggressive), keeping the 30 ms frame size and 16 kHz decode fixed.

| Asset | Mode 0 | Mode 1 | Mode 2 | Mode 3 |
|---|---:|---:|---:|---:|
| IN-005 positive-frame ratio | 59.52% | 36.90% | 32.14% | 31.55% |
| IN-008 positive-frame ratio | 82.15% | 79.40% | 71.25% | 57.50% |

IN-005 is materially mode-sensitive: modes 2 and 3 agree closely, while less aggressive modes classify substantially more audio as speech-like. Its two mode-2 candidate spans are therefore triage locations, not confirmed dialogue.

For IN-008, the 20–25 s passage remains relatively sparse across all modes. In the eight one-second bins from 20–27 s, the mode-2 ratios are 0.30, 0.24, 0.24, 0.27, 0.00, 0.26, 0.64 and 0.61; mode 3 is 0.27, 0.24, 0.24, 0.15, 0.00, 0.12, 0.55 and 0.18. The 24–25 s bin has zero positive frames in all four modes. The robust finding is *relative sparsity*, not a precise dialogue-coverage percentage. Full per-mode data is in the companion JSON.


## IN-008 scene-detector candidate visual confirmation

The six algorithmic candidates were checked against source frames immediately before, at, and after each candidate. Five are supported as hard visual cuts in the inspected samples: 10.000, 20.000, 30.000, 40.000 and 50.000 seconds.

The 27.566667 s candidate is **not supported as a hard cut**: frames at 27.533, 27.567 and 27.600 s retain the same close-up composition of the woman looking down at the object in her hands. It is treated as a detector false positive for hard-cut counting, while remaining a possible within-shot visual-change event.

This changes how the low-level audio interval should be interpreted: the previously reported 20.000–27.566667 s and 27.566667–30.000 s measurements were algorithmically segmented, not confirmed editorial scenes. For editorial scene-level interpretation, the supported visual span is 20–30 s, with the 27.566667 s split removed unless further evidence supports it. The audio VAD/loudness data remains descriptive and has not been remeasured or reinterpreted as dialogue absence.

This is a frame-sampled manual triage, not a full frame-by-frame edit conform. Exact findings and limitations are in `scene_aligned_audio_analysis.visual_cut_review` in the companion JSON.


### IN-008 continuous 20–30 s editorial-scene audio recheck

After the 27.566667 s scene-detector candidate was rejected as a supported hard cut, the full visually supported 20–30 s span was re-extracted and analyzed as one continuous 10 s interval.

- Whole interval: **-34.2 LUFS integrated**, **13.9 LU LRA**.
- One-second integrated loudness (20 s through 29 s): **-42.4, -44.3, -43.1, -46.7, -49.3, -47.9, -39.3, -42.9, -27.1, -32.3 LUFS**.
- The deepest trough is 24–25 s (-49.3 LUFS); 23–26 s remains especially low.
- VAD was re-run on the same 10 s interval at all four aggressiveness modes. Positive-frame ratios were 46.25%, 42.64%, 34.53% and 16.52% for modes 0–3. All four modes recorded zero positive frames in 24–25 s. Activity increases after 26 s, and loudness rises sharply in 28–29 s.

The robust interpretation is a low-energy passage with sparse detected speech-like activity from approximately 23–26 s, followed by a level/activity change. The detector cannot identify whether the sound is dialogue, music, ambience or effects; this does not establish missing dialogue or an edit defect. One-second loudness values are short-window descriptive diagnostics, not delivery-compliance measurements. No human listening, ASR, diarization, source separation, intelligibility assessment or editorial intent confirmation was performed.

Full method and per-second VAD ratios are in `scene_aligned_audio_analysis.editorial_scene_20_30_recheck` in the companion JSON.
