# scan_to_text.py
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from collections import defaultdict

import numpy as np
import pytesseract
from PIL import Image, ImageSequence
from pdf2image import convert_from_path

# Пытаемся взять готовый препроцессор из вашего проекта
try:
    from OCR_processor_v5 import LayoutPreservingOCR, DEFAULT_POPPLER_PATH
except ImportError:
    LayoutPreservingOCR = None
    DEFAULT_POPPLER_PATH = None

TESSERACT_CONFIG = r'--oem 3 --psm 6 -l rus+eng'


# ---------- 1. Загрузка страниц ----------
def load_pages(input_path: str, dpi: int = 300, poppler_path: str = None):
    ext = os.path.splitext(input_path)[1].lower()
    if ext == '.pdf':
        return convert_from_path(input_path, dpi=dpi, poppler_path=poppler_path)
    img = Image.open(input_path)
    pages = []
    for page in ImageSequence.Iterator(img):
        if page.mode != 'RGB':
            page = page.convert('RGB')
        pages.append(page)
    return pages


# ---------- 2. OCR одной страницы → структурированные строки ----------
def ocr_page_to_lines(image_np):
    """Возвращает список строк страницы.
    Каждая строка = {'words': [...], 'x1': int, 'y': float, 'h': int}."""
    tsv = pytesseract.image_to_data(
        Image.fromarray(image_np),
        config=TESSERACT_CONFIG,
        output_type=pytesseract.Output.DICT,
    )
    buckets = defaultdict(list)
    for i, raw in enumerate(tsv['text']):
        text = (raw or '').strip()
        if not text:
            continue
        try:
            conf = int(tsv['conf'][i])
        except (ValueError, TypeError):
            conf = -1
        if conf < 30:
            continue
        # Tesseract сам группирует слова в строки — используем это
        key = (tsv['block_num'][i], tsv['par_num'][i], tsv['line_num'][i])
        buckets[key].append({
            'text': text,
            'x1': tsv['left'][i],
            'y1': tsv['top'][i],
            'x2': tsv['left'][i] + tsv['width'][i],
            'y2': tsv['top'][i] + tsv['height'][i],
        })

    ordered = []
    for key in sorted(buckets.keys()):
        words = sorted(buckets[key], key=lambda w: w['x1'])
        if not words:
            continue
        y_top = min(w['y1'] for w in words)
        y_bot = max(w['y2'] for w in words)
        ordered.append({
            'words': words,
            'x1': words[0]['x1'],
            'y': (y_top + y_bot) / 2,
            'h': max(y_bot - y_top, 1),
        })
    return ordered


# ---------- 3. Отрисовка с сохранением отступов и абзацев ----------
def render_lines_to_text(lines):
    if not lines:
        return ''

    # Средняя ширина одного символа (в пикселях) — для отступов
    widths = []
    for ln in lines:
        for w in ln['words']:
            widths.append((w['x2'] - w['x1']) / max(len(w['text']), 1))
    char_w = max((sum(widths) / len(widths)) if widths else 8.0, 1.0)

    min_x = min(ln['x1'] for ln in lines)
    heights = sorted(ln['h'] for ln in lines)
    median_h = heights[len(heights) // 2] if heights else 20

    out, prev_y = [], None
    for ln in lines:
        if prev_y is not None and (ln['y'] - prev_y) > median_h * 1.6:
            out.append('')  # разрыв абзаца
        indent = min(int(round((ln['x1'] - min_x) / char_w)), 40)
        out.append(' ' * indent + ' '.join(w['text'] for w in ln['words']))
        prev_y = ln['y']
    return '\n'.join(out)


# ---------- 4. Полная конвертация ----------
def convert(input_path: str, poppler_path: str = None) -> str:
    pages = load_pages(input_path, dpi=300, poppler_path=poppler_path)
    preproc = LayoutPreservingOCR(dpi=300) if LayoutPreservingOCR else None
    parts = []
    for i, pil in enumerate(pages, 1):
        arr = np.array(pil)
        if preproc is not None:
            arr = preproc.preprocess(arr)
        page_text = render_lines_to_text(ocr_page_to_lines(arr))
        parts.append(f'--- Страница {i} ---\n{page_text}')
    return '\n\n'.join(parts)


# ---------- 5. Предпросмотр и сохранение ----------
def show_preview(text: str, input_path: str, out_path: str):
    win = tk.Tk()
    win.title(f'Результат: {os.path.basename(input_path)}')
    win.geometry('1000x700')

    frame = ttk.Frame(win)
    frame.pack(fill='both', expand=True, padx=8, pady=8)

    sb = ttk.Scrollbar(frame, orient='vertical')
    sb.pack(side='right', fill='y')

    txt = tk.Text(frame, wrap='none', font=('Consolas', 11),
                  yscrollcommand=sb.set)
    txt.pack(side='left', fill='both', expand=True)
    sb.config(command=txt.yview)
    txt.insert('1.0', text)

    def save_as():
        p = filedialog.asksaveasfilename(
            defaultextension='.txt',
            initialfile=os.path.basename(out_path),
            filetypes=[('Text', '*.txt'), ('All files', '*.*')]
        )
        if p:
            with open(p, 'w', encoding='utf-8') as f:
                f.write(text)
            messagebox.showinfo('Готово', f'Сохранено: {p}')

    bar = ttk.Frame(win)
    bar.pack(fill='x', padx=8, pady=(0, 8))
    ttk.Button(bar, text='💾 Сохранить как…', command=save_as).pack(side='left')
    ttk.Button(bar, text='Закрыть', command=win.destroy).pack(side='right')

    win.mainloop()


# ---------- 6. Точка входа ----------
def main():
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    path = filedialog.askopenfilename(
        title='Выберите файл (PDF или изображение)',
        filetypes=[
            ('Все поддерживаемые', '*.pdf *.jpg *.jpeg *.png *.tif *.tiff *.bmp'),
            ('PDF', '*.pdf'),
            ('Изображения', '*.jpg *.jpeg *.png *.tif *.tiff *.bmp'),
        ]
    )
    root.destroy()
    if not path:
        print('Файл не выбран.')
        return

    poppler = DEFAULT_POPPLER_PATH if (DEFAULT_POPPLER_PATH
                                       and os.path.exists(DEFAULT_POPPLER_PATH)) else None

    print(f'Обработка: {path}')
    try:
        text = convert(path, poppler_path=poppler)
    except Exception as e:
        messagebox.showerror('Ошибка', str(e))
        raise

    out_path = os.path.splitext(path)[0] + '_text.txt'
    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(text)
    print(f'Сохранено: {out_path}')

    show_preview(text, path, out_path)


if __name__ == '__main__':
    main()