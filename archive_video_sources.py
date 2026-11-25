"""Automatic video discovery for NASA, Library of Congress and NARA.
Only records with usable direct video URLs and conservative rights signals are returned for download.
"""
from __future__ import annotations
import re, urllib.parse
from typing import Any
import requests
UA="YouTubeAIStudio/0.8 (video discovery; see source pages for rights)"

def _s(x: Any) -> str:
    if isinstance(x,list): return "; ".join(_s(v) for v in x)
    if isinstance(x,dict): return _s(x.get("value") or x.get("name") or "")
    return re.sub(r"\s+"," ",str(x or "")).strip()

def _duration_seconds(value: Any) -> int:
    text=str(value or "").strip()
    if not text: return 0
    if re.fullmatch(r"\d+(?:\.\d+)?",text): return int(float(text))
    parts=text.split(":")
    try:
        total=0
        for part in parts: total=total*60+int(float(part))
        return total
    except Exception: return 0

def _get(url,params=None,timeout=30):
    r=requests.get(url,params=params,headers={"User-Agent":UA},timeout=timeout); r.raise_for_status(); return r

def _direct_video(value: Any) -> list[str]:
    urls=[]
    def walk(x):
        if isinstance(x,str):
            low=x.lower().split("?")[0]
            if x.startswith("http") and low.endswith((".mp4",".mov",".m4v",".mpeg",".mpg",".webm")) and not any(z in low for z in ("thumb","poster","preview")):
                urls.append(x)
        elif isinstance(x,dict):
            for k,v in x.items():
                if isinstance(v,str) and v.startswith("http"):
                    low=v.lower().split("?")[0]
                    if low.endswith((".mp4",".mov",".m4v",".mpeg",".mpg",".webm")) and not any(z in low for z in ("thumb","poster","preview")):
                        urls.append(v)
                elif isinstance(v,(dict,list)): walk(v)
        elif isinstance(x,list):
            for v in x: walk(v)
    walk(value)
    return list(dict.fromkeys(urls))

def nasa_video_search(query: str, per_page: int=4) -> list[dict[str,Any]]:
    r=_get("https://images-api.nasa.gov/search",{"q":query,"media_type":"video","page":1})
    items=r.json().get("collection",{}).get("items",[])
    out=[]
    for it in items[:per_page]:
        meta=(it.get("data") or [{}])[0]; nasa_id=meta.get("nasa_id")
        if not nasa_id: continue
        desc=_s(meta.get("description")); title=_s(meta.get("title")) or "NASA video"
        # NASA warns that some pages include third-party copyrighted material; reject explicit signals.
        rights_text=" ".join([desc,_s(meta.get("secondary_creator")),_s(meta.get("copyright"))]).lower()
        if any(x in rights_text for x in ("copyrighted material","all rights reserved","©","copyright holder","third-party copyright")):
            continue
        try:
            manifest=_get(f"https://images-api.nasa.gov/asset/{urllib.parse.quote(str(nasa_id),safe='')}").json()
        except Exception: continue
        urls=_direct_video(manifest)
        if not urls: continue
        urls.sort(key=lambda u:(0 if "~medium" in u else 1, -int(re.search(r"(\d{3,4})p",u).group(1)) if re.search(r"(\d{3,4})p",u) else 0))
        creator=_s(meta.get("center")) or "NASA"
        out.append({"provider":"NASA","id":str(nasa_id),"url":urls[0],"page":f"https://images.nasa.gov/details/{nasa_id}",
            "creator":creator,"title":title,"duration":0,"width":1280,"license":"NASA Media Usage Guidelines (item-level review required)",
            "license_url":"https://www.nasa.gov/nasa-brand-center/images-and-media/",
            "license_status":"ALLOWLISTED_NASA_MEDIA_GUIDELINES","attribution":f"{creator} / NASA",
            "rights_status":"NASA media guidance; no explicit third-party copyright marker found in API metadata. Check the item page before publication."})
    return out

def _loc_rights(item: dict[str,Any]) -> tuple[bool,str]:
    fields=[item.get("rights"),item.get("rights_advisory"),item.get("rights_information")]
    text=" ".join(_s(x) for x in fields).lower()
    allowed=("no known restrictions on publication" in text or "public domain" in text or "cc0" in text or "creative commons attribution" in text)
    blocked=any(x in text for x in ("publication may be restricted","copyright not evaluated","rights status not evaluated","permission required"))
    return allowed and not blocked, text[:500]

