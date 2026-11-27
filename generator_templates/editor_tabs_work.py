# editor_tabs_work.py
import os
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

from classSearchPattern import SearchPattern, RegionSpec
from generator_templates.ui.region_canvas import RegionCanvas
from editor_tabs_build import BaseTab


class VariablesTab(BaseTab):
    title = "3. Переменные"
    order = 3

    def build(self):
        top = ttk.Frame(self)
        top.pack(fill='x', padx=8, pady=6)

        ttk.Label(top, text="Переменная для текущего банка:").pack(side='left')
        ttk.Button(top, text="➕ Переменная банка",
                   command=lambda: self.add_variable(None)).pack(side='left', padx=4)
        ttk.Button(top, text="➕ Переменная документа",
                   command=self.add_variable_for_doc).pack(side='left', padx=4)
        ttk.Button(top, text="➕ Вариант",
                   command=self.add_pattern).pack(side='left', padx=4)
        ttk.Button(top, text="🗑 Удалить",
                   command=self.remove_selected).pack(side='left', padx=4)

        body = ttk.PanedWindow(self, orient='horizontal')
        body.pack(fill='both', expand=True, padx=8, pady=4)

        left = ttk.LabelFrame(body, text="Все переменные")
        body.add(left, weight=1)

        self.tree = ttk.Treeview(left, show='tree')
        self.tree.pack(fill='both', expand=True, padx=4, pady=4)
        self.tree.bind('<<TreeviewSelect>>', lambda e: self.on_select())

        right = ttk.LabelFrame(body, text="Настройки выбранного варианта")
        body.add(right, weight=3)

        self._build_editor(right)

    def _build_editor(self, parent):
        self._loading = False

        scope_row = ttk.Frame(parent)
        scope_row.pack(fill='x', padx=6, pady=6)
        ttk.Label(scope_row, text="Искать:").pack(side='left')
        self.scope_var = tk.StringVar(value='whole')
        self.scope_combo = ttk.Combobox(scope_row, textvariable=self.scope_var,
                                        state='readonly', width=40,
                                        values=[
                                            "whole — во всём тексте досье",
                                            "document — только внутри документа",
                                            "region — только в областях",
                                        ])
        self.scope_combo.pack(side='left', padx=4)
        self.scope_combo.bind('<<ComboboxSelected>>', lambda e: self.on_scope_change())

        self.doc_type_label = ttk.Label(scope_row, text="Документ:")
        self.doc_type_var = tk.StringVar()
        self.doc_type_combo = ttk.Combobox(scope_row, textvariable=self.doc_type_var,
                                           state='readonly', width=25)
        self.doc_type_combo.bind('<<ComboboxSelected>>', lambda e: self.on_field_change())

        self.doc_region_label = ttk.Label(scope_row, text="Области:")
        self.doc_region_var = tk.BooleanVar(value=False)
        self.doc_region_cb = ttk.Checkbutton(
            scope_row, text="📌 только в областях",
            variable=self.doc_region_var,
            command=self.on_scope_change)

        f1 = ttk.Frame(parent)
        f1.pack(fill='x', padx=6, pady=2)
        ttk.Label(f1, text="START:", width=10).pack(side='left')
        self.start_entry = ttk.Entry(f1, state='readonly')
        self.start_entry.pack(side='left', fill='x', expand=True, padx=2)
        ttk.Button(f1, text="📌 Из выделения",
                   command=self.mark_start).pack(side='left')

        f2 = ttk.Frame(parent)
        f2.pack(fill='x', padx=6, pady=2)
        ttk.Label(f2, text="END:", width=10).pack(side='left')
        self.end_entry = ttk.Entry(f2, state='readonly')
        self.end_entry.pack(side='left', fill='x', expand=True, padx=2)
        ttk.Button(f2, text="📌 Из выделения",
                   command=self.mark_end).pack(side='left')

        f3 = ttk.Frame(parent)
        f3.pack(fill='x', padx=6, pady=2)
        ttk.Label(f3, text="Режим:", width=10).pack(side='left')
        self.line_mode_var = tk.StringVar()
        ttk.Combobox(f3, textvariable=self.line_mode_var, state='readonly',
                     values=["Между фразами", "До конца строки",
                             "До конца абзаца", "Следующая строка",
                             "Вся текущая строка"]).pack(side='left', padx=2)
        ttk.Label(f3, text="Тип:").pack(side='left', padx=(12, 2))
        self.type_var = tk.StringVar()
        ttk.Combobox(f3, textvariable=self.type_var, state='readonly',
                     values=["Всё", "Только цифры и знаки", "Только буквы и знаки",
                             "Дата", "ФИО", "ИНН", "Почтовый индекс", "Адрес",
                             "Паспорт", "Телефон", "Email"]).pack(side='left', padx=2)

        self.line_mode_var.trace_add(
            'write', lambda _name, _idx, _mode: self.on_field_change())
        self.type_var.trace_add(
            'write', lambda _name, _idx, _mode: self.on_field_change())

        self.region_frame = ttk.LabelFrame(parent, text="Области (scope=region)")
        self.region_hint = ttk.Label(self.region_frame, text="",
                                     foreground='#1565c0')
        self.region_hint.pack(anchor='w', padx=4, pady=2)
        ttk.Label(self.region_frame,
                  text="Области задаются во вкладке «4. Тест» (выделение мышью на изображении).",
                  foreground='#666').pack(anchor='w', padx=4)

        self.use_phrases_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            self.region_frame,
            text="Использовать START/END внутри области (иначе — ближайшая строка)",
            variable=self.use_phrases_var,
            command=self.on_field_change,
        ).pack(anchor='w', padx=4, pady=2)

        bf = ttk.Frame(self.region_frame)
        bf.pack(fill='x', padx=4, pady=4)
        ttk.Button(bf, text="✕ Очистить области",
                   command=self.clear_regions).pack(side='left')

        btns = ttk.Frame(parent)
        btns.pack(fill='x', padx=6, pady=8)
        ttk.Button(btns, text="💾 Сохранить",
                   command=self.save_current).pack(side='right')
        ttk.Button(btns, text="🧪 Тест →",
                   command=lambda: self.app.goto_tab(4)).pack(side='right', padx=6)
        self._btns_frame = btns

    def rebuild_tree(self):
        self.tree.delete(*self.tree.get_children())
        bank_node = self.tree.insert('', 'end',
                                     text=f"🏦 {self.state.current_bank.bank_name or '(без имени)'}",
                                     open=True)
        for var, pats in self.state.current_bank.variables.items():
            var_node = self.tree.insert(bank_node, 'end', text=f"▸ {var}", open=True)
            for i, p in enumerate(pats):
                self.tree.insert(var_node, 'end',
                                 text=f"вариант {i + 1} [{p.scope}]",
                                 iid=f"bank|{var}|{i}")
        for dt in self.state.get_doc_types_for_bank():
            dt_node = self.tree.insert('', 'end',
                                       text=f"📄 {dt.name}", open=True)
            if not dt.variables:
                self.tree.insert(dt_node, 'end', text="(нет переменных)")
                continue
            for var, pats in dt.variables.items():
                var_node = self.tree.insert(dt_node, 'end', text=f"▸ {var}", open=True)
                for i, p in enumerate(pats):
                    self.tree.insert(var_node, 'end',
                                     text=f"вариант {i + 1} [{p.scope}]",
                                     iid=f"doc|{dt.name}|{var}|{i}")

    def on_show(self):
        self.rebuild_tree()

    def on_select(self):
        sel = self.tree.selection()
        if not sel:
            return
        iid = sel[0]
        parts = iid.split('|')
        if len(parts) == 3:
            owner, var, idx = parts
            self.state.current_pattern_owner = (var, None, int(idx))
            self.state.current_var = var
            self.state.current_idx = int(idx)
        elif len(parts) == 4:
            _, dt_name, var, idx = parts
            self.state.current_pattern_owner = (var, dt_name, int(idx))
            self.state.current_var = var
            self.state.current_idx = int(idx)
        else:
            return
        self._load_current_pattern()

    def _load_current_pattern(self):
        if not self.state.current_pattern_owner:
            return
        self._loading = True
        try:
            var, dt_name, idx = self.state.current_pattern_owner
            p = self.state.resolve_pattern(var, dt_name, idx)
            if not p:
                return
            scope = p.scope
            if scope == 'whole':
                self.scope_var.set("whole — во всём тексте досье")
                self.doc_region_var.set(False)
            elif scope == 'document':
                self.scope_var.set("document — только внутри документа")
                self.doc_region_var.set(False)
            elif scope == 'document_region':
                self.scope_var.set("document — только внутри документа")
                self.doc_region_var.set(True)
            else:  # region
                self.scope_var.set("region — только в областях")
                self.doc_region_var.set(False)

            names = [dt.name for dt in self.state.get_doc_types_for_bank()]
            self.doc_type_combo['values'] = names
            self.doc_type_var.set(p.doc_type_name or (names[0] if names else ""))
            self._update_scope_visibility()

            self.start_entry.config(state='normal')
            self.start_entry.delete(0, 'end')
            self.start_entry.insert(0, p.start_phrase)
            self.start_entry.config(state='readonly')

            self.end_entry.config(state='normal')
            self.end_entry.delete(0, 'end')
            self.end_entry.insert(0, p.end_phrase)
            self.end_entry.config(state='readonly')

            self.line_mode_var.set(p.line_mode)
            self.type_var.set(p.text_type)
            self.region_hint.config(text=f"Областей: {len(p.regions)}")
            self.use_phrases_var.set(bool(getattr(p, 'use_phrases_in_region', False)))
        finally:
            self._loading = False

    def _update_scope_visibility(self):
        scope = self.scope_var.get()
        if scope.startswith('document'):
            if not self.doc_type_label.winfo_manager():
                self.doc_type_label.pack(side='left', padx=(12, 2))
            if not self.doc_type_combo.winfo_manager():
                self.doc_type_combo.pack(side='left', padx=2)
            if not self.doc_region_cb.winfo_manager():
                self.doc_region_cb.pack(side='left', padx=(12, 2))
        else:
            for w in (self.doc_type_label, self.doc_type_combo, self.doc_region_cb):
                if w.winfo_manager():
                    w.pack_forget()

        # регионы (панель «Области») показывать и для region, и для document+region
        show_regions = (scope.startswith('region')
                        or (scope.startswith('document')
                            and self.doc_region_var.get()))
        if show_regions:
            if not self.region_frame.winfo_manager():
                self.region_frame.pack(fill='x', padx=6, pady=6,
                                       before=self._btns_frame)
        else:
            if self.region_frame.winfo_manager():
                self.region_frame.pack_forget()

    def on_scope_change(self):
        if self._loading:
            return
        self._update_scope_visibility()
        self.on_field_change()

    def on_field_change(self):
        if self._loading:
            return
        if not self.state.current_pattern_owner:
            return
        var, dt_name, idx = self.state.current_pattern_owner
        p = self.state.resolve_pattern(var, dt_name, idx)
        if not p:
            return

        val = self.scope_var.get()
        if val.startswith('whole'):
            p.scope = 'whole'
        elif val.startswith('document'):
            p.scope = 'document_region' if self.doc_region_var.get() else 'document'
            p.doc_type_name = self.doc_type_var.get()
        else:
            p.scope = 'region'
        p.line_mode = self.line_mode_var.get()
        p.text_type = self.type_var.get()
        p.use_phrases_in_region = self.use_phrases_var.get()

        iid = (f"doc|{dt_name}|{var}|{idx}" if dt_name
               else f"bank|{var}|{idx}")
        if self.tree.exists(iid):
            self.tree.item(iid, text=f"вариант {idx + 1} [{p.scope}]")

    def select_pattern(self, var: str, dt_name: str | None, idx: int):
        iid = (f"doc|{dt_name}|{var}|{idx}" if dt_name
               else f"bank|{var}|{idx}")
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.see(iid)

    def mark_start(self):
        p = self._current_pattern()
        if not p:
            return
        txt = simpledialog.askstring("START", "Фраза до значения:",
                                     parent=self.winfo_toplevel())
        if txt is not None:
            p.start_phrase = txt
            self._load_current_pattern()
            self.save_current(quiet=True)

    def mark_end(self):
        p = self._current_pattern()
        if not p:
            return
        txt = simpledialog.askstring("END", "Фраза после значения:",
                                     parent=self.winfo_toplevel())
        if txt is not None:
            p.end_phrase = txt
            self._load_current_pattern()
            self.save_current(quiet=True)

    def clear_regions(self):
        p = self._current_pattern()
        if not p:
            return
        p.regions = []
        self.region_hint.config(text="Областей: 0")
        self.save_current(quiet=True)

    def _current_pattern(self):
        if not self.state.current_pattern_owner:
            return None
        var, dt_name, idx = self.state.current_pattern_owner
        return self.state.resolve_pattern(var, dt_name, idx)

    def add_variable(self, doc_type_name: str | None):
        name = simpledialog.askstring("Новая переменная", "Имя переменной:",
                                      parent=self.winfo_toplevel())
        if not name:
            return
        if doc_type_name:
            dt = self.state.doc_library.get_by_name(doc_type_name)
            if not dt:
                return
            if name in dt.variables:
                messagebox.showerror("Ошибка", "Уже есть")
                return
            dt.variables[name] = [SearchPattern(text_type="Всё",
                                                line_mode="До конца строки",
                                                scope="document",
                                                doc_type_name=doc_type_name)]
            self.state.doc_library.save(dt)
        else:
            if name in self.state.current_bank.variables:
                messagebox.showerror("Ошибка", "Уже есть")
                return
            self.state.current_bank.variables[name] = [SearchPattern(
                text_type="Всё", line_mode="До конца строки", scope="whole")]
        self.rebuild_tree()

    def add_variable_for_doc(self):
        names = [dt.name for dt in self.state.get_doc_types_for_bank()]
        if not names:
            messagebox.showinfo("Нет документов",
                                "Сначала настройте типы документов во вкладке «2»")
            return
        win = tk.Toplevel(self)
        win.title("Переменная документа")
        ttk.Label(win, text="Документ:").pack(side='left', padx=4)
        v = tk.StringVar(value=names[0])
        ttk.Combobox(win, textvariable=v, values=names,
                     state='readonly').pack(side='left', padx=4)
        ttk.Button(win, text="OK",
                   command=lambda: (self.add_variable(v.get()), win.destroy())
                   ).pack(side='left', padx=4)

    def add_pattern(self):
        if not self.state.current_pattern_owner:
            return
        var, dt_name, idx = self.state.current_pattern_owner
        if dt_name:
            dt = self.state.doc_library.get_by_name(dt_name)
            if not dt:
                return
            dt.variables[var].append(SearchPattern(
                text_type="Всё", line_mode="До конца строки",
                scope="document", doc_type_name=dt_name))
            self.state.doc_library.save(dt)
        else:
            self.state.current_bank.variables[var].append(SearchPattern(
                text_type="Всё", line_mode="До конца строки", scope="whole"))
        self.rebuild_tree()

    def remove_selected(self):
        if not self.state.current_pattern_owner:
            return
        var, dt_name, idx = self.state.current_pattern_owner
        if dt_name:
            dt = self.state.doc_library.get_by_name(dt_name)
            if not dt:
                return
            pats = dt.variables[var]
            if len(pats) <= 1:
                messagebox.showwarning("Нельзя", "Последний вариант нельзя удалить")
                return
            del pats[idx]
            self.state.doc_library.save(dt)
        else:
            pats = self.state.current_bank.variables[var]
            if len(pats) <= 1:
                messagebox.showwarning("Нельзя", "Последний вариант нельзя удалить")
                return
            del pats[idx]
        self.state.current_pattern_owner = None
        self.rebuild_tree()

    def save_current(self, quiet=False):
        p = self._current_pattern()
        if p is not None:
            if p.scope in ('region', 'document_region') and not p.regions:
                messagebox.showerror("Пустой шаблон",
                                     "scope=region/document_region без областей не имеет смысла")
                return
            if (not p.start_phrase and not p.end_phrase
                    and p.scope == 'whole' and p.text_type == "Всё"):
                messagebox.showerror("Пустой шаблон",
                                     "Задайте START/END, регион или text_type")
                return

        var, dt_name, idx = self.state.current_pattern_owner or (None, None, None)
        if dt_name:
            dt = self.state.doc_library.get_by_name(dt_name)
            if dt:
                self.state.doc_library.save(dt)
        else:
            if self.state.current_bank.bank_name:
                self.state.bank_library.save(self.state.current_bank)
        if not quiet:
            messagebox.showinfo("Сохранено", "Шаблон записан на диск")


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

        ttk.Label(pat_row, text="Документ:").pack(side='left')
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
        r_copy = dict(r)
        r_copy['page'] = max(1, r_copy['page'] - doc_start + 1)
        p.regions.append(RegionSpec.from_dict(r_copy))
        p.scope = 'region'
        self._update_region_info()

    def _region_changed(self, idx, r):
        p = self._current_region_pattern()
        if p and 0 <= idx < len(p.regions):
            doc_start = self._get_doc_start_page(p.doc_type_name)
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

        found, detected_bank, detected_types, scanned, total = \
            self.state.parse_dossier(first)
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

    # ← НОВЫЙ МЕТОД: заполнение таблицы результатов
    def _fill_results_table(self, bank, doc_types, found):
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
        dt_name = group.replace("📄 ", "") if group.startswith("📄") else None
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
        messagebox.showinfo("Сохранено", "Шаблон банка и все документы записаны")

    def _refresh_pattern_selector(self):
        names = ['(весь банк)'] + [
            dt.name for dt in self.state.get_doc_types_for_bank()]
        self.tb_doc_combo['values'] = names
        if self.tb_doc_var.get() not in names:
            self.tb_doc_var.set(names[0])
        self._tb_on_doc_change()

    def _tb_on_doc_change(self):
        dt_name = self.tb_doc_var.get()
        if dt_name == '(весь банк)' or not dt_name:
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

        if dt_name == '(весь банк)' or not dt_name:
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
        owner_dt = None if dt_name == '(весь банк)' else dt_name
        self.state.current_pattern_owner = (self.tb_var_var.get(), owner_dt, idx)
        self._sync_canvas()
        self._update_ghost_regions()

    def _update_ghost_regions(self):
        dt_name = self.tb_doc_var.get()
        if not dt_name or dt_name == '(весь банк)':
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


class Tooltip:
    """Простейший tooltip на tkinter."""
    def __init__(self, widget, text):
        self.widget = widget
        self.text = text
        self.tip = None
        widget.bind('<Enter>', self._show, add='+')
        widget.bind('<Leave>', self._hide, add='+')

    def _show(self, _e=None):
        x = self.widget.winfo_rootx() + 20
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=self.text, background='#ffffe0',
                 relief='solid', borderwidth=1,
                 font=('', 9), padx=6, pady=2).pack()

    def _hide(self, _e=None):
        if self.tip:
            self.tip.destroy()
            self.tip = None