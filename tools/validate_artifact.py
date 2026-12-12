#!/usr/bin/env python3
"""Validate workflow artifacts against JSON Schema and cross-field rules.

This tool validates supplied JSON artifacts. It does not inspect generated media
or claim that a media synchronization measurement has actually been performed.
"""
from __future__ import annotations

import argparse
import json
import hashlib
import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from tools.evidence_snapshot import hash_file_at, open_directory_nofollow, read_file_at, read_file_snapshot

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = {
    "module_envelope": ROOT / "contracts/module-envelope.schema.json",
    "shot_spec": ROOT / "contracts/shot-spec.schema.json",
    "character_continuity": ROOT / "contracts/character-continuity.schema.json",
    "continuity_sequence": ROOT / "contracts/continuity-sequence.schema.json",
    "shot_spatial_sequence": ROOT / "contracts/shot-spatial-sequence.schema.json",
    "audio_cue": ROOT / "contracts/audio-cue.schema.json",
    "audio_cue_sheet": ROOT / "contracts/audio-cue-sheet.schema.json",
    "sync_reference_set": ROOT / "contracts/sync-reference-set.schema.json",
    "edit_timeline": ROOT / "contracts/edit-timeline.schema.json",
    "render_asset_map": ROOT / "contracts/render-asset-map.schema.json",
    "sync_marker_set": ROOT / "contracts/sync-marker-set.schema.json",
    "media_sync_report": ROOT / "contracts/media-sync-report.schema.json",
    "frame_sample_plan": ROOT / "contracts/frame-sample-plan.schema.json",
    "media_frame_evidence": ROOT / "contracts/media-frame-evidence.schema.json",
    "media_technical_qc_report": ROOT / "contracts/media-technical-qc-report.schema.json",
    "visual_review_report": ROOT / "contracts/visual-review-report.schema.json",
    "release_gate_report": ROOT / "contracts/release-gate-report.schema.json",
    "clip_prefix_similarity_report": ROOT / "contracts/clip-prefix-similarity-report.schema.json",
    "causal_chain": ROOT / "contracts/causal-chain.schema.json",
    "narrative_outline": ROOT / "contracts/narrative-outline.schema.json",
    "scene_breakdown": ROOT / "contracts/scene-breakdown.schema.json",
    "character_motivation_map": ROOT / "contracts/character-motivation-map.schema.json",
    "story_concept": ROOT / "contracts/story-concept.schema.json",
    "dialogue_script": ROOT / "contracts/dialogue-script.schema.json",
    "narrative_constraints": ROOT / "contracts/narrative-constraints.schema.json",
    "character_bible": ROOT / "contracts/character-bible.schema.json",
    "character_continuity_sheet": ROOT / "contracts/character-continuity-sheet.schema.json",
    "voice_identity_spec": ROOT / "contracts/voice-identity-spec.schema.json",
    "camera_plan": ROOT / "contracts/camera-plan.schema.json",
    "lighting_plan": ROOT / "contracts/lighting-plan.schema.json",
    "spatial_continuity_map": ROOT / "contracts/spatial-continuity-map.schema.json",
    "prop_state_ledger": ROOT / "contracts/prop-state-ledger.schema.json",
    "video_prompt_package": ROOT / "contracts/video-prompt-package.schema.json",
    "timed_shot_instruction": ROOT / "contracts/timed-shot-instruction.schema.json",
    "generation_constraints": ROOT / "contracts/generation-constraints.schema.json",
    "model_compatibility_report": ROOT / "contracts/model-compatibility-report.schema.json",
    "kling_task_manifest": ROOT / "contracts/kling-task-manifest.schema.json",
    "kling_omni_manifest": ROOT / "contracts/kling-omni-manifest.schema.json",
    "kling_asset_preflight": ROOT / "contracts/kling-asset-preflight.schema.json",
    "kling_asset_delivery": ROOT / "contracts/kling-asset-delivery.schema.json",
    "kling_submission_gate": ROOT / "contracts/kling-submission-gate.schema.json",
    "kling_task_submission": ROOT / "contracts/kling-task-submission.schema.json",
    "kling_task_result": ROOT / "contracts/kling-task-result.schema.json",
    "kling_video_download": ROOT / "contracts/kling-video-download.schema.json",
    "kling_video_acceptance_bundle": ROOT / "contracts/kling-video-acceptance-bundle.schema.json",
    "dialogue_track_plan": ROOT / "contracts/dialogue-track-plan.schema.json",
    "audio_mix_spec": ROOT / "contracts/audio-mix-spec.schema.json",
    "edit_decision_list": ROOT / "contracts/edit-decision-list.schema.json",
    "sync_report": ROOT / "contracts/edit-sync-report.schema.json",
    "export_manifest": ROOT / "contracts/export-manifest.schema.json",
    "test_report": ROOT / "contracts/test-report.schema.json",
    "defect_record": ROOT / "contracts/defect-record.schema.json",
    "evidence_bundle": ROOT / "contracts/evidence-bundle.schema.json",
    "release_decision": ROOT / "contracts/release-decision.schema.json",
    "codex_runtime_acceptance": ROOT / "contracts/codex-runtime-acceptance.schema.json",
}


def _pointer(path: Any) -> str:
    parts = [str(part).replace("~", "~0").replace("/", "~1") for part in path]
    return "/" + "/".join(parts) if parts else "/"


