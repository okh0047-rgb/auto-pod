import unittest
from unittest.mock import patch
from main import catalog


class CatalogTests(unittest.TestCase):
    @patch("main.api", return_value=[])
    def test_missing_shop(self, api):
        with self.assertRaises(ValueError):
            catalog()

    @patch("main.api", return_value=[{"sales_channel":"etsy"}]*2)
    def test_ambiguous_shop(self, api):
        with self.assertRaises(ValueError):
            catalog()

    @patch("main.api")
    def test_no_substitute_size(self, api):
        api.side_effect = [[{"id":1,"sales_channel":"etsy"}], {"title":"Matte Vertical Posters"},
                           [{"id":2,"title":"Sensaria"}], {"variants":[{"title":'18" x 12"'}]}]
        with self.assertRaises(ValueError):
            catalog()

    def test_price_guard(self):
        import main
        item = {"title":"poster","variants":[{"id":1,"price":2901,"is_enabled":True}]}
        with self.assertRaises(ValueError):
            main.validate_product(item,1,"poster")

    @patch("main.marker", side_effect=[False, True])
    @patch("main.Path.glob", return_value=[__import__("pathlib").Path("a"*64+".pod")])
    def test_interrupted_attempt_cannot_repeat(self, paths, markers):
        import main
        with self.assertRaises(RuntimeError):
            main.next_poster()

    @patch("main.marker", return_value=True)
    @patch("main.Path.glob", return_value=[__import__("pathlib").Path("a"*64+".pod")])
    def test_published_is_skipped(self, paths, markers):
        import main
        self.assertIsNone(main.next_poster())

    def test_unreviewed_and_changed_source(self):
        import hashlib, io, artwork
        from PIL import Image
        im = Image.new("RGB", (1086,1448))
        im.putpixel((0,0), (255,255,255))
        buf = io.BytesIO()
        im.save(buf,"PNG")
        raw = buf.getvalue()
        with self.assertRaisesRegex(ValueError,"Source changed"):
            artwork.inspect_poster(raw,{"source_sha256":"invalid"})
        with self.assertRaisesRegex(ValueError,"No GPT review"):
            artwork.inspect_poster(raw,{"source_sha256":hashlib.sha256(raw).hexdigest(),
                                        "reviewer":"GPT","decision":"fail"})