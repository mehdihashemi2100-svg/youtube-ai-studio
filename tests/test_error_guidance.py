import tempfile
import unittest
from error_guidance import diagnose_error,format_error_message,write_error_log
class ErrorGuidanceTests(unittest.TestCase):
    def test_api_auth_error_gives_key_steps(self):
        info=diagnose_error("401 Unauthorized","جست‌وجوی فوتیج");self.assertEqual(info["category"],"api_auth")
        self.assertTrue(any("کلید" in x for x in info["steps"]))
    def test_footage_error_gives_search_and_rights_steps(self):
        info=diagnose_error("Relevant approved footage was not found for every scene");self.assertEqual(info["category"],"footage")
        self.assertTrue(any("مجوز" in x for x in info["steps"]))
    def test_memory_and_render_errors_are_distinguished(self):
        self.assertEqual(diagnose_error("Out of memory","render")["category"],"memory")
        self.assertEqual(diagnose_error("FFmpeg render failed")["category"],"render")
    def test_message_includes_stage_and_project_path(self):
        msg=format_error_message("boom","رندر نهایی","C:/Project")
        self.assertIn("رندر نهایی",msg);self.assertIn("C:/Project",msg);self.assertIn("راهکارهای پیشنهادی",msg)
    def test_error_log_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=write_error_log(tmp,"رندر","boom","trace line");self.assertTrue(path.is_file())
            data=path.read_text(encoding="utf-8");self.assertIn("FAILED STAGE: رندر",data);self.assertIn("trace line",data)
if __name__=="__main__":unittest.main(verbosity=2)
