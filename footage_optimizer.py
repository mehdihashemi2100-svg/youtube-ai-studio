"""Adaptive documentary-footage ranking, budgeting and reuse safeguards.

All priority/source scores are editorial heuristics unless the provider supplies real ratings.
They are not audience votes, factual verification or legal advice.
"""
from __future__ import annotations
import math, re
from typing import Any

_WORD = re.compile(r"[a-z0-9]{3,}", re.I)
_EVIDENCE = re.compile(r"\b(according to|study|research|report|data|survey|expert|engineer|scientist|filing|patent|measured|announced|launched|compared|versus|because|therefore)\b", re.I)
_NUMERIC = re.compile(r"\b\d+(?:[.,]\d+)?\s?(?:%|million|billion|trillion|GHz|MHz|nm|GB|TB|years?|months?)?\b", re.I)
_STOP = {"the","and","for","with","from","that","this","into","how","why","are","was","were","its","their","about","you","your","they","them","then","than"}

def tokens(text: str) -> set[str]:
    return {x.lower() for x in _WORD.findall(text or "") if x.lower() not in _STOP}

def scene_priority_score(scene: dict[str, Any]) -> tuple[float, str]:
    try:
        if scene.get("editorial_priority_score") is not None:
            value=max(1.0,min(10.0,float(scene["editorial_priority_score"])))
            return value, str(scene.get("editorial_priority_rationale") or "Manual/editorial score; review required")
    except (TypeError, ValueError):
        pass
    text=f"{scene.get('heading','')} {scene.get('narration','')}"
    words=len(_WORD.findall(text)); evidence=len(_EVIDENCE.findall(text)); numbers=len(_NUMERIC.findall(text))
    contrast=len(re.findall(r"\b(however|but|yet|while|although|instead|risk|impact|breakthrough|consequence|controversy|expert|opinion|critic|review)\b",text,re.I))
    score=2.8+min(2.1,words/85)+min(1.7,evidence*.45)+min(1.2,numbers*.35)+min(1.5,contrast*.35)
    return round(max(1,min(10,score)),2), f"Heuristic estimate: {words} words; {evidence} evidence cues; {numbers} quantified details; {contrast} significance/opinion cues. Not verified."

def score_clip_for_scene(item: dict[str, Any], scene: dict[str, Any]) -> tuple[float, dict[str,float]]:
    scene_text=" ".join([str(scene.get("heading","")),str(scene.get("narration",""))," ".join(map(str,scene.get("visual_queries") or []))])
    item_text=" ".join(str(item.get(k,"")) for k in ("title","description","tags","keywords","creator"))
    a,b=tokens(scene_text),tokens(item_text);lexical=len(a&b)/max(1,len(a|b))
    lexical_fit=min(10.0,2.0+lexical*45.0)
    try: vision=max(0.0,min(10.0,float(item.get("vision_score")))) if item.get("vision_score") is not None else None
    except (TypeError,ValueError): vision=None
    visual=.76*vision+.24*lexical_fit if vision is not None else lexical_fit
    try: width=max(0,int(item.get("width") or 0))
    except (TypeError,ValueError): width=0
    try: height=max(0,int(item.get("height") or 0))
    except (TypeError,ValueError): height=0
    resolution_w=min(10,3+width/1920*7) if width else 4.0
    resolution_h=min(10,3+height/1080*7) if height else 4.0
    resolution=(resolution_w+resolution_h)/2
    try: duration=max(0,float(item.get("duration") or 0))
    except (TypeError,ValueError): duration=0
    duration_score=min(10,2+math.log1p(duration)*1.35) if duration else 4
    try: rating=max(0,min(10,float(item.get("rating")))) if item.get("rating") is not None else 5
    except (TypeError,ValueError): rating=5
    try: reviews=max(0,int(item.get("review_count") or 0))
    except (TypeError,ValueError): reviews=0
    conf=min(1,reviews/100);rating_component=5*(1-conf)+rating*conf
    metadata_quality=(2.0 if str(item.get("title","")).strip() else 0.0)
    metadata_quality+=(2.0 if str(item.get("description","")).strip() else 0.0)
    metadata_quality+=(1.5 if str(item.get("creator","")).strip() and str(item.get("creator","")).lower() not in {"unknown","anonymous"} else 0.0)
    metadata_quality+=(2.0 if duration>0 else 0.0)
    metadata_quality+=(1.5 if width>0 and height>0 else 0.0)
    metadata_quality+=(1.0 if item.get("page") else 0.0)
    total=.50*visual+.17*resolution+.16*duration_score+.09*rating_component+.08*metadata_quality
    return round(max(0,min(10,total)),3), {
        "scene_fit":round(visual,3),"lexical_overlap":round(lexical,4),"resolution":round(resolution,3),
        "duration":round(duration_score,3),"provider_rating_component":round(rating_component,3),
        "metadata_quality":round(metadata_quality,3)}

