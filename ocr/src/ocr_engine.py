from __future__ import annotations

from PIL import Image, ImageOps
import pytesseract

from .config import NO_TEXT_PLACEHOLDER, AppConfig
from .utils import sanitize_text


class OcrEngine:
    def __init__(self, config: AppConfig) -> None:
        self.lang = config.lang
        self.tesseract_config = config.tesseract_config
        self.preprocess = config.preprocess

    def recognize(self, image: Image.Image) -> str:
        prepared_image = self._prepare_image(image)
        try:
            text = pytesseract.image_to_string(
                prepared_image,
                lang=self.lang,
                config=self.tesseract_config,
            )
        finally:
            if prepared_image is not image:
                prepared_image.close()

        cleaned = sanitize_text(text).strip()
        return cleaned or NO_TEXT_PLACEHOLDER

    def _prepare_image(self, image: Image.Image) -> Image.Image:
        if not self.preprocess:
            return image
        grayscale = ImageOps.grayscale(image)
        return ImageOps.autocontrast(grayscale)