def loc_video_search(query: str, per_page: int=4) -> list[dict[str,Any]]:
    r=_get("https://www.loc.gov/film-and-videos/",{"q":query,"fo":"json","c":per_page})
    out=[]
    for summary in r.json().get("results",[])[:per_page]:
        item_url=summary.get("id")
        if not item_url: continue
        if not item_url.startswith("https://"): item_url="https://www.loc.gov"+item_url
        try: detail=_get(item_url,{"fo":"json"}).json()
        except Exception: continue
        item=detail.get("item",{}) or {}
        ok,rights=_loc_rights(item)
        if not ok or item.get("access_restricted"): continue
        urls=_direct_video(detail.get("resources",[])) or _direct_video(item)
        if not urls: continue
        title=_s(item.get("title") or summary.get("title")) or "Library of Congress video"
        creator=_s(item.get("contributor") or item.get("contributors")) or "Library of Congress"
        out.append({"provider":"Library of Congress","id":str(item.get("id") or summary.get("id")),"url":urls[0],"page":item_url,
            "creator":creator,"title":title,"duration":0,"width":1280,"license":"No known restrictions / public domain statement in item metadata",
            "license_url":item_url,"license_status":"ALLOWLISTED_PD_CC0_CC_BY","attribution":f"{creator} — Library of Congress",
            "rights_status":"Rights advisory found in item metadata; verify original record and any third-party rights."})
    return out

def internet_archive_video_search(query: str, per_page: int=3) -> list[dict[str,Any]]:
    """Search Internet Archive moving-image items; only ingest records with explicit permissive rights metadata."""
    search=_get("https://archive.org/advancedsearch.php",{
        "q":f'({query}) AND mediatype:movies',
        "fl[]":["identifier","title","creator","year"],"rows":per_page,"page":1,"output":"json"})
    docs=search.json().get("response",{}).get("docs",[])
    out=[]
    for doc in docs[:per_page]:
        ident=str(doc.get("identifier", ""))
        if not ident: continue
        try: meta=_get(f"https://archive.org/metadata/{urllib.parse.quote(ident,safe='')}").json()
        except Exception: continue
        md=meta.get("metadata",{}) or {}
        lic_url=_s(md.get("licenseurl") or md.get("license_url"))
        rights=_s(md.get("rights") or md.get("rights_statement") or "")
        combined=(lic_url+" "+rights).lower()
        is_pd=("publicdomain/mark" in combined or "publicdomain/zero" in combined or "public domain" in combined)
        is_cc_by=bool(re.search(r"creativecommons\.org/licenses/by/[0-9.]+",combined)) and not any(x in combined for x in ("by-sa","by-nc","by-nd"))
        if not (is_pd or is_cc_by): continue
        files=meta.get("files",[]) or []
        candidates=[]
        for f in files:
            name=str(f.get("name", "")); low=name.lower()
            if low.endswith((".mp4",".ogv",".webm",".mov")) and not any(x in low for x in ("sample","thumb","preview")):
                try: size=int(f.get("size",0) or 0)
                except Exception: size=0
                if size and size > 600*1024*1024: continue
                candidates.append((0 if low.endswith(".mp4") else 1,size,name))
        if not candidates: continue
        candidates.sort(key=lambda x:(x[0],x[1] if x[1] else 10**12))
        name=candidates[0][2]
        url=f"https://archive.org/download/{urllib.parse.quote(ident,safe='')}/{urllib.parse.quote(name,safe='/')}"
        title=_s(md.get("title") or doc.get("title")) or ident
        creator=_s(md.get("creator") or doc.get("creator")) or "Unknown"
        license_name="Public Domain" if is_pd else "Creative Commons Attribution (CC BY)"
        out.append({"provider":"Internet Archive","id":ident,"url":url,"page":f"https://archive.org/details/{urllib.parse.quote(ident,safe='')}",
            "creator":creator,"title":title,"duration":_duration_seconds(md.get("runtime")),"width":1280,
            "license":license_name,"license_url":lic_url or "https://archive.org/about/terms.php",
            "license_status":"ALLOWLISTED_PD_CC0_CC_BY","attribution":f"{creator} — {title} — Internet Archive",
            "rights_status":"Explicit Public Domain/CC BY rights metadata found; verify the item record and embedded third-party content."})
    return out
