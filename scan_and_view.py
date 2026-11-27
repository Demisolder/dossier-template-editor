# text_browser.py
# Просмотр того, что реально распознано в каждом файле и каким движком.
# - левое поле: список файлов в папке
# - правое поле: полный текст по страницам с заголовками
#   "=== Страница N — ДВИЖОК ==="
# - сверху: поиск (обычный текст или regex), подсветка всех совпадений,
#   кнопка "Найти далее" и переход к следующему совпадению.
#
# Требуется: pdfplumber, PyMuPDF (fitz), pytesseract, Pillow, easyocr, opencv-python-headless

import os
import re
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import pdfplumber
import fitz  # PyMuPDF
import pytesseract
from PIL import Image, ImageSequence
import numpy as np

# ---------- настройки ----------
TESSERACT_CONFIG = r'--oem 3 --psm 6 -l rus+eng'
DPI = 300

EASYOCR_MODEL_DIR = None
ALLOW_EASYOCR_DOWNLOAD = False
EASYOCR_LANGS = ['ru', 'en']
# ---------- /настройки ----------


_easyocr_reader = None


def get_easyocr_reader():
    global _easyocr_reader
    if _easyocr_reader is None:
        import easyocr
        kwargs = dict(
            lang_list=EASYOCR_LANGS,
            gpu=False,
            download_enabled=ALLOW_EASYOCR_DOWNLOAD,
        )
        if EASYOCR_MODEL_DIR:
            kwargs['model_storage_directory'] = EASYOCR_MODEL_DIR
        _easyocr_reader = easyocr.Reader(**kwargs)
    return _easyocr_reader


# ---------- загрузка и извлечение текста ----------
def load_pdf_text_pages(path: str) -> list[tuple[int, str]]:
    pages: list[tuple[int, str]] = []
    try:
        with pdfplumber.open(path) as pdf:
            for i, page in enumerate(pdf.pages, 1):
                pages.append((i, page.extract_text() or ''))
    except Exception:
        return []
    return pages


def render_pdf_pages(path: str, dpi: int = DPI) -> list[tuple[int, Image.Image]]:
    pages: list[tuple[int, Image.Image]] = []
    doc = fitz.open(path)
    try:
        for i, page in enumerate(doc, 1):
            pix = page.get_pixmap(dpi=dpi)
            img = Image.frombytes('RGB', [pix.width, pix.height], pix.samples)
            pages.append((i, img))
    finally:
        doc.close()
    return pages


def load_image_pages(path: str) -> list[tuple[int, Image.Image]]:
    pages: list[tuple[int, Image.Image]] = []
    img = Image.open(path)
    for i, frame in enumerate(ImageSequence.Iterator(img), 1):
        if frame.mode != 'RGB':
            frame = frame.convert('RGB')
        pages.append((i, frame.copy()))
    return pages


def ocr_tesseract(image: Image.Image) -> str:
    return pytesseract.image_to_string(image, config=TESSERACT_CONFIG)


def ocr_easyocr(image: Image.Image) -> str:
    reader = get_easyocr_reader()
    arr = np.array(image)
    result = reader.readtext(arr, detail=0, paragraph=True)
    return '\n'.join(result)


def extract_pages_for_file(path: str) -> list[dict]:
    """
    Возвращает [{'page': int, 'engine': str, 'text': str}, ...].
    Логика:
      - PDF с непустым текстовым слоем -> показываем его как есть (engine='PDF text layer').
      - PDF без текста / сканы / картинки -> Tesseract, если пусто -> EasyOCR.
    """
    ext = os.path.splitext(path)[1].lower()
    result: list[dict] = []

    if ext == '.pdf':
        text_pages = load_pdf_text_pages(path)
        if any(t.strip() for _, t in text_pages):
            for pnum, text in text_pages:
                result.append({'page': pnum, 'engine': 'PDF text layer', 'text': text})
            return result

        # текстового слоя нет — рендерим и OCR
        for pnum, img in render_pdf_pages(path):
            text = ocr_tesseract(img)
            engine = 'Tesseract'
            if not text.strip():
                try:
                    text = ocr_easyocr(img)
                    engine = 'EasyOCR'
                except Exception:
                    text = ''
                    engine = 'Tesseract → EasyOCR ошибка'
            result.append({'page': pnum, 'engine': engine, 'text': text})
        return result

    if ext in ('.tif', '.tiff', '.png', '.jpg', '.jpeg'):
        for pnum, img in load_image_pages(path):
            text = ocr_tesseract(img)
            engine = 'Tesseract'
            if not text.strip():
                try:
                    text = ocr_easyocr(img)
                    engine = 'EasyOCR'
                except Exception:
                    text = ''
                    engine = 'Tesseract → EasyOCR ошибка'
            result.append({'page': pnum, 'engine': engine, 'text': text})
        return result

    return result


