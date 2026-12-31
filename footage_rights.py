"""Conservative, metadata-only rights screening for documentary footage."""
from __future__ import annotations
import re
from typing import Any
from urllib.parse import urlparse

_UNKNOWN={"","unknown","anonymous","n/a","none","not available"}
_RESTRICTED=("by-nc","by-nd","by-sa","noncommercial","non-commercial","no derivatives","sharealike","all rights reserved","copyrighted material")

def _https_url(value: Any) -> bool:
    try:
        u=urlparse(str(value or "").strip())
        return u.scheme=="https" and bool(u.netloc)
    except Exception:
        return False

def assess_source_rights(item: dict[str,Any], allowlist: set[str] | None=None) -> dict[str,Any]:
    provider=str(item.get("provider","")).strip()
    status=str(item.get("license_status","")).strip()
    license_name=str(item.get("license","")).strip()
    license_url=str(item.get("license_url","")).strip()
    page=str(item.get("page","")).strip()
    creator=str(item.get("creator","")).strip()
    note=str(item.get("rights_status","")).strip()
    low=(license_name+" "+license_url+" "+note).lower()
    host=urlparse(license_url).netloc.lower() if _https_url(license_url) else ""
    known=creator.lower() not in _UNKNOWN
    def reject(reason):
        return {"accepted":False,"review_required":True,"status":"REJECTED_INCOMPLETE_OR_RESTRICTED_RIGHTS","reason":reason}
    if allowlist is not None and status not in allowlist: return reject("وضعیت مجوز ارائه‌دهنده در فهرست مجاز برنامه نیست.")
    if not _https_url(page): return reject("صفحه HTTPS اختصاصی همان فایل موجود نیست.")
    if not _https_url(license_url): return reject("پیوند HTTPS معتبر به مجوز یا شرایط استفاده موجود نیست.")
    if any(term in low for term in _RESTRICTED): return reject("فراداده نشانهٔ مجوز غیرتجاری، بدون مشتق، ShareAlike یا محدودیت حق نشر دارد.")
    review=True
    if status=="ALLOWLISTED_PEXELS_LICENSE":
        if provider.lower()!="pexels" or "pexels.com" not in host: return reject("وضعیت Pexels با دامنهٔ مجوز Pexels تطابق ندارد.")
        review=True; reason="فیلتر مجوز Pexels عبور کرده؛ پیش از رندر، صفحهٔ همان فایل را برای نشان تجاری، اشخاص، ملک و موسیقی شخص ثالث بررسی کن."
    elif status=="ALLOWLISTED_PIXABAY_CONTENT_LICENSE":
        if provider.lower()!="pixabay" or "pixabay.com" not in host: return reject("وضعیت Pixabay با دامنهٔ مجوز Pixabay تطابق ندارد.")
        review=True; reason="فیلتر مجوز Pixabay عبور کرده؛ پیش از رندر، صفحهٔ همان فایل را برای نشان تجاری، اشخاص، ملک و موسیقی شخص ثالث بررسی کن."
    elif status=="ALLOWLISTED_PD_CC0_CC_BY":
        is_by=bool(re.search(r"creativecommons\.org/licenses/by/[0-9.]+/?",license_url.lower())) or bool(re.search(r"\bcc\s*by\b|creative commons attribution",license_name,re.I))
        if is_by and not known: return reject("برای CC BY نام سازنده لازم است تا اعتباردهی صحیح انجام شود.")
        if not any(t in low for t in ("public domain","pdm","cc0","creative commons attribution","cc by","no known restrictions")):
            return reject("برچسب مجاز ثبت شده اما نام مجوز واقعی در فراداده روشن نیست.")
        # A permissive metadata label is only a first-pass screen. Every
        # individual asset still requires a human check for embedded music,
        # people, trademarks, property and third-party contributions.
        review=True
        reason=("CC BY نیازمند بررسی نام سازنده، متن اعتباردهی و صفحهٔ اصلی فایل است؛ حقوق اشخاص و محتوای شخص ثالث را نیز بررسی کن."
                if is_by else "برچسب Public Domain/CC0 یا نبود محدودیت شناخته‌شده در فیلتر اولیه ثبت شده؛ صفحهٔ اصلی فایل و حقوق اشخاص/موسیقی/علائم شخص ثالث را بررسی کن.")
    elif status=="ALLOWLISTED_DVIDS_API_TERMS":
        if provider.lower()!="dvids" or not known or "dvidshub.net" not in host: return reject("DVIDS فاقد صفحهٔ شرایط رسمی یا credit قابل استفاده است.")
        if urlparse(page).path in ("","/"): return reject("پیوند عمومی DVIDS جای صفحهٔ اختصاصی همان رسانه را نمی‌گیرد.")
        review=True; reason="شرایط API DVIDS عبور کرده؛ صفحهٔ همان رسانه را برای محدودیت خاص و محتوای شخص ثالث بررسی کن."
    elif status=="ALLOWLISTED_NASA_MEDIA_GUIDELINES":
        if provider.lower()!="nasa" or not known or "nasa.gov" not in host: return reject("NASA فاقد پیوند راهنمای رسمی یا credit مشخص مرکز/سازنده است.")
        if any(x in low for x in ("third-party copyrighted material","copyrighted material","all rights reserved","copyright holder")):
            return reject("فرادادهٔ NASA وجود محتوای دارای حق نشر شخص ثالث را محتمل می‌داند.")
        review=True; reason="راهنمای رسانه‌ای NASA بررسی اولیه شده؛ بعضی فایل‌ها مشارکت‌کنندهٔ شخص ثالث دارند، صفحهٔ دقیق همان آیتم را بررسی کن."
    else: return reject("برای این ارائه‌دهنده قانون مشخصی در فیلتر مجوز برنامه وجود ندارد.")
    return {"accepted":True,"review_required":review,"status":"MANUAL_ITEM_PAGE_REVIEW_REQUIRED" if review else "PROVIDER_POLICY_SCREENED","reason":reason}
