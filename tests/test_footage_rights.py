import unittest
from footage_rights import assess_source_rights
ALLOW={"ALLOWLISTED_PEXELS_LICENSE","ALLOWLISTED_PIXABAY_CONTENT_LICENSE","ALLOWLISTED_PD_CC0_CC_BY","ALLOWLISTED_DVIDS_API_TERMS","ALLOWLISTED_NASA_MEDIA_GUIDELINES"}
class FootageRightsTests(unittest.TestCase):
    def item(self,**updates):
        d={"provider":"Wikimedia Commons","id":"1","page":"https://commons.wikimedia.org/wiki/File:Demo.webm","creator":"Jane Example","license":"CC BY 4.0","license_url":"https://creativecommons.org/licenses/by/4.0/","license_status":"ALLOWLISTED_PD_CC0_CC_BY"}
        d.update(updates);return d
    def test_cc_by_requires_creator_and_manual_review(self):
        good=assess_source_rights(self.item(),ALLOW);bad=assess_source_rights(self.item(creator="Unknown"),ALLOW)
        self.assertTrue(good["accepted"]);self.assertTrue(good["review_required"]);self.assertFalse(bad["accepted"])
    def test_restricted_terms_are_rejected(self):
        for name in ("CC BY-NC 4.0","CC BY-SA 4.0","CC BY-ND 4.0"):
            with self.subTest(name=name):self.assertFalse(assess_source_rights(self.item(license=name),ALLOW)["accepted"])
    def test_missing_page_is_rejected(self):
        result=assess_source_rights(self.item(page=""),ALLOW);self.assertFalse(result["accepted"])
    def test_nasa_warning_is_manual_review_not_rejection(self):
        item=self.item(provider="NASA",page="https://images.nasa.gov/details/abc",creator="NASA Johnson Space Center",license="NASA Media Usage Guidelines",license_url="https://www.nasa.gov/nasa-brand-center/images-and-media/",license_status="ALLOWLISTED_NASA_MEDIA_GUIDELINES",rights_status="No explicit third-party copyright marker found in API metadata. Check item page.")
        result=assess_source_rights(item,ALLOW);self.assertTrue(result["accepted"]);self.assertTrue(result["review_required"])
    def test_pexels_and_pixabay_always_require_item_page_review(self):
        pexels = self.item(
            provider="Pexels", page="https://www.pexels.com/video/example/",
            creator="Jane Example", license="Pexels License",
            license_url="https://www.pexels.com/license/",
            license_status="ALLOWLISTED_PEXELS_LICENSE",
        )
        pixabay = self.item(
            provider="Pixabay", page="https://pixabay.com/videos/example/",
            creator="Jane Example", license="Pixabay Content License",
            license_url="https://pixabay.com/service/license-summary/",
            license_status="ALLOWLISTED_PIXABAY_CONTENT_LICENSE",
        )
        for item in (pexels, pixabay):
            with self.subTest(provider=item["provider"]):
                result = assess_source_rights(item, ALLOW)
                self.assertTrue(result["accepted"])
                self.assertTrue(result["review_required"])
                self.assertEqual(result["status"], "MANUAL_ITEM_PAGE_REVIEW_REQUIRED")

    def test_cc0_or_public_domain_still_requires_item_page_review(self):
        item = self.item(
            license="CC0 1.0",
            license_url="https://creativecommons.org/publicdomain/zero/1.0/",
            creator="Jane Example",
            license_status="ALLOWLISTED_PD_CC0_CC_BY",
        )
        result = assess_source_rights(item, ALLOW)
        self.assertTrue(result["accepted"])
        self.assertTrue(result["review_required"])
        self.assertEqual(result["status"], "MANUAL_ITEM_PAGE_REVIEW_REQUIRED")

    def test_explicit_copyright_marker_is_rejected(self):
        item=self.item(provider="NASA",page="https://images.nasa.gov/details/abc",creator="NASA",license="NASA Media Usage Guidelines",license_url="https://www.nasa.gov/nasa-brand-center/images-and-media/",license_status="ALLOWLISTED_NASA_MEDIA_GUIDELINES",rights_status="Contains copyrighted material supplied by a third party.")
        self.assertFalse(assess_source_rights(item,ALLOW)["accepted"])
    def test_provider_status_mismatch_is_rejected(self):
        self.assertFalse(assess_source_rights(self.item(provider="Pexels",license_status="ALLOWLISTED_PEXELS_LICENSE"),ALLOW)["accepted"])
if __name__=="__main__":unittest.main(verbosity=2)
