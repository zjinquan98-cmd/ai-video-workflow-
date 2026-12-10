# Android Manual Acceptance — Offline Visual Review Worksheet

## Scope and status

This checklist covers real-device browser behavior that repository CI cannot establish. It is a manual acceptance protocol, not evidence that a device test has already passed.

**Current status: NOT RUN — no Android device/browser execution evidence is attached to this repository change.**

Test only with a non-production sample review packet and synthetic or otherwise approved media. The worksheet is offline and embeds its frame images; do not use a real project containing sensitive footage on a shared or untrusted device.

## Test environment record

Record before testing:

- Device model:
- Android version:
- Browser name and full version:
- Display size / browser viewport in CSS pixels:
- Orientation:
- Worksheet HTML SHA-256:
- Packet, candidate, and frame-manifest identity:
- Tester and UTC test date:

Use a viewport at or below 640 CSS pixels for the narrow-screen cases. Test both portrait and landscape if both orientations are part of the intended workflow.

## Test cases

For every case, record exactly one result: `PASS`, `FAIL`, or `NOT RUN`. Attach a short observation and, where useful, a screenshot or exported test artifact. A test is not PASS merely because the HTML contains the relevant control.

| ID | Test | Procedure | Expected result |
|---|---|---|---|
| MOB-01 | Narrow layout | Open the worksheet in portrait at a viewport no wider than 640 CSS px. Inspect header, buttons, cards, images, and text fields. | No unintended horizontal page overflow; controls remain visible and usable; content is single-column. |
| MOB-02 | Touch and keyboard | Tap reviewer field, select controls, and notes fields. Enter long notes with the on-screen keyboard. | Controls are easy to tap; text remains readable; keyboard does not permanently obscure the active field; text entry is retained. |
| MOB-03 | Quick navigation | Use the quick-jump selector to visit each section and several individual frame entries. | Correct target is reached and its heading is not hidden behind the sticky header. |
| MOB-04 | Portable draft export | Enter partial values, tap “导出审核草稿”, and locate the downloaded JSON file. | A valid JSON draft is downloaded with the expected filename and partial values. |
| MOB-05 | Same-device refresh recovery | Enter partial values, wait for the local-save indicator, refresh the same browser tab/profile, and reopen the worksheet. | Previously entered values return. If browser storage is unavailable, the page clearly tells the reviewer to use JSON export instead. |
| MOB-06 | Cross-device draft import | Transfer an exported draft to another device/browser with the exact same worksheet evidence bundle, then import it. | Matching project/video and evidence hashes restore the partial state. |
| MOB-07 | Mismatched evidence | On a different worksheet, try importing a draft from another project or a worksheet with a changed packet, manifest, or candidate file. | Import is rejected before current form values are changed. |
| MOB-08 | Malformed draft | Import invalid JSON, a truncated JSON file, and a draft with an unsupported version. | Each import is rejected with a visible error; current form values remain unchanged. |
| MOB-09 | Overwrite protection | Enter values, choose a valid different draft, then cancel the overwrite confirmation. Repeat and confirm. | Cancel preserves current entries. Confirm replaces them with the imported draft. |
| MOB-10 | Final export guard | Attempt final export with required fields missing; then complete the worksheet and cancel the final confirmation; finally confirm it. | Incomplete review is blocked. Cancel produces no final download. Confirm downloads `human-decisions.json`; the page does not claim M07 approval. |
| MOB-11 | Rotation and return | Rotate the device and return to portrait while positioned in the middle of the frame list. | Layout reflows without losing current form state or trapping the reviewer away from the current section. |
| MOB-12 | Long review | On a representative multi-frame sample, navigate between early and late frames and edit notes near the bottom. | Scrolling and input remain responsive; no frame or category is silently omitted. |
| MOB-13 | Accessible control names | Use Android TalkBack or another screen reader to move through reviewer, AI-candidate, and per-frame controls. | Every status selector and notes field announces its frame/category and purpose; controls are not exposed as unlabeled inputs. |

## Result record

Copy this block and fill it in after a real device run:

```text
Device:
Android:
Browser/version:
Viewport (CSS px):
Orientation(s):
Worksheet HTML SHA-256:
Tester:
UTC date:

MOB-01: NOT RUN — observation:
MOB-02: NOT RUN — observation:
MOB-03: NOT RUN — observation:
MOB-04: NOT RUN — observation:
MOB-05: NOT RUN — observation:
MOB-06: NOT RUN — observation:
MOB-07: NOT RUN — observation:
MOB-08: NOT RUN — observation:
MOB-09: NOT RUN — observation:
MOB-10: NOT RUN — observation:
MOB-11: NOT RUN — observation:
MOB-12: NOT RUN — observation:
MOB-13: NOT RUN — observation:

Overall: NOT RUN
Known defects:
Evidence files:
```

## Acceptance rule

- A failed case blocks mobile acceptance until fixed and rerun.
- A case not exercised remains `NOT RUN`; it must never be silently counted as PASS.
- Browser-local autosave is only same-browser convenience. Portable JSON export/import is the supported cross-device recovery route.
- A mobile worksheet PASS does not establish correctness of reviewer judgments, validate the resulting JSON, or satisfy visual-review provenance/M07. The existing command-line validators remain mandatory.
