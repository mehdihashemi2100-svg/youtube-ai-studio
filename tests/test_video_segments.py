import tempfile
import unittest
from pathlib import Path
from app import desired_excerpt_count, find_best_excerpt_windows
import helpers

class VideoSegmentTests(unittest.TestCase):
    def test_short_source_is_one_excerpt(self):
        self.assertEqual(desired_excerpt_count(25,20),1)
    def test_medium_source_is_two_excerpts(self):
        self.assertEqual(desired_excerpt_count(60,20),2)
    def test_long_high_value_source_can_provide_six_distinct_shots(self):
        self.assertEqual(desired_excerpt_count(600,20,value_score=9.5),6)
    def test_shot_count_is_limited_by_readable_time(self):
        self.assertEqual(desired_excerpt_count(600,4,value_score=10),1)
    def test_source_windows_do_not_overlap_reserved_time_or_each_other(self):
        with tempfile.TemporaryDirectory() as tmp:
            video=helpers.make_clip(Path(tmp)/"long.mp4",45,size="320x180")
            windows=find_best_excerpt_windows(video,12,value_score=9.5,candidate_count=1,reserved_ranges=[(6,9)])
            self.assertEqual(len(windows),3)
            for start,duration in windows:self.assertFalse(start<9 and start+duration>6)
            for (a,da),(b,db) in zip(windows,windows[1:]):self.assertGreaterEqual(b,a+da-.001)

if __name__=='__main__':unittest.main()