# ---------- GUI ----------
class TextBrowser:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title('Просмотр распознанного текста (диагностика)')
        root.geometry('1400x820')

        self._files: list[str] = []
        self._cache: dict[str, list[dict]] = {}
        self._current_matches: list[tuple[str, str]] = []
        self._current_idx = -1
        self._last_query = ''
        self._last_regex = False

        # верхняя панель
        top = ttk.Frame(root)
        top.pack(fill='x', padx=8, pady=6)

        ttk.Button(top, text='Выбрать папку…',
                   command=self.choose_folder).pack(side='left')
        self.folder_label = ttk.Label(top, text='Папка не выбрана')
        self.folder_label.pack(side='left', padx=8)

        ttk.Label(top, text='Поиск:').pack(side='left', padx=(20, 4))
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(top, textvariable=self.search_var, width=32)
        self.search_entry.pack(side='left')
        self.search_entry.bind('<Return>', lambda e: self.find_next())

        self.regex_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(top, text='Regex',
                        variable=self.regex_var).pack(side='left', padx=6)
        ttk.Button(top, text='Найти далее',
                   command=self.find_next).pack(side='left')

        self.matches_label = ttk.Label(top, text='')
        self.matches_label.pack(side='left', padx=8)

        # центральная часть — split
        main = ttk.PanedWindow(root, orient='horizontal')
        main.pack(fill='both', expand=True, padx=8, pady=(0, 8))

        # левая колонка — список файлов
        left = ttk.Frame(main)
        main.add(left, weight=1)

        ttk.Label(left, text='Файлы:').pack(anchor='w')
        self.file_list = tk.Listbox(left, exportselection=False)
        self.file_list.pack(fill='both', expand=True)
        self.file_list.bind('<<ListboxSelect>>', self.on_file_select)

        # правая колонка — текст с номерами строк
        right = ttk.Frame(main)
        main.add(right, weight=4)

        text_frame = ttk.Frame(right)
        text_frame.pack(fill='both', expand=True)

        self.line_numbers = tk.Text(
            text_frame, width=6, padx=4, takefocus=0, border=0,
            background='#f0f0f0', state='disabled', font=('Consolas', 10),
        )
        self.line_numbers.pack(side='left', fill='y')

        self.vsb = ttk.Scrollbar(text_frame, orient='vertical')
        self.vsb.pack(side='right', fill='y')

        self.text = tk.Text(text_frame, wrap='none', font=('Consolas', 10),
                            yscrollcommand=self._on_yscroll)
        self.text.pack(side='left', fill='both', expand=True)
        self.vsb.config(command=self.text.yview)

        self.hsb = ttk.Scrollbar(right, orient='horizontal',
                                 command=self.text.xview)
        self.text.configure(xscrollcommand=self.hsb.set)
        self.hsb.pack(fill='x')

        # теги подсветки
        self.text.tag_configure('hit', background='#fff59d', foreground='black')
        self.text.tag_configure('current', background='#ffb74d', foreground='black')
        self.text.tag_configure('page_header', background='#e0e0e0',
                                font=('Consolas', 10, 'bold'))

    # --- скролл: держим номера строк синхронно ---
    def _on_yscroll(self, *args):
        self.vsb.set(*args)
        self.line_numbers.yview_moveto(args[0])

    # --- выбор папки и предварительное извлечение ---
    def choose_folder(self):
        folder = filedialog.askdirectory(title='Выберите папку')
        if not folder:
            return
        self.folder_label.config(text=folder)
        self._cache.clear()
        self._files = []
        self.file_list.delete(0, 'end')
        self._clear_matches()
        self.matches_label.config(text='')

        supported = {'.pdf', '.tif', '.tiff', '.png', '.jpg', '.jpeg'}
        self._files = sorted(
            os.path.join(folder, f)
            for f in os.listdir(folder)
            if os.path.splitext(f)[1].lower() in supported
        )
        for f in self._files:
            self.file_list.insert('end', os.path.basename(f))

        self.root.config(cursor='watch')
        self.root.update()
        try:
            for i, f in enumerate(self._files):
                self.file_list.itemconfig(i, foreground='gray')
                self.root.update()
                try:
                    self._cache[f] = extract_pages_for_file(f)
                    self.file_list.itemconfig(i, foreground='black')
                except Exception as e:
                    self._cache[f] = [
                        {'page': 0, 'engine': 'ОШИБКА', 'text': str(e)}
                    ]
                    self.file_list.itemconfig(i, foreground='red')
        finally:
            self.root.config(cursor='')

        if self._files:
            self.file_list.selection_set(0)
            self.on_file_select(None)

    # --- показ выбранного файла ---
    def on_file_select(self, event):
        sel = self.file_list.curselection()
        if not sel:
            return
        path = self._files[sel[0]]
        pages = self._cache.get(path, [])

        self.text.delete('1.0', 'end')

        # шапка файла
        self.text.insert('end', f'# Файл: {os.path.basename(path)}\n\n')

        for p in pages:
            empty_mark = ' [ПУСТО]' if not p['text'].strip() else ''
            header = f'=== Страница {p["page"]} — {p["engine"]}{empty_mark} ==='
            start = self.text.index('end-1c')
            self.text.insert('end', header + '\n')
            end = self.text.index('end-1c')
            self.text.tag_add('page_header', start, end)

            self.text.insert('end', p['text'] + '\n\n')

        self._update_line_numbers()
        self._clear_matches()

        # если в строке поиска уже что-то есть — сразу ищем
        if self.search_var.get().strip():
            self.find_next()

    def _update_line_numbers(self):
        self.line_numbers.config(state='normal')
        self.line_numbers.delete('1.0', 'end')
        total_lines = int(self.text.index('end-1c').split('.')[0])
        content = '\n'.join(str(i) for i in range(1, total_lines + 1))
        self.line_numbers.insert('1.0', content)
        self.line_numbers.config(state='disabled')

    # --- поиск ---
    def _clear_matches(self):
        self.text.tag_remove('hit', '1.0', 'end')
        self.text.tag_remove('current', '1.0', 'end')
        self._current_matches = []
        self._current_idx = -1

    def _do_search(self, use_regex: bool):
        self._clear_matches()
        query = self.search_var.get()
        if not query:
            self.matches_label.config(text='')
            return

        try:
            pattern = re.compile(query if use_regex else re.escape(query))
        except re.error as e:
            messagebox.showerror('Ошибка регулярки', str(e))
            self.matches_label.config(text='')
            return

        content = self.text.get('1.0', 'end-1c')
        for m in pattern.finditer(content):
            start = self._char_to_index(content, m.start())
            end = self._char_to_index(content, m.end())
            self.text.tag_add('hit', start, end)
            self._current_matches.append((start, end))

        if self._current_matches:
            self.matches_label.config(
                text=f'Всего: {len(self._current_matches)}'
            )
        else:
            self.matches_label.config(text='Не найдено')

    def _char_to_index(self, content: str, char_idx: int) -> str:
        """Абсолютное смещение в content → индекс Tk Text 'line.col'."""
        before = content[:char_idx]
        line = before.count('\n') + 1
        last_nl = before.rfind('\n')
        col = char_idx if last_nl == -1 else char_idx - last_nl - 1
        return f'{line}.{col}'

    def find_next(self):
        query = self.search_var.get()
        if not query:
            return
        use_regex = self.regex_var.get()

        if query != self._last_query or use_regex != self._last_regex:
            self._do_search(use_regex)
            self._last_query = query
            self._last_regex = use_regex

        if not self._current_matches:
            return

        self.text.tag_remove('current', '1.0', 'end')
        self._current_idx = (self._current_idx + 1) % len(self._current_matches)
        start, end = self._current_matches[self._current_idx]
        self.text.tag_add('current', start, end)
        self.text.see(start)
        self.matches_label.config(
            text=f'{self._current_idx + 1} / {len(self._current_matches)}'
        )


def main():
    root = tk.Tk()
    TextBrowser(root)
    root.mainloop()


if __name__ == '__main__':
    main()