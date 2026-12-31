"""Exercise mixed-dice sampling across the old address limit without a huge file."""
import unittest

import numpy as np

from poly_data import get_pixels


class AddressProbe:
    """Record each gather without allocating the archive it would read."""

    def __init__(self, count, side):
        self.shape = (count, side, side, 3)
        self.addresses = []

    def reshape(self, *shape):
        return self

    def take(self, indices, axis):
        self.addresses.append(indices)
        return np.zeros((*indices.shape, 3), dtype=np.uint8)


class PixelSampling(unittest.TestCase):
    def test_all_neighbors_across_signed_32_bit_boundary(self):
        for side in (320, 192, 256):
            with self.subTest(side=side):
                image, offset = divmod(2**31, side * side)
                row, col = divmod(offset, side)
                # For 256 the boundary falls exactly between two images.
                # Otherwise the bottom right neighbor is the first to cross it.
                probe = AddressProbe(image + 1, side)
                ids = np.array([image - 1, image, image], dtype=np.int32)
                x = np.array([[side], [col], [side]], dtype=np.float32)
                y = np.array([[side], [row], [side]], dtype=np.float32)
                get_pixels(probe, ids, x, y)
                first = image * side * side
                last = first + side * side - 1
                corners = [first - side - 2, max(first, 2**31 - side - 1), last - side - 1]
                self.assertEqual(len(probe.addresses), 4)
                for indices, shift in zip(probe.addresses, (0, 1, side, side + 1)):
                    self.assertEqual(indices.dtype, np.int64)
                    np.testing.assert_array_equal(indices[:, 0], [p + shift for p in corners])

    def test_image_offset_is_wide_before_adding_the_row(self):
        # The first multiplication alone reaches 2**31 here.
        image = 2**23
        probe = AddressProbe(image + 1, 256)
        center = np.array([[.5]], dtype=np.float32)
        get_pixels(probe, np.array([image], dtype=np.int32), center, center)
        self.assertEqual(probe.addresses[0].item(), image * 256 * 256)

    def test_fractional_coordinates_and_clipped_edges(self):
        # A linear ramp gives an exact reference for bilinear interpolation.
        images = np.arange(2 * 3 * 5 * 3, dtype=np.uint8).reshape(2, 3, 5, 3)
        ids = np.array([1, 0], dtype=np.int64)
        x = np.array([[1.75, -2], [4.25, 12]], dtype=np.float32)
        y = np.array([[2, -1], [1.25, 7]], dtype=np.float32)
        actual = get_pixels(images, ids, x, y)
        # The last sample clips to (3.999, 1.999) in pixel-center coordinates.
        expected = np.array([[45 + 3*1.25 + 15*1.5, 45],
                             [3*3.75 + 15*.75, 3*3.999 + 15*1.999]])
        self.assertEqual(actual.dtype, np.float32)
        np.testing.assert_allclose(actual, expected[..., None] + np.arange(3), atol=1e-5)


if __name__ == "__main__":
    unittest.main()
