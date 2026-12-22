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
        api.side_effect = [[{"id":1,"sales_channel":"etsy"}], {"title":"Matte Posters"},
                           [{"id":2}], {"variants":[{"title":'18" x 12"'}]}]
        with self.assertRaises(ValueError):
            catalog()