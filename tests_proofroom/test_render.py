"""Product inputs, reference masks and the delivery quality gate."""

import io
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw, features

from proofroom import render


def encoded(image, fmt="PNG", **options):
    stream = io.BytesIO()
    image.save(stream, format=fmt, **options)
    return stream.getvalue()


def bottle():
    surface = Image.new("RGBA", (80, 126))
    draw = ImageDraw.Draw(surface)
    draw.rectangle((31, 8, 48, 29), fill="#354e55")
    draw.rounded_rectangle((9, 25, 71, 121), radius=11, fill=(170, 83, 31, 220))
    draw.rectangle((13, 38, 67, 106), fill="#e9c581")
    return surface


class Intake(unittest.TestCase):
    def test_jpeg_rotated_once_and_metadata_dropped(self):
        image = Image.new("RGB", (80, 60), "#336699")
        exif = Image.Exif()
        exif[274] = 6
        exif[315] = "Private artist"
        first = render.decode(encoded(image, "JPEG", exif=exif))
        self.assertEqual((first.mode, first.size, first.info), ("RGB", (60, 80), {}))
        self.assertFalse(first.getexif())
        second = render.decode(render.png(first))
        self.assertEqual(first.tobytes(), second.tobytes())
        self.assertNotIn(b"Private artist", render.png(first))

    def test_palette_transparency_survives_intake(self):
        im = Image.new("P", (32, 32))
        im.putpalette([25, 128, 23, 210, 10, 64])
        im.putpixel((1, 2), 1)
        loaded = render.decode(encoded(im, transparency=0))
        self.assertEqual(loaded.getpixel((0, 0))[3], 0)
        self.assertEqual(loaded.getpixel((1, 2)), (210, 10, 64, 255))

    @unittest.skipUnless(features.check("webp"), "Requires WebP support in Pillow")
    def test_webp(self):
        artwork = bottle()
        result = render.decode(encoded(artwork, "WEBP", lossless=True))
        self.assertEqual(result.getpixel((26, 66)), artwork.getpixel((26, 66)))
        self.assertEqual(result.getpixel((0, 0))[3], 0)

    def test_reject_bad_files_and_over_limit(self):
        image = bottle()
        other = Image.new("RGBA", image.size, "red")
        for payload in (
            b"",
            b"not a valid image",
            encoded(image, "BMP"),
            encoded(image)[:64],
            encoded(image, save_all=True, append_images=[other]),
            encoded(Image.new("RGB", (8193, 1))),
        ):
            with self.subTest(length=len(payload)), self.assertRaises(ValueError):
                render.decode(payload)
        with patch.object(render, "MAX_BYTES", 8), self.assertRaises(ValueError):
            render.decode(encoded(image))
        with patch.object(render, "MAX_PIXELS", 100), self.assertRaises(ValueError):
            render.decode(encoded(image))


