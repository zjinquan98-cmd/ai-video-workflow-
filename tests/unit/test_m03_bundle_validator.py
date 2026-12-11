"""Cross-artifact M03 shot, camera, lighting and spatial continuity tests."""
from __future__ import annotations

import unittest

from tools.m03_bundle_validator import validate_m03_bundle


class M03BundleValidatorTests(unittest.TestCase):
    def setUp(self):
        self.shot_specs = [{
            "project_id": "p", "scene_id": "scene-1", "shot_id": "shot-1",
            "duration_seconds": 5, "frame_rate_fps": 24,
            "framing": {"shot_size": "wide", "angle": "Eye level", "start_frame": "Door visible", "end_frame": "Character at table"},
            "camera": {
                "camera_id": "camera-1", "lens": {"focal_length_mm": 35},
                "movement": {
                    "type": "static", "start_position_m": {"x": 0, "y": 1, "z": 3},
                    "end_position_m": {"x": 0, "y": 1, "z": 3},
                    "path_m": [{"x": 0, "y": 1, "z": 3}, {"x": 0, "y": 1, "z": 3}],
                    "speed_mps": 0, "duration_seconds": 5
                }
            },
            "lighting": {"key_light_direction": "Window camera left", "continuity_notes": "Maintain soft window key."},
            "blocking": [{
                "subject_id": "character-1", "start_position_m": {"x": 0, "y": 0, "z": 0},
                "end_position_m": {"x": 1, "y": 0, "z": 0}, "action": "Walks to the table.",
                "screen_direction": "left_to_right"
            }],
            "continuity_constraints": ["Blue mug remains on the table."]
        }]
        self.camera_plan = {
            "project_id": "p", "plan_id": "camera-1", "version": "1.0.0",
            "shots": [{
                "shot_id": "shot-1", "scene_id": "scene-1", "story_purpose": "Establish the kitchen.",
                "framing": "Wide", "camera_height": "Eye level", "lens_intention": "Natural perspective",
                "focus_behavior": "Deep focus",
                "movement": {"type": "static", "path": "Locked tripod", "speed": "None", "start": "Wide", "end": "Wide"},
                "start_framing": "Wide", "end_framing": "Wide", "screen_direction": "left_to_right",
                "axis_id": "axis-1", "camera_side": "A", "evidence_ref": "camera/shot-1.png"
            }]
        }
        self.lighting_plan = {
            "project_id": "p", "plan_id": "lighting-1", "version": "1.0.0",
            "setups": [{
                "setup_id": "light-1", "scene_id": "scene-1", "key_source": "Window",
                "direction": "Camera left", "quality": "Soft", "color_temperature": "5600K",
                "exposure_intention": "Protect window highlights.", "continuity_anchors": ["Window key from camera left"],
                "evidence_ref": "lighting/scene-1.png"
            }]
        }
        self.spatial_map = {
            "project_id": "p", "map_id": "space-map-1", "version": "1.0.0",
            "spaces": [{
                "space_id": "kitchen-1", "scene_id": "scene-1", "orientation_anchor": "Window on north wall.",
                "zones": [{"zone_id": "door", "description": "Entry zone.", "adjacent_zone_ids": ["table"]},
                          {"zone_id": "table", "description": "Dining table.", "adjacent_zone_ids": ["door"]}],
                "character_positions": [{"character_id": "character-1", "zone_id": "door", "screen_position": "Left", "facing": "Toward table"}],
                "movement_paths": [{"path_id": "path-1", "actor_id": "character-1", "from_zone_id": "door", "to_zone_id": "table", "route_description": "Walks along the clear aisle.", "trigger": "Enters the room."}],
                "evidence_ref": "spatial/kitchen-1.png"
            }]
        }
        self.sequence = {
            "project_id": "p", "shot_order": ["shot-1"],
            "shot_specs": [{"project_id": "p", "scene_id": "scene-1", "shot_id": "shot-1"}],
            "shot_contexts": [{"shot_id": "shot-1", "scene_id": "scene-1", "axis_id": "axis-1", "camera_side": "A"}]
        }

    def run_bundle(self):
        return validate_m03_bundle(self.shot_specs, self.camera_plan, self.lighting_plan, self.spatial_map, self.sequence)

    def test_valid_m03_bundle_passes(self):
        self.assertEqual(self.run_bundle(), [])

    def test_shot_scenes_must_resolve_to_m01_scene_breakdown(self):
        from test_m01_bundle_validator import M01BundleValidatorTests

        story = M01BundleValidatorTests()
        story.setUp()
        story.scenes["project_id"] = "p"
        story.scenes["scenes"][0]["scene_id"] = "different-scene"
        errors = validate_m03_bundle(
            self.shot_specs, self.camera_plan, self.lighting_plan, self.spatial_map,
            self.sequence, scene_breakdown=story.scenes,
        )
        self.assertTrue(any("scenes absent from M01 scene breakdown" in error for error in errors))

    def test_blocking_subjects_must_resolve_to_m02_character_bible(self):
        from test_m02_bundle_validator import M02BundleValidatorTests

        character = M02BundleValidatorTests()
        character.setUp()
        character.bible["project_id"] = "p"
        character.bible["characters"][0]["character_id"] = "different-character"
        errors = validate_m03_bundle(
            self.shot_specs, self.camera_plan, self.lighting_plan, self.spatial_map,
            self.sequence, character_bible=character.bible,
        )
        self.assertTrue(any("absent from M02 character bible" in error for error in errors))

    def test_camera_plan_order_must_match_shot_specs(self):
        self.camera_plan["shots"][0]["shot_id"] = "other-shot"
        self.assertTrue(any("camera_plan shot IDs and order" in error for error in self.run_bundle()))

    def test_every_scene_requires_lighting_setup(self):
        self.lighting_plan["setups"][0]["scene_id"] = "other-scene"
        self.assertTrue(any("no setup for scenes" in error for error in self.run_bundle()))

    def test_spatial_paths_must_resolve_to_declared_zones(self):
        self.spatial_map["spaces"][0]["movement_paths"][0]["to_zone_id"] = "missing-zone"
        self.assertTrue(any("references unknown to_zone_id" in error for error in self.run_bundle()))

    def test_camera_axis_and_side_must_match_spatial_context(self):
        self.sequence["shot_contexts"][0]["camera_side"] = "B"
        self.assertTrue(any("camera_side differs" in error for error in self.run_bundle()))

    def test_blocking_subject_must_exist_in_spatial_scene(self):
        self.shot_specs[0]["blocking"][0]["subject_id"] = "unknown-character"
        self.assertTrue(any("is absent from its spatial scene map" in error for error in self.run_bundle()))


if __name__ == "__main__":
    unittest.main()
