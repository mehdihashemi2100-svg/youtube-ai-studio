import unittest
from footage_optimizer import allocate_scene_budgets, can_reuse_source, desired_shot_count, scene_priority_score, validate_independent_sources, score_clip_for_scene

class FootageOptimizerTests(unittest.TestCase):
    def test_high_value_scene_can_use_six_sources(self):
        scene={"heading":"Major breakthrough","narration":"Research data. "*70,"editorial_priority_score":10}
        self.assertEqual(scene_priority_score(scene)[0],10)
        self.assertEqual(desired_shot_count(1200,30,9.5,6),6)
    def test_high_value_longer_source_gets_more_seconds(self):
        scene={"heading":"AI chip","narration":"AI chip manufacturing research data impact","editorial_priority_score":8}
        low={"id":"short","duration":15,"value_score":4,"scene_match_score":4,"remaining_duration_s":30}
        high={"id":"long","duration":900,"value_score":9,"scene_match_score":9,"remaining_duration_s":30}
        allocations=allocate_scene_budgets(scene,30,[low,high]);values={x['item']['id']:x['duration_s'] for x in allocations}
        self.assertAlmostEqual(sum(values.values()),30,delta=.01);self.assertGreater(values['long'],values['short'])
    def test_short_source_is_capped_by_real_remaining_duration(self):
        scene={"heading":"Research","narration":"Research results"}
        short={"id":"s","duration":8,"value_score":9,"remaining_duration_s":5}
        long={"id":"l","duration":600,"value_score":8,"remaining_duration_s":40}
        x=allocate_scene_budgets(scene,20,[short,long]);values={i['item']['id']:i['duration_s'] for i in x}
        self.assertAlmostEqual(values['s'],5,delta=.01);self.assertAlmostEqual(values['l'],15,delta=.01)
    def test_insufficient_unique_time_refuses_loops(self):
        with self.assertRaisesRegex(RuntimeError,'unique source footage'):
            allocate_scene_budgets({"heading":"x","narration":"y"},10,[{"id":"s","remaining_duration_s":4,"value_score":9}])
    def test_related_source_reuse_stops_at_six_scenes(self):
        src={"title":"AI chip design research","description":"AI chip design research","duration":600,"vision_score":9,"width":1920}
        scene={"heading":"AI chip research","narration":"AI chip design research and processor testing"}
        self.assertTrue(can_reuse_source(src,scene,5));self.assertFalse(can_reuse_source(src,scene,6))
    def test_distinct_files_need_distinct_hashes(self):
        with self.assertRaisesRegex(RuntimeError,'at least 2'):
            validate_independent_sources([{"local_path":"a","file_sha256":"same"},{"local_path":"b","file_sha256":"same"}])

    def test_metadata_completeness_improves_source_confidence(self):
        scene={"heading":"AI processor","narration":"The AI processor uses silicon transistors."}
        sparse={"title":"AI processor","width":1280,"duration":30}
        complete={"title":"AI processor","description":"Silicon processor test footage","creator":"Lab","width":1920,"height":1080,"duration":120,"page":"https://example.org/item"}
        low,parts_low=score_clip_for_scene(sparse,scene);high,parts_high=score_clip_for_scene(complete,scene)
        self.assertGreater(high,low);self.assertGreater(parts_high["metadata_quality"],parts_low["metadata_quality"])

    def test_vision_score_is_blended_with_story_match(self):
        scene={"heading":"Robotics factory","narration":"Industrial robot arms assemble devices."}
        relevant={"title":"Robotics factory","description":"Robot arms in an industrial assembly line","vision_score":9}
        irrelevant={"title":"Ocean waves","description":"Ocean waves and beach","vision_score":9}
        good,good_parts=score_clip_for_scene(relevant,scene);bad,bad_parts=score_clip_for_scene(irrelevant,scene)
        self.assertGreater(good,bad);self.assertGreater(good_parts["lexical_overlap"],bad_parts["lexical_overlap"])

if __name__=='__main__':unittest.main()
