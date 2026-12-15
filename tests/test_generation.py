from __future__ import annotations

import json
import queue
import threading
import unittest
from unittest import mock

import helpers  # noqa: F401
import app
import requests


def outline(n_scenes: int = 10, hook: str = "Why does your phone get warm?") -> str:
    return json.dumps({
        "title": "Why Your Phone Gets Warm", "thumbnail_text": "HEAT PROBLEM", "description": "d", "tags": ["tech"],
        "hook_options": [{"formula": "The Question", "text": hook, "reason": "r"},
                         {"formula": "The Statistic", "text": "In 2020 phones sold 1 billion units.", "reason": "r"}],
        "selected_hook": hook, "selected_hook_formula": "The Question",
        "scenes": [{"heading": f"Scene {i}", "narration": f"Beat {i} explains one idea.", "visual_queries": [f"phone macro {i}"]} for i in range(n_scenes)],
    })


class JsonAndTextTests(unittest.TestCase):
    def test_parse_json_loose(self):
        self.assertEqual(app.parse_json_loose('```json\n{"a": 1}\n```'), {"a": 1})
        self.assertEqual(app.parse_json_loose('Sure! Here it is: {"a": 1} Hope it helps'), {"a": 1})
        with self.assertRaises(json.JSONDecodeError):
            app.parse_json_loose("no json here")

    def test_clean_narration(self):
        self.assertEqual(app.clean_narration("**Scene 2:** The chip [pause] is *tiny*.\n\nReally."), "The chip is tiny. Really.")


class OllamaTransportTests(unittest.TestCase):
    def test_missing_model_gives_pull_instruction(self):
        with mock.patch.object(app.requests, "post", return_value=mock.Mock(status_code=404)):
            with self.assertRaises(RuntimeError) as ctx:
                app.ollama_post({}, 5, "qwen3:1.7b")
        self.assertIn("ollama pull qwen3:1.7b", str(ctx.exception))
        self.assertNotIn("Could not reach", str(ctx.exception))

    def test_connection_error_message(self):
        with mock.patch.object(app.requests, "post", side_effect=requests.ConnectionError("refused")):
            with self.assertRaises(RuntimeError) as ctx:
                app.ollama_post({}, 5, "m")
        self.assertIn("Could not reach Ollama", str(ctx.exception))

    def test_out_of_memory_message(self):
        resp = mock.Mock(status_code=500)
        resp.json.return_value = {"error": "model requires more system memory (3.1 GiB) than is available"}
        with mock.patch.object(app.requests, "post", return_value=resp):
            with self.assertRaises(RuntimeError) as ctx:
                app.ollama_post({}, 5, "m")
        self.assertIn("not enough free RAM", str(ctx.exception))

    def test_exact_model_match(self):
        resp = mock.Mock(); resp.json.return_value = {"models": [{"name": "moondream:latest"}, {"name": "qwen3:1.7b"}]}
        with mock.patch.object(app.requests, "get", return_value=resp):
            self.assertTrue(app.ollama_has_model("qwen3:1.7b"))
            self.assertFalse(app.ollama_has_model("moondream:1.8b-v2-q2_K"))   # other moondream tag must not count
            self.assertTrue(app.ollama_has_model("moondream"))


