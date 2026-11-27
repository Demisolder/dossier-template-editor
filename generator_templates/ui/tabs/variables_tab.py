# ui/tabs/variables_tab.py

"""Вкладка «3. Переменные»: список переменных банка, документов и свободных (глобальных),
редактор SearchPattern (START/END, режим, тип, области, галочка фраз в регионе)."""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from generator_templates.core.global_variables import GLOBAL_DOC_TYPE
from generator_templates.core.search_pattern import SearchPattern
from generator_templates.ui.tabs.base import BaseTab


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
        ttk.Button(top, text="➕ Глобальная",
                   command=self.add_global_variable).pack(side='left', padx=4)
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
                                            "global — в любом досье (вне банка)",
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
        # ← редактируемое поле: можно вводить/удалять/копировать/вставлять
        self.start_entry = ttk.Entry(f1)
        self.start_entry.pack(side='left', fill='x', expand=True, padx=2)
        self.start_entry.bind('<KeyRelease>',
                              lambda e: self._on_phrase_edit('start'))

        f2 = ttk.Frame(parent)
        f2.pack(fill='x', padx=6, pady=2)
        ttk.Label(f2, text="END:", width=10).pack(side='left')
        self.end_entry = ttk.Entry(f2)
        self.end_entry.pack(side='left', fill='x', expand=True, padx=2)
        self.end_entry.bind('<KeyRelease>',
                            lambda e: self._on_phrase_edit('end'))

        f3 = ttk.Frame(parent)
        f3.pack(fill='x', padx=6, pady=2)
        ttk.Label(f3, text="Режим:", width=10).pack(side='left')
        self.line_mode_var = tk.StringVar()
        ttk.Combobox(f3, textvariable=self.line_mode_var, state='readonly',
                     values=["Между фразами", "До конца строки",
                             "До конца абзаца", "Следующая строка",
                             "Вся текущая строка"]).pack(side='left', padx=2)
        ttk.Label(f3, text="Тип:").pack(side='left', padx=(12, 2))

        f4 = ttk.Frame(parent)
        f4.pack(fill='x', padx=6, pady=2)
        ttk.Label(f4, text="Внутри:", width=10).pack(side='left')
        self.parent_var = tk.StringVar()
        self.parent_combo = ttk.Combobox(f4, textvariable=self.parent_var,
                                         state='readonly', width=30)
        self.parent_combo.pack(side='left', padx=2)
        self.parent_combo.bind('<<ComboboxSelected>>', lambda e: self.on_field_change())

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
        # свободные (глобальные) переменные
        glob_node = self.tree.insert('', 'end',
                                     text="🌐 Глобальные (вне банка)",
                                     open=True)
        if not self.state.global_variables:
            self.tree.insert(glob_node, 'end', text="(нет переменных)")
        for var, pats in self.state.global_variables.items():
            var_node = self.tree.insert(glob_node, 'end', text=f"▸ {var}", open=True)
            for i, p in enumerate(pats):
                self.tree.insert(var_node, 'end',
                                 text=f"вариант {i + 1} [{p.scope}]",
                                 iid=f"global|{var}|{i}")
        # банк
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
            dt_name = GLOBAL_DOC_TYPE if owner == 'global' else None
            self.state.current_pattern_owner = (var, dt_name, int(idx))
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
            if scope == 'global':
                self.scope_var.set("global — в любом досье (вне банка)")
                self.doc_region_var.set(False)
            elif scope == 'whole':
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

            names = [""]
            owner = self.state.current_pattern_owner
            if owner:
                var, dt_name, idx = owner
                if dt_name == GLOBAL_DOC_TYPE:
                    names += [v for v in self.state.global_variables if v != var]
                elif dt_name:
                    dt = self.state.doc_library.get_by_name(dt_name)
                    if dt:
                        names += [v for v in dt.variables if v != var]
                else:
                    names += [v for v in self.state.current_bank.variables if v != var]
            self.parent_combo['values'] = names
            self.parent_var.set(getattr(p, 'parent_variable', None) or "")
            # names = [dt.name for dt in self.state.get_doc_types_for_bank()]
            self.doc_type_combo['values'] = names
            self.doc_type_var.set(p.doc_type_name or (names[0] if names else ""))
            self._update_scope_visibility()

            self.start_entry.delete(0, 'end')
            self.start_entry.insert(0, p.start_phrase)

            self.end_entry.delete(0, 'end')
            self.end_entry.insert(0, p.end_phrase)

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

    def _on_phrase_edit(self, which: str):
        """Запись START/END из редактируемых полей в паттерн."""
        if self._loading:
            return
        p = self._current_pattern()
        if not p:
            return
        if which == 'start':
            p.start_phrase = self.start_entry.get()
        else:
            p.end_phrase = self.end_entry.get()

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
        if val.startswith('global'):
            p.scope = 'global'
            p.doc_type_name = ""
        elif val.startswith('whole'):
            p.scope = 'whole'
        elif val.startswith('document'):
            p.scope = 'document_region' if self.doc_region_var.get() else 'document'
            p.doc_type_name = self.doc_type_var.get()
        else:
            p.scope = 'region'
        p.line_mode = self.line_mode_var.get()
        p.text_type = self.type_var.get()
        p.use_phrases_in_region = self.use_phrases_var.get()

        if dt_name == GLOBAL_DOC_TYPE:
            iid = f"global|{var}|{idx}"
        elif dt_name:
            iid = f"doc|{dt_name}|{var}|{idx}"
        else:
            iid = f"bank|{var}|{idx}"
        if self.tree.exists(iid):
            self.tree.item(iid, text=f"вариант {idx + 1} [{p.scope}]")

        parent = self.parent_var.get().strip() or None
        p.parent_variable = parent

    def select_pattern(self, var: str, dt_name: str | None, idx: int):
        if dt_name == GLOBAL_DOC_TYPE:
            iid = f"global|{var}|{idx}"
        elif dt_name:
            iid = f"doc|{dt_name}|{var}|{idx}"
        else:
            iid = f"bank|{var}|{idx}"
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.see(iid)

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

    def add_global_variable(self):
        """Свободная переменная — ищется в любом досье, вне банка и документов."""
        name = simpledialog.askstring(
            "Глобальная переменная",
            "Имя переменной (ищется в любом досье, даже если банк не определился):",
            parent=self.winfo_toplevel())
        if not name:
            return
        name = name.strip()
        if not name:
            return
        if name in self.state.global_variables:
            messagebox.showerror("Ошибка", "Такая глобальная переменная уже есть")
            return
        self.state.global_variables[name] = [SearchPattern(
            text_type="Всё", line_mode="До конца строки",
            scope="global", doc_type_name="")]
        self.state.save_globals()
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
        if dt_name == GLOBAL_DOC_TYPE:
            self.state.global_variables[var].append(SearchPattern(
                text_type="Всё", line_mode="До конца строки",
                scope="global", doc_type_name=""))
            self.state.save_globals()
        elif dt_name:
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
        """Удаляет выбранный вариант; если вариант последний — удаляет переменную целиком."""
        if not self.state.current_pattern_owner:
            return
        var, dt_name, idx = self.state.current_pattern_owner

        if dt_name == GLOBAL_DOC_TYPE:
            pats = self.state.global_variables.get(var, [])
            if not pats:
                return
            if len(pats) <= 1:
                if not messagebox.askyesno(
                        "Удалить переменную",
                        f"«{var}» — последний вариант. Удалить переменную целиком?"):
                    return
                del self.state.global_variables[var]
            else:
                del pats[idx]
            self.state.save_globals()
        elif dt_name:
            dt = self.state.doc_library.get_by_name(dt_name)
            if not dt or var not in dt.variables:
                return
            pats = dt.variables[var]
            if len(pats) <= 1:
                if not messagebox.askyesno(
                        "Удалить переменную",
                        f"«{var}» — последний вариант. Удалить переменную целиком?"):
                    return
                del dt.variables[var]
            else:
                del pats[idx]
            self.state.doc_library.save(dt)
        else:
            pats = self.state.current_bank.variables.get(var, [])
            if not pats:
                return
            if len(pats) <= 1:
                if not messagebox.askyesno(
                        "Удалить переменную",
                        f"«{var}» — последний вариант. Удалить переменную целиком?"):
                    return
                del self.state.current_bank.variables[var]
            else:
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
                    and p.scope in ('whole', 'global') and p.text_type == "Всё"):
                messagebox.showerror("Пустой шаблон",
                                     "Задайте START/END, регион или text_type")
                return

        var, dt_name, idx = self.state.current_pattern_owner or (None, None, None)
        if dt_name == GLOBAL_DOC_TYPE:
            self.state.save_globals()
        elif dt_name:
            dt = self.state.doc_library.get_by_name(dt_name)
            if dt:
                self.state.doc_library.save(dt)
        else:
            if self.state.current_bank.bank_name:
                self.state.bank_library.save(self.state.current_bank)
        if not quiet:
            messagebox.showinfo("Сохранено", "Шаблон записан на диск")