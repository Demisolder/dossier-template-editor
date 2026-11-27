import re
import cv2
import numpy as np
import pytesseract
from pdf2image import convert_from_path
from PIL import Image, ImageSequence
import os
import tempfile
import json
from dataclasses import dataclass
from typing import List, Tuple, Optional, Dict
from concurrent.futures import ThreadPoolExecutor, as_completed
import glob
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox
from pypdf import PdfWriter

# ========== КОНФИГУРАЦИЯ ==========
SUPPORTED_EXTENSIONS = ('.pdf', '.jpg', '.jpeg', '.png', '.tif', '.tiff', '.bmp')
DEFAULT_POPPLER_PATH = r"C:\poppler\Library\bin"  # можно изменить или сделать None

# ========== КЛАССЫ OCR (СОХРАНЯЮТ СТРУКТУРУ, НО МЫ ИСПОЛЬЗУЕМ ИХ ДЛЯ PDF) ==========

@dataclass
class OCRWord:
    text: str
    x1: int; y1: int; x2: int; y2: int
    confidence: float
    @property
    def center_x(self) -> float: return (self.x1 + self.x2) / 2
    @property
    def center_y(self) -> float: return (self.y1 + self.y2) / 2

@dataclass
class OCRLine:
    words: List[OCRWord]
    @property
    def text(self) -> str: return ' '.join(w.text for w in self.words)
    @property
    def y_center(self) -> float: return sum(w.center_y for w in self.words) / len(self.words)

