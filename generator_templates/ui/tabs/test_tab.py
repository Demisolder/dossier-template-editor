# ui/tabs/test_tab.py

"""Вкладка «4. Тест»: изображение страницы, редактирование областей,
полный OCR-текст слева, OCR по областям справа, таблица результатов прогона."""
import os
import tkinter as tk
from tkinter import ttk, messagebox
from generator_templates.core.global_variables import GLOBAL_DOC_TYPE
from generator_templates.core.search_pattern import RegionSpec
from generator_templates.ui.region_canvas import RegionCanvas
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

        # ← НОВОЕ: ручной выбор банка (как в батче), чтобы тест не ломался,
        #   когда банк по маркерам не определяется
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

        self.tb_regions_lbl = ttk.Label(pat_row, text="", foreground='#1565c0')
        self.tb_regions_lbl.pack(side='left', padx=8)

        ttk.Button(pat_row, text="🗑 Все области варианта",
                   command=self._tb_clear_regions).pack(side='right')

        # ── единый вертикальный сплиттер для изображения, OCR-текста, результатов ──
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

        # 3) тулбар + результаты (внизу)
        bottom = ttk.Frame(paned)
        paned.add(bottom, weight=2)

        tb = ttk.Frame(bottom)
        tb.pack(fill='x', pady=(0, 4))

        self.edit_regions_var = tk.BooleanVar(value=False)
        cb_edit = ttk.Checkbutton(tb, text="✏ Редактировать области",
                                  variable=self.edit_regions_var,
                                  command=self._toggle_edit_regions)
        cb_edit.pack(side='left', padx=(20, 2))
        Tooltip(cb_edit, "Включить перетаскивание/изменение размера областей.\n"
                         "ПКМ по области работает всегда — даже без этой галочки.")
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
        self._doc_start_cache = {}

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
        self.canvas = RegionCanvas(body)
        hsb = ttk.Scrollbar(body, orient='horizontal', command=self.canvas.xview)
        vsb = ttk.Scrollbar(body, orient='vertical', command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=hsb.set, yscrollcommand=vsb.set)
        self.canvas.grid(row=0, column=0, sticky='nsew')
        vsb.grid(row=0, column=1, sticky='ns')
        hsb.grid(row=1, column=0, sticky='ew')
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=1)

        self.canvas.on_region_added = self._region_added
        self.canvas.on_region_changed = self._region_changed
        self.canvas.on_region_deleted = self._region_deleted
        self.canvas.on_edit_request = self._enable_canvas_editing

    def _build_text(self, parent):
        paned = ttk.PanedWindow(parent, orient='horizontal')
        paned.pack(fill='both', expand=True)

        left = ttk.Frame(paned)
        paned.add(left, weight=3)
        vsb = ttk.Scrollbar(left, orient='vertical')
        vsb.pack(side='right', fill='y')
        self.text = tk.Text(left, wrap='none', font=('Consolas', 10),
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

        right = ttk.LabelFrame(paned, text="OCR по областям")
        paned.add(right, weight=2)
        self.region_info_text = tk.Text(right, wrap='word', font=('Consolas', 9),
                                        height=8)
        self.region_info_text.pack(fill='both', expand=True, padx=4, pady=4)
        self.region_info_text.bind('<<Paste>>', lambda e: 'break')
        self.region_info_text.bind('<<Cut>>', lambda e: 'break')
        self.region_info_text.bind(
            '<Control-c>', lambda e: self._copy_from_widget(self.region_info_text))
        self.region_info_text.bind(
            '<Control-C>', lambda e: self._copy_from_widget(self.region_info_text))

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
        self.canvas.set_image(img)
        self._sync_canvas()
        self._update_ghost_regions()

        # OCR-текст для текущей страницы
        page = self.state.get_page(self._img_path, p)
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', page.text if page else "")
        self._update_region_info()

    def zoom_in(self):
        self.canvas.zoom_in()
        self._update_zoom_label()

    def zoom_out(self):
        self.canvas.zoom_out()
        self._update_zoom_label()

    def zoom_reset(self):
        self.canvas.reset_zoom()
        self._update_zoom_label()

    def _update_zoom_label(self):
        self.zoom_lbl.config(text=f"{int(self.canvas.get_zoom() * 100)}%")

    def _enable_canvas_editing(self):
        self.edit_regions_var.set(True)
        self._toggle_edit_regions()

    def _toggle_edit_regions(self):
        self.canvas.set_enabled(self.edit_regions_var.get())

    def _region_added(self, r):
        p = self._current_region_pattern()
        if p is None:
            return
        doc_start = self._get_doc_start_page(p.doc_type_name)
        if p.doc_type_name and doc_start == 1 and not self._anchor_found_on_page(p.doc_type_name, 1):
            if not messagebox.askyesno(
                    "Маркер документа не найден",
                    f"Фраза «{self._anchor_phrase(p.doc_type_name)}» не найдена "
                    f"в текущем досье. Регион будет сохранён как страница 1 "
                    f"от начала документа.\n\n"
                    f"Если якорь будет найден на другой странице при прогоне, "
                    f"регион уедет. Продолжить?"):
                return
        r_copy = dict(r)
        r_copy['page'] = max(1, r_copy['page'] - doc_start + 1)
        p.regions.append(RegionSpec.from_dict(r_copy))
        p.scope = 'region'
        self._update_region_info()

    def _anchor_phrase(self, doc_type_name):
        dt = self.state.doc_library.get_by_name(doc_type_name)
        if not dt or not dt.anchor_variable:
            return ""
        pats = dt.variables.get(dt.anchor_variable, [])
        return pats[0].start_phrase if pats else ""

    def _anchor_found_on_page(self, doc_type_name, page_num):
        needle = self._anchor_phrase(doc_type_name).lower()
        if not needle or not self._img_path:
            return False
        page = self.state.get_page(self._img_path, page_num)
        return bool(page and needle in page.text.lower())

    def _region_changed(self, idx, r):
        p = self._current_region_pattern()
        if p and 0 <= idx < len(p.regions):
            doc_start = self._get_doc_start_page(p.doc_type_name)
            if p.doc_type_name and doc_start == 1 and not self._anchor_found_on_page(p.doc_type_name, 1):
                if not messagebox.askyesno(
                        "Маркер документа не найден",
                        f"Фраза «{self._anchor_phrase(p.doc_type_name)}» не найдена "
                        f"в текущем досье. Регион будет сохранён как страница 1 "
                        f"от начала документа.\n\n"
                        f"Если якорь будет найден на другой странице при прогоне, "
                        f"регион уедет. Продолжить?"):
                    return
            r_copy = dict(r)
            r_copy['page'] = max(1, r_copy['page'] - doc_start + 1)
            p.regions[idx] = RegionSpec.from_dict(r_copy)
            self._update_region_info()

    def _region_deleted(self, idx):
        p = self._current_region_pattern()
        if p and 0 <= idx < len(p.regions):
            del p.regions[idx]
            self._update_region_info()

    def _current_region_pattern(self):
        owner = self.state.current_pattern_owner
        if not owner:
            return None
        var, dt_name, idx = owner
        return self.state.resolve_pattern(var, dt_name, idx)

    def _sync_canvas(self):
        p = self._current_region_pattern()
        if not p:
            self.canvas.set_regions([], self._img_page)
            self.tb_regions_lbl.config(text="")
            self._update_region_info()
            return
        doc_start = self._get_doc_start_page(p.doc_type_name)
        var_name = (self.state.current_pattern_owner[0]
                    if self.state.current_pattern_owner else "")
        regions = []
        for r in p.regions:
            d = r.to_dict()
            d['page'] = d['page'] + doc_start - 1
            if not d.get('label'):
                d['label'] = var_name
            regions.append(d)
        self.canvas.set_regions(regions, self._img_page)
        self.tb_regions_lbl.config(text=f"Областей: {len(regions)}")
        self._update_region_info()

    def _load_image(self, path, page):
        key = f"{path}::{page}"
        if key in self.state.img_cache:
            return self.state.img_cache[key]
        from PIL import Image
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
            self._update_region_info()
            return
        first = self.state.current_dossier.files[0]
        if first != self._img_path:
            self._doc_start_cache.clear()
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
        self.canvas.set_image(img)
        self._update_zoom_label()
        self._sync_canvas()

    def _get_page_count(self, path):
        try:
            import fitz
            from PIL import Image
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
        self._doc_start_cache.clear()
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
        self._update_region_info()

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
            self.canvas.clear_highlight()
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
            self.canvas.clear_highlight()
            return
        if loc.get('page'):
            if loc['page'] != self._img_page:
                self.page_var.set(str(loc['page']))
                self.reload_page()
        if loc.get('bbox'):
            self.canvas.highlight_bbox(loc['bbox'], f"{var}={loc['value']}")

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
        messagebox.showinfo("Сохранено", "Шаблон банка, документы и глобальные переменные записаны")

    def _refresh_pattern_selector(self):
        # список банков для ручного выбора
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
            self.idx_combo_clear = True
            self.tb_idx_combo['values'] = []
            self.tb_idx_var.set('')
            self._sync_canvas()
            self._update_ghost_regions()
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
        self._sync_canvas()
        self._update_ghost_regions()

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
        self._sync_canvas()
        self._update_ghost_regions()

    def _update_ghost_regions(self):
        dt_name = self.tb_doc_var.get()
        if (not dt_name or dt_name == '(весь банк)'
                or dt_name == '(глобальные)'):
            self.canvas.set_ghost_regions([], self._img_page)
            return
        dt = self.state.doc_library.get_by_name(dt_name)
        if not dt:
            self.canvas.set_ghost_regions([], self._img_page)
            return
        active = self.state.current_pattern_owner
        doc_start = self._get_doc_start_page(dt_name)
        ghosts = []
        for var, pats in dt.variables.items():
            for i, p in enumerate(pats):
                if active and active[0] == var and active[1] == dt_name and active[2] == i:
                    continue
                for r in p.regions:
                    d = r.to_dict()
                    d['page'] = d['page'] + doc_start - 1
                    if not d.get('label'):
                        d['label'] = var
                    ghosts.append(d)
        self.canvas.set_ghost_regions(ghosts, self._img_page)

    def _tb_clear_regions(self):
        p = self._current_region_pattern()
        if not p:
            return
        if not messagebox.askyesno("Очистить",
                                   f"Удалить все {len(p.regions)} областей?"):
            return
        p.regions = []
        self._sync_canvas()
        self.tb_regions_lbl.config(text="Областей: 0")

    def _get_doc_start_page(self, doc_type_name):
        if not doc_type_name or not self._img_path:
            return 1
        key = (self._img_path, doc_type_name)
        if key in self._doc_start_cache:
            return self._doc_start_cache[key]
        if doc_type_name in self.state.last_doc_start_pages:
            n = self.state.last_doc_start_pages[doc_type_name]
            self._doc_start_cache[key] = n
            return n
        dt = self.state.doc_library.get_by_name(doc_type_name)
        if not dt or not dt.anchor_variable:
            self._doc_start_cache[key] = 1
            return 1
        pats = dt.variables.get(dt.anchor_variable, [])
        if not pats or not pats[0].start_phrase:
            self._doc_start_cache[key] = 1
            return 1
        needle = pats[0].start_phrase.lower()
        for p_num in range(1, (self._img_total or 1) + 1):
            page = self.state.get_page(self._img_path, p_num)
            if page and needle in page.text.lower():
                self._doc_start_cache[key] = p_num
                return p_num
        self._doc_start_cache[key] = 1
        return 1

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

    def _update_region_info(self):
        w = self.region_info_text
        w.delete('1.0', 'end')
        p = self._current_region_pattern()
        if not p or not p.regions:
            w.insert('1.0', "(выберите переменную с областями)")
            return
        if not self._img_path:
            w.insert('1.0', "(нет досье)")
            return
        page = self.state.get_page(self._img_path, self._img_page)
        if not page:
            w.insert('1.0', "(нет OCR для этой страницы)")
            return
        doc_start = self._get_doc_start_page(p.doc_type_name)
        pw = page.width or 1.0
        ph = page.height or 1.0
        for i, r in enumerate(p.regions):
            rel = int(getattr(r, 'page', 1))
            abs_p = doc_start + rel - 1
            if abs_p != self._img_page:
                w.insert('end', f"[#{i + 1}] отн.стр.{rel} → абс.стр.{abs_p} "
                                f"(не текущая)\n\n")
                continue
            px0, py0 = r.x0 * pw, r.y0 * ph
            px1, py1 = r.x1 * pw, r.y1 * ph
            lines = [
                l for l in page.lines
                if (l.x <= px1 + 5
                    and l.x + (getattr(l, 'w', 0) or l.h * 4) >= px0 - 5
                    and l.y - l.h / 2 <= py1 + 5
                    and l.y + l.h / 2 >= py0 - 5)
            ]
            txt = "\n".join(l.text for l in lines) or "(пусто)"
            w.insert('end', f"[#{i + 1}] отн.стр.{rel} → абс.стр.{abs_p}:\n{txt}\n\n")

            for i, r in enumerate(p.regions):
                rel = int(getattr(r, 'page', 1))
                abs_p = doc_start + rel - 1
                marker = ""
                if doc_start == 1 and p.doc_type_name:
                    if not self._anchor_found_on_page(p.doc_type_name, 1):
                        marker = " ⚠ маркер не найден на стр.1"
                w.insert('end', f"[#{i + 1}] отн.стр.{rel} → абс.стр.{abs_p}{marker}\n")