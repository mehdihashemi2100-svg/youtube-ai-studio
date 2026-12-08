from __future__ import annotations
import unittest
from unittest import mock
import archive_video_sources as av
import research_engine as re
import deep_research
import app
import tempfile
from pathlib import Path

class FakeResponse:
    def __init__(self, payload=None, text='', status=200):
        self._payload=payload or {}; self.text=text; self.status_code=status; self.content=text.encode()
    def json(self): return self._payload
    def raise_for_status(self):
        if self.status_code>=400: raise RuntimeError(f'HTTP {self.status_code}')

class ArchiveProviderTests(unittest.TestCase):
    def test_direct_video_extractor_accepts_manifest_strings(self):
        urls=av._direct_video(['https://cdn.example/a.mp4','https://cdn.example/poster.jpg'])
        self.assertEqual(urls,['https://cdn.example/a.mp4'])

    def test_nasa_video_search_returns_direct_video_with_caution(self):
        search=FakeResponse({'collection':{'items':[{'data':[{'nasa_id':'ABC123','title':'Rocket test','center':'NASA','description':'Launch footage'}]}]}})
        manifest=FakeResponse(['https://cdn.example/ABC123~medium.mp4'])
        with mock.patch.object(av.requests,'get',side_effect=[search,manifest]):
            items=av.nasa_video_search('rocket launch',2)
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]['provider'],'NASA')
        self.assertEqual(items[0]['license_status'],'ALLOWLISTED_NASA_MEDIA_GUIDELINES')
        self.assertIn('check the item page',items[0]['rights_status'].lower())

    def test_nasa_rejects_explicit_third_party_copyright_marker(self):
        search=FakeResponse({'collection':{'items':[{'data':[{'nasa_id':'ABC123','title':'Licensed clip','description':'Contains copyrighted material'}]}]}})
        with mock.patch.object(av.requests,'get',return_value=search):
            self.assertEqual(av.nasa_video_search('test',2),[])

    def test_loc_requires_explicit_clear_rights_advisory(self):
        search=FakeResponse({'results':[{'id':'https://www.loc.gov/item/123/','title':'Old film'}]})
        detail=FakeResponse({'item':{'id':'123','title':'Old film','rights_advisory':'No known restrictions on publication.'},
                             'resources':[{'files':[[{'filename':'https://tile.loc.gov/video/film.mov'}]]}]})
        with mock.patch.object(av.requests,'get',side_effect=[search,detail]):
            items=av.loc_video_search('old film',2)
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]['provider'],'Library of Congress')

    def test_internet_archive_only_returns_explicit_public_domain_or_cc_by_video(self):
        search=FakeResponse({"response":{"docs":[{"identifier":"techfilm1","title":"Early computer film","creator":"Archive creator"}]}})
        meta=FakeResponse({"metadata":{"title":"Early computer film","creator":"Archive creator","licenseurl":"https://creativecommons.org/licenses/by/4.0/","runtime":"00:02:30"},
                           "files":[{"name":"film.mp4","size":"12000000"},{"name":"thumb.jpg","size":"10000"}]})
        with mock.patch.object(av.requests,'get',side_effect=[search,meta]):
            items=av.internet_archive_video_search('early computer',2)
        self.assertEqual(len(items),1)
        self.assertEqual(items[0]['provider'],'Internet Archive')
        self.assertEqual(items[0]['duration'],150)
        self.assertIn('film.mp4',items[0]['url'])


    def test_fact_check_queue_marks_numeric_and_superlative_claims_for_human_review(self):
        data={"scenes":[{"narration":"The company launched its first chip in 2024. It became popular."}]}
        sources=[{"url":"https://example.com/source"}]
        with tempfile.TemporaryDirectory() as td:
            app.write_fact_check_queue(data,sources,Path(td))
            text=(Path(td)/"FACT_CHECK_QUEUE.csv").read_text(encoding="utf-8-sig")
            self.assertIn("HUMAN_VERIFICATION_REQUIRED",text)
            self.assertIn("2024",text)
            self.assertIn("EDITORIAL_REVIEW_GUIDE.txt",[p.name for p in Path(td).iterdir()])

    def test_chapters_and_shorts_suggestions_are_generated(self):
        data={"scenes":[{"heading":"The Beginning","narration":"A short opening."},{"heading":"The Breakthrough","narration":"A longer scene."}]}
        with tempfile.TemporaryDirectory() as td:
            app.write_chapters_and_shorts(data,[35.0,45.0],Path(td))
            chapters=(Path(td)/"CHAPTERS.txt").read_text(encoding="utf-8")
            self.assertIn("00:00 The Beginning",chapters)
            self.assertIn("00:35 The Breakthrough",chapters)
            self.assertTrue((Path(td)/"SHORTS_SUGGESTIONS.csv").is_file())


class ResearchEngineTests(unittest.TestCase):
    def test_collect_research_frontloads_review_opinion_leads_without_claiming_consensus(self):
        review = {"source_type": "review_lead", "source_quality": "review_and_critic_opinion_lead_not_a_rating_source_until_opened",
                  "title": "Film X: a divided critical response", "url": "https://example.com/review",
                  "date": "2026-01-01", "author": "Reviewer", "excerpt": "An individual review with its own score."}
        empty = []
        with mock.patch.object(deep_research, "openalex", return_value=[]), \
             mock.patch.object(re, "wikipedia", return_value=[]), \
             mock.patch.object(re, "crossref", return_value=[]), \
             mock.patch.object(re, "arxiv", return_value=[]), \
             mock.patch.object(re, "google_news", side_effect=[[review], empty, empty]):
            notes, sources = re.collect_research("Film X")
        self.assertTrue(notes.startswith("REVIEW, RATINGS, CRITICISM AND EXPERT-OPINION LEADS"))
        self.assertIn("not verified ratings or consensus", notes)
        self.assertEqual(sources[0]["source_type"], "review_lead")

    def test_collect_research_isolates_provider_failures_and_deduplicates(self):
        source={'source_type':'scholarly_metadata','source_quality':'scholarly_record_check_full_text','title':'Paper','url':'https://doi.org/10/x','date':'2025','author':'A','excerpt':'abstract'}
        with mock.patch.object(deep_research,'openalex',return_value=[]), \
             mock.patch.object(re,'wikipedia',side_effect=RuntimeError('offline')), \
             mock.patch.object(re,'crossref',return_value=[source]), \
             mock.patch.object(re,'arxiv',return_value=[dict(source,source_type='preprint')]), \
             mock.patch.object(re,'google_news',return_value=[]):
            notes,sources=re.collect_research('quantum chips')
        self.assertIn('Paper',notes)
        self.assertEqual(len(sources),1)
        self.assertEqual(sources[0]['source_type'],'scholarly_metadata')

if __name__=='__main__': unittest.main(verbosity=2)
