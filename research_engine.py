"""Multi-source research dossier for YouTube AI Studio.
Uses public metadata/search APIs; source snippets are leads, not legal or factual certification.
"""
from __future__ import annotations
import re, urllib.parse, xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any
import requests

UA = "YouTubeAIStudio/1.0 (documentary research; respectful API client)"

def _clean(value: Any, limit: int = 1600) -> str:
    value = re.sub(r"<[^>]+>", " ", str(value or ""))
    value = re.sub(r"\s+", " ", value).strip()
    return value[:limit]

def _get(url: str, params: dict[str, Any], timeout: int = 25) -> requests.Response:
    r = requests.get(url, params=params, headers={"User-Agent": UA}, timeout=timeout)
    r.raise_for_status()
    return r

def wikipedia(topic: str, limit: int = 4) -> list[dict[str, str]]:
    api = "https://en.wikipedia.org/w/api.php"
    p = _get(api, {"action":"query","list":"search","srsearch":topic,"srlimit":limit,"format":"json","utf8":1})
    out = []
    for hit in p.json().get("query",{}).get("search",[])[:limit]:
        title = hit.get("title", "")
        d = _get(api, {"action":"query","prop":"extracts","explaintext":1,"exchars":1800,"titles":title,"format":"json","redirects":1})
        pages = d.json().get("query",{}).get("pages",{})
        page = next(iter(pages.values()), {})
        excerpt = _clean(page.get("extract", ""))
        if excerpt:
            out.append({"source_type":"encyclopedia","source_quality":"background_only","title":title,
                "url":"https://en.wikipedia.org/wiki/"+urllib.parse.quote(title.replace(" ","_")),"date":"",
                "author":"Wikipedia contributors","excerpt":excerpt})
    return out

def crossref(topic: str, limit: int = 5) -> list[dict[str, str]]:
    r = _get("https://api.crossref.org/works", {"query.bibliographic":topic,"rows":limit,
        "select":"title,author,URL,DOI,published-print,published-online,abstract,publisher,type"})
    out=[]
    for x in r.json().get("message",{}).get("items",[])[:limit]:
        title = _clean((x.get("title") or [""])[0], 240)
        if not title: continue
        date_obj = x.get("published-print") or x.get("published-online") or {}
        parts = date_obj.get("date-parts", [[]])[0]
        date = "-".join(str(z) for z in parts) if parts else ""
        authors = ", ".join(" ".join(filter(None,[a.get("given"),a.get("family")])) for a in x.get("author",[])[:4])
        url = x.get("URL") or ("https://doi.org/"+x["DOI"] if x.get("DOI") else "")
        links = x.get("link") or []
        pdf_url = next((a.get("URL","") for a in links if "pdf" in str(a.get("content-type","")).lower()), "")
        out.append({"source_type":"scholarly_metadata","source_quality":"scholarly_record_check_full_text",
            "title":title,"url":url,"pdf_url":pdf_url,"date":date,"author":authors,"excerpt":_clean(x.get("abstract", ""),1200) or "Abstract not supplied by Crossref; open the DOI/full text."})
    return out

def arxiv(topic: str, limit: int = 5) -> list[dict[str, str]]:
    r = _get("https://export.arxiv.org/api/query", {"search_query":"all:"+topic,"start":0,"max_results":limit,"sortBy":"relevance","sortOrder":"descending"}, timeout=35)
    root = ET.fromstring(r.text)
    ns={"a":"http://www.w3.org/2005/Atom"}
    out=[]
    for e in root.findall("a:entry",ns):
        title=_clean(e.findtext("a:title",default="",namespaces=ns),240)
        if not title: continue
        url=e.findtext("a:id",default="",namespaces=ns)
        arxiv_id=url.rsplit("/",1)[-1]
        date=e.findtext("a:published",default="",namespaces=ns)[:10]
        authors=", ".join(_clean(a.findtext("a:name",default="",namespaces=ns),80) for a in e.findall("a:author",ns)[:4])
        abstract=_clean(e.findtext("a:summary",default="",namespaces=ns),1300)
        out.append({"source_type":"preprint","source_quality":"preprint_not_peer_reviewed_by_default","title":title,"url":url,"full_text_url":f"https://arxiv.org/html/{arxiv_id}","pdf_url":f"https://arxiv.org/pdf/{arxiv_id}","date":date,"author":authors,"excerpt":abstract})
    return out

