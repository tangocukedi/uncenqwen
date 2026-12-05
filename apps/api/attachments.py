"""Bounds and normalizes inline still images before cloud submission."""

import base64
import binascii
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

IMAGE_LIMIT = 4 * 1024 * 1024
ENCODED_IMAGE_LIMIT = 4 * ((IMAGE_LIMIT + 2) // 3)


class InvalidImage(ValueError):
    pass


def normalize_image(encoded: str) -> bytes:
    try:
        source = base64.b64decode(encoded.encode("ascii"), validate=True)
        if len(source) > IMAGE_LIMIT:
            raise InvalidImage("Choose an image no larger than 4 MiB.")
        normalized = BytesIO()
        with Image.open(BytesIO(source), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > 16_000_000:
                raise InvalidImage("Choose an image with at most 16 megapixels.")
            if getattr(image, "is_animated", False):
                raise InvalidImage("Choose a still image.")
            with ImageOps.exif_transpose(image) as oriented:
                oriented.thumbnail((1280, 1280))
                oriented.convert("RGB").save(normalized, format="JPEG", quality=90)
    except (
        UnicodeEncodeError,
        binascii.Error,
        UnidentifiedImageError,
        OSError,
        Image.DecompressionBombError,
    ):
        raise InvalidImage("Choose a valid JPEG, PNG, or WebP image.") from None
    return normalized.getvalue()