class ScriptGenerationTests(unittest.TestCase):
    def run_generate(self, duration, replies, narration_words=60):
        calls = []
        def fake_post(payload, timeout, model):
            calls.append(payload)
            if "system" in payload:
                return replies.pop(0)
            return " ".join(["word"] * narration_words) + "."
        q: queue.Queue = queue.Queue()
        with mock.patch.object(app, "ollama_post", side_effect=fake_post), mock.patch.object(app, "ollama_unload") as unload:
            data = app.ollama_generate("Phones", duration, "m", "research text", q)
        return data, calls, unload

    def test_long_video_is_expanded_scene_by_scene_to_target_length(self):
        data, calls, unload = self.run_generate(6, [outline(10)], narration_words=80)
        scene_calls = [c for c in calls if "system" not in c]
        self.assertEqual(len(scene_calls), len(data["scenes"]))
        self.assertTrue(all(c["options"]["num_ctx"] == app.OLLAMA_NUM_CTX for c in calls))
        self.assertGreater(data["word_count"], 6 * 135 * 0.7)
        self.assertTrue(data["scenes"][0]["narration"].startswith(data["selected_hook"]))
        self.assertEqual(len(data["hook_options"]), 1)
        self.assertEqual(data["hook_options"][0]["text"], data["selected_hook"])
        unload.assert_called_once_with("m")

    def test_short_output_sets_a_warning_instead_of_silently_producing_a_short_video(self):
        data, _, _ = self.run_generate(20, [outline(28)], narration_words=15)
        self.assertIn("length_warning", data)

    def test_retry_once_on_invalid_json_then_succeed(self):
        data, calls, _ = self.run_generate(2, ["not json", outline(4)], narration_words=70)
        self.assertEqual(len([c for c in calls if "system" in c]), 2)
        self.assertEqual(len(data["scenes"]), 4)

    def test_too_few_scenes_raises_clear_error(self):
        bad = json.loads(outline(2))
        with self.assertRaises(RuntimeError) as ctx:
            self.run_generate(2, [json.dumps(bad), json.dumps(bad)])
        self.assertIn("too few scenes", str(ctx.exception))

    def test_malformed_hook_options_do_not_crash(self):
        d = json.loads(outline(4)); d["hook_options"] = ["just a string", 5, None]; d["selected_hook"] = ""
        data, _, _ = self.run_generate(2, [json.dumps(d)])
        self.assertTrue(data["selected_hook"])

    def test_full_2d_mode_injects_bundled_faceless_explainer_skill(self):
        calls = []
        def fake_post(payload, timeout, model):
            calls.append(payload)
            if "system" in payload:
                return outline(5)
            return " ".join(["word"] * 60) + "."
        with mock.patch.object(app, "ollama_post", side_effect=fake_post), \
             mock.patch.object(app, "ollama_unload"), \
             mock.patch.object(app, "load_faceless_explainer_prompt", return_value="SKILL_INJECTION_MARKER") as loader:
            data = app.ollama_generate("How AI chips work", 1, "m", "supported research", queue.Queue(),
                                       project_mode=app.FULL_2D_ANIMATION)
        prompt = next(item["prompt"] for item in calls if "system" in item)
        self.assertIn("<bundled_2d_animation_skill>", prompt)
        self.assertIn("SKILL_INJECTION_MARKER", prompt)
        self.assertIn("selected_animation_style", prompt)
        self.assertNotIn("character_cartoon", prompt)
        self.assertIn("anime_motion_comic", prompt)
        self.assertIn("visual_summary", prompt)
        self.assertTrue(all(scene.get("visual_summary") for scene in data["scenes"]))
        self.assertEqual(len(data["hook_options"]), 1)
        self.assertIn("exactly ONE", next(item["prompt"] for item in calls if "system" in item))
        self.assertIn("2D motion-graphics art director", next(item["system"] for item in calls if "system" in item))
        self.assertTrue(all(len(scene["visual_queries"]) <= 3 and max(map(len, scene["visual_queries"])) <= 220 for scene in data["scenes"]))
        loader.assert_called_once()

    def test_documentary_mode_never_loads_or_injects_animation_skill(self):
        calls = []
        def fake_post(payload, timeout, model):
            calls.append(payload)
            if "system" in payload:
                return outline(4)
            return " ".join(["word"] * 60) + "."
        with mock.patch.object(app, "ollama_post", side_effect=fake_post), \
             mock.patch.object(app, "ollama_unload"), \
             mock.patch.object(app, "load_faceless_explainer_prompt", side_effect=AssertionError("2D skill leaked into documentary")) as loader:
            app.ollama_generate("How AI chips work", 1, "m", "supported research", queue.Queue(),
                                project_mode=app.DOCUMENTARY_FOOTAGE)
        prompt = next(item["prompt"] for item in calls if "system" in item)
        self.assertNotIn("<bundled_2d_animation_skill>", prompt)
        self.assertIn("REAL-FOOTAGE DOCUMENTARY", prompt)
        loader.assert_not_called()

    def test_cancel_before_start(self):
        ev = threading.Event(); ev.set()
        with mock.patch.object(app, "ollama_post") as post, mock.patch.object(app, "ollama_unload"):
            with self.assertRaises(app.CancelledError):
                app.ollama_generate("t", 2, "m", "", queue.Queue(), cancel=ev)
            post.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