def semantic_errors(schema_name: str, data: dict[str, Any]) -> list[str]:
    errors: list[str] = []

    if schema_name == "codex_runtime_acceptance":
        required_skills = {
            "story", "character", "cinematography", "video-prompt",
            "audio-engineering", "editing", "validation",
        }
        discovery = data.get("discovery", {})
        discovered = set(discovery.get("discovered_skills", []))
        invocations = data.get("skill_invocations", [])
        by_skill: dict[str, dict[str, Any]] = {}
        invocation_refs: dict[str, str] = {}
        artifact_owners: dict[str, str] = {}
        for index, invocation in enumerate(invocations):
            invocation_ref = invocation.get("invocation_ref")
            skill = invocation.get("skill")
            if invocation_ref:
                previous_skill = invocation_refs.get(invocation_ref)
                if previous_skill is not None:
                    errors.append(
                        f"skill_invocations reuses invocation_ref {invocation_ref!r} "
                        f"for {previous_skill!r} and {skill!r}"
                    )
                else:
                    invocation_refs[invocation_ref] = skill
            for artifact_ref in invocation.get("artifact_refs", []):
                previous_owner = artifact_owners.get(artifact_ref)
                if previous_owner is not None and previous_owner != skill:
                    errors.append(
                        f"artifact_ref {artifact_ref!r} is claimed by multiple producer skills "
                        f"{previous_owner!r} and {skill!r}"
                    )
                else:
                    artifact_owners[artifact_ref] = skill
            skill = invocation.get("skill")
            if skill in by_skill:
                errors.append(f"skill_invocations contains duplicate entry for {skill!r}")
            else:
                by_skill[skill] = invocation
            if invocation.get("status") == "PASS":
                if not invocation.get("invocation_ref"):
                    errors.append(f"skill_invocations[{index}] PASS requires invocation_ref")
                if not invocation.get("artifact_refs"):
                    errors.append(f"skill_invocations[{index}] PASS requires artifact_refs")
        for skill in sorted(discovered - required_skills):
            errors.append(f"discovery contains unsupported skill {skill!r}")
        for skill in sorted(required_skills - discovered):
            if data.get("overall_status") == "PASS":
                errors.append(f"overall PASS requires runtime discovery of {skill!r}")
        for skill in sorted(required_skills - set(by_skill)):
            if data.get("overall_status") == "PASS":
                errors.append(f"overall PASS requires an invocation record for {skill!r}")
        if data.get("overall_status") == "PASS":
            for skill in sorted(required_skills):
                invocation = by_skill.get(skill)
                if invocation and invocation.get("status") != "PASS":
                    errors.append(f"overall PASS requires {skill!r} invocation status PASS")
            if not discovery.get("evidence_refs"):
                errors.append("overall PASS requires discovery evidence_refs")
            if not discovery.get("scanned_paths"):
                errors.append("overall PASS requires scanned_paths")
        evidence_records = data.get("evidence_records", [])
        evidence_by_id: dict[str, dict[str, Any]] = {}
        for evidence in evidence_records:
            evidence_id = evidence.get("evidence_id")
            if evidence_id in evidence_by_id:
                errors.append(f"evidence_records contains duplicate evidence_id {evidence_id!r}")
            else:
                evidence_by_id[evidence_id] = evidence
        def require_evidence(reference: str, expected_type: str, location: str) -> None:
            evidence = evidence_by_id.get(reference)
            if not evidence:
                errors.append(f"{location} references missing evidence_id {reference!r}")
            elif evidence.get("evidence_type") != expected_type:
                errors.append(f"{location} requires evidence_type {expected_type!r}, got {evidence.get('evidence_type')!r}")
        for index, reference in enumerate(discovery.get("evidence_refs", [])):
            require_evidence(reference, "discovery_log", f"discovery.evidence_refs[{index}]")
            record = evidence_by_id.get(reference, {})
            if record.get("event") != "skill_discovery":
                errors.append("discovery evidence must declare event skill_discovery")
            if record.get("scanned_paths") != discovery.get("scanned_paths"):
                errors.append("discovery evidence scanned_paths must match the report")
            if set(record.get("discovered_skills", [])) != discovered:
                errors.append("discovery evidence discovered_skills must match the report")
            if not isinstance(record.get("raw_output"), str) or not record.get("raw_output").strip():
                errors.append("discovery evidence must preserve non-empty raw_output")
        for index, invocation in enumerate(invocations):
            invocation_ref = invocation.get("invocation_ref", "")
            require_evidence(invocation_ref, "runtime_trace", f"skill_invocations[{index}].invocation_ref")
            trace_record = evidence_by_id.get(invocation_ref, {})
            if trace_record.get("invocation_ref") != invocation_ref or trace_record.get("skill") != invocation.get("skill"):
                errors.append(f"skill_invocations[{index}] runtime_trace must bind to its exact skill and invocation_ref")
            if trace_record.get("event") != "skill_invocation":
                errors.append(f"skill_invocations[{index}] runtime_trace must declare event skill_invocation")
            if trace_record.get("status") != invocation.get("status"):
                errors.append(f"skill_invocations[{index}] runtime_trace status must match skill_invocations status")
            if not isinstance(trace_record.get("raw_output"), str) or not trace_record.get("raw_output").strip():
                errors.append(f"skill_invocations[{index}] runtime_trace must preserve non-empty raw_output")
            for artifact_index, reference in enumerate(invocation.get("artifact_refs", [])):
                require_evidence(reference, "artifact", f"skill_invocations[{index}].artifact_refs[{artifact_index}]")
                artifact_record = evidence_by_id.get(reference, {})
                expected_type = reference.split(":", 2)[2] if reference.count(":") >= 2 else "skill_output"
                if artifact_record.get("producer_skill") != invocation.get("skill"):
                    errors.append(f"artifact {reference!r} producer_skill must match its invocation")
                if artifact_record.get("producer_invocation_ref") != invocation_ref:
                    errors.append(f"artifact {reference!r} producer_invocation_ref must match its invocation")
                if artifact_record.get("artifact_type") != expected_type:
                    errors.append(f"artifact {reference!r} artifact_type must be {expected_type!r}")
        for index, handoff in enumerate(data.get("handoffs", [])):
            require_evidence(handoff.get("artifact_ref", ""), "artifact", f"handoffs[{index}].artifact_ref")
            require_evidence(handoff.get("consumer_invocation_ref", ""), "runtime_trace", f"handoffs[{index}].consumer_invocation_ref")
        condition_decisions = data.get("condition_decisions", [])
        referenced_evidence_ids = set(discovery.get("evidence_refs", []))
        for invocation in invocations:
            referenced_evidence_ids.add(invocation.get("invocation_ref"))
            referenced_evidence_ids.update(invocation.get("artifact_refs", []))
        for decision in condition_decisions:
            referenced_evidence_ids.add(decision.get("decision_ref"))
        for handoff in data.get("handoffs", []):
            for item in handoff.get("artifacts", []):
                referenced_evidence_ids.add(item.get("artifact_ref"))
                referenced_evidence_ids.add(item.get("consumption_evidence_ref"))
            referenced_evidence_ids.add(handoff.get("consumer_invocation_ref"))
        referenced_evidence_ids.discard(None)
        for evidence_id in evidence_by_id:
            if evidence_id not in referenced_evidence_ids:
                errors.append(f"evidence_records contains unreferenced evidence_id {evidence_id!r}")
        catalog_path = Path(__file__).resolve().parents[1] / "contracts" / "module-catalog.json"
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        module_to_skill = {module["module_id"]: module["slug"] for module in catalog["modules"]}
        condition_decisions = data.get("condition_decisions", [])
        decisions_by_id = {item.get("condition_id"): item for item in condition_decisions}
        if len(decisions_by_id) != len(condition_decisions):
            errors.append("condition_decisions contains duplicate condition_id")
        native_audio = decisions_by_id.get("native_audio_generation")
        if data.get("overall_status") == "PASS" and not native_audio:
            errors.append("overall PASS requires an explicit native_audio_generation decision")
        if native_audio:
            require_evidence(native_audio.get("decision_ref", ""), "runtime_trace", "condition_decisions.native_audio_generation.decision_ref")
            decision_evidence = evidence_by_id.get(native_audio.get("decision_ref", ""), {})
            if decision_evidence.get("event") != "condition_decision" or decision_evidence.get("condition_id") != "native_audio_generation":
                errors.append("native_audio_generation decision evidence must be a matching condition_decision runtime trace")
            if not isinstance(decision_evidence.get("raw_output"), str) or not decision_evidence.get("raw_output").strip():
                errors.append("native_audio_generation decision evidence must preserve non-empty raw_output")
            if native_audio.get("selected") and not native_audio.get("capability_verified"):
                errors.append("native_audio_generation selected requires verified model/interface capability")
        expected_edges = {
            (module_to_skill[edge["from"]], module_to_skill[edge["to"]])
            for edge in catalog["handoffs"]
            if edge.get("condition_id") != "native_audio_generation"
        }
        actual_edges = [
            (handoff.get("producer_skill"), handoff.get("consumer_skill"))
            for handoff in data.get("handoffs", [])
        ]
        actual_edge_set = set(actual_edges)
        conditional_edge = ("audio-engineering", "video-prompt")
        if native_audio and native_audio.get("selected") and native_audio.get("capability_verified"):
            expected_edges.add(conditional_edge)
        elif conditional_edge in actual_edge_set:
            errors.append("native_audio_generation handoff requires selected=true and capability_verified=true")
        for producer, consumer in sorted(expected_edges - actual_edge_set):
            if data.get("overall_status") == "PASS":
                errors.append(f"overall PASS requires catalog handoff {producer!r} -> {consumer!r}")
        for producer, consumer in sorted(actual_edge_set - expected_edges):
            if (producer, consumer) not in {("audio-engineering", "video-prompt")}:
                errors.append(f"handoff {producer!r} -> {consumer!r} is not a catalog edge")
        if len(actual_edges) != len(actual_edge_set):
            errors.append("handoffs contains duplicate producer_skill/consumer_skill edge")
        invocation_by_skill = {item.get("skill"): item for item in data.get("skill_invocations", [])}
        for handoff in data.get("handoffs", []):
            producer = handoff.get("producer_skill")
            consumer = handoff.get("consumer_skill")
            edge = next((item for item in catalog["handoffs"]
                         if module_to_skill[item["from"]] == producer
                         and module_to_skill[item["to"]] == consumer), None)
            if not edge:
                continue
            declared = set(edge.get("required_artifact_types", []))
            items = handoff.get("artifacts", [])
            types = [item.get("artifact_type") for item in items]
            if len(types) != len(set(types)):
                errors.append(f"handoff {producer!r} -> {consumer!r} contains duplicate artifact_type")
            if set(types) != declared:
                errors.append(
                    f"handoff {producer!r} -> {consumer!r} artifacts must exactly cover required types; "
                    f"missing={sorted(declared - set(types))}, extra={sorted(set(types) - declared)}"
                )
            producer_invocation = invocation_by_skill.get(producer, {})
            consumer_invocation = invocation_by_skill.get(consumer, {})
            producer_refs = set(producer_invocation.get("artifact_refs", []))
            consumer_refs = set(consumer_invocation.get("consumed_artifact_refs", []))
            for item in items:
                artifact_ref = item.get("artifact_ref")
                if artifact_ref not in producer_refs:
                    errors.append(f"handoff artifact {artifact_ref!r} is not declared by producer {producer!r}")
                require_evidence(artifact_ref, "artifact", f"handoff {producer}->{consumer} artifact_ref")
                if artifact_ref not in consumer_refs:
                    errors.append(f"consumer {consumer!r} did not record reading artifact {artifact_ref!r}")
                consumption_ref = item.get("consumption_evidence_ref", "")
                require_evidence(consumption_ref, "handoff_trace",
                                 f"handoff {producer}->{consumer} consumption_evidence_ref")
                consumption_record = evidence_by_id.get(consumption_ref, {})
                if consumption_record.get("consumer_invocation_ref") != consumer_invocation.get("invocation_ref"):
                    errors.append(
                        f"handoff {producer}->{consumer} consumption evidence must bind to the consumer invocation"
                    )
                if consumption_record.get("producer_invocation_ref") != producer_invocation.get("invocation_ref"):
                    errors.append(
                        f"handoff {producer}->{consumer} consumption evidence must bind to the producer invocation"
                    )
                if consumption_record.get("artifact_ref") != artifact_ref:
                    errors.append(
                        f"handoff {producer}->{consumer} consumption evidence must identify the exact artifact"
                    )
                if consumption_record.get("event") != "artifact_read":
                    errors.append(
                        f"handoff {producer}->{consumer} consumption evidence must record artifact_read"
                    )
                artifact_record = evidence_by_id.get(artifact_ref, {})
                if artifact_record.get("producer_skill") != producer:
                    errors.append(f"handoff artifact {artifact_ref!r} evidence producer_skill must match {producer!r}")
                if artifact_record.get("artifact_type") != item.get("artifact_type"):
                    errors.append(f"handoff artifact {artifact_ref!r} evidence artifact_type must match the handoff")
                if consumption_record.get("content_sha256") != artifact_record.get("sha256"):
                    errors.append(f"handoff {producer}->{consumer} consumption evidence must bind the consumed content SHA-256")
        invocation_by_ref = {
            item.get("invocation_ref"): item
            for item in invocations if item.get("invocation_ref")
        }
        for index, handoff in enumerate(data.get("handoffs", [])):
            producer = by_skill.get(handoff.get("producer_skill"), {})
            consumer = invocation_by_ref.get(handoff.get("consumer_invocation_ref"))
            if handoff.get("status") == "PASS":
                if handoff.get("artifact_ref") not in producer.get("artifact_refs", []):
                    errors.append(
                        f"handoffs[{index}] PASS artifact_ref must be listed by its producer invocation"
                    )
                if not consumer or consumer.get("skill") != handoff.get("consumer_skill"):
                    errors.append(
                        f"handoffs[{index}] consumer_invocation_ref must identify an invocation of consumer_skill"
                    )
        if data.get("overall_status") == "PASS":
            for index, handoff in enumerate(data.get("handoffs", [])):
                if handoff.get("status") != "PASS":
                    errors.append(f"overall PASS requires handoffs[{index}] status PASS")

    if schema_name == "module_envelope":
        if data.get("status") == "PASS":
            results = data.get("validation_results", [])
            if not results:
                errors.append("PASS envelope must contain at least one validation_result")
            for index, result in enumerate(results):
                if result.get("status") != "PASS":
                    errors.append(
                        f"validation_results[{index}] is {result.get('status')!r}; "
                        "a PASS envelope requires every listed result to be PASS"
                    )
                if not result.get("evidence_refs"):
                    errors.append(
                        f"validation_results[{index}] has no evidence_refs; "
                        "PASS requires traceable evidence"
                    )
            if data.get("errors"):
                errors.append("PASS envelope must not contain unresolved errors")

        artifact_ids = [
            item.get("artifact_id")
            for item in data.get("artifacts", [])
            if isinstance(item, dict)
        ]
        if len(artifact_ids) != len(set(artifact_ids)):
            errors.append("artifacts contains duplicate artifact_id values")

    elif schema_name == "causal_chain":
        events = data.get("events", [])
        ids = [event.get("event_id") for event in events if isinstance(event, dict)]
        sequences = [event.get("sequence") for event in events if isinstance(event, dict)]
        if len(ids) != len(set(ids)):
            errors.append("event_id values must be unique")
        if len(sequences) != len(set(sequences)):
            errors.append("event sequence values must be unique")
        if sequences and sorted(sequences) != list(range(1, len(sequences) + 1)):
            errors.append("event sequence values must be contiguous from 1")
        known = set(ids)
        for index, event in enumerate(events):
            if not isinstance(event, dict):
                continue
            for cause_id in event.get("cause_event_ids", []):
                if cause_id not in known:
                    errors.append(f"events[{index}] references unknown cause_event_id {cause_id!r}")
                elif cause_id == event.get("event_id"):
                    errors.append(f"events[{index}] cannot cite itself as a cause")
                else:
                    cause = next((item for item in events if item.get("event_id") == cause_id), None)
                    if cause and cause.get("sequence", 0) >= event.get("sequence", 0):
                        errors.append(f"events[{index}] cause {cause_id!r} must precede its consequence")
        if events and events[0].get("event_type") != "initial_state":
            errors.append("first causal-chain event must be initial_state")
        if any(event.get("event_type") == "initial_state" for event in events[1:]):
            errors.append("initial_state may appear only as the first event")

    elif schema_name == "narrative_outline":
        beats = data.get("beats", [])
        ids = [beat.get("beat_id") for beat in beats if isinstance(beat, dict)]
        sequences = [beat.get("sequence") for beat in beats if isinstance(beat, dict)]
        if len(ids) != len(set(ids)):
            errors.append("beat_id values must be unique")
        if len(sequences) != len(set(sequences)):
            errors.append("beat sequence values must be unique")
        if sequences and sorted(sequences) != list(range(1, len(sequences) + 1)):
            errors.append("beat sequence values must be contiguous from 1")
        known = set(ids)
        for index, beat in enumerate(beats):
            if not isinstance(beat, dict):
                continue
            for predecessor in beat.get("causal_predecessor_ids", []):
                if predecessor not in known:
                    errors.append(f"beats[{index}] references unknown causal predecessor {predecessor!r}")
                elif predecessor == beat.get("beat_id"):
                    errors.append(f"beats[{index}] cannot be its own causal predecessor")
                else:
                    prior = next((item for item in beats if item.get("beat_id") == predecessor), None)
                    if prior and prior.get("sequence", 0) >= beat.get("sequence", 0):
                        errors.append(f"beats[{index}] predecessor {predecessor!r} must occur earlier")

    elif schema_name == "scene_breakdown":
        scenes = data.get("scenes", [])
        ids = [scene.get("scene_id") for scene in scenes if isinstance(scene, dict)]
        sequences = [scene.get("sequence") for scene in scenes if isinstance(scene, dict)]
        if len(ids) != len(set(ids)):
            errors.append("scene_id values must be unique")
        if len(sequences) != len(set(sequences)):
            errors.append("scene sequence values must be unique")
        if sequences and sorted(sequences) != list(range(1, len(sequences) + 1)):
            errors.append("scene sequence values must be contiguous from 1")
        known = set(ids)
        by_id = {scene.get("scene_id"): scene for scene in scenes if isinstance(scene, dict)}
        for index, scene in enumerate(scenes):
            if not isinstance(scene, dict):
                continue
            for predecessor in scene.get("causal_predecessor_scene_ids", []):
                if predecessor not in known:
                    errors.append(f"scenes[{index}] references unknown predecessor scene {predecessor!r}")
                elif predecessor == scene.get("scene_id"):
                    errors.append(f"scenes[{index}] cannot be its own causal predecessor")
                elif by_id[predecessor].get("sequence", 0) >= scene.get("sequence", 0):
                    errors.append(f"scenes[{index}] predecessor {predecessor!r} must occur earlier")
            if scene.get("beginning_state") == scene.get("ending_state") and scene.get("narrative_function") not in {"transition", "other"}:
                errors.append(f"scenes[{index}] must describe a meaningful state change or use transition/other")
        if scenes and scenes[0].get("causal_predecessor_scene_ids"):
            errors.append("first scene cannot have an in-document predecessor")

    elif schema_name == "character_motivation_map":
        characters = data.get("characters", [])
        character_ids = [item.get("character_id") for item in characters if isinstance(item, dict)]
        if len(character_ids) != len(set(character_ids)):
            errors.append("character_id values must be unique")
        for index, character in enumerate(characters):
            if not isinstance(character, dict):
                continue
            decisions = character.get("decision_logic", [])
            triggers = [item.get("trigger") for item in decisions if isinstance(item, dict)]
            if len(triggers) != len(set(triggers)):
                errors.append(f"characters[{index}] decision triggers must be unique; merge duplicate decision entries")
            for decision_index, decision in enumerate(decisions):
                if not isinstance(decision, dict):
                    continue
                options = decision.get("perceived_options", [])
                chosen = decision.get("chosen_action")
                if options and chosen not in options:
                    errors.append(
                        f"characters[{index}].decision_logic[{decision_index}] chosen_action "
                        "must be one of the character's perceived_options"
                    )
            knowledge = character.get("knowledge_state", [])
            knowledge_sequences = [
                item.get("known_from_sequence") for item in knowledge if isinstance(item, dict)
            ]
            if knowledge_sequences != sorted(knowledge_sequences):
                errors.append(f"characters[{index}] knowledge_state must be ordered by known_from_sequence")
            if len(knowledge_sequences) != len(set(knowledge_sequences)):
                errors.append(f"characters[{index}] knowledge_state known_from_sequence values must be unique")

    elif schema_name == "dialogue_script":
        scene_ids = [scene.get("scene_id") for scene in data.get("scenes", []) if isinstance(scene, dict)]
        if len(scene_ids) != len(set(scene_ids)):
            errors.append("scene_id values must be unique")
        for scene_index, scene in enumerate(data.get("scenes", [])):
            if not isinstance(scene, dict):
                continue
            beats = scene.get("beats", [])
            beat_ids = [beat.get("beat_id") for beat in beats if isinstance(beat, dict)]
            sequences = [beat.get("sequence") for beat in beats if isinstance(beat, dict)]
            if len(beat_ids) != len(set(beat_ids)):
                errors.append(f"scenes[{scene_index}] beat_id values must be unique")
            if len(sequences) != len(set(sequences)):
                errors.append(f"scenes[{scene_index}] beat sequence values must be unique")
            if sequences and sorted(sequences) != list(range(1, len(sequences) + 1)):
                errors.append(f"scenes[{scene_index}] beat sequence values must be contiguous from 1")
            known = set(beat_ids)
            by_id = {beat.get("beat_id"): beat for beat in beats if isinstance(beat, dict)}
            for beat_index, beat in enumerate(beats):
                if not isinstance(beat, dict):
                    continue
                if not beat.get("text", "").strip() and not beat.get("is_nonverbal", False):
                    errors.append(f"scenes[{scene_index}].beats[{beat_index}] empty dialogue must be explicitly nonverbal")
                for response_id in beat.get("response_to_beat_ids", []):
                    if response_id not in known:
                        errors.append(f"scenes[{scene_index}].beats[{beat_index}] references unknown response beat {response_id!r}")
                    elif response_id == beat.get("beat_id"):
                        errors.append(f"scenes[{scene_index}].beats[{beat_index}] cannot respond to itself")
                    elif by_id[response_id].get("sequence", 0) >= beat.get("sequence", 0):
                        errors.append(f"scenes[{scene_index}].beats[{beat_index}] response target must occur earlier")

    elif schema_name == "narrative_constraints":
        constraints = data.get("constraints", [])
        ids = [item.get("constraint_id") for item in constraints if isinstance(item, dict)]
        if len(ids) != len(set(ids)):
            errors.append("constraint_id values must be unique")
        critical_categories = {"character_identity", "wardrobe", "prop_state", "spatial_continuity", "temporal_continuity", "physical_realism"}
        for index, item in enumerate(constraints):
            if not isinstance(item, dict):
                continue
            if item.get("severity") == "critical" and item.get("validation_method", "").strip().lower() in {"none", "not applicable", "n/a"}:
                errors.append(f"constraints[{index}] critical constraints must declare a concrete validation_method")
            if item.get("category") in critical_categories and not item.get("applies_to_ids"):
                errors.append(f"constraints[{index}] continuity/identity constraints must identify applies_to_ids")
            if item.get("enforcement_method", "").strip().lower() in {"none", "unspecified", "tbd"}:
                errors.append(f"constraints[{index}] must specify an enforcement_method")

    elif schema_name == "character_bible":
        characters = data.get("characters", [])
        ids = [item.get("character_id") for item in characters if isinstance(item, dict)]
        if len(ids) != len(set(ids)):
            errors.append("character_id values must be unique")
        known = set(ids)
        for index, character in enumerate(characters):
            if not isinstance(character, dict):
                continue
            anchors = character.get("identity_anchors", [])
            if len(anchors) != len(set(anchors)):
                errors.append(f"characters[{index}] identity_anchors must be unique")
            relationship_targets = [
                relationship.get("other_character_id")
                for relationship in character.get("relationships", [])
                if isinstance(relationship, dict)
            ]
            if len(relationship_targets) != len(set(relationship_targets)):
                errors.append(f"characters[{index}] relationship targets must be unique")
            for target in relationship_targets:
                if target not in known:
                    errors.append(f"characters[{index}] references unknown relationship character {target!r}")
                elif target == character.get("character_id"):
                    errors.append(f"characters[{index}] cannot define a relationship to itself")

    elif schema_name == "character_continuity_sheet":
        characters = data.get("characters", [])
        character_ids = [item.get("character_id") for item in characters if isinstance(item, dict)]
        if len(character_ids) != len(set(character_ids)):
            errors.append("character_id values must be unique")
        for character_index, character in enumerate(characters):
            if not isinstance(character, dict):
                continue
            states = character.get("states", [])
            state_ids = [item.get("state_id") for item in states if isinstance(item, dict)]
            sequences = [item.get("sequence") for item in states if isinstance(item, dict)]
            if len(state_ids) != len(set(state_ids)):
                errors.append(f"characters[{character_index}] state_id values must be unique")
            if len(sequences) != len(set(sequences)):
                errors.append(f"characters[{character_index}] state sequence values must be unique")
            if sequences and sorted(sequences) != list(range(1, len(sequences) + 1)):
                errors.append(f"characters[{character_index}] state sequence must be contiguous from 1")
            seen_states = set()
            for state_index, state in enumerate(states):
                if not isinstance(state, dict):
                    continue
                previous = state.get("previous_state_id")
                if state_index == 0 and previous is not None:
                    errors.append(f"characters[{character_index}] first state cannot have previous_state_id")
                elif state_index > 0 and previous != states[state_index - 1].get("state_id"):
                    errors.append(f"characters[{character_index}].states[{state_index}] previous_state_id must reference the immediately preceding state")
                if state.get("state_id") in seen_states:
                    errors.append(f"characters[{character_index}] duplicate state_id {state.get('state_id')!r}")
                seen_states.add(state.get("state_id"))

    elif schema_name == "voice_identity_spec":
        voices = data.get("voices", [])
        voice_ids = [item.get("voice_id") for item in voices if isinstance(item, dict)]
        character_ids = [item.get("character_id") for item in voices if isinstance(item, dict)]
        if len(voice_ids) != len(set(voice_ids)):
            errors.append("voice_id values must be unique")
        if len(character_ids) != len(set(character_ids)):
            errors.append("each character_id must have exactly one canonical voice identity")
        for index, voice in enumerate(voices):
            if not isinstance(voice, dict):
                continue
            anchors = voice.get("consistency_anchors", [])
            if len(anchors) != len(set(anchors)):
                errors.append(f"voices[{index}] consistency_anchors must be unique")
            if not voice.get("reference_basis", "").strip():
                errors.append(f"voices[{index}] must explain the basis for this voice identity")

    elif schema_name == "prop_state_ledger":
        props = data.get("props", [])
        prop_ids = [item.get("prop_id") for item in props if isinstance(item, dict)]
        if len(prop_ids) != len(set(prop_ids)):
            errors.append("prop_id values must be unique")
        for prop_index, prop in enumerate(props):
            if not isinstance(prop, dict):
                continue
            transitions = prop.get("state_transitions", [])
            transition_ids = [item.get("transition_id") for item in transitions if isinstance(item, dict)]
            sequences = [item.get("sequence") for item in transitions if isinstance(item, dict)]
            if len(transition_ids) != len(set(transition_ids)):
                errors.append(f"props[{prop_index}] transition_id values must be unique")
            if len(sequences) != len(set(sequences)):
                errors.append(f"props[{prop_index}] transition sequence values must be unique")
            if sequences and sorted(sequences) != list(range(1, len(sequences) + 1)):
                errors.append(f"props[{prop_index}] transition sequence must be contiguous from 1")
            previous_state = prop.get("initial_state")
            for transition_index, transition in enumerate(transitions):
                if not isinstance(transition, dict):
                    continue
                if transition.get("from_state") != previous_state:
                    errors.append(
                        f"props[{prop_index}].state_transitions[{transition_index}] "
                        "from_state must match the preceding state"
                    )
                if transition.get("to_state") == transition.get("from_state"):
                    errors.append(
                        f"props[{prop_index}].state_transitions[{transition_index}] "
                        "must change the prop state"
                    )
                previous_state = transition.get("to_state")
            anchors = prop.get("continuity_anchors", [])
            if len(anchors) != len(set(anchors)):
                errors.append(f"props[{prop_index}] continuity_anchors must be unique")

    elif schema_name == "audio_cue":
        start, end = data.get("start_time"), data.get("end_time")
        if isinstance(start, (int, float)) and isinstance(end, (int, float)) and end <= start:
            errors.append("end_time must be greater than start_time")
        sync = data.get("synchronization")
        if isinstance(sync, dict):
            measured = sync.get("measured_offset")
            expected = sync.get("expected_offset")
            tolerance = sync.get("tolerance")
            if sync.get("verification_status") == "PASS" and measured is None:
                errors.append("synchronization PASS requires measured_offset")
            if measured is not None and expected is not None and isinstance(tolerance, (int, float)):
                if abs(measured - expected) > tolerance:
                    errors.append(
                        "measured_offset exceeds tolerance from expected_offset "
                        f"({measured} vs {expected}, tolerance {tolerance})"
                    )

    elif schema_name == "video_prompt_package":
        shots = data.get("shots", [])
        shot_ids = [item.get("shot_id") for item in shots if isinstance(item, dict)]
        sequences = [item.get("sequence") for item in shots if isinstance(item, dict)]
        if len(shot_ids) != len(set(shot_ids)):
            errors.append("shot_id values must be unique")
        if len(sequences) != len(set(sequences)) or (sequences and sorted(sequences) != list(range(1, len(sequences) + 1))):
            errors.append("shot sequence values must be unique and contiguous from 1")
        target = data.get("target", {})
        if target.get("model_version_status") == "verified" and not target.get("model_version"):
            errors.append("verified model_version_status requires an exact model_version")
        for index, shot in enumerate(shots):
            if not isinstance(shot, dict):
                continue
            prompt = shot.get("canonical_prompt", "")
            provider_prompt = shot.get("provider_prompt", prompt)
            if shot.get("prompt_character_count") is not None and shot["prompt_character_count"] != len(prompt):
                errors.append(f"shots[{index}].prompt_character_count must equal the canonical_prompt character count")
            if shot.get("provider_prompt_character_count") is not None and shot["provider_prompt_character_count"] != len(provider_prompt):
                errors.append(f"shots[{index}].provider_prompt_character_count must equal the exact provider prompt character count")

    elif schema_name == "timed_shot_instruction":
        shots = data.get("shots", [])
        shot_ids = [item.get("shot_id") for item in shots if isinstance(item, dict)]
        sequences = [item.get("sequence") for item in shots if isinstance(item, dict)]
        if len(shot_ids) != len(set(shot_ids)):
            errors.append("shot_id values must be unique")
        if len(sequences) != len(set(sequences)) or (sequences and sorted(sequences) != list(range(1, len(sequences) + 1))):
            errors.append("shot sequence values must be unique and contiguous from 1")
        if sequences and sequences != list(range(1, len(sequences) + 1)):
            errors.append("shot array order must match contiguous sequence values starting at 1")
        previous_end = 0.0
        allow_gaps = data.get("allow_declared_gaps", False)
        for shot_index, shot in enumerate(shots):
            if not isinstance(shot, dict):
                continue
            start, end = shot.get("start"), shot.get("end")
            prefix = f"shots[{shot_index}]"
            if isinstance(start, (int, float)) and isinstance(end, (int, float)):
                if end <= start:
                    errors.append(f"{prefix}.end must be greater than start")
                if end > data.get("total_duration", end):
                    errors.append(f"{prefix} exceeds total_duration")
                if start < previous_end:
                    errors.append(f"{prefix} overlaps or precedes the previous shot")
                elif shot_index > 0 and not allow_gaps and start != previous_end:
                    errors.append(f"{prefix} leaves an undeclared gap after the previous shot")
                if data.get("timebase") == "frames" and (not float(start).is_integer() or not float(end).is_integer()):
                    errors.append(f"{prefix} frame-based boundaries must be integers")
                if shot_index == 0 and not allow_gaps and start != 0:
                    errors.append("first shot must start at zero unless allow_declared_gaps is true")
                previous_end = max(previous_end, end)
            phase_ids = [p.get("phase_id") for p in shot.get("action_phases", []) if isinstance(p, dict)]
            if len(phase_ids) != len(set(phase_ids)):
                errors.append(f"{prefix} phase_id values must be unique")
            phases = [p for p in shot.get("action_phases", []) if isinstance(p, dict)]
            for phase_index, phase in enumerate(phases):
                pstart, pend = phase.get("start"), phase.get("end")
                if isinstance(pstart, (int, float)) and isinstance(pend, (int, float)):
                    if pend <= pstart or pstart < start or pend > end:
                        errors.append(f"{prefix}.action_phases[{phase_index}] must have a positive interval inside its shot")
                    if data.get("timebase") == "frames" and (not float(pstart).is_integer() or not float(pend).is_integer()):
                        errors.append(f"{prefix}.action_phases[{phase_index}] frame boundaries must be integers")
                    for prior_index, prior in enumerate(phases[:phase_index]):
                        prior_start, prior_end = prior.get("start"), prior.get("end")
                        overlaps = isinstance(prior_start, (int, float)) and isinstance(prior_end, (int, float)) and pstart < prior_end and prior_start < pend
                        same_parallel_group = phase.get("simultaneous_group") and phase.get("simultaneous_group") == prior.get("simultaneous_group")
                        if overlaps and not same_parallel_group:
                            errors.append(f"{prefix}.action_phases[{phase_index}] overlaps another phase without a shared simultaneous_group")
            camera = shot.get("camera_timing", {})
            if isinstance(camera, dict):
                cstart, cend = camera.get("start"), camera.get("end")
                if isinstance(cstart, (int, float)) and isinstance(cend, (int, float)):
                    if cend <= cstart or cstart < start or cend > end:
                        errors.append(f"{prefix}.camera_timing must have a positive interval inside its shot")
                    if data.get("timebase") == "frames" and (not float(cstart).is_integer() or not float(cend).is_integer()):
                        errors.append(f"{prefix}.camera_timing frame boundaries must be integers")
        if shots and not allow_gaps and previous_end != data.get("total_duration"):
            errors.append("last shot must end at total_duration unless allow_declared_gaps is true")

    elif schema_name == "generation_constraints":
        constraints = data.get("constraints", [])
        ids = [item.get("constraint_id") for item in constraints if isinstance(item, dict)]
        if len(ids) != len(set(ids)):
            errors.append("constraint_id values must be unique")
        known_shots = set(data.get("shot_ids", []))
        for index, item in enumerate(constraints):
            if not isinstance(item, dict):
                continue
            unknown = sorted(set(item.get("applies_to_shot_ids", [])) - known_shots)
            if unknown:
                errors.append(f"constraints[{index}] references undeclared shot IDs: {', '.join(unknown)}")
            if item.get("severity") == "hard" and item.get("failure_behavior") == "allow_with_warning":
                errors.append(f"constraints[{index}] hard constraints cannot use allow_with_warning")
            if item.get("failure_behavior") == "fallback_route" and not item.get("fallback_instruction"):
                errors.append(f"constraints[{index}] fallback_route requires fallback_instruction")

    elif schema_name == "model_compatibility_report":
        requirements = data.get("requirements", [])
        ids = [item.get("requirement_id") for item in requirements if isinstance(item, dict)]
        if len(ids) != len(set(ids)):
            errors.append("requirement_id values must be unique")
        by_id = {item.get("requirement_id"): item for item in requirements if isinstance(item, dict)}
        for index, item in enumerate(requirements):
            if not isinstance(item, dict):
                continue
            status = item.get("status")
            evidence_status = item.get("evidence_status")
            evidence_refs = item.get("evidence_refs", [])
            if status in {"SUPPORTED", "UNSUPPORTED", "CONDITIONAL"} and (evidence_status != "verified" or not evidence_refs):
                errors.append(f"requirements[{index}] {status} requires verified evidence_refs")
            if evidence_status in {"user_reported", "not_verified"} and status != "UNKNOWN":
                errors.append(f"requirements[{index}] unverified/user-reported evidence must remain UNKNOWN")
            if status == "CONDITIONAL" and not item.get("conditions"):
                errors.append(f"requirements[{index}] CONDITIONAL requires explicit conditions")
        required = [item for item in requirements if isinstance(item, dict) and item.get("criticality") == "required"]
        adaptations = data.get("adaptations", [])
        adaptation_ids = [item.get("requirement_id") for item in adaptations if isinstance(item, dict)]
        if len(adaptation_ids) != len(set(adaptation_ids)):
            errors.append("adaptation requirement_id values must be unique")
        for index, adaptation in enumerate(adaptations):
            if adaptation.get("requirement_id") not in by_id:
                errors.append(f"adaptations[{index}] references an undeclared requirement_id")
        if not required:
            errors.append("model compatibility report requires at least one required capability")
        for item in required:
            if item.get("status") == "CONDITIONAL":
                adaptation = next((entry for entry in adaptations if entry.get("requirement_id") == item.get("requirement_id")), None)
                if not adaptation or not adaptation.get("preserves_intent"):
                    errors.append(f"required conditional capability {item.get('requirement_id')!r} needs an intent-preserving adaptation")
        if data.get("overall_status") == "READY_WITH_ADAPTATIONS" and not adaptations:
            errors.append("READY_WITH_ADAPTATIONS requires at least one explicit adaptation")

        # Derive the one valid overall status; do not let an unrelated adaptation
        # hide an unknown required capability or let UNKNOWN mask a hard blocker.
        route = data.get("target_route", {})
        route_identity_verified = (
            route.get("model_version_status") == "verified"
            and bool(route.get("model_version"))
            and route.get("interface") != "unknown"
        )
        if (
            data.get("verification_scope") == "not_checked"
            or not route_identity_verified
        ):
            expected_overall = "UNKNOWN"
        elif any(
            item.get("status") == "UNSUPPORTED" and item.get("evidence_status") == "verified"
            for item in required
        ):
            expected_overall = "BLOCKED"
        elif any(
            item.get("status") == "UNKNOWN" or item.get("evidence_status") != "verified"
            for item in required
        ):
            expected_overall = "UNKNOWN"
        elif any(item.get("status") == "CONDITIONAL" for item in required) or adaptations:
            expected_overall = "READY_WITH_ADAPTATIONS"
        else:
            expected_overall = "READY"
        if data.get("overall_status") != expected_overall:
            errors.append(
                f"overall_status must be {expected_overall} for the required capability evidence and adaptations"
            )
        route = data.get("target_route", {})
        if route.get("model_version_status") == "verified" and not route.get("model_version"):
            errors.append("verified target model_version_status requires an exact model_version")

    elif schema_name == "dialogue_track_plan":
        tracks = data.get("tracks", [])
        track_ids = [track.get("track_id") for track in tracks if isinstance(track, dict)]
        if len(track_ids) != len(set(track_ids)):
            errors.append("track_id values must be unique")
        line_ids = []
        for track_index, track in enumerate(tracks):
            if not isinstance(track, dict):
                continue
            lines = track.get("lines", [])
            ids = [line.get("line_id") for line in lines if isinstance(line, dict)]
            if len(ids) != len(set(ids)):
                errors.append(f"tracks[{track_index}] line_id values must be unique")
            line_ids.extend(ids)
            previous_start = -1.0
            for line_index, line in enumerate(lines):
                if not isinstance(line, dict):
                    continue
                start, end = line.get("start"), line.get("end")
                if isinstance(start, (int, float)) and isinstance(end, (int, float)):
                    if end <= start:
                        errors.append(f"tracks[{track_index}].lines[{line_index}] end must be greater than start")
                    if start < previous_start:
                        errors.append(f"tracks[{track_index}].lines must be ordered by start time")
                    previous_start = start
                    for prior_index, prior in enumerate(lines[:line_index]):
                        if not isinstance(prior, dict):
                            continue
                        prior_start, prior_end = prior.get("start"), prior.get("end")
                        overlaps = isinstance(prior_start, (int, float)) and isinstance(prior_end, (int, float)) and start < prior_end and prior_start < end
                        same_overlap_group = line.get("overlap_group") and line.get("overlap_group") == prior.get("overlap_group")
                        if overlaps and not same_overlap_group:
                            errors.append(f"tracks[{track_index}].lines[{line_index}] overlaps another line without a shared overlap_group")
                    if data.get("duration") is not None and end > data["duration"]:
                        errors.append(f"tracks[{track_index}].lines[{line_index}] exceeds declared duration")
                    if data.get("timebase", {}).get("unit") == "frames" and (not float(start).is_integer() or not float(end).is_integer()):
                        errors.append(f"tracks[{track_index}].lines[{line_index}] frame boundaries must be integers")
                if not line.get("exact_text", "").strip() and not line.get("is_nonverbal"):
                    errors.append(f"tracks[{track_index}].lines[{line_index}] empty text must be explicitly nonverbal")
        if len(line_ids) != len(set(line_ids)):
            errors.append("line_id values must be unique across all tracks")
        if data.get("timebase", {}).get("unit") == "frames" and not data.get("timebase", {}).get("frame_rate_fps"):
            errors.append("frame-based dialogue plan requires timebase.frame_rate_fps")

    elif schema_name == "audio_mix_spec":
        stems = data.get("stems", [])
        stem_ids = [stem.get("stem_id") for stem in stems if isinstance(stem, dict)]
        if len(stem_ids) != len(set(stem_ids)):
            errors.append("stem_id values must be unique")
        known_stems = set(stem_ids)
        routed = data.get("master_bus", {}).get("routing_stem_ids", [])
        if set(routed) != known_stems:
            errors.append("master_bus routing_stem_ids must include every declared stem exactly once")
        for index, stem in enumerate(stems):
            if not isinstance(stem, dict):
                continue
            if stem.get("bus_id") != data.get("master_bus", {}).get("bus_id"):
                errors.append(f"stems[{index}].bus_id must reference the declared master bus")
            for point_index, point in enumerate(stem.get("automation", [])):
                if isinstance(point, dict) and data.get("timebase") == "frames" and not float(point.get("time", 0)).is_integer():
                    errors.append(f"stems[{index}].automation[{point_index}] frame time must be an integer")
        if data.get("timebase") == "frames" and not data.get("frame_rate_fps"):
            errors.append("frame-based mix spec requires frame_rate_fps")

    elif schema_name == "edit_decision_list":
        decisions = data.get("decisions", [])
        ids = [item.get("decision_id") for item in decisions if isinstance(item, dict)]
        clips = [item.get("clip_id") for item in decisions if isinstance(item, dict)]
        sequences = [item.get("sequence") for item in decisions if isinstance(item, dict)]
        if len(ids) != len(set(ids)):
            errors.append("decision_id values must be unique")
        if len(clips) != len(set(clips)):
            errors.append("clip_id values must be unique in the edit decision list")
        if len(sequences) != len(set(sequences)) or sequences != list(range(1, len(sequences) + 1)):
            errors.append("decision sequence values must be unique, ordered, and contiguous from 1")
        source_ref_items = [item for item in data.get("source_asset_refs", []) if isinstance(item, dict)]
        source_ref_ids = [item.get("asset_id") for item in source_ref_items]
        if len(source_ref_ids) != len(set(source_ref_ids)):
            errors.append("source_asset_refs asset_id values must be unique")
        source_refs = {item.get("asset_id"): item for item in source_ref_items}
        previous_by_track = {}
        for index, item in enumerate(decisions):
            if not isinstance(item, dict):
                continue
            prefix = f"decisions[{index}]"
            source = source_refs.get(item.get("source_asset_id"))
            if source is None:
                errors.append(f"{prefix} references undeclared source_asset_id")
            elif source.get("version") != item.get("source_asset_version"):
                errors.append(f"{prefix} source asset version does not match source_asset_refs")
            source_in, source_out = item.get("source_in"), item.get("source_out")
            timeline_start, timeline_end = item.get("timeline_start"), item.get("timeline_end")
            if isinstance(source_in, (int, float)) and isinstance(source_out, (int, float)) and source_out <= source_in:
                errors.append(f"{prefix}.source_out must be greater than source_in")
            if isinstance(timeline_start, (int, float)) and isinstance(timeline_end, (int, float)):
                if timeline_end <= timeline_start:
                    errors.append(f"{prefix}.timeline_end must be greater than timeline_start")
                if timeline_end > data.get("total_duration", timeline_end):
                    errors.append(f"{prefix} exceeds total_duration")
                prior = previous_by_track.get(item.get("track_id"))
                if prior and timeline_start < prior:
                    errors.append(f"{prefix} is not ordered on its timeline track")
                previous_by_track[item.get("track_id")] = timeline_start
                if data.get("timebase", {}).get("unit") == "frames" and (not float(timeline_start).is_integer() or not float(timeline_end).is_integer()):
                    errors.append(f"{prefix} frame boundaries must be integers")
            if data.get("timebase", {}).get("unit") == "frames" and isinstance(source_in, (int, float)) and isinstance(source_out, (int, float)) and (not float(source_in).is_integer() or not float(source_out).is_integer()):
                errors.append(f"{prefix} source frame boundaries must be integers")
            for transition_key in ("transition_in", "transition_out"):
                transition = item.get(transition_key)
                if isinstance(transition, dict) and isinstance(timeline_start, (int, float)) and isinstance(timeline_end, (int, float)) and transition.get("duration", 0) > timeline_end - timeline_start:
                    errors.append(f"{prefix}.{transition_key} duration exceeds clip duration")

    elif schema_name == "sync_report":
        results = data.get("results", [])
        ids = [item.get("event_id") for item in results if isinstance(item, dict)]
        if len(ids) != len(set(ids)):
            errors.append("sync event_id values must be unique")
        statuses = []
        for index, item in enumerate(results):
            if not isinstance(item, dict):
                continue
            status = item.get("verification_status")
            statuses.append(status)
            if status in {"PASS", "FAIL"}:
                if not item.get("evidence_refs"):
                    errors.append(f"results[{index}] {status} requires evidence_refs")
                if not item.get("measurement_method"):
                    errors.append(f"results[{index}] {status} requires a measurement_method")
                visual, audio, measured = item.get("visual_event_time"), item.get("audio_event_time"), item.get("measured_offset")
                if not all(isinstance(value, (int, float)) for value in (visual, audio, measured)):
                    errors.append(f"results[{index}] {status} requires visual_event_time, audio_event_time, and measured_offset")
                else:
                    calculated = audio - visual
                    if abs(calculated - measured) > 1e-6:
                        errors.append(f"results[{index}].measured_offset must equal audio_event_time - visual_event_time")

                    report_timebase = data.get("timebase", {})
                    report_unit = report_timebase.get("unit", "seconds")
                    frame_rate = report_timebase.get("frame_rate_fps")
                    measurement_unit = item.get("measurement_unit", report_unit)

                    def _to_seconds(value: float, unit: str) -> float | None:
                        if unit == "seconds":
                            return float(value)
                        if unit == "milliseconds":
                            return float(value) / 1000.0
                        if unit == "frames":
                            if not isinstance(frame_rate, (int, float)) or frame_rate <= 0:
                                return None
                            return float(value) / float(frame_rate)
                        return None

                    def _from_seconds(value: float, unit: str) -> float | None:
                        if unit == "seconds":
                            return float(value)
                        if unit == "milliseconds":
                            return float(value) * 1000.0
                        if unit == "frames":
                            if not isinstance(frame_rate, (int, float)) or frame_rate <= 0:
                                return None
                            return float(value) * float(frame_rate)
                        return None

                    expected_seconds = _to_seconds(item.get("expected_offset", 0), measurement_unit)
                    tolerance_seconds = _to_seconds(item.get("tolerance", 0), measurement_unit)
                    expected_in_report_unit = (
                        _from_seconds(expected_seconds, report_unit)
                        if expected_seconds is not None else None
                    )
                    tolerance_in_report_unit = (
                        _from_seconds(tolerance_seconds, report_unit)
                        if tolerance_seconds is not None else None
                    )
                    if expected_in_report_unit is None or tolerance_in_report_unit is None:
                        errors.append(
                            f"results[{index}] cannot compare {measurement_unit} measurements "
                            f"with report timebase {report_unit}; a valid frame_rate_fps may be required"
                        )
                    else:
                        within = abs(measured - expected_in_report_unit) <= tolerance_in_report_unit
                        if status == "PASS" and not within:
                            errors.append(f"results[{index}] cannot PASS outside its declared tolerance")
                        if status == "FAIL" and within:
                            errors.append(f"results[{index}] cannot FAIL when measured offset is within tolerance")
                relationship = item.get("expected_relationship")
                expected = item.get("expected_offset", 0)
                if relationship == "simultaneous" and abs(expected) > item.get("tolerance", 0):
                    errors.append(f"results[{index}] simultaneous relationship must target zero offset within tolerance")
                if relationship == "audio_leads" and expected >= 0:
                    errors.append(f"results[{index}] audio_leads requires a negative expected_offset")
                if relationship == "audio_follows" and expected <= 0:
                    errors.append(f"results[{index}] audio_follows requires a positive expected_offset")
            elif status in {"BLOCKED", "NOT RUN"}:
                if "measured_offset" in item:
                    errors.append(f"results[{index}] BLOCKED/NOT RUN must not claim a measured_offset")
        if data.get("overall_status") == "PASS" and (not statuses or any(status != "PASS" for status in statuses)):
            errors.append("overall_status PASS requires every synchronization result to PASS")
        if data.get("overall_status") == "FAIL" and "FAIL" not in statuses:
            errors.append("overall_status FAIL requires at least one failed synchronization result")
        if data.get("overall_status") == "BLOCKED" and not any(status in {"BLOCKED", "NOT RUN"} for status in statuses):
            errors.append("overall_status BLOCKED requires a blocked or unrun result")
        if data.get("overall_status") == "BLOCKED" and "FAIL" in statuses:
            errors.append("overall_status BLOCKED cannot mask an executed failed synchronization result")
        if data.get("overall_status") == "NOT RUN" and any(status != "NOT RUN" for status in statuses):
            errors.append("overall_status NOT RUN requires every result to be NOT RUN")

    elif schema_name == "export_manifest":
        if data.get("export_status") == "PASS":
            actual = data.get("actual_output", {})
            requested = data.get("requested_profile", {})
            pairs = [
                ("container", "container"), ("video_codec", "video_codec"),
                ("audio_codec", "audio_codec"), ("frame_rate_fps", "frame_rate_fps"),
                ("audio_sample_rate_hz", "audio_sample_rate_hz"), ("channel_layout", "channel_layout")
            ]
            for requested_key, actual_key in pairs:
                if requested.get(requested_key) != actual.get(actual_key):
                    errors.append(f"actual_output.{actual_key} does not match requested_profile.{requested_key}")
            resolution = requested.get("resolution", "")
            if "x" in resolution:
                width, height = resolution.split("x", 1)
                if str(actual.get("width")) != width or str(actual.get("height")) != height:
                    errors.append("actual_output dimensions do not match requested_profile resolution")
            expected_frames = actual.get("duration_seconds", 0) * actual.get("frame_rate_fps", 0)
            if abs(actual.get("frame_count", 0) - expected_frames) > max(1.0, actual.get("frame_rate_fps", 0) * 0.05):
                errors.append("actual_output frame_count is inconsistent with duration_seconds and frame_rate_fps")

    elif schema_name == "test_report":
        tests = data.get("tests", [])
        ids = [item.get("test_id") for item in tests if isinstance(item, dict)]
        if len(ids) != len(set(ids)):
            errors.append("test_id values must be unique")
        counts = {
            status: sum(1 for item in tests if isinstance(item, dict) and item.get("status") == status)
            for status in ("PASS", "FAIL", "BLOCKED", "NOT RUN")
        }
        summary = data.get("summary", {})
        if summary.get("total") != len(tests):
            errors.append("summary.total must equal the number of test records")
        for status, count in counts.items():
            if summary.get(status) != count:
                errors.append(f"summary.{status} must equal the number of {status} test records")
        for index, item in enumerate(tests):
            if not isinstance(item, dict):
                continue
            status = item.get("status")
            if status in {"PASS", "FAIL"}:
                if not item.get("executed_at"):
                    errors.append(f"tests[{index}] executed {status} requires executed_at")
                if not item.get("evidence_refs"):
                    errors.append(f"tests[{index}] executed {status} requires evidence_refs")
            if status in {"BLOCKED", "NOT RUN"} and not item.get("actual_result", "").strip():
                errors.append(f"tests[{index}] BLOCKED/NOT RUN requires an explicit actual_result")
            if status == "BLOCKED" and not item.get("blocker"):
                errors.append(f"tests[{index}] BLOCKED requires a documented blocker")
            if status == "NOT RUN" and item.get("executed_at"):
                errors.append(f"tests[{index}] NOT RUN cannot claim executed_at")

    elif schema_name == "defect_record":
        status = data.get("status")
        if status == "VERIFIED":
            retest = data.get("retest", {})
            if retest.get("status") != "PASS" or not retest.get("evidence_refs"):
                errors.append("VERIFIED defect requires a passing retest with evidence_refs")
            if not data.get("resolution"):
                errors.append("VERIFIED defect requires a documented resolution")
        if status == "ACCEPTED_RISK" and not data.get("risk_acceptance"):
            errors.append("ACCEPTED_RISK defect requires formal risk_acceptance")
        location = data.get("location", {})
        if (
            isinstance(location, dict)
            and location.get("start_time") is not None
            and location.get("end_time") is not None
            and location["end_time"] <= location["start_time"]
        ):
            errors.append("defect location end_time must be greater than start_time")

    elif schema_name == "evidence_bundle":
        items = data.get("items", [])
        ids = [item.get("evidence_id") for item in items if isinstance(item, dict)]
        if len(ids) != len(set(ids)):
            errors.append("evidence_id values must be unique")
        content_refs = [item.get("content_ref") for item in items if isinstance(item, dict)]
        if len(content_refs) != len(set(content_refs)):
            errors.append("evidence content_ref values must be unique")
        if set(ids).intersection(content_refs):
            errors.append("evidence_id values must not collide with evidence content_ref values")
        for index, item in enumerate(items):
            if (
                isinstance(item, dict)
                and item.get("evidence_type") in {"test_log", "workflow_run", "schema_validation"}
                and str(item.get("source_commit", "")).lower()
                != str(data.get("tested_commit", "")).lower()
            ):
                errors.append(
                    f"items[{index}].source_commit must match the bundle tested_commit "
                    "for code-execution evidence"
                )

    elif schema_name == "release_decision":
        candidate_assets = data.get("candidate_asset_refs", [])
        supported_candidate_types = {"edited_video", "audio_mix", "audio_asset"}
        candidate_types = [
            item.get("asset_type") for item in candidate_assets if isinstance(item, dict)
        ]
        if (
            candidate_types
            and all(asset_type in supported_candidate_types for asset_type in candidate_types)
            and "edited_video" not in candidate_types
        ):
            errors.append(
                "release decision requires at least one candidate with asset_type must be edited_video"
            )
        candidate_asset_ids = [
            item.get("asset_id") for item in candidate_assets if isinstance(item, dict)
        ]
        if len(candidate_asset_ids) != len(set(candidate_asset_ids)):
            errors.append("candidate asset IDs must be unique")
        test_report_refs = data.get("test_report_refs", [])
        if len(test_report_refs) != len(set(test_report_refs)):
            errors.append("test_report_refs must be unique")

        checks = data.get("gate_checks", [])
        check_ids = [item.get("check_id") for item in checks if isinstance(item, dict)]
        if len(check_ids) != len(set(check_ids)):
            errors.append("gate check IDs must be unique")
        required_core_check_ids = {
            "source_media_identity",
            "structured_continuity",
            "visual_review",
            "audio_video_sync",
            "technical_media_qc",
        }
        checks_by_id = {
            item.get("check_id"): item for item in checks if isinstance(item, dict)
        }
        missing_core_check_ids = sorted(required_core_check_ids - set(checks_by_id))
        if missing_core_check_ids:
            errors.append(
                "release decision is missing required core gate checks: "
                + ", ".join(missing_core_check_ids)
            )
        for check_id in sorted(required_core_check_ids & set(checks_by_id)):
            if not checks_by_id[check_id].get("required"):
                errors.append(
                    f"core gate check {check_id!r} must be marked required"
                )
        for index, item in enumerate(checks):
            if (
                isinstance(item, dict)
                and item.get("status") in {"PASS", "FAIL"}
                and not item.get("evidence_refs")
            ):
                errors.append(
                    f"gate_checks[{index}] {item.get('status')} requires evidence_refs"
                )

        required = [item for item in checks if isinstance(item, dict) and item.get("required")]
        dispositions = data.get("defect_dispositions", [])
        defect_ids = [item.get("defect_id") for item in dispositions if isinstance(item, dict)]
        if len(defect_ids) != len(set(defect_ids)):
            errors.append("defect disposition IDs must be unique")

        unresolved_critical = [
            item for item in dispositions
            if isinstance(item, dict)
            and item.get("severity") in {"CRITICAL", "HIGH"}
            and item.get("disposition") not in {"RESOLVED", "ACCEPTED_RISK"}
        ]
        accepted_without_approval = [
            item for item in dispositions
            if isinstance(item, dict)
            and item.get("disposition") == "ACCEPTED_RISK"
            and not item.get("approval_ref")
        ]
        if accepted_without_approval:
            errors.append("accepted-risk defect dispositions require approval_ref")

        decision = data.get("decision")
        if decision in {"APPROVE", "BLOCKED", "NOT RUN"} and not required:
            errors.append(f"{decision} decision requires at least one mandatory gate check")
        if decision == "APPROVE":
            if any(item.get("status") != "PASS" for item in required):
                errors.append("APPROVE requires every required gate check to PASS")
            if unresolved_critical:
                errors.append("APPROVE is blocked by unresolved CRITICAL/HIGH defects")
            if any(not item.get("evidence_refs") for item in required):
                errors.append("APPROVE requires evidence_refs for every required gate check")
        if decision == "REJECT" and not any(item.get("status") == "FAIL" for item in required):
            errors.append("REJECT requires at least one executed failed gate")
        if decision == "BLOCKED" and not any(
            item.get("status") in {"BLOCKED", "NOT RUN", "REVIEW_REQUIRED"} for item in required
        ):
            errors.append("BLOCKED requires a blocked, unrun, or review-required mandatory gate")
        if decision == "NOT RUN" and any(item.get("status") != "NOT RUN" for item in required):
            errors.append("NOT RUN decision requires every mandatory gate to be NOT RUN")

    elif schema_name == "release_gate_report":
        checks = data.get("checks", [])
        check_ids = [item.get("check_id") for item in checks if isinstance(item, dict)]
        required_check_ids = {
            "source_media_identity",
            "structured_continuity",
            "visual_review",
            "audio_video_sync",
            "technical_media_qc",
        }
        seen_check_ids: set[str] = set()
        for check_id in check_ids:
            if check_id in seen_check_ids:
                errors.append(f"release checks contain duplicate check_id {check_id!r}")
            seen_check_ids.add(check_id)
        missing_check_ids = sorted(required_check_ids - seen_check_ids)
        if missing_check_ids:
            errors.append(
                "release checks are missing required check_id values: "
                + ", ".join(missing_check_ids)
            )
        statuses = [item.get("status") for item in checks if isinstance(item, dict)]
        if data.get("check_count") != len(checks):
            errors.append("check_count must equal the number of release checks")
        expected_counts = {
            "pass_count": statuses.count("PASS"),
            "fail_count": statuses.count("FAIL"),
            "blocked_count": statuses.count("BLOCKED"),
            "review_required_count": statuses.count("REVIEW_REQUIRED"),
            "not_run_count": statuses.count("NOT RUN"),
        }
        for key, expected in expected_counts.items():
            if data.get(key) != expected:
                errors.append(f"{key} must match the release check statuses")
        if statuses:
            if "FAIL" in statuses:
                expected_status = "FAIL"
            elif "BLOCKED" in statuses:
                expected_status = "BLOCKED"
            elif "NOT RUN" in statuses:
                expected_status = "NOT RUN"
            elif "REVIEW_REQUIRED" in statuses:
                expected_status = "REVIEW_REQUIRED"
            else:
                expected_status = "PASS"
            if data.get("status") != expected_status:
                errors.append(f"overall release status must be {expected_status}")

    elif schema_name == "clip_prefix_similarity_report":
        clip_a = data.get("clip_a", {})
        clip_b = data.get("clip_b", {})
        window = data.get("comparison_window_seconds")
        if isinstance(window, (int, float)):
            for label, clip in (("clip_a", clip_a), ("clip_b", clip_b)):
                duration = clip.get("duration_seconds")
                if isinstance(duration, (int, float)) and window > duration:
                    errors.append(f"comparison_window_seconds cannot exceed {label} duration")
        minimum = data.get("min_ssim")
        mean = data.get("mean_ssim")
        maximum = data.get("max_ssim")
        if all(isinstance(value, (int, float)) for value in (minimum, mean, maximum)):
            if not minimum <= mean <= maximum:
                errors.append("SSIM values must satisfy min_ssim <= mean_ssim <= max_ssim")
        threshold = data.get("threshold")
        if isinstance(mean, (int, float)) and isinstance(threshold, (int, float)):
            expected_status = "REVIEW_REQUIRED" if mean >= threshold else "PASS"
            if data.get("status") != expected_status:
                errors.append(
                    f"clip prefix similarity status must be {expected_status} for the reported mean_ssim and threshold"
                )

    elif schema_name == "visual_review_report":
        if data.get("assessment_count") != data.get("sample_count"):
            errors.append("assessment_count must equal sample_count; every evidence frame requires one review")
        summary = data.get("category_summary", {})
        category_totals = []
        for category, counts in summary.items():
            total = sum(counts.get(status, 0) for status in ("PASS", "FAIL", "BLOCKED", "NOT RUN", "NOT APPLICABLE"))
            category_totals.append(total)
            if total != data.get("sample_count"):
                errors.append(f"category_summary.{category} must account for every reviewed frame")
        failed_count = sum(counts.get("FAIL", 0) for counts in summary.values())
        blocked_count = sum(counts.get("BLOCKED", 0) for counts in summary.values())
        not_run_count = sum(counts.get("NOT RUN", 0) for counts in summary.values())
        pass_count = sum(counts.get("PASS", 0) for counts in summary.values())
        if failed_count:
            expected_status = "FAIL"
        elif blocked_count:
            expected_status = "BLOCKED"
        elif not_run_count:
            expected_status = "NOT RUN"
        elif pass_count:
            expected_status = "PASS"
        else:
            # An all-N/A review is blocked; it cannot pass vacuously.
            expected_status = "BLOCKED"
        if data.get("status") != expected_status:
            errors.append(
                f"visual_review_report status must be {expected_status} for the reported category totals"
            )

    elif schema_name == "media_technical_qc_report":
        findings = data.get("findings", {})
        detected_count = sum(
            len(findings.get(key, []))
            for key in ("black_segments", "freeze_segments", "silence_segments")
        )
        if data.get("finding_count") != detected_count:
            errors.append("finding_count must equal black + freeze + silence segment counts")
        if data.get("status") == "PASS" and detected_count:
            errors.append("media technical QC PASS requires zero detected black/freeze/silence segments")
        if data.get("status") == "REVIEW_REQUIRED" and not detected_count:
            errors.append("REVIEW_REQUIRED requires at least one detected segment")

    elif schema_name == "media_sync_report":
        results = data.get("results", [])
        statuses = [item.get("status") for item in results if isinstance(item, dict)]
        pass_count = statuses.count("PASS")
        fail_count = statuses.count("FAIL")
        if data.get("event_count") != len(results):
            errors.append("event_count must equal the number of results")
        if data.get("pass_count") != pass_count or data.get("fail_count") != fail_count:
            errors.append("pass_count/fail_count must match event result statuses")
        if pass_count + fail_count != len(results):
            errors.append("every media sync result must have PASS or FAIL status")
        if data.get("status") == "PASS" and (fail_count or pass_count != len(results)):
            errors.append("overall media_sync_report PASS requires every event to PASS")
        for index, item in enumerate(results):
            if not isinstance(item, dict):
                continue
            detection = item.get("detection", {})
            if item.get("status") == "PASS":
                if not detection.get("detected"):
                    errors.append(f"results[{index}] PASS requires a detected audio event")
                if item.get("measured_offset_seconds") is None:
                    errors.append(f"results[{index}] PASS requires measured_offset_seconds")
                if item.get("deviation_from_expected_ms") is None:
                    errors.append(f"results[{index}] PASS requires deviation_from_expected_ms")
                elif abs(item["deviation_from_expected_ms"]) > item.get("tolerance_ms", -1):
                    errors.append(f"results[{index}] PASS exceeds its declared tolerance")

    elif schema_name == "audio_cue_sheet":
        cues = data.get("cues", [])
        cue_ids = [item.get("cue_id") for item in cues if isinstance(item, dict)]
        if len(cue_ids) != len(set(cue_ids)):
            errors.append("cue_id values must be unique within an audio cue sheet")
        for index, cue in enumerate(cues):
            if not isinstance(cue, dict):
                continue
            if cue.get("end_time", 0) <= cue.get("start_time", 0):
                errors.append(f"cues[{index}] end_time must be greater than start_time")
            if cue.get("timebase", {}).get("unit") == "frames":
                rate = cue.get("timebase", {}).get("frame_rate_fps")
                if not rate:
                    errors.append(f"cues[{index}] frame timebase requires frame_rate_fps")
                elif int(cue.get("start_time", 0)) != cue.get("start_time") or int(cue.get("end_time", 0)) != cue.get("end_time"):
                    errors.append(f"cues[{index}] frame boundaries must be integers")

    elif schema_name == "sync_reference_set":
        references = data.get("references", [])
        visual_event_ids = [item.get("visual_event_id") for item in references if isinstance(item, dict)]
        cue_ids = [item.get("cue_id") for item in references if isinstance(item, dict)]
        if len(visual_event_ids) != len(set(visual_event_ids)):
            errors.append("visual_event_id values must be unique within a sync reference set")
        if len(cue_ids) != len(set(cue_ids)):
            errors.append("each cue_id may have only one primary sync reference")

    elif schema_name == "edit_timeline":
        tracks = data.get("tracks", [])
        track_ids: set[str] = set()
        clip_ids: set[str] = set()
        for track_index, track in enumerate(tracks):
            track_id = track.get("track_id")
            if track_id in track_ids:
                errors.append(f"tracks[{track_index}] duplicates track_id {track_id!r}")
            track_ids.add(track_id)
            for clip_index, clip in enumerate(track.get("clips", [])):
                prefix = f"tracks[{track_index}].clips[{clip_index}]"
                clip_id = clip.get("clip_id")
                if clip_id in clip_ids:
                    errors.append(f"{prefix} duplicates clip_id {clip_id!r}")
                clip_ids.add(clip_id)
                source_in, source_out = clip.get("source_in"), clip.get("source_out")
                timeline_start, timeline_end = clip.get("timeline_start"), clip.get("timeline_end")
                if (isinstance(source_in, (int, float))
                        and isinstance(source_out, (int, float))
                        and source_out <= source_in):
                    errors.append(f"{prefix}: source_out must be greater than source_in")
                if (isinstance(timeline_start, (int, float))
                        and isinstance(timeline_end, (int, float))
                        and timeline_end <= timeline_start):
                    errors.append(f"{prefix}: timeline_end must be greater than timeline_start")

    return errors