class ProductShot(unittest.TestCase):
    def test_nearly_transparent_border_noise_does_not_raise_subject_above_plinth(self):
        clean = bottle()
        noisy = clean.copy()
        noisy.putpixel((79, 125), (255, 0, 0, 1))
        noisy.putpixel((0, 0), (0, 0, 0, 4))
        expected = render.compose(clean, "sand", 160)
        actual = render.compose(noisy, "sand", 160)
        for a, b in zip(actual, expected):
            self.assertEqual(a.tobytes(), b.tobytes())

    def test_all_styles_retain_the_product_and_are_repeatable(self):
        original = bottle()
        before = original.tobytes()
        outputs = set()
        for style in ("sand", "mint", "ink"):
            reference, mask, shot = render.compose(original, style, 256)
            self.assertEqual(
                (reference.mode, mask.mode, shot.mode), ("RGB", "L", "RGB")
            )
            self.assertEqual(reference.size, (256, 256))
            self.assertEqual(set(np.unique(np.asarray(mask)).tolist()), {0, 255})
            self.assertEqual(reference.getpixel((128, 127)), (233, 197, 129))
            self.assertEqual(mask.getpixel((128, 127)), 0)
            self.assertEqual(mask.getpixel((0, 0)), 255)
            protected = np.asarray(mask) == 0
            np.testing.assert_array_equal(
                np.asarray(reference)[protected], np.asarray(shot)[protected]
            )
            self.assertTrue(render.inspect(reference, mask, shot)["passed"])
            outputs.add(shot.tobytes())
            repeated = render.compose(original, style, 256)[2]
            self.assertEqual(shot.tobytes(), repeated.tobytes())
        self.assertEqual(len(outputs), 3)
        self.assertEqual(original.tobytes(), before)

    def test_opaque_photo_print_keeps_edges_and_aspect_ratio(self):
        original = Image.new("RGB", (200, 100), "#753125")
        draw = ImageDraw.Draw(original)
        draw.rectangle((0, 0, 199, 99), width=8, outline="#062548")
        ref, mask, result = render.compose(original, "sand", 400)
        self.assertEqual(result.getpixel((200, 190)), (117, 49, 37))
        color = np.all(np.asarray(result) == (6, 37, 72), axis=2)
        y, x = np.nonzero(color)
        self.assertAlmostEqual(float(np.ptp(x) / np.ptp(y)), 2, delta=0.05)
        self.assertTrue(render.inspect(ref, mask, result)["passed"])

    def test_no_subject_bad_style_or_bad_dimensions(self):
        with self.assertRaises(ValueError):
            render.compose(Image.new("RGBA", (80, 80)), "mint", 64)
        for side in (0, 63, 2401, 4.5, True):
            with self.subTest(side=side), self.assertRaises(ValueError):
                render.compose(bottle(), "sand", side)
        with self.assertRaises(ValueError):
            render.compose(bottle(), "missing", 256)

    def test_default_export_and_reimport(self):
        stack = render.compose(bottle(), "ink")
        self.assertTrue(all(image.size == (1200, 1200) for image in stack))
        reloaded = [render.decode(render.png(image)) for image in stack]
        self.assertEqual(render.inspect(*reloaded), render.inspect(*stack))


class QualityGate(unittest.TestCase):
    def setUp(self):
        self.ref = Image.new("RGB", (100, 260), (150, 90, 20))
        self.mask = Image.new("L", self.ref.size, 127)
        self.mask.paste(128, (0, 0, 10, 10))

    def test_threshold_and_stripe_boundaries(self):
        shot = self.ref.copy()
        shot.putpixel((0, 0), (150, 94, 20))
        self.assertEqual(
            render.inspect(self.ref, self.mask, shot)["reason"], "unchanged"
        )
        shot.putpixel((1, 0), (150, 85, 20))
        self.assertEqual(
            render.inspect(self.ref, self.mask, shot),
            {
                "passed": True,
                "reason": "pass",
                "leaked": 0,
                "changed": 1,
                "protected": 25900,
                "width": 100,
                "height": 260,
            },
        )
        for y in (127, 128, 255, 256, 259):
            shot.putpixel((99, y), (150, 90, 15))
        report = render.inspect(self.ref, self.mask, shot)
        self.assertEqual(
            (report["passed"], report["reason"], report["leaked"]), (False, "leak", 5)
        )

    def test_edit_coverage_must_reach_one_percent(self):
        shot = self.ref.copy()
        self.mask.putpixel((11, 11), 255)
        shot.putpixel((0, 0), (42, 0, 0))
        self.assertEqual(
            render.inspect(self.ref, self.mask, shot)["reason"], "unchanged"
        )
        shot.putpixel((1, 0), (0, 42, 0))
        self.assertTrue(render.inspect(self.ref, self.mask, shot)["passed"])

    def test_do_not_approve_blanket_masks_or_unflattened_candidates(self):
        for value in (0, 255):
            result = render.inspect(
                self.ref, Image.new("L", self.ref.size, value), self.ref
            )
            self.assertEqual(
                (result["passed"], result["reason"]), (False, "empty_mask")
            )
        with self.assertRaises(ValueError):
            render.inspect(self.ref, self.mask, self.ref.resize((50, 130)))
        with self.assertRaises(ValueError):
            render.inspect(self.ref, self.ref, self.ref)
        with self.assertRaises(ValueError):
            render.inspect(self.ref, self.mask, Image.new("RGBA", self.ref.size))


if __name__ == "__main__":
    unittest.main()
