import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from deep_research import TextExtractor, expand_full_text, fetch_text

class DeepResearchTests(unittest.TestCase):
    def test_html_extractor_skips_navigation_and_scripts(self):
        p=TextExtractor(); p.feed('<html><nav>menu</nav><script>bad()</script><main><h1>Title</h1><p>Evidence paragraph.</p></main></html>')
        text=' '.join(p.parts)
        self.assertIn('Title',text); self.assertIn('Evidence paragraph',text)
        self.assertNotIn('menu',text); self.assertNotIn('bad()',text)

    @patch('deep_research.requests.get')
    def test_fetch_text_reads_public_html(self, get):
        class Resp:
            status_code=200; headers={'content-type':'text/html'}
            def __enter__(self): return self
            def __exit__(self,*a): pass
            def raise_for_status(self): pass
            def iter_content(self,chunk_size): yield b'<html><main><h1>Public article</h1><p>'+b'Open text. '*300+b'</p></main></html>'
        get.return_value=Resp()
        text,status=fetch_text('https://example.org/article')
        self.assertEqual(status,'full_text_html'); self.assertIn('Public article',text)

    @patch('deep_research.fetch_text')
    def test_reviews_and_opinions_are_prioritized_for_fulltext_retrieval(self, fetch):
        fetch.side_effect = [
            ("Review source full text. " * 100, "full_text_html"),
            ("Scholarly full text. " * 100, "full_text_pdf"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            sources = [
                {"title": "Research paper", "url": "https://example.org/paper", "source_type": "preprint"},
                {"title": "Film critics review", "url": "https://example.org/review", "source_type": "review_lead"},
            ]
            _, combined = expand_full_text(sources, Path(tmp))
        self.assertEqual(fetch.call_args_list[0].args[0], "https://example.org/review")
        self.assertIn("Film critics review", combined)

    @patch('deep_research.fetch_text')
    def test_fulltext_is_saved_and_linked(self, fetch):
        fetch.return_value=('Important open research text. '*100,'full_text_html')
        with tempfile.TemporaryDirectory() as tmp:
            src=[{'title':'Open paper','url':'https://example.org/paper','source_type':'preprint'}]
            result, combined=expand_full_text(src,Path(tmp))
            self.assertEqual(result[0]['full_text_status'],'full_text_html')
            self.assertTrue(Path(result[0]['full_text_path']).is_file())
            self.assertIn('Important open research text',combined)

if __name__=='__main__': unittest.main()
