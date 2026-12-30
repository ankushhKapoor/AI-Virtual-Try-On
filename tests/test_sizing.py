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

from sizing.chart import recommend_sizes, waist_inches
from sizing.engine import CHECKPOINT
from sizing.router import router

PHOTO = os.getenv("SIZE_TEST_PHOTO")


def measurements(chest, waist, hip):
    return {"chest_cm": chest, "waist_cm": waist, "hip_cm": hip}


class ChartTests(unittest.TestCase):
    def test_matching_body_parts(self):
        sizes = recommend_sizes(measurements(94, 78, 96))
        self.assertEqual(sizes, {"upper": "M", "lower": "M", "overall": "M"})

    def test_larger_part_wins(self):
        sizes = recommend_sizes(measurements(88, 72, 106))
        self.assertEqual(sizes, {"upper": "S", "lower": "XL", "overall": "XL"})

    def test_extremes(self):
        self.assertEqual(set(recommend_sizes(measurements(60, 50, 60)).values()), {"XS"})
        self.assertEqual(set(recommend_sizes(measurements(150, 130, 150)).values()), {"3XL"})

    def test_jeans_waist(self):
        self.assertEqual(waist_inches(measurements(90, 76, 95)), 30)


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
