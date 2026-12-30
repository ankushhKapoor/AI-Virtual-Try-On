"""Checks for size recommendation. None of them measures accuracy.

The photo tests need the downloaded model and a full-body picture:
SIZE_TEST_PHOTO=path/to/person.jpg
"""

import io
import os
import sys
import unittest
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sizing.chart import recommend_sizes, scale_to_height
from sizing.engine import CHECKPOINT
from sizing.router import router

PHOTO = os.getenv("SIZE_TEST_PHOTO")


def measurements(chest, waist, hip):
    return {"chest_cm": chest, "waist_cm": waist, "hip_cm": hip}


def ind(chest, waist, hip, chart):
    sizes = recommend_sizes(measurements(chest, waist, hip), chart)
    return {garment: size["ind"] for garment, size in sizes.items()}


class ChartTests(unittest.TestCase):
    def test_matching_body_parts(self):
        self.assertEqual(ind(90, 75, 98, "women"), {"upper": 36, "lower": 30, "overall": 36})
        sizes = recommend_sizes(measurements(90, 75, 98), "women")
        self.assertEqual(sizes["upper"]["letter"], "M")

    def test_larger_part_wins(self):
        self.assertEqual(ind(85, 70, 108, "women"), {"upper": 34, "lower": 34, "overall": 40})

    def test_men(self):
        self.assertEqual(ind(99, 82, 98, "men"), {"upper": 40, "lower": 32, "overall": 40})
        sizes = recommend_sizes(measurements(99, 82, 98), "men")
        self.assertIsNone(sizes["lower"]["letter"])

    def test_scaled_to_real_height(self):
        scaled = scale_to_height({**measurements(90, 80, 100), "height_cm": 180.0}, 162)
        self.assertEqual(scaled, {**measurements(81.0, 72.0, 90.0), "height_cm": 162.0})

    def test_extremes(self):
        self.assertEqual(ind(60, 50, 60, "women"), {"upper": 32, "lower": 26, "overall": 32})
        self.assertEqual(ind(60, 50, 60, "men"), {"upper": 38, "lower": 28, "overall": 38})
        self.assertEqual(ind(150, 130, 150, "women"), {"upper": 44, "lower": 38, "overall": 44})
        self.assertEqual(ind(150, 130, 150, "men"), {"upper": 48, "lower": 40, "overall": 48})


def client():
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def png(image):
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


class ApiTests(unittest.TestCase):
    def post(self, data):
        return client().post("/size/recommend", files={"person_image": ("p.png", data)})

    def test_rejects_non_image(self):
        self.assertEqual(self.post(b"hello").status_code, 422)

    def test_rejects_impossible_height(self):
        response = client().post("/size/recommend", data={"height_cm": 20},
                                 files={"person_image": ("p.png", b"x")})
        self.assertEqual(response.status_code, 422)

    def test_rejects_large_file(self):
        self.assertEqual(self.post(b"0" * (10 * 1024 * 1024 + 1)).status_code, 413)


@unittest.skipUnless(CHECKPOINT.is_file() and PHOTO, "needs the model and SIZE_TEST_PHOTO")
class PhotoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = client()
        cls.photo = Image.open(PHOTO).convert("RGB")

    def post(self, image):
        return self.client.post("/size/recommend",
                                files={"person_image": ("p.png", png(image))})

    def test_full_body_gets_a_size(self):
        response = self.post(self.photo)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(set(response.json()["sizes"]), {"upper", "lower", "overall"})

    def test_weight_changes_the_size(self):
        waists = []
        for weight in (45, 60, 85):
            response = self.client.post(
                "/size/recommend", data={"height_cm": 165, "weight_kg": weight},
                files={"person_image": ("p.png", png(self.photo))})
            self.assertEqual(response.status_code, 200, response.text)
            waists.append(response.json()["measurements"]["waist_cm"])
        self.assertEqual(waists, sorted(waists))
        self.assertGreater(waists[-1] - waists[0], 20)

    def test_cut_off_bodies_are_rejected(self):
        width, height = self.photo.size
        for keep in (0.5, 0.75):
            response = self.post(self.photo.crop((0, 0, width, int(height * keep))))
            self.assertEqual(response.status_code, 422, response.text)

    def test_blank_picture_is_rejected(self):
        response = self.post(Image.new("RGB", (600, 800), "gray"))
        self.assertEqual(response.status_code, 422, response.text)


if __name__ == "__main__":
    unittest.main()
