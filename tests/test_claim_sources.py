import csv, tempfile, unittest
from pathlib import Path
from app import write_fact_check_queue

class ClaimSourceCandidateTests(unittest.TestCase):
    def test_candidates_are_generated_but_never_marked_verified(self):
        data={'scenes':[{'narration':'NVIDIA launched a new GPU in 2025. The chip uses advanced packaging.'}]}
        sources=[{'source_type':'press_release','source_quality':'primary','title':'NVIDIA GPU launch announcement','date':'2025','url':'https://example.org/nvidia','excerpt':'New GPU chip launch with advanced packaging in 2025.'}]
        with tempfile.TemporaryDirectory() as tmp:
            write_fact_check_queue(data,sources,Path(tmp))
            path=Path(tmp)/'CLAIM_SOURCE_CANDIDATES.csv'
            with path.open(encoding='utf-8-sig') as stream:
                rows=list(csv.DictReader(stream))
            self.assertTrue(rows)
            self.assertTrue(all(r['status']=='CANDIDATE_RELEVANCE_ONLY_HUMAN_CHECK_REQUIRED' for r in rows))
            self.assertTrue(all(r['source_url']=='https://example.org/nvidia' for r in rows))

    def test_candidate_includes_best_extracted_evidence_passage_without_claiming_support(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            full = root / "source.txt"
            full.write_text(
                "TITLE: Official GPU release\nSOURCE: https://example.org/release\nSTATUS: full_text_html\n\n"
                "The company reported quarterly revenue growth across several business areas.\n\n"
                "NVIDIA launched the X90 GPU in March 2025 with a redesigned memory subsystem. "
                "The official announcement lists the release date and technical specifications.\n\n"
                "The company also described its developer ecosystem and software tools.",
                encoding="utf-8")
            data = {"scenes": [{"narration": "NVIDIA launched the X90 GPU in March 2025."}]}
            sources = [{
                "source_type": "official_press_release", "source_quality": "primary_source_candidate",
                "title": "Quarterly company update", "date": "2025",
                "url": "https://example.org/release",
                "excerpt": "The organization shared a general business update.",
                "full_text_path": str(full), "full_text_status": "full_text_html",
            }]
            write_fact_check_queue(data, sources, root)
            with (root / "CLAIM_SOURCE_CANDIDATES.csv").open(encoding="utf-8-sig") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 1)
            self.assertIn("redesigned memory subsystem", rows[0]["evidence_passage_candidate"])
            self.assertEqual(rows[0]["passage_type"], "accessible_full_text")
            self.assertEqual(rows[0]["status"], "CANDIDATE_RELEVANCE_ONLY_HUMAN_CHECK_REQUIRED")

    def test_fact_check_queue_classifies_high_risk_claims_and_never_marks_verified(self):
        data = {"scenes": [{"narration": "The company launched its first device in 2025. This caused a major change."}]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_fact_check_queue(data, [], root)
            with (root / "FACT_CHECK_QUEUE.csv").open(encoding="utf-8-sig") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(rows[0]["claim_type"], "quantitative_or_statistical")
            self.assertEqual(rows[0]["review_priority"], "high")
            self.assertEqual(rows[0]["status"], "HUMAN_VERIFICATION_REQUIRED")
            self.assertEqual(rows[1]["claim_type"], "causal_or_interpretive")

if __name__=='__main__': unittest.main()