def desired_source_count(scene: dict[str,Any], candidate_count:int, maximum:int=6, candidate_scores:list[float]|None=None)->int:
    if candidate_count<=0:return 0
    priority,_=scene_priority_score(scene); wanted=2
    if priority>=4.5:wanted+=1
    if priority>=6:wanted+=1
    if priority>=7.5:wanted+=1
    if priority>=9 and candidate_count>=6:wanted+=1
    if candidate_scores:
        top=sorted((max(0,min(10,float(x))) for x in candidate_scores),reverse=True)[:3]
        avg=sum(top)/len(top)
        if avg>=7.5:wanted+=1
        if avg>=8.8 and candidate_count>=5:wanted+=1
    return max(1,min(maximum,candidate_count,wanted))

def allocate_scene_budgets(scene:dict[str,Any], total_seconds:float, items:list[dict[str,Any]])->list[dict[str,Any]]:
    if not items or total_seconds<=0:return []
    priority,rationale=scene_priority_score(scene); weights=[]; capacities=[]
    for item in items:
        score=float(item.get("value_score") or score_clip_for_scene(item,scene)[0])
        match=float(item.get("scene_match_score") or score)
        duration=max(0,float(item.get("duration") or 0))
        duration_factor=.72+.28*min(1,math.log1p(duration)/math.log1p(600)) if duration else .86
        weights.append(max(.01,(max(.3,score)**1.45)*(.65+.35*max(.2,match)/10)*duration_factor))
        cap=item.get("remaining_duration_s") if "remaining_duration_s" in item else item.get("actual_duration_s",total_seconds)
        capacities.append(max(0,float(cap or 0)))
    if sum(capacities)+.05<total_seconds:
        raise RuntimeError(f"Only {sum(capacities):.1f}s of unique source footage remain for a {total_seconds:.1f}s narration scene. The app will not loop or repeat previously used shots; obtain more footage.")
    allocations=[0.0]*len(items); active=set(range(len(items))); remaining=float(total_seconds)
    while active and remaining>.001:
        weight_sum=sum(weights[i] for i in active) or len(active); saturated=[]
        for i in list(active):
            proposed=remaining*weights[i]/weight_sum; cap_left=capacities[i]-allocations[i]
            if proposed>=cap_left-1e-9:
                allocations[i]+=cap_left; remaining-=cap_left; saturated.append(i)
        if saturated:active.difference_update(saturated);continue
        for i in active:allocations[i]+=remaining*weights[i]/weight_sum
        remaining=0
    if sum(allocations)+.05<total_seconds:raise RuntimeError("Unique source allocation could not cover the scene without repetition.")
    out=[]
    for item,seconds in zip(items,allocations):
        if seconds<=.05:continue
        out.append({"item":item,"share":seconds/total_seconds,"duration_s":seconds,"priority_score":priority,"priority_rationale":rationale,"source_value_score":float(item.get("value_score") or score_clip_for_scene(item,scene)[0])})
    return out

def desired_shot_count(source_duration:float,allocated_seconds:float,value_score:float=5,candidate_count:int=2,maximum:int=6)->int:
    if source_duration<=0 or allocated_seconds<=0:return 1
    ratio=source_duration/max(1,allocated_seconds)
    count=1 if ratio<2 else 2 if ratio<4 else 3 if ratio<8 else 4 if ratio<15 else 5 if ratio<28 else 6
    if value_score>=8.5 and ratio>=3:count+=1
    if candidate_count<=1 and ratio>=6:count+=1
    return max(1,min(maximum,count,max(1,int(allocated_seconds/2.5))))

def can_reuse_source(item:dict[str,Any],scene:dict[str,Any],previous_scene_count:int)->bool:
    if previous_scene_count>=6:return False
    score,parts=score_clip_for_scene(item,scene); duration=float(item.get("duration") or 0)
    strong=score>=6.4 or (float(item.get("vision_score") or 0)>=8 and score>=5.8)
    return parts["lexical_overlap"]>=.025 and strong and (duration>=45 or score>=8)

def validate_independent_sources(items:list[dict[str,Any]],minimum:int=2)->None:
    identities=set()
    for x in items:
        path=x.get("local_path")
        if not path:continue
        identities.add(str(x.get("file_sha256") or x.get("id") or path))
    if len(identities)<minimum:
        raise RuntimeError(f"Only {len(identities)} distinct approved video source file(s) are available; at least {minimum} are required. Add more approved footage; one source will not be counted twice.")
