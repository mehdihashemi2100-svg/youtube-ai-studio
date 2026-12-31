import inspect
import unittest
from project_modes import (
    DOCUMENTARY_FOOTAGE, FULL_2D_ANIMATION, DEFAULT_PROJECT_MODE,
    normalize_project_mode, uses_real_footage, allows_generated_animation_insert,
    is_standalone_animation_project, validate_project_duration,
    validate_project_duration_seconds,
)
import app


class ProjectModeTests(unittest.TestCase):
    def test_default_is_real_footage_documentary(self):
        self.assertEqual(DEFAULT_PROJECT_MODE, DOCUMENTARY_FOOTAGE)
        self.assertEqual(normalize_project_mode(None), DOCUMENTARY_FOOTAGE)
        self.assertTrue(uses_real_footage(None))

    def test_unknown_values_fail_closed_to_documentary(self):
        for value in ('legacy_animation', 'true', '', None):
            self.assertEqual(normalize_project_mode(value), DOCUMENTARY_FOOTAGE)

    def test_full_2d_is_a_standalone_project_type(self):
        self.assertEqual(normalize_project_mode(FULL_2D_ANIMATION), FULL_2D_ANIMATION)
        self.assertFalse(uses_real_footage(FULL_2D_ANIMATION))
        self.assertTrue(is_standalone_animation_project(FULL_2D_ANIMATION))

    def test_generated_animation_is_never_an_insert(self):
        for mode in (None, DOCUMENTARY_FOOTAGE, FULL_2D_ANIMATION, 'legacy_animation'):
            self.assertFalse(allows_generated_animation_insert(mode))

    def test_documentary_renderer_does_not_call_2d_engine(self):
        source = inspect.getsource(app.render_project)
        self.assertNotIn('render_2d_video', source)
        self.assertNotIn('render_full_2d_project', source)

    def test_second_based_duration_limits(self):
        validate_project_duration_seconds(DOCUMENTARY_FOOTAGE, 60)
        validate_project_duration_seconds(DOCUMENTARY_FOOTAGE, 1800)
        with self.assertRaises(ValueError):
            validate_project_duration_seconds(DOCUMENTARY_FOOTAGE, 59)
        with self.assertRaises(ValueError):
            validate_project_duration_seconds(DOCUMENTARY_FOOTAGE, 1801)
        validate_project_duration_seconds(FULL_2D_ANIMATION, 60)
        validate_project_duration_seconds(FULL_2D_ANIMATION, 180)
        with self.assertRaises(ValueError):
            validate_project_duration_seconds(FULL_2D_ANIMATION, 181)

    def test_2d_short_duration_is_limited(self):
        validate_project_duration(FULL_2D_ANIMATION, 1)
        validate_project_duration(FULL_2D_ANIMATION, 3)
        with self.assertRaises(ValueError):
            validate_project_duration(FULL_2D_ANIMATION, 4)
        validate_project_duration(DOCUMENTARY_FOOTAGE, 30)


if __name__ == '__main__':
    unittest.main()
