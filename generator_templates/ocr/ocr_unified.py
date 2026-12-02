# ocr_unified.py
# Единый OCR-конвейер: PDF text layer → Tesseract → EasyOCR (fallback).
# Возвращает текст с сохранением строк + координаты строк + warnings.

import os
import pickle
import hashlib
import threading
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Tuple
from collections import defaultdict

import cv2
import numpy as np
import pytesseract
from PIL import Image, ImageSequence
import fitz  # PyMuPDF
import time

try:
    import pdfplumber
    HAS_PDFPLUMBER = True
except ImportError:
    HAS_PDFPLUMBER = False


_easyocr_reader = None
_easyocr_lock = threading.Lock()


@dataclass
class OCRLine:
    text: str
    x: float          # левая граница (для отступа)
    y: float          # центр по вертикали
    h: float          # высота
    conf: float       # 0–100
    w: float = 0.0  # ← NEW: ширина строки для bbox



@dataclass
class OCRPage:
    page_num: int
    engine: str
    text: str
    lines: List[OCRLine] = field(default_factory=list)
    avg_conf: float = 0.0
    warnings: List[str] = field(default_factory=list)
    width: float = 0.0     # ← новое
    height: float = 0.0    # ← новое


class UnifiedOCR:
    def __init__(
        self,
        dpi: int = 300,
        tesseract_config: str = r'--oem 1 --psm 6 -l rus+eng',  # ← было --oem 3
        easyocr_langs: Tuple[str, ...] = ('ru', 'en'),
        easyocr_model_dir: Optional[str] = None,
        use_easyocr: bool = True,
        preprocess: bool = True,
        remove_grid: bool = False,  # Удаление сетки /Для табличных документов лучше True
        grid_kernel: int = 0,         # 0 = авто по DPI
        cache_dir: Optional[str] = ".ocr_cache",
    ):
        self.dpi = dpi
        self.tesseract_config = tesseract_config
        self.easyocr_langs = easyocr_langs
        self.easyocr_model_dir = easyocr_model_dir
        self.use_easyocr = use_easyocr
        self.preprocess = preprocess
        self.remove_grid = remove_grid
        self.grid_kernel = grid_kernel or max(20, int(dpi / 7.5))
        self.cache_dir = cache_dir
        self._mem_cache: Dict[str, List[OCRPage]] = {}
        self._lock = threading.Lock()

    # ---------- public API ----------
    def extract(self, path: str) -> List[OCRPage]:
        try:
            total = self._page_count(path)
        except Exception:
            total = 0
        if total == 0:
            return []
        return [p for p in (self.extract_page(path, i) for i in range(1, total + 1)) if p]

    def extract_text(self, path: str, page_sep: str = "\n\n--- Страница ---\n\n") -> str:
        return page_sep.join(p.text for p in self.extract(path))

    def extract_with_report(self, path: str) -> Tuple[str, str]:
        """Возвращает (текст, отчёт-по-страницам: движок/уверенность/warnings)."""
        pages = self.extract(path)
        parts, report = [], []
        for p in pages:
            parts.append(p.text)
            warn = "; ".join(p.warnings) if p.warnings else "ok"
            report.append(f"стр.{p.page_num}: {p.engine}, "
                          f"conf={p.avg_conf:.0f}, строк={len(p.lines)}, {warn}")
        return "\n\n--- Страница ---\n\n".join(parts), "\n".join(report)

    def invalidate_cache(self):
        with self._lock:
            self._mem_cache.clear()
        if self.cache_dir and os.path.isdir(self.cache_dir):
            for f in os.listdir(self.cache_dir):
                try: os.remove(os.path.join(self.cache_dir, f))
                except OSError: pass

    # ---------- cache ----------
    def _cache_key(self, path: str) -> str:
        try:
            st = os.stat(path)
            mtime, size = st.st_mtime, st.st_size
        except OSError:
            mtime, size = 0, 0
        sig = (f"{self.dpi}|{self.tesseract_config}|{self.use_easyocr}|"
               f"{self.preprocess}|{self.remove_grid}|{self.easyocr_langs}")
        return hashlib.md5(f"{path}|{mtime}|{size}|{sig}".encode()).hexdigest()

    def _load_disk(self, key: str) -> Optional[List[OCRPage]]:
        if not self.cache_dir:
            return None
        fp = os.path.join(self.cache_dir, key + ".pkl")
        if not os.path.exists(fp):
            return None
        try:
            with open(fp, "rb") as f:
                return pickle.load(f)
        except Exception:
            return None

    def _save_disk(self, key: str, pages: List[OCRPage]):
        if not self.cache_dir:
            return
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            fp = os.path.join(self.cache_dir, key + ".pkl")
            with open(fp, "wb") as f:
                pickle.dump(pages, f)
        except Exception as e:
            print(f"OCR cache: {e}")

    # ---------- extraction ----------
    def _extract_uncached(self, path: str) -> List[OCRPage]:
        ext = os.path.splitext(path)[1].lower()
        if ext == ".pdf":
            text_pages = self._try_pdf_text_layer(path)
            if text_pages is not None:
                return text_pages
            images = self._render_pdf(path)
        elif ext in (".tif", ".tiff", ".png", ".jpg", ".jpeg", ".bmp"):
            images = self._load_images(path)
        else:
            return []

        return [self._ocr_image(img, i) for i, img in enumerate(images, 1)]

    def _try_pdf_text_layer(self, path: str) -> Optional[List[OCRPage]]:
        try:
            with fitz.open(path) as doc:
                pages: List[OCRPage] = []
                for i, page in enumerate(doc, 1):
                    text = page.get_text()
                    lines: List[OCRLine] = []
                    try:
                        for b in page.get_text("blocks"):
                            # b = (x0, y0, x1, y1, text, block_no, block_type)
                            if len(b) >= 7 and b[6] == 0 and b[4].strip():
                                x0, y0, x1, y1 = float(b[0]), float(b[1]), float(b[2]), float(b[3])
                                btext = b[4]
                                for ln_text in btext.split('\n'):
                                    ln_text = ln_text.strip()
                                    if not ln_text:
                                        continue
                                    lines.append(OCRLine(
                                        text=ln_text,
                                        x=x0,
                                        y=(y0 + y1) / 2,
                                        h=max(y1 - y0, 1.0),
                                        conf=100.0,
                                        w=max(x1 - x0, 1.0),
                                    ))
                    except Exception:
                        pass
                    pages.append(OCRPage(
                        page_num=i, engine="PDF text layer", text=text,
                        lines=lines, avg_conf=100.0,
                        width=float(page.rect.width),
                        height=float(page.rect.height),
                    ))
                if any(p.text.strip() for p in pages):
                    return pages
        except Exception:
            pass
        return None

    # def _render_pdf(self, path: str) -> List[Image.Image]:
    #     images = []
    #     with fitz.open(path) as doc:
    #         for page in doc:
    #             pix = page.get_pixmap(dpi=self.dpi)
    #             images.append(Image.frombytes("RGB", [pix.width, pix.height], pix.samples))
    #     return images

    def _render(self, lines: List[OCRLine], page_width: float = None) -> str:
        """
        Собирает текст с учётом возможной двухколоночной вёрстки.
        Сначала идёт весь левый столбец, потом правый.
        """
        if not lines:
            return ""

        columns = self._detect_columns(lines, page_width)

        # Если один столбец — старое поведение (с отступами)
        if len(columns) == 1:
            return self._render_single_column(columns[0])

        # Два (или больше) столбца
        parts = []
        for i, col_lines in enumerate(columns):
            if i > 0:
                parts.append("\n\n--- Столбец {} ---\n".format(i + 1))
            parts.append(self._render_single_column(col_lines))

        return "\n".join(parts)

    def _render_single_column(self, lines: List[OCRLine]) -> str:
        """Обычный рендер одного столбца с сохранением отступов."""
        if not lines:
            return ""

        min_x = min(l.x for l in lines)
        heights = sorted(l.h for l in lines)
        median_h = heights[len(heights) // 2] if heights else 20
        char_w = max(median_h * 0.45, 1.0)

        out = []
        prev_y = None

        for l in lines:
            # Пустая строка при большом вертикальном разрыве
            if prev_y is not None and (l.y - prev_y) > median_h * 1.7:
                out.append("")

            indent = min(int(round((l.x - min_x) / char_w)), 50)
            out.append(" " * indent + l.text)
            prev_y = l.y

        return "\n".join(out)

    def _load_images(self, path: str) -> List[Image.Image]:
        pages = []
        img = Image.open(path)
        for frame in ImageSequence.Iterator(img):
            if frame.mode != "RGB":
                frame = frame.convert("RGB")
            pages.append(frame.copy())
        return pages

    # ---------- OCR одного изображения ----------
    def _ocr_image(self, pil_img: Image.Image, page_num: int) -> OCRPage:
        arr = np.array(pil_img)
        h, w = arr.shape[:2]
        warnings: List[str] = []
        if self.preprocess:
            arr = self._preprocess(arr, warnings)

        tess_lines, tess_conf = self._tesseract(arr, warnings)

        if self.use_easyocr and self._should_try_easyocr(tess_lines, tess_conf):
            try:
                ez_lines = self._easyocr(arr, warnings)
                if ez_lines:
                    ez_conf = sum(l.conf for l in ez_lines) / len(ez_lines)
                    if ez_conf > tess_conf + 5 or len(ez_lines) > len(tess_lines) * 1.3:
                        return OCRPage(page_num, "EasyOCR",
                                       self._render(ez_lines), ez_lines, ez_conf,
                                       warnings, float(w), float(h))
                    merged = self._merge(tess_lines, ez_lines)
                    return OCRPage(page_num, "Tesseract+EasyOCR",
                                   self._render(merged), merged,
                                   (tess_conf + ez_conf) / 2,
                                   warnings, float(w), float(h))
            except Exception as e:
                warnings.append(f"EasyOCR: {e}")

        return OCRPage(page_num, "Tesseract", self._render(tess_lines,float(w)),
                       tess_lines, tess_conf, warnings, float(w), float(h))

    # ---------- preprocessing ----------
    def _preprocess(self, arr: np.ndarray, warnings: List[str]) -> np.ndarray:
        gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY) if arr.ndim == 3 else arr.copy()

        # 1. Deskew
        try:
            coords = np.column_stack(np.where(gray < 128))
            if len(coords) >= 100:
                angle = cv2.minAreaRect(coords)[-1]
                angle = -(90 + angle) if angle < -45 else -angle
                if 0.5 < abs(angle) < 15:
                    h, w = gray.shape[:2]
                    M = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
                    gray = cv2.warpAffine(gray, M, (w, h), flags=cv2.INTER_CUBIC,
                                          borderMode=cv2.BORDER_REPLICATE)
                    warnings.append(f"deskew {angle:.1f}°")
        except Exception:
            pass

        # 2. Удаление сетки таблиц (улучшенная версия)
        if self.remove_grid:
            try:
                # Инвертируем, чтобы линии были белыми
                bw = cv2.adaptiveThreshold(
                    gray, 255,
                    cv2.ADAPTIVE_THRESH_MEAN_C,
                    cv2.THRESH_BINARY_INV,
                    31, 12
                )

                k = self.grid_kernel

                # Горизонтальные линии
                horizontal_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (k, 1))
                detected_horizontal = cv2.morphologyEx(bw, cv2.MORPH_OPEN, horizontal_kernel, iterations=1)

                # Вертикальные линии
                vertical_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, k))
                detected_vertical = cv2.morphologyEx(bw, cv2.MORPH_OPEN, vertical_kernel, iterations=1)

                # Объединяем линии
                grid_mask = cv2.bitwise_or(detected_horizontal, detected_vertical)

                # Немного расширяем маску, чтобы лучше закрыть толстые линии
                grid_mask = cv2.dilate(grid_mask, cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2)), iterations=1)

                # Убираем линии из изображения
                bw_clean = cv2.subtract(bw, grid_mask)

                # Возвращаем обратно в обычный вид (чёрный текст на белом)
                gray = cv2.bitwise_not(bw_clean)

                warnings.append("grid removed (enhanced)")
            except Exception as e:
                warnings.append(f"grid: {e}")

        # 3. Адаптивная бинаризация (лучше Otsu на неровных сканах)
        try:
            gray = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C,
                                         cv2.THRESH_BINARY, 31, 10)
        except Exception:
            pass
        return cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)

    # ---------- Tesseract ----------
    def _tesseract(self, arr: np.ndarray, warnings: List[str]) -> Tuple[List[OCRLine], float]:
        try:
            data = pytesseract.image_to_data(
                Image.fromarray(arr), config=self.tesseract_config,
                output_type=pytesseract.Output.DICT,
            )
        except Exception as e:
            warnings.append(f"Tesseract: {e}")
            return [], 0.0

        buckets = defaultdict(list)
        confs = []
        for i, text in enumerate(data["text"]):
            text = (text or "").strip()
            if not text:
                continue
            try:
                conf = int(data["conf"][i])
            except (ValueError, TypeError):
                conf = -1
            if conf < 30:
                continue
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            buckets[key].append({
                "text": text, "conf": conf,
                "x1": data["left"][i], "y1": data["top"][i],
                "x2": data["left"][i] + data["width"][i],
                "y2": data["top"][i] + data["height"][i],
            })
            confs.append(conf)

        lines: List[OCRLine] = []
        for key in sorted(buckets):
            words = sorted(buckets[key], key=lambda w: w["x1"])
            if not words:
                continue
            x_min = min(w["x1"] for w in words)
            x_max = max(w["x2"] for w in words)
            y_top = min(w["y1"] for w in words)
            y_bot = max(w["y2"] for w in words)
            lines.append(OCRLine(
                text=" ".join(w["text"] for w in words),
                x=float(x_min),
                y=float((y_top + y_bot) / 2),
                h=float(max(y_bot - y_top, 1)),
                conf=sum(w["conf"] for w in words) / len(words),
                w=float(max(x_max - x_min, 1)),
            ))
        lines.sort(key=lambda l: l.y)
        return lines, (sum(confs) / len(confs) if confs else 0.0)

    # ---------- EasyOCR ----------
    def _easyocr(self, arr: np.ndarray, warnings: List[str]) -> List[OCRLine]:
        global _easyocr_reader
        with _easyocr_lock:
            if _easyocr_reader is None:
                import easyocr
                kwargs = dict(lang_list=list(self.easyocr_langs), gpu=False,
                              download_enabled=False)
                if self.easyocr_model_dir:
                    kwargs["model_storage_directory"] = self.easyocr_model_dir
                _easyocr_reader = easyocr.Reader(**kwargs)
        result = _easyocr_reader.readtext(arr, detail=1, paragraph=False)
        lines: List[OCRLine] = []
        for bbox, text, conf in result:
            text = (text or "").strip()
            if not text or conf < 0.3:
                continue
            xs = [p[0] for p in bbox]
            ys = [p[1] for p in bbox]
            lines.append(OCRLine(
                text=text, x=float(min(xs)),
                y=float((min(ys) + max(ys)) / 2),
                h=float(max(max(ys) - min(ys), 1)),
                conf=float(conf) * 100,
                w=float(max(max(xs) - min(xs), 1)),
            ))
        lines.sort(key=lambda l: l.y)
        return lines

    def _should_try_easyocr(self, lines: List[OCRLine], conf: float) -> bool:
        if not lines:
            return True
        if conf < 65:
            return True
        if sum(len(l.text) for l in lines) < 30:
            return True
        return False

    # ---------- merge / render ----------
    def _merge(self, a: List[OCRLine], b: List[OCRLine]) -> List[OCRLine]:
        result = list(a)
        for lb in b:
            if not any(abs(la.y - lb.y) < min(la.h, lb.h) * 0.5 for la in a):
                result.append(lb)
        result.sort(key=lambda l: l.y)
        return result

    def _render(self, lines: List[OCRLine]) -> str:
        if not lines:
            return ""
        min_x = min(l.x for l in lines)
        heights = sorted(l.h for l in lines)
        median_h = heights[len(heights) // 2] if heights else 20
        char_w = max(median_h * 0.5, 1.0)

        out, prev_y = [], None
        for l in lines:
            if prev_y is not None and (l.y - prev_y) > median_h * 1.6:
                out.append("")
            indent = min(int(round((l.x - min_x) / char_w)), 60)
            out.append(" " * indent + l.text)
            prev_y = l.y
        return "\n".join(out)

    def _text_to_lines(self, text: str) -> List[OCRLine]:
        return [OCRLine(text=ln, x=0.0, y=float(i * 20), h=20.0, conf=100.0)
                for i, ln in enumerate(text.splitlines()) if ln.strip()]

    def extract_page(self, path: str, page_num: int) -> Optional[OCRPage]:
        """OCR одной страницы (1-based) с кешем. Аналог extract(), но постранично."""
        key = self._cache_key(path) + f"_p{int(page_num)}"
        with self._lock:
            if key in self._mem_cache:
                cached = self._mem_cache[key]
                return cached[0] if cached else None
        disk = self._load_disk(key)
        if disk is not None:
            with self._lock:
                self._mem_cache[key] = disk
            return disk[0] if disk else None

        page = self._extract_page_uncached(path, int(page_num))
        if page is None:
            return None
        with self._lock:
            self._mem_cache[key] = [page]
        self._save_disk(key, [page])
        return page

    def _extract_page_uncached(self, path: str, page_num: int) -> Optional[OCRPage]:
        ext = os.path.splitext(path)[1].lower()
        if ext == ".pdf":
            # 1) текстовый слой этой страницы
            page = self._try_pdf_text_layer_page(path, page_num)
            if page is not None and page.text.strip():
                return page
            # 2) рендер одной страницы и OCR
            img = self._render_pdf_page(path, page_num)
            if img is None:
                return None
            return self._ocr_image(img, page_num)
        if ext in (".tif", ".tiff", ".png", ".jpg", ".jpeg", ".bmp"):
            img = self._load_image_frame(path, page_num)
            if img is None:
                return None
            return self._ocr_image(img, page_num)
        return None

    def _try_pdf_text_layer_page(self, path, page_num) -> Optional[OCRPage]:
        try:
            with fitz.open(path) as doc:
                if not (1 <= page_num <= len(doc)):
                    return None
                page = doc[page_num - 1]
                text = page.get_text()
                lines: List[OCRLine] = []
                try:
                    for b in page.get_text("blocks"):
                        if len(b) >= 7 and b[6] == 0 and b[4].strip():
                            x0, y0, x1, y1 = map(float, b[:4])
                            for ln in b[4].split("\n"):
                                ln = ln.strip()
                                if not ln:
                                    continue
                                lines.append(OCRLine(
                                    text=ln, x=x0, y=(y0 + y1) / 2,
                                    h=max(y1 - y0, 1.0), conf=100.0,
                                    w=max(x1 - x0, 1.0),
                                ))
                except Exception:
                    pass
                return OCRPage(
                    page_num=page_num, engine="PDF text layer", text=text,
                    lines=lines, avg_conf=100.0,
                    width=float(page.rect.width), height=float(page.rect.height),
                )
        except Exception:
            return None

    def _render_pdf_page(self, path, page_num) -> Optional[Image.Image]:
        try:
            with fitz.open(path) as doc:
                if not (1 <= page_num <= len(doc)):
                    return None
                page = doc[page_num - 1]
                pix = page.get_pixmap(dpi=self.dpi)
                return Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        except Exception:
            return None

    def _load_image_frame(self, path, page_num) -> Optional[Image.Image]:
        try:
            img = Image.open(path)
            for i, frame in enumerate(ImageSequence.Iterator(img), 1):
                if i == page_num:
                    return frame.convert("RGB").copy()
            return None
        except Exception:
            return None

    def extract_region(self, path, page_num, bbox_norm) -> Optional[OCRPage]:
        """OCR только прямоугольника (нормализованные x0,y0,x1,y1 ∈ 0..1)."""
        ext = os.path.splitext(path)[1].lower()
        if ext == ".pdf":
            img = self._render_pdf_page(path, page_num)
        else:
            img = self._load_image_frame(path, page_num)
        if img is None:
            return None
        w, h = img.size
        x0, y0, x1, y1 = bbox_norm
        crop = img.crop((int(x0 * w), int(y0 * h),
                         int(x1 * w), int(y1 * h)))
        return self._ocr_image(crop, page_num)

    def _page_count(self, path) -> int:
        ext = os.path.splitext(path)[1].lower()
        if ext == ".pdf":
            with fitz.open(path) as d:
                return len(d)
        img = Image.open(path)
        return getattr(img, 'n_frames', 1)

    def clean_old_cache(self, days=30):
        """Удаляет .pkl файлы старше N дней."""
        if not self.cache_dir or not os.path.isdir(self.cache_dir):
            return
        now = time.time()
        cutoff = now - (days * 86400)
        removed = 0
        for f in os.listdir(self.cache_dir):
            if not f.endswith('.pkl'):
                continue
            fp = os.path.join(self.cache_dir, f)
            try:
                if os.path.getmtime(fp) < cutoff:
                    os.remove(fp)
                    removed += 1
            except OSError:
                pass
        if removed:
            print(f"OCR Cache: удалено {removed} старых файлов (старше {days} дней).")

    def clean_cache_by_size(self, max_size_gb=2.0):
        """Удаляет самые старые файлы, если кэш превышает max_size_gb."""
        if not self.cache_dir or not os.path.isdir(self.cache_dir):
            return
        max_size_bytes = max_size_gb * 1024 * 1024 * 1024
        total_size = 0
        files = []

        for f in os.listdir(self.cache_dir):
            fp = os.path.join(self.cache_dir, f)
            if os.path.isfile(fp) and f.endswith('.pkl'):
                try:
                    size = os.path.getsize(fp)
                    mtime = os.path.getmtime(fp)
                    total_size += size
                    files.append((fp, mtime, size))
                except OSError:
                    pass

        if total_size <= max_size_bytes:
            return

        # Сортируем от старых к новым
        files.sort(key=lambda x: x[1])
        removed = 0
        for fp, mtime, size in files:
            if total_size <= max_size_bytes:
                break
            try:
                os.remove(fp)
                total_size -= size
                removed += 1
            except OSError:
                pass

        if removed:
            print(f"OCR Cache: превышен лимит {max_size_gb}ГБ. Удалено {removed} файлов.")

    def _detect_columns(self, lines: List[OCRLine], page_width: float = None) -> List[List[OCRLine]]:
        """
        Пытается разделить строки на столбцы по координате x.
        Возвращает список столбцов (каждый столбец — список строк, отсортированных по y).
        Если столбцов не найдено — возвращает один столбец со всеми строками.
        """
        if not lines:
            return []

        # Собираем левые границы строк
        xs = np.array([l.x for l in lines])

        # Если страница узкая или строк мало — считаем, что один столбец
        if len(lines) < 8:
            return [sorted(lines, key=lambda l: l.y)]

        # Простая кластеризация: ищем большой разрыв по x
        sorted_x = np.sort(xs)
        gaps = np.diff(sorted_x)

        # Ищем самый большой разрыв (потенциальная граница между столбцами)
        if len(gaps) == 0:
            return [sorted(lines, key=lambda l: l.y)]

        max_gap_idx = np.argmax(gaps)
        max_gap = gaps[max_gap_idx]

        # Порог: разрыв должен быть заметным (примерно 12–18% ширины страницы)
        page_w = page_width or (max(xs) - min(xs) + 100)
        gap_threshold = page_w * 0.13

        if max_gap < gap_threshold:
            # Нет явного разделения на столбцы
            return [sorted(lines, key=lambda l: l.y)]

        # Граница между столбцами
        split_x = sorted_x[max_gap_idx] + max_gap / 2

        left = [l for l in lines if l.x < split_x]
        right = [l for l in lines if l.x >= split_x]

        # Если один из столбцов почти пустой — считаем, что это один столбец
        if len(left) < 3 or len(right) < 3:
            return [sorted(lines, key=lambda l: l.y)]

        # Сортируем каждый столбец сверху вниз
        left = sorted(left, key=lambda l: l.y)
        right = sorted(right, key=lambda l: l.y)

        return [left, right]