def google_news(topic: str, limit: int = 5, source_type: str = "news_lead") -> list[dict[str, str]]:
    q=urllib.parse.quote(topic)
    url=f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
    r=requests.get(url,headers={"User-Agent":UA},timeout=25); r.raise_for_status()
    root=ET.fromstring(r.content); out=[]
    for item in root.findall("./channel/item")[:limit]:
        title=_clean(item.findtext("title"),240)
        link=item.findtext("link") or ""
        desc=_clean(item.findtext("description"),700)
        pub=_clean(item.findtext("pubDate"),100)
        if title and link:
            quality = {
                "review_lead": "review_and_critic_opinion_lead_not_a_rating_source_until_opened",
                "expert_opinion_lead": "expert_opinion_and_debate_lead_not_a_consensus",
            }.get(source_type, "headline_lead_open_original_article")
            out.append({"source_type":source_type,"source_quality":quality,"title":title,"url":link,"date":pub,"author":"","excerpt":desc})
    return out

def collect_research(topic: str, log=None, fulltext_dir=None) -> tuple[str, list[dict[str,str]]]:
    """Collect several source classes independently; one failed API never blocks others."""
    providers=[("Wikipedia background",lambda:wikipedia(topic,4)),("Crossref scholarly records",lambda:crossref(topic,5)),
              ("arXiv research preprints",lambda:arxiv(topic,5)),("OpenAlex open-access research",lambda:__import__("deep_research").openalex(topic,8)),
              ("Google News current leads",lambda:google_news(topic,5)),
              ("Google News reviews, ratings and criticism",lambda:google_news(f"{topic} reviews ratings critics",5,"review_lead")),
              ("Google News expert opinions and debate",lambda:google_news(f"{topic} expert opinions analysis debate controversy",5,"expert_opinion_lead"))]
    sources=[]
    for label,fn in providers:
        try:
            found=fn(); sources.extend(found)
            if log: log(f"Research: {label}: {len(found)} result(s).")
        except Exception as exc:
            if log: log(f"Research warning — {label}: {type(exc).__name__}: {str(exc)[:180]}")
    # Deduplicate by canonical URL, preserve the first/strongest source class.
    seen=set(); unique=[]
    for s in sources:
        u=s.get("url","")
        if u and u not in seen: seen.add(u); unique.append(s)
    # Editorial leads are prioritized in both the prompt and the returned source list.
    editorial_priority = {"review_lead": 0, "expert_opinion_lead": 1}
    unique.sort(key=lambda item: editorial_priority.get(item.get("source_type", ""), 2))
    if fulltext_dir is not None:
        try:
            from deep_research import expand_full_text
            unique, full_text = expand_full_text(unique, fulltext_dir, log)
        except Exception as exc:
            full_text = ""
            if log: log(f"Deep research warning: {type(exc).__name__}: {str(exc)[:160]}")
    else:
        full_text = ""
    notes=[]
    for i,s in enumerate(unique,1):
        notes.append(f"[{i}] TYPE: {s['source_type']} | QUALITY: {s['source_quality']} | DATE: {s.get('date','')}\nTITLE: {s['title']}\nAUTHOR: {s.get('author','')}\nURL: {s['url']}\nEXCERPT: {s.get('excerpt','')}")
    if not unique:
        return "No external research sources were reachable. Do not invent facts; mark all specific claims for human verification.", []
    editorial_sources = [s for s in unique if s.get("source_type") in {"review_lead", "expert_opinion_lead"}]
    editorial_block = ""
    if editorial_sources:
        editorial_notes = []
        for i, item in enumerate(editorial_sources[:10], 1):
            editorial_notes.append(
                f"[{i}] TYPE: {item.get('source_type')} | DATE: {item.get('date','')}\n"
                f"TITLE: {item.get('title','')}\nURL: {item.get('url','')}\n"
                f"LEAD ONLY: {item.get('excerpt','')}\n"
                "Open the original article; distinguish an individual review from an aggregate rating or broad consensus."
            )
        editorial_block = ("REVIEW, RATINGS, CRITICISM AND EXPERT-OPINION LEADS (not verified ratings or consensus):\n\n"
                           + "\n\n".join(editorial_notes) + "\n\n")
    return ((editorial_block + "OPEN-ACCESS FULL TEXT EXTRACTS (source-linked, prompt excerpts):\n\n" + full_text + "\n\nSOURCE METADATA:\n\n" + "\n\n".join(notes)) if full_text else (editorial_block + "No accessible full text was retrieved; use source links and do not infer full-text coverage.\n\n" + "\n\n".join(notes))), unique
