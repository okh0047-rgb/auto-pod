import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from main import catalog


class PublishingPauseTests(unittest.TestCase):
    @patch("main.next_poster", return_value=None)
    @patch("main.datetime")
    def test_pause_ends_at_0900_seoul(self, clock, queue):
        import main
        clock.now.return_value = datetime(2026, 12, 26, 23, 59, 59, tzinfo=timezone.utc)
        main.run(live=True)
        queue.assert_not_called()
        clock.now.return_value = datetime(2026, 12, 27, 0, 0, tzinfo=timezone.utc)
        main.run(live=True)
        queue.assert_called_once_with()

    @patch("main.next_poster", return_value=None)
    @patch("main.datetime")
    def test_pause_does_not_repeat_next_year(self, clock, queue):
        import main
        clock.now.return_value = datetime(2027, 12, 25, tzinfo=timezone.utc)
        main.run(live=True)
        queue.assert_called_once_with()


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