class LayoutPreservingOCR:
    """Улучшенный OCR с коррекцией геометрии и созданием PDF."""
    def __init__(self, tesseract_path: str = None, dpi: int = 300):
        if tesseract_path:
            pytesseract.pytesseract.tesseract_cmd = tesseract_path
        self.dpi = dpi
        # PSM 6 — предполагает единый блок текста (лучше для таблиц и сканов)
        self.tesseract_config = r'--oem 3 --psm 6 -l rus+eng'

    # ---------- Геометрическая коррекция (скопировано из v4) ----------
    def correct_skew(self, image: np.ndarray) -> np.ndarray:
        coords = np.column_stack(np.where(image > 0))
        if len(coords) < 100:
            return image
        angle = cv2.minAreaRect(coords)[-1]
        if angle < -45:
            angle = -(90 + angle)
        else:
            angle = -angle
        if abs(angle) < 0.5:
            return image
        (h, w) = image.shape[:2]
        center = (w // 2, h // 2)
        M = cv2.getRotationMatrix2D(center, angle, 1.0)
        cos, sin = abs(M[0,0]), abs(M[0,1])
        new_w = int((h * sin) + (w * cos))
        new_h = int((h * cos) + (w * sin))
        M[0,2] += (new_w / 2) - center[0]
        M[1,2] += (new_h / 2) - center[1]
        rotated = cv2.warpAffine(image, M, (new_w, new_h),
                                 flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        return rotated

    def fix_orientation(self, image: np.ndarray) -> np.ndarray:
        try:
            osd = pytesseract.image_to_osd(image)
            angle = int(osd.split('Rotate: ')[1].split('\n')[0])
            if angle == 0:
                return image
            h, w = image.shape[:2]
            pad = int(max(h, w) * 0.2)
            padded = cv2.copyMakeBorder(image, pad, pad, pad, pad,
                                        cv2.BORDER_CONSTANT, value=255)
            new_h, new_w = padded.shape[:2]
            center = (new_w // 2, new_h // 2)
            M = cv2.getRotationMatrix2D(center, -angle, 1.0)
            cos, sin = abs(M[0,0]), abs(M[0,1])
            rot_w = int((new_h * sin) + (new_w * cos))
            rot_h = int((new_h * cos) + (new_w * sin))
            M[0,2] += (rot_w / 2) - center[0]
            M[1,2] += (rot_h / 2) - center[1]
            rotated = cv2.warpAffine(padded, M, (rot_w, rot_h),
                                     flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=255)
            return rotated
        except Exception:
            return image

    # ---------- Предобработка изображения для OCR ----------
    def preprocess(self, image: np.ndarray) -> np.ndarray:
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image.copy()
        # Увеличение разрешения
        scale = 1.5
        if scale != 1.0:
            gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        # Шумоподавление
        denoised = cv2.fastNlMeansDenoising(gray, None, 10, 7, 21)
        # Бинаризация Otsu
        _, binary = cv2.threshold(denoised, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        # Коррекция перекоса и поворота
        deskewed = self.correct_skew(binary)
        oriented = self.fix_orientation(deskewed)
        return oriented

    # ---------- Создание searchable PDF (аналог v4) ----------
    def process_file_to_pdf(self, input_path: str, output_pdf_path: str, poppler_path: str = None):
        """Создаёт PDF с текстовым слоем, используя улучшенную предобработку."""
        print(f"[{os.path.basename(input_path)}] Обработка...")
        pages_images = []  # список PIL Image

        ext = os.path.splitext(input_path)[1].lower()
        if ext == '.pdf':
            pages_images = convert_from_path(input_path, dpi=self.dpi, poppler_path=poppler_path)
        else:
            img = Image.open(input_path)
            for page in ImageSequence.Iterator(img):
                if page.mode != 'RGB':
                    page = page.convert('RGB')
                pages_images.append(page)

        if not pages_images:
            raise Exception("Файл не содержит страниц для обработки")

        with tempfile.TemporaryDirectory() as tmpdir:
            writer = PdfWriter()
            for i, pil_img in enumerate(pages_images):
                # Предобработка
                img_np = np.array(pil_img)
                processed = self.preprocess(img_np)   # уже бинарное, выровненное
                processed_pil = Image.fromarray(processed)

                # OCR в PDF (одна страница)
                page_pdf_bytes = pytesseract.image_to_pdf_or_hocr(
                    processed_pil, extension='pdf', config=self.tesseract_config
                )
                temp_path = os.path.join(tmpdir, f"page_{i+1:04d}.pdf")
                with open(temp_path, "wb") as f:
                    f.write(page_pdf_bytes)
                writer.append(temp_path)

            with open(output_pdf_path, "wb") as out_f:
                writer.write(out_f)

        print(f"[{os.path.basename(input_path)}] Готово -> {os.path.basename(output_pdf_path)}")

    # ---------- Остальные методы (для совместимости, если нужны) ----------
    def ocr_with_layout(self, image: np.ndarray) -> Dict:
        """Возвращает структурированный результат (слова, строки, колонки) без создания PDF."""
        processed = self.preprocess(image)
        tsv_data = pytesseract.image_to_data(processed, config=self.tesseract_config,
                                             output_type=pytesseract.Output.DICT)
        words = []
        for i, text in enumerate(tsv_data['text']):
            text = text.strip()
            conf = int(tsv_data['conf'][i])
            if not text or conf < 30:
                continue
            words.append(OCRWord(
                text=text,
                x1=tsv_data['left'][i],
                y1=tsv_data['top'][i],
                x2=tsv_data['left'][i] + tsv_data['width'][i],
                y2=tsv_data['top'][i] + tsv_data['height'][i],
                confidence=conf
            ))
        # ... (группировка в строки и колонки, но для PDF это не нужно)
        return {'full_text': ' '.join(w.text for w in words), 'words': words}


# ========== ФУНКЦИИ ДЛЯ ИНТЕРАКТИВНОГО ИСПОЛЬЗОВАНИЯ (АНАЛОГИЧНО v4) ==========

def select_folder():
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    folder = filedialog.askdirectory(title="Выберите папку с файлами (PDF, JPG, PNG, TIFF и др.)")
    root.destroy()
    return folder

def select_file():
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    file_path = filedialog.askopenfilename(
        title="Выберите файл (PDF, JPG, PNG, TIFF ...)",
        filetypes=[("Все поддерживаемые", "*.pdf *.jpg *.jpeg *.png *.tif *.tiff *.bmp"),
                   ("PDF", "*.pdf"),
                   ("Изображения", "*.jpg *.jpeg *.png *.tif *.tiff *.bmp")]
    )
    root.destroy()
    return file_path

def find_supported_files(folder):
    files = []
    for ext in SUPPORTED_EXTENSIONS:
        pattern = os.path.join(folder, "**", "*" + ext)
        files.extend(glob.glob(pattern, recursive=True))
    return list(set(files))

def process_single_file_to_pdf(input_path, poppler_path=None, dpi=300):
    """Обработка одного файла: создание PDF с текстовым слоем (суффикс _1.pdf)."""
    base, _ = os.path.splitext(input_path)
    output_pdf = f"{base}_1.pdf"
    if os.path.exists(output_pdf):
        print(f"  Пропускаем (файл {output_pdf} уже существует).")
        return (input_path, True, "exists")
    try:
        ocr = LayoutPreservingOCR(dpi=dpi)
        ocr.process_file_to_pdf(input_path, output_pdf, poppler_path)
        return (input_path, True, None)
    except Exception as e:
        print(f"  Ошибка обработки {input_path}: {e}")
        traceback.print_exc()
        return (input_path, False, str(e))

def main_interactive():
    """Интерактивный режим: выбор одного файла или папки для пакетной обработки."""
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    choice = messagebox.askquestion("Выбор режима",
                                    "Обработать один файл (PDF или изображение)?\n\nДа – выбрать файл\nНет – выбрать папку для пакетной обработки")
    root.destroy()

    if choice == 'yes':
        input_path = select_file()
        if not input_path:
            print("Файл не выбран. Выход.")
            return
        output_pdf = os.path.splitext(input_path)[0] + "_1.pdf"
        if os.path.exists(output_pdf):
            root = tk.Tk()
            root.withdraw()
            overwrite = messagebox.askyesno("Файл существует", f"{output_pdf} уже существует. Перезаписать?")
            root.destroy()
            if not overwrite:
                print("Отменено пользователем.")
                return
        try:
            ocr = LayoutPreservingOCR(dpi=300)
            poppler = DEFAULT_POPPLER_PATH if os.path.exists(DEFAULT_POPPLER_PATH) else None
            ocr.process_file_to_pdf(input_path, output_pdf, poppler_path=poppler)
            print(f"Готово: {output_pdf}")
            root = tk.Tk()
            root.withdraw()
            messagebox.showinfo("Успех", f"PDF с текстовым слоем сохранён:\n{output_pdf}")
            root.destroy()
        except Exception as e:
            print(f"Ошибка: {e}")
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("Ошибка", str(e))
            root.destroy()
    else:
        input_folder = select_folder()
        if not input_folder:
            print("Папка не выбрана. Выход.")
            return
        supported_files = find_supported_files(input_folder)
        if not supported_files:
            print("Нет поддерживаемых файлов.")
            return
        print(f"Найдено {len(supported_files)} файлов. Начинаем многопоточную обработку...")
        max_workers = min(os.cpu_count() or 2, 6, len(supported_files))
        print(f"Потоков: {max_workers}")

        poppler = DEFAULT_POPPLER_PATH if os.path.exists(DEFAULT_POPPLER_PATH) else None
        dpi = 300
        success_count = 0
        skipped_count = 0
        error_files = []

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_file = {executor.submit(process_single_file_to_pdf, f, poppler, dpi): f for f in supported_files}
            for future in as_completed(future_to_file):
                input_f = future_to_file[future]
                try:
                    _, ok, err = future.result()
                    if ok:
                        if err == "exists":
                            skipped_count += 1
                        else:
                            success_count += 1
                    else:
                        error_files.append(input_f)
                except Exception as e:
                    print(f"Критическая ошибка {input_f}: {e}")
                    error_files.append(input_f)

        print(f"\nПакетная обработка завершена.")
        print(f"Успешно: {success_count}")
        print(f"Пропущено (PDF уже есть): {skipped_count}")
        print(f"Ошибок: {len(error_files)}")
        if error_files:
            print("Файлы с ошибками:")
            for f in error_files:
                print(f"  {f}")
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo("Готово",
                            f"Обработано: {success_count}\nПропущено: {skipped_count}\nОшибок: {len(error_files)}")
        root.destroy()


if __name__ == "__main__":
    main_interactive()