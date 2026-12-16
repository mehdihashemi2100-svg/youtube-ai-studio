"""Actionable Persian diagnostics for common desktop production failures."""
from __future__ import annotations
from pathlib import Path
from typing import Any

def diagnose_error(error: Any, stage: str="") -> dict[str,Any]:
    t=f"{stage} {error}".lower()
    cases=[
      (("401","403","unauthorized","forbidden","invalid api key","api key"),"api_auth","کلید API یا مجوز دسترسی",["کلید همان سرویس را در بخش منابع/API بررسی و دوباره وارد کن.","مطمئن شو API در پنل ارائه‌دهنده فعال است و سهمیه حساب تمام نشده.","پس از اصلاح کلید، پروژه را دوباره اجرا کن."]),
      (("429","rate limit","quota exceeded","too many requests"),"rate_limit","محدودیت درخواست سرویس",["کمی بعد دوباره تلاش کن؛ سرویس تعداد درخواست را محدود کرده است.","تعداد جست‌وجوها را کاهش بده یا موقتاً از منبع دیگری استفاده کن."]),
      (("relevant approved footage","approved video source","not found for every scene","unique source footage"),"footage","فوتیج مناسب یا دارای مجوز کافی پیدا نشد",["عبارت‌های Visual Query هر صحنه را دقیق‌تر و تصویری‌تر کن.","کلید Pexels یا Pixabay را بررسی کن؛ منابع عمومی ممکن است برای موضوعات خاص نتیجهٔ کمی داشته باشند.","صفحهٔ منبع و نوع مجوز را بررسی کن؛ کلیپ نامرتبط یا دارای مجوز نامشخص را تأیید نکن.","برای پوشش همهٔ صحنه‌ها چند ویدئوی مستقل و مجاز اضافه کن."]),
      (("11434","ollama","qwen","model not found"),"local_ai","اتصال به هوش مصنوعی محلی",["مطمئن شو Ollama نصب و در حال اجراست.","وضعیت مدل انتخاب‌شده را بررسی و در صورت نیاز همان Qwen3 1.7B یا 4B را دریافت کن.","اگر اتصال محلی برقرار نمی‌شود Ollama را ببند و دوباره اجرا کن."]),
      (("no space left","disk full","not enough space","errno 28"),"disk","فضای خالی دیسک کافی نیست",["فضای آزاد درایو خروجی و پوشه داده برنامه را بررسی کن.","پس از پشتیبان‌گیری فایل‌های موقت یا پروژه‌های غیرضروری را پاک کن.","پوشهٔ خروجی را به درایوی با فضای بیشتر منتقل کن."]),
      (("out of memory","cannot allocate memory","memoryerror","not enough memory"),"memory","حافظهٔ RAM کافی نیست",["برنامه‌های سنگین و مرورگر را ببند و دوباره اجرا کن.","در سیستم کم‌رم از Qwen3 1.7B، خروجی 720p و حالت بدون Vision استفاده کن.","در صورت نیاز زمان‌بندی دقیق Whisper را موقتاً خاموش کن."]),
      (("whisper","word timestamp","forced alignment","transcription"),"captions","ساخت زیرنویس و زمان‌بندی کلمات",["فایل صوتی گویندگی را بررسی کن تا کامل و قابل پخش باشد.","فضای دیسک و RAM آزاد را افزایش بده و دوباره اجرا کن.","در سیستم کم‌رم زمان‌بندی دقیق کلمه‌ای را موقتاً خاموش کن."]),
      (("kokoro","piper","phonemizer","voice worker","wav synthesis","voice"),"voice","تولید صدای گوینده",["وضعیت نصب Kokoro AF Heart یا صدای پشتیبان Piper را بررسی کن.","فضای دیسک و اینترنت برای دریافت بستهٔ صدا را بررسی کن.","برای ادامهٔ کار صدای پشتیبان Piper را فعال کن و یک بار نمونهٔ صدا را آزمایش کن."]),
      (("ffmpeg","hyperframes","chromium","render failed","encoder"),"render","رندر و خروجی ویدئو",["فضای آزاد درایو خروجی را بررسی کن و پوشهٔ پروژه را در مسیر ساده‌ای قرار بده.","در سیستم کم‌رم کیفیت را روی 720p بگذار و برنامه‌های دیگر را ببند.","گزارش فنی ERROR_LOG.txt را نگه دار."]),
      (("permission denied","access is denied","winerror 5","read-only"),"permissions","دسترسی به فایل یا پوشه",["پوشهٔ خروجی را به Documents یا درایوی با دسترسی نوشتن منتقل کن.","مطمئن شو فایل پروژه توسط برنامهٔ دیگری قفل نشده است.","در پوشهٔ همگام‌سازی‌شده یک مسیر محلی ساده را امتحان کن."]),
      (("connectionerror","connection aborted","timed out","timeout","dns","network is unreachable"),"network","ارتباط اینترنت یا سرویس برقرار نشد",["اتصال اینترنت و دسترسی به دامنهٔ سرویس را بررسی کن.","VPN، پراکسی یا فایروال ممکن است اتصال را مسدود کرده باشد.","اگر سرویس موقتاً در دسترس نیست بعداً دوباره تلاش کن."]),
    ]
    for needles,category,title,steps in cases:
        if any(n in t for n in needles): return {"category":category,"title":title,"steps":steps}
    return {"category":"unknown","title":"خطای پیش‌بینی‌نشده","steps":["پروژه را دوباره اجرا کن و فضای دیسک و دسترسی پوشه را بررسی کن.","اگر خطا تکرار شد فایل ERROR_LOG.txt داخل پوشهٔ پروژه را نگه دار.","متن خطا و مرحلهٔ توقف را ثبت کن؛ کلید API یا اطلاعات خصوصی را ارسال نکن."]}

def format_error_message(error: Any, stage: str="", project: str|Path|None=None) -> str:
    info=diagnose_error(error,stage)
    lines=[f"مرحله ناموفق: {stage or 'نامشخص'}",f"نوع مشکل: {info['title']}","","راهکارهای پیشنهادی:"]
    lines.extend(f"{i}. {step}" for i,step in enumerate(info["steps"],1))
    if error: lines.extend(["",f"جزئیات خطا: {str(error)[:700]}"])
    if project: lines.extend(["",f"پوشه پروژه: {project}","جزئیات فنی در فایل ERROR_LOG.txt ذخیره شده است."])
    return "\n".join(lines)

def write_error_log(project: str|Path|None,stage: str,error: str,traceback_text: str):
    if project is None:return None
    root=Path(project);root.mkdir(parents=True,exist_ok=True);target=root/"ERROR_LOG.txt"
    target.write_text("MEHDI'S YOUTUBE AI STUDIO — ERROR DIAGNOSTIC\n"+f"FAILED STAGE: {stage}\nERROR: {error}\n\nTRACEBACK:\n{traceback_text}\n",encoding="utf-8")
    return target
