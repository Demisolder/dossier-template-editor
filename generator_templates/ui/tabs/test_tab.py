# ui/tabs/test_tab.py

"""Вкладка «4. Тест»: изображение страницы, полный OCR-текст,
таблица результатов прогона. Без областей/регионов."""
import os
import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk
from generator_templates.core.global_variables import GLOBAL_DOC_TYPE
from generator_templates.ui.tabs.base import BaseTab
from generator_templates.ui.widgets import Tooltip


class TestTab(BaseTab):
    title = "4. Тест"
    order = 4

    def build(self):
        ocr_row = ttk.Frame(self)
        ocr_row.pack(fill='x', padx=8, pady=4)
        self.preproc_var = tk.BooleanVar(value=True)
        self.grid_var = tk.BooleanVar(value=False)
        self.easy_var = tk.BooleanVar(value=True)

        cb_pre = ttk.Checkbutton(ocr_row, text="Препроцессинг",
                                 variable=self.preproc_var)
        cb_pre.pack(side='left')
        Tooltip(cb_pre, "Выравнивание перекоса и бинаризация\nперед OCR (для сканов)")

        cb_grid = ttk.Checkbutton(ocr_row, text="Сетка", variable=self.grid_var)
        cb_grid.pack(side='left', padx=4)
        Tooltip(cb_grid, "Удалить линии таблиц перед OCR\n(для форм с сеткой)")

        cb_easy = ttk.Checkbutton(ocr_row, text="EasyOCR", variable=self.easy_var)
        cb_easy.pack(side='left', padx=4)
        Tooltip(cb_easy, "Второй OCR-движок.\nЗапускается, если Tesseract не уверен.\nМедленнее, но точнее.")

        btn_reocr = ttk.Button(ocr_row, text="♻ ПереOCR", command=self.reocr)
        btn_reocr.pack(side='left', padx=8)
        Tooltip(btn_reocr, "Сбросить кеш и распознать заново\nс текущими настройками")

        self.summary_lbl = ttk.Label(ocr_row, text="", foreground='gray')
        self.summary_lbl.pack(side='left', padx=8)

        pat_row = ttk.Frame(self)
        pat_row.pack(fill='x', padx=8, pady=4)

        ttk.Label(pat_row, text="Банк:").pack(side='left')
        self.tb_bank_var = tk.StringVar(value='(авто)')
        self.tb_bank_combo = ttk.Combobox(pat_row, textvariable=self.tb_bank_var,
                                          state='readonly', width=18)
        self.tb_bank_combo.pack(side='left', padx=2)

        ttk.Label(pat_row, text="Документ:").pack(side='left', padx=(10, 0))
        self.tb_doc_var = tk.StringVar()
        self.tb_doc_combo = ttk.Combobox(pat_row, textvariable=self.tb_doc_var,
                                         state='readonly', width=25)
        self.tb_doc_combo.pack(side='left', padx=4)
        self.tb_doc_combo.bind('<<ComboboxSelected>>',
                               lambda e: self._tb_on_doc_change())

        ttk.Label(pat_row, text="Переменная:").pack(side='left', padx=(12, 2))
        self.tb_var_var = tk.StringVar()
        self.tb_var_combo = ttk.Combobox(pat_row, textvariable=self.tb_var_var,
                                         state='readonly', width=22)
        self.tb_var_combo.pack(side='left', padx=4)
        self.tb_var_combo.bind('<<ComboboxSelected>>',
                               lambda e: self._tb_on_var_change())

        ttk.Label(pat_row, text="Вариант:").pack(side='left', padx=(12, 2))
        self.tb_idx_var = tk.StringVar()
        self.tb_idx_combo = ttk.Combobox(pat_row, textvariable=self.tb_idx_var,
                                         state='readonly', width=10)
        self.tb_idx_combo.pack(side='left', padx=4)
        self.tb_idx_combo.bind('<<ComboboxSelected>>',
                               lambda e: self._tb_on_idx_change())

        # ── вертикальный сплиттер ──
        paned = ttk.PanedWindow(self, orient='vertical')
        paned.pack(fill='both', expand=True, padx=8, pady=4)

        # 1) изображение
        img_frame = ttk.Frame(paned)
        paned.add(img_frame, weight=3)
        self._build_image(img_frame)

        # 2) OCR-текст
        text_frame = ttk.Frame(paned)
        paned.add(text_frame, weight=1)
        self._build_text(text_frame)

        # 3) тулбар + результаты
        bottom = ttk.Frame(paned)
        paned.add(bottom, weight=2)

        tb = ttk.Frame(bottom)
        tb.pack(fill='x', pady=(0, 4))

        ttk.Button(tb, text="🔍 Тест на текущем",
                   command=self.run_test).pack(side='right')
        ttk.Button(tb, text="💾 Сохранить шаблон",
                   command=self.save_all).pack(side='right', padx=4)

        results = ttk.LabelFrame(bottom, text="Результаты теста")
        results.pack(fill='both', expand=True)
        cols = ('group', 'var', 'idx', 'found', 'source')
        self.results = ttk.Treeview(results, columns=cols, show='headings')
        for c, h, w in [('group', 'Группа', 130), ('var', 'Переменная', 150),
                        ('idx', 'Вар.', 50), ('found', 'Найдено', 300),
                        ('source', 'Источник', 100)]:
            self.results.heading(c, text=h)
            self.results.column(c, width=w, anchor='w')
        # скролл для результатов — на случай 30+ переменных
        results_vsb = ttk.Scrollbar(results, orient='vertical',
                                    command=self.results.yview)
        self.results.configure(yscrollcommand=results_vsb.set)
        self.results.pack(side='left', fill='both', expand=True)
        results_vsb.pack(side='right', fill='y')
        self.results.bind('<<TreeviewSelect>>', lambda e: self.on_result_select())

        self._test_locations = {}
        self._img_path = None
        self._img_page = 1
        self._img_total = 0
        self._photo = None
        self._pil_image = None
        self._zoom = 1.0

    def _build_image(self, parent):
        bar = ttk.Frame(parent)
        bar.pack(fill='x')

        ttk.Label(bar, text="Страница:").pack(side='left')
        ttk.Button(bar, text="◀", width=3,
                   command=self.prev_page).pack(side='left', padx=1)
        self.page_var = tk.StringVar(value="1")
        page_entry = ttk.Entry(bar, textvariable=self.page_var, width=5)
        page_entry.pack(side='left', padx=2)
        page_entry.bind('<Return>', lambda e: self.reload_page())
        ttk.Button(bar, text="▶", width=3,
                   command=self.next_page).pack(side='left', padx=1)
        ttk.Button(bar, text="↻", width=3,
                   command=self.reload_page).pack(side='left', padx=2)
        self.page_total_lbl = ttk.Label(bar, text="?")
        self.page_total_lbl.pack(side='left', padx=6)

        ttk.Label(bar, text="  Масштаб:").pack(side='left', padx=(20, 2))
        ttk.Button(bar, text="−", width=3,
                   command=self.zoom_out).pack(side='left', padx=1)
        self.zoom_lbl = ttk.Label(bar, text="100%", width=6, anchor='center')
        self.zoom_lbl.pack(side='left', padx=2)
        ttk.Button(bar, text="+", width=3,
                   command=self.zoom_in).pack(side='left', padx=1)
        ttk.Button(bar, text="↺", width=3,
                   command=self.zoom_reset).pack(side='left', padx=2)

        body = ttk.Frame(parent)
        body.pack(fill='both', expand=True)

        self.canvas = tk.Canvas(body, background='#444', highlightthickness=0)
        hsb = ttk.Scrollbar(body, orient='horizontal', command=self.canvas.xview)
        vsb = ttk.Scrollbar(body, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=hsb.set, yscrollcommand=vsb.set)
        self.canvas.grid(row=0, column=0, sticky='nsew')
        vsb.grid(row=0, column=1, sticky='ns')
        hsb.grid(row=1, column=0, sticky='ew')
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)

        self._highlight = None  # (bbox_norm, label)

        self.canvas.bind('<MouseWheel>', self._on_wheel)
        self.canvas.bind('<Button-4>', self._on_wheel_linux)
        self.canvas.bind('<Button-5>', self._on_wheel_linux)
        self.canvas.bind('<Configure>', self._on_canvas_configure)

    def _build_text(self, parent):
        vsb = ttk.Scrollbar(parent, orient='vertical')
        vsb.pack(side='right', fill='y')
        self.text = tk.Text(parent, wrap='none', font=('Consolas', 10),
                            yscrollcommand=vsb.set)
        self.text.pack(side='left', fill='both', expand=True)
        vsb.config(command=self.text.yview)

        self._text_menu = tk.Menu(self.text, tearoff=0)
        self._text_menu.add_command(
            label="Копировать",
            command=lambda: self._copy_from_widget(self.text))
        self._text_menu.add_command(
            label="Выделить всё",
            command=lambda: self._select_all(self.text))
        self.text.bind('<Button-3>', self._show_text_menu)
        self.text.bind('<Control-c>', lambda e: self._copy_from_widget(self.text))
        self.text.bind('<Control-C>', lambda e: self._copy_from_widget(self.text))
        self.text.bind('<Control-a>', lambda e: (self._select_all(self.text), 'break'))
        self.text.bind('<Control-A>', lambda e: (self._select_all(self.text), 'break'))

    def prev_page(self):
        try:
            p = int(self.page_var.get())
        except ValueError:
            p = self._img_page
        self.page_var.set(str(max(1, p - 1)))
        self.reload_page()

    def next_page(self):
        try:
            p = int(self.page_var.get())
        except ValueError:
            p = self._img_page
        self.page_var.set(str(min(self._img_total or 1, p + 1)))
        self.reload_page()

    def reload_page(self):
        if not self._img_path:
            return
        try:
            p = int(self.page_var.get())
        except ValueError:
            p = 1
        p = max(1, min(p, self._img_total or 1))
        self._img_page = p
        self.page_var.set(str(p))

        img = self._load_image(self._img_path, p)
        self._pil_image = img
        self._render_image()

        # OCR-текст для текущей страницы
        page = self.state.get_page(self._img_path, p)
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', page.text if page else "")

    def zoom_in(self):
        self._zoom = min(4.0, self._zoom * 1.2)
        self._render_image()
        self._update_zoom_label()

    def zoom_out(self):
        self._zoom = max(0.25, self._zoom / 1.2)
        self._render_image()
        self._update_zoom_label()

    def zoom_reset(self):
        self._zoom = 1.0
        self._render_image()
        self._update_zoom_label()

    def _update_zoom_label(self):
        self.zoom_lbl.config(text=f"{int(self._zoom * 100)}%")

    def _render_image(self):
        self.canvas.delete('all')
        self._photo = None
        if self._pil_image is None:
            self.canvas.create_text(20, 20, text='(нет изображения)',
                                    fill='white', anchor='nw')
            return
        cw = max(self.canvas.winfo_width(), 400)
        w, h = self._pil_image.size
        base_scale = min(1.0, cw / w) if w else 1.0
        scale = base_scale * self._zoom
        dw, dh = int(w * scale), int(h * scale)
        display = (self._pil_image.resize((dw, dh), Image.LANCZOS)
                   if scale != 1.0 else self._pil_image)
        self._photo = ImageTk.PhotoImage(display)
        self.canvas.create_image(0, 0, anchor='nw', image=self._photo)
        self.canvas.configure(scrollregion=(0, 0, dw, dh))

        # подсветка найденного фрагмента
        if self._highlight:
            bbox_norm, label = self._highlight
            hx0 = bbox_norm[0] * dw
            hy0 = bbox_norm[1] * dh
            hx1 = bbox_norm[2] * dw
            hy1 = bbox_norm[3] * dh
            self.canvas.create_rectangle(hx0, hy0, hx1, hy1,
                                         outline='#ff5252', width=2, dash=(4, 2))
            if label:
                self.canvas.create_text(hx0, hy1 + 2, text=label, anchor='nw',
                                        fill='#ff5252', font=('Arial', 8))

    def _on_canvas_configure(self, event):
        if event.widget is self.canvas and self._pil_image is not None:
            self.after(100, self._render_image)

    def _on_wheel(self, event):
        if event.state & 0x4:  # Ctrl
            if event.delta > 0:
                self.zoom_in()
            else:
                self.zoom_out()
            return
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), 'units')

    def _on_wheel_linux(self, event):
        if event.state & 0x4:
            if event.num == 4:
                self.zoom_in()
            elif event.num == 5:
                self.zoom_out()
            return
        if event.num == 4:
            self.canvas.yview_scroll(-1, 'units')
        elif event.num == 5:
            self.canvas.yview_scroll(1, 'units')

    def highlight_bbox(self, bbox_norm, label=''):
        self._highlight = (tuple(bbox_norm), label) if bbox_norm else None
        self._render_image()

    def clear_highlight(self):
        self._highlight = None
        self._render_image()

    def _load_image(self, path, page):
        key = f"{path}::{page}"
        if key in self.state.img_cache:
            return self.state.img_cache[key]
        import fitz
        try:
            ext = os.path.splitext(path)[1].lower()
            if ext == '.pdf':
                with fitz.open(path) as doc:
                    if 1 <= page <= len(doc):
                        pix = doc[page - 1].get_pixmap(dpi=150)
                        img = Image.frombytes('RGB', (pix.width, pix.height),
                                              pix.samples)
                    else:
                        return None
            else:
                img = Image.open(path)
                if page > 1:
                    img.seek(page - 1)
                img = img.convert('RGB')
            self.state.img_cache[key] = img
            return img
        except Exception as e:
            print(f"image: {e}")
            return None

    def on_show(self):
        self._refresh_pattern_selector()
        if not self.state.current_dossier or not self.state.current_dossier.files:
            self.text.delete('1.0', 'end')
            self.text.insert('1.0', "(нет досье — откройте папку во вкладке 1)")
            return
        first = self.state.current_dossier.files[0]
        if first != self._img_path:
            self.state.last_doc_start_pages = {}
        self._img_path = first
        self._img_page = 1
        self._img_total = self._get_page_count(first)
        self.page_total_lbl.config(text=f"из {self._img_total}")
        self.page_var.set("1")
        page = self.state.get_page(first, 1)
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', page.text if page else "")
        img = self._load_image(first, 1)
        self._pil_image = img
        self._zoom = 1.0
        self._update_zoom_label()
        self._render_image()

    def _get_page_count(self, path):
        try:
            import fitz
            ext = os.path.splitext(path)[1].lower()
            if ext == '.pdf':
                with fitz.open(path) as d:
                    return len(d)
            img = Image.open(path)
            return getattr(img, 'n_frames', 1)
        except Exception:
            return 1

    def run_test(self):
        if not self.state.current_dossier or not self.state.current_dossier.files:
            messagebox.showinfo("Нет досье", "Откройте папку во вкладке 1")
            return
        first = self.state.current_dossier.files[0]
        self.state.clear_page_cache_for(first)
        self.results.delete(*self.results.get_children())
        self._test_locations = {}
        self.summary_lbl.config(text="Сканирование…")
        self.update_idletasks()

        # ← ручной выбор банка: как в батче, чтобы тест работал,
        #   даже когда маркеры банка не находятся
        forced_bank = None
        bank_sel = self.tb_bank_var.get()
        if bank_sel and bank_sel != '(авто)':
            forced_bank = self.state.bank_library.get_by_name(bank_sel)
            if forced_bank is None:
                messagebox.showerror("Банк не найден",
                                     f"Шаблон «{bank_sel}» не загружен")
                return

        found, detected_bank, detected_types, scanned, total = \
            self.state.parse_dossier(first, forced_bank=forced_bank)
        self._fill_results_table(
            detected_bank,
            detected_types or self.state.get_doc_types_for_bank(),
            found,
        )
        parts = [f"просканировано {scanned}/{total} стр.",
                 f"найдено {len(found)}"]
        if detected_bank is None:
            parts.append("⚠ банк не определён")
        elif not detected_types:
            parts.append("⚠ типы документов не найдены")
        self.summary_lbl.config(text="Готово: " + ", ".join(parts))

    #  заполнение таблицы результатов
    def _fill_results_table(self, bank, doc_types, found):
        # свободные (глобальные) переменные — всегда
        for var, pats in self.state.global_variables.items():
            for i in range(len(pats)):
                self._insert_result_row(
                    "🌐 Глобальные", var, i, (var, GLOBAL_DOC_TYPE, i), found)
        if bank is None:
            bank = self.state.current_bank
            doc_types = doc_types or self.state.get_doc_types_for_bank()
        for var, pats in bank.variables.items():
            for i in range(len(pats)):
                self._insert_result_row(
                    f"🏦 {bank.bank_name}", var, i, (var, None, i), found)
        for dt in (doc_types or []):
            for var, pats in dt.variables.items():
                for i in range(len(pats)):
                    self._insert_result_row(
                        f"📄 {dt.name}", var, i, (var, dt.name, i), found)

    # ← НОВЫЙ МЕТОД: одна строка результата
    def _insert_result_row(self, group, var, idx, key, found):
        entry = found.get(key)
        if entry:
            _, r = entry
            self._test_locations[key] = r
            self.results.insert('', 'end', values=(
                group, var, idx + 1, r.get('value', ''), r.get('source', '')))
        else:
            self.results.insert('', 'end', values=(group, var, idx + 1, "", ""))

    def on_result_select(self):
        sel = self.results.selection()
        if not sel:
            self.clear_highlight()
            return
        vals = self.results.item(sel[0], 'values')
        if len(vals) < 3:
            return
        group, var, idx = vals[0], vals[1], int(vals[2]) - 1
        if group.startswith("📄"):
            dt_name = group.replace("📄 ", "")
        elif group.startswith("🌐"):
            dt_name = GLOBAL_DOC_TYPE
        else:
            dt_name = None
        loc = self._test_locations.get((var, dt_name, idx))
        if not loc:
            self.clear_highlight()
            return
        if loc.get('page'):
            if loc['page'] != self._img_page:
                self.page_var.set(str(loc['page']))
                self.reload_page()
        if loc.get('bbox'):
            self.highlight_bbox(loc['bbox'], f"{var}={loc['value']}")

    def reocr(self):
        self.state.ocr.preprocess = self.preproc_var.get()
        self.state.ocr.remove_grid = self.grid_var.get()
        self.state.ocr.use_easyocr = self.easy_var.get()
        self.state.invalidate_ocr_cache()
        self.on_show()

    def save_all(self):
        if self.state.current_bank.bank_name:
            self.state.bank_library.save(self.state.current_bank)
        for dt in self.state.get_doc_types_for_bank():
            self.state.doc_library.save(dt)
        self.state.save_globals()
        messagebox.showinfo("Сохранено",
                            "Шаблон банка, документы и глобальные переменные записаны")

    def _refresh_pattern_selector(self):
        bank_names = ['(авто)'] + [b.bank_name
                                   for b in self.state.bank_library.templates]
        self.tb_bank_combo['values'] = bank_names
        if self.tb_bank_var.get() not in bank_names:
            self.tb_bank_var.set('(авто)')

        names = ['(весь банк)', '(глобальные)'] + [
            dt.name for dt in self.state.get_doc_types_for_bank()]
        self.tb_doc_combo['values'] = names
        if self.tb_doc_var.get() not in names:
            self.tb_doc_var.set(names[0])
        self._tb_on_doc_change()

    def _tb_on_doc_change(self):
        dt_name = self.tb_doc_var.get()
        if dt_name == '(глобальные)':
            vars_dict = self.state.global_variables
        elif dt_name == '(весь банк)' or not dt_name:
            vars_dict = self.state.current_bank.variables
        else:
            dt = self.state.doc_library.get_by_name(dt_name)
            vars_dict = dt.variables if dt else {}

        vars_list = list(vars_dict.keys())
        self.tb_var_combo['values'] = vars_list
        if vars_list and self.tb_var_var.get() not in vars_list:
            self.tb_var_var.set(vars_list[0])
        elif not vars_list:
            self.tb_var_var.set('')
        self._tb_on_var_change()

    def _tb_on_var_change(self):
        dt_name = self.tb_doc_var.get()
        var = self.tb_var_var.get()
        if not var:
            self.state.current_pattern_owner = None
            self.tb_idx_combo['values'] = []
            self.tb_idx_var.set('')
            return

        if dt_name == '(глобальные)':
            pats = self.state.global_variables.get(var, [])
            owner_dt = GLOBAL_DOC_TYPE
        elif dt_name == '(весь банк)' or not dt_name:
            pats = self.state.current_bank.variables.get(var, [])
            owner_dt = None
        else:
            dt = self.state.doc_library.get_by_name(dt_name)
            pats = dt.variables.get(var, []) if dt else []
            owner_dt = dt_name

        self.tb_idx_combo['values'] = [f"вариант {i + 1}"
                                       for i in range(len(pats))]
        if pats:
            self.tb_idx_var.set("вариант 1")
            self.state.current_pattern_owner = (var, owner_dt, 0)
        else:
            self.tb_idx_var.set('')
            self.state.current_pattern_owner = None

    def _tb_on_idx_change(self):
        s = self.tb_idx_var.get().replace("вариант ", "").strip()
        try:
            idx = max(0, int(s) - 1)
        except ValueError:
            idx = 0
        dt_name = self.tb_doc_var.get()
        if dt_name == '(глобальные)':
            owner_dt = GLOBAL_DOC_TYPE
        elif dt_name == '(весь банк)':
            owner_dt = None
        else:
            owner_dt = dt_name
        self.state.current_pattern_owner = (self.tb_var_var.get(), owner_dt, idx)

    def _copy_from_widget(self, widget):
        try:
            sel = widget.get('sel.first', 'sel.last')
            if sel:
                self.clipboard_clear()
                self.clipboard_append(sel)
        except tk.TclError:
            pass
        return 'break'

    def _select_all(self, widget):
        widget.tag_add('sel', '1.0', 'end-1c')
        widget.mark_set('insert', '1.0')
        widget.see('insert')
        return 'break'

    def _show_text_menu(self, event):
        try:
            self._text_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self._text_menu.grab_release()
