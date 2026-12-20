"""Regression checks for CatVTON garment-mask selection."""

import os
import unittest
from unittest.mock import patch

from ai.garment_type import detect_garment_type, resolve_garment_type


class GarmentTypeTests(unittest.TestCase):
    def test_catalog_garment_types(self):
        cases = [
            ("Women Pleated Midi Skirt", "lower"),
            ("Women Cotton Top", "upper"),
            ("Women Floral Maxi Dress", "overall"),
            ("Women Floral Maxi", "overall"),
            ("Women Cotton Tunic", "overall"),
            ("Women Long Top", "overall"),
            ("Men Oxford Formal Shirt", "upper"),
            ("Men Blue Denim Jeans", "lower"),
            ("Men Cotton Chino Shorts", "lower"),
            ("Men Slim Fit Trackpants", "lower"),
            ("Men Cotton Pyjamas", "lower"),
            ("Men Linen Blazer", "outer"),
            ("Men Casual Jacket", "outer"),
            ("Men Blue Denim Jacket", "outer"),
            ("Men Bomber", "outer"),
            ("Women Knit Cardigan", "outer"),
            ("Men Casual Coat", "outer"),
            ("Men Zip-Up Hoodie", "outer"),
            ("Men Hoodie with Zip", "outer"),
            ("Men Cotton Pullover Hoodie", "upper"),
            ("Women Straight Kurta", "overall"),
            ("Women Printed Kurti", "overall"),
            ("Women Plain Cotton Kurti", "overall"),
            ("Women Kurta with Pyjama", "overall"),
            ("Women Kurti Palazzo Set", "overall"),
            ("Palazo Pants with Kurta", "overall"),
            ("Embroidered Kurta and Churidar", "overall"),
            ("Festive Kurti Sharara Set", "overall"),
            ("Women Anarkali Suit", "overall"),
        ]
        for title, expected in cases:
            with self.subTest(title=title):
                self.assertEqual(detect_garment_type(title), expected)

    def test_jacket_type_env_override(self):
        with patch.dict(os.environ, {"TRYON_JACKET_TYPE": "upper"}):
            self.assertEqual(detect_garment_type("Men Casual Jacket"), "upper")
            self.assertEqual(detect_garment_type("Men Linen Blazer"), "upper")
            self.assertEqual(detect_garment_type("Men Zip-Up Hoodie"), "upper")
        with patch.dict(os.environ, {"TRYON_JACKET_TYPE": "outer"}):
            self.assertEqual(detect_garment_type("Men Casual Jacket"), "outer")

    def test_explicit_cloth_type_overrides_guess(self):
        self.assertEqual(resolve_garment_type("outer", "Women Floral Dress"), "outer")
        self.assertEqual(resolve_garment_type("overall", "Men Oxford Shirt"), "overall")
        self.assertEqual(resolve_garment_type(None, "Men Casual Jacket"), "outer")
        self.assertEqual(resolve_garment_type("invalid", "Women Straight Kurta"), "overall")
        self.assertEqual(resolve_garment_type(None, "Unknown Item"), "upper")