@lru_cache(maxsize=None)
def _schema_validator(schema_name: str) -> Draft202012Validator:
    if schema_name not in SCHEMAS:
        raise ValueError(f"unknown schema {schema_name!r}")
    schema = json.loads(SCHEMAS[schema_name].read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def validate(schema_name: str, data: Any) -> list[str]:
    if schema_name not in SCHEMAS:
        return [f"unknown schema {schema_name!r}; choose from: {', '.join(sorted(SCHEMAS))}"]
    if not isinstance(data, dict):
        return ["artifact root must be a JSON object"]

    validator = _schema_validator(schema_name)
    errors = [
        f"schema{_pointer(error.absolute_path)}: {error.message}"
        for error in sorted(validator.iter_errors(data), key=lambda item: list(map(str, item.absolute_path)))
    ]
    if not errors:
        errors.extend(f"semantic: {message}" for message in semantic_errors(schema_name, data))
    return errors


def verify_evidence_files(data: dict[str, Any], evidence_root: Path) -> list[str]:
    """Verify evidence beneath a pinned root; hash and parse identical bytes."""
    errors: list[str] = []
    try:
        root_fd = open_directory_nofollow(evidence_root)
    except (OSError, ValueError) as exc:
        return [f"evidence root cannot be opened safely: {exc}"]

    try:
        for index, record in enumerate(data.get("evidence_records", [])):
            if not isinstance(record, dict):
                errors.append(f"evidence_records[{index}] must be an object")
                continue
            uri = record.get("uri", "")
            if not isinstance(uri, str) or not uri:
                errors.append(f"evidence_records[{index}].uri must be a non-empty string")
                continue
            relative = Path(uri)
            if relative.is_absolute() or not relative.parts or ".." in relative.parts:
                errors.append(f"evidence_records[{index}].uri escapes evidence root")
                continue

            evidence_type = record.get("evidence_type")
            structured = evidence_type in {"discovery_log", "runtime_trace", "handoff_trace"}
            payload_bytes: bytes | None = None
            try:
                if structured:
                    # The digest and JSON parser consume this exact immutable snapshot.
                    payload_bytes = read_file_at(root_fd, relative)
                    actual = hashlib.sha256(payload_bytes).hexdigest()
                else:
                    actual, _, _ = hash_file_at(root_fd, relative)
            except FileNotFoundError:
                errors.append(f"evidence_records[{index}] evidence file not found: {uri}")
                continue
            except (OSError, ValueError) as exc:
                errors.append(f"evidence_records[{index}] cannot read {uri}: {exc}")
                continue

            if actual != record.get("sha256"):
                errors.append(
                    f"evidence_records[{index}] SHA-256 mismatch for {uri}: "
                    f"expected {record.get('sha256')}, got {actual}"
                )
                continue

            if structured:
                try:
                    assert payload_bytes is not None
                    payload = json.loads(payload_bytes.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    errors.append(
                        f"evidence_records[{index}] {evidence_type} must be valid JSON: {exc}"
                    )
                    continue
                if not isinstance(payload, dict):
                    errors.append(
                        f"evidence_records[{index}] {evidence_type} payload must be a JSON object"
                    )
                    continue
                fields = {
                    "discovery_log": ("event", "scanned_paths", "discovered_skills", "raw_output"),
                    "runtime_trace": ("event", "skill", "invocation_ref", "condition_id", "status", "raw_output"),
                    "handoff_trace": (
                        "event", "artifact_ref", "producer_invocation_ref",
                        "consumer_invocation_ref", "content_sha256",
                    ),
                }[evidence_type]
                for field in fields:
                    if field in record and payload.get(field) != record.get(field):
                        errors.append(
                            f"evidence_records[{index}] {evidence_type} payload {field} "
                            "does not match its declared evidence record"
                        )
                    elif field in record and field not in payload:
                        errors.append(
                            f"evidence_records[{index}] {evidence_type} payload is missing {field}"
                        )
    finally:
        os.close(root_fd)
    return errors

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema", required=True, choices=sorted(SCHEMAS))
    parser.add_argument("--input", required=True, type=Path, help="Path to a JSON artifact")
    parser.add_argument("--evidence-root", type=Path, help="Root directory containing evidence files; enables existence and SHA-256 verification")
    args = parser.parse_args()

    try:
        data = json.loads(read_file_snapshot(args.input).decode("utf-8"))
        errors = validate(args.schema, data)
        if args.evidence_root is not None and args.schema == "codex_runtime_acceptance" and not errors:
            errors.extend(verify_evidence_files(data, args.evidence_root))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if errors:
        print(f"FAIL: {args.input} ({len(errors)} issue(s))")
        for error in errors:
            print(f"- {error}")
        return 1

    print(f"PASS: {args.input} conforms to {args.schema} schema and semantic checks")
    if args.schema == "codex_runtime_acceptance" and args.evidence_root is None:
        print("NOTE: Evidence references and digest formats were checked; file existence and SHA-256 were NOT verified. Pass --evidence-root to verify files.")
    elif args.schema == "codex_runtime_acceptance":
        print("PASS: Every declared evidence file exists beneath --evidence-root and matches its SHA-256 digest.")
    print("NOTE: This does not verify media generation or A/V sync.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
