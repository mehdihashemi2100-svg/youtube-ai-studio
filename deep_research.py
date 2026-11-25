"""Respectful full-text research expansion for public/open-access sources.
Never bypasses paywalls, logins, robots restrictions, or access controls.
"""
from __future__ import annotations
import hashlib, html, re, time
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
import requests

UA = "YouTubeAIStudio/1.1.0 (open-access research; contact: local desktop app)"
MAX_BYTES = 8 * 1024 * 1024
MAX_CHARS_PER_SOURCE = 14000
MAX_TOTAL_CHARS = 60000
MAX_STORED_CHARS_PER_SOURCE = 500000

class TextExtractor(HTMLParser):
    SKIP = {"script", "style", "nav", "footer", "header", "noscript", "svg", "form"}
    def __init__(self):
        super().__init__(); self.parts=[]; self.skip=0
    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP: self.skip += 1
    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip: self.skip -= 1
        if tag in {"p","h1","h2","h3","li","br"}: self.parts.append("\n")
    def handle_data(self, data):
        if not self.skip and data.strip(): self.parts.append(data.strip())

def clean_text(s: str) -> str:
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", s).strip()

def extract_pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
        import io
        reader = PdfReader(io.BytesIO(data))
        chunks=[]
        for page in reader.pages[:60]:
            chunks.append(page.extract_text() or "")
        return "\n".join(chunks)
    except Exception:
        return ""

def fetch_text(url: str) -> tuple[str,str]:
    if not url or urlparse(url).scheme not in {"http","https"}: return "", "no_public_url"
    try:
        with requests.get(url, headers={"User-Agent":UA}, timeout=(10,35), stream=True, allow_redirects=True) as r:
            if r.status_code in (401,403,404,429): return "", f"not_accessible_http_{r.status_code}"
            r.raise_for_status()
            ctype = r.headers.get("content-type","").lower()
            chunks=[]; size=0
            for chunk in r.iter_content(65536):
                if not chunk: continue
                size += len(chunk)
                if size > MAX_BYTES: return "", "size_limit_reached"
                chunks.append(chunk)
            data=b"".join(chunks)
        if "pdf" in ctype or data[:4] == b"%PDF":
            text=extract_pdf(data)
            return (text, "full_text_pdf") if len(text)>1000 else ("", "pdf_text_extraction_unavailable")
        if "html" in ctype or b"<html" in data[:1000].lower() or b"<!doctype" in data[:1000].lower():
            decoded=data.decode("utf-8",errors="replace")
            text=""
            try:
                import trafilatura
                text=trafilatura.extract(decoded, include_comments=False, include_tables=True, favor_precision=True) or ""
            except Exception:
                pass
            if len(text)<1200:
                parser=TextExtractor(); parser.feed(decoded)
                text=clean_text(" ".join(parser.parts))
            if len(text)<1200: return "", "page_too_short_or_blocked"
            return text, "full_text_html"
        return "", "unsupported_content_type"
    except requests.HTTPError as e: return "", f"http_error_{getattr(e.response,'status_code','unknown')}"
    except Exception as e: return "", f"fetch_error_{type(e).__name__}"

def openalex(topic: str, limit: int=8) -> list[dict[str,Any]]:
    r=requests.get("https://api.openalex.org/works",params={"search":topic,"per-page":limit,"filter":"open_access.is_oa:true","select":"id,doi,title,publication_year,authorships,primary_location,open_access,biblio"},headers={"User-Agent":UA},timeout=25)
    r.raise_for_status(); out=[]
    for x in r.json().get("results",[]):
        loc=x.get("primary_location") or {}; source=loc.get("source") or {}; oa=x.get("open_access") or {}
        landing=loc.get("landing_page_url") or ("https://doi.org/"+x["doi"].split("doi.org/")[-1] if x.get("doi") else "")
        pdf=loc.get("pdf_url") or oa.get("oa_url") or ""
        authors=", ".join((a.get("author") or {}).get("display_name","") for a in x.get("authorships",[])[:4])
        out.append({"source_type":"open_access_scholarly_work","source_quality":"openalex_metadata_fulltext_attempted","title":clean_text(x.get("title", "")),"author":authors,"date":str(x.get("publication_year") or ""),"url":landing or pdf,"pdf_url":pdf,"excerpt":"","full_text_status":"pending"})
    return out

def expand_full_text(sources: list[dict[str,Any]], folder: Path, log=None) -> tuple[list[dict[str,Any]],str]:
    folder.mkdir(parents=True,exist_ok=True); used=0; blocks=[]
    # Highest-value open scholarly records and source pages first; no auth/cookie/paywall circumvention.
    priority = {"review_lead": 0, "expert_opinion_lead": 1,
                "preprint": 2, "open_access_scholarly_work": 3}
    candidates=sorted(sources,key=lambda x: priority.get(x.get("source_type", ""), 4))
    count=0
    for s in candidates:
        if count>=12 or used>=MAX_TOTAL_CHARS: break
        urls=[]
        if s.get("full_text_url"): urls.append(s["full_text_url"])
        if s.get("pdf_url") and s["pdf_url"] not in urls: urls.append(s["pdf_url"])
        if s.get("url") and s["url"] not in urls: urls.append(s["url"])
        text=""; status="not_attempted"
        for url in urls:
            text,status=fetch_text(url)
            if text: break
        if not text:
            s["full_text_status"]=status
            continue
        original_chars=len(text)
        stored_text=text[:MAX_STORED_CHARS_PER_SOURCE]
        model_text=text[:min(MAX_CHARS_PER_SOURCE,MAX_TOTAL_CHARS-used)]
        digest=hashlib.sha256((s.get("url","")+s.get("title","")).encode()).hexdigest()[:12]
        path=folder/f"source_{digest}.txt"
        path.write_text(f"TITLE: {s.get('title','')}\nSOURCE: {s.get('url','')}\nSTATUS: {status}\nORIGINAL_CHAR_COUNT: {original_chars}\nSTORED_CHAR_COUNT: {len(stored_text)}\n\n{stored_text}\n",encoding="utf-8")
        final_status=status if original_chars<=len(stored_text) else status+"_storage_capped"
        s["full_text_status"]=final_status; s["full_text_path"]=str(path); s["full_text_chars"]=str(original_chars); s["full_text_stored_chars"]=str(len(stored_text)); s["full_text_excerpt"]=text[:900]
        blocks.append(f"FULL TEXT EXTRACT: {s.get('title','')}\nURL: {s.get('url','')}\nTEXT: {model_text}")
        used+=len(model_text); count+=1
        if log: log(f"Deep research: retrieved accessible text ({len(text):,} chars): {s.get('title','')[:100]}")
        time.sleep(0.15)
    return sources,"\n\n".join(blocks)
