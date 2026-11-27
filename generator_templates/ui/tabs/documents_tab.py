

import os
from generator_templates.core.document_type import DocumentTypeTemplate
from generator_templates.ui.tabs.base import BaseTab
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from generator_templates.core.search_pattern import SearchPattern


class DocumentsTab(BaseTab):
    title = "2. Документы"
    order = 2

    def build(self):
        self._selected_doc: str | None = None
        self.check_vars: dict[str, tk.BooleanVar] = {}

        top = ttk.Frame(self)
        top.pack(fill='x', padx=8, pady=6)
        ttk.Label(top, text="Какие типы документов искать в досье этого банка:",
                  font=('', 10, 'bold')).pack(side='left')
        ttk.Button(top, text="➕ Новый тип", command=self.new_doc_type).pack(side='right')
        ttk.Button(top, text="✏ Редактировать", command=self.edit_selected).pack(side='right', padx=4)

        body = ttk.PanedWindow(self, orient='horizontal')
        body.pack(fill='both', expand=True, padx=8, pady=4)

        left = ttk.LabelFrame(body, text="Все типы документов (включить в банк)")
        body.add(left, weight=1)

        self.check_container = ttk.Frame(left)
        self.check_container.pack(fill='both', expand=True, padx=4, pady=4)
        self.rebuild_checkboxes()

        right = ttk.LabelFrame(body, text="Выбранный тип документа")
        body.add(right, weight=2)

        self.detail_name = ttk.Label(right, text="(выберите тип слева)",
                                     font=('', 11, 'bold'))
        self.detail_name.pack(anchor='w', padx=6, pady=4)

        ttk.Label(right, text="Маркер документа (якорная переменная):",
                  foreground='#555').pack(anchor='w', padx=6, pady=(6, 0))
        self.detail_anchor_lbl = ttk.Label(right, text="(не задан)",
                                           foreground='#b71c1c', wraplength=520,
                                           justify='left')
        self.detail_anchor_lbl.pack(anchor='w', padx=6, pady=2)

        mf = ttk.Frame(right)
        mf.pack(fill='x', padx=6, pady=4)
        ttk.Button(mf, text="📌 Назначить маркер…",
                   command=self.edit_anchor).pack(side='left')
        ttk.Button(mf, text="🗑 Удалить тип",
                   command=self.delete_doc_type).pack(side='left', padx=4)

        ttk.Label(right,
                  text="Маркер — это обычная переменная документа. Завести её можно\n"
                       "во вкладке «3. Переменные» (кнопка «➕ Переменная документа») или\n"
                       "кнопкой «📌 Назначить маркер…» здесь. Документ определяется\n"
                       "по фразе START этой переменной.",
                  foreground='#777', justify='left').pack(anchor='w', padx=6, pady=(8, 0))

        ttk.Label(right, text="Границы документа в досье (от маркера до…):",
                  foreground='#555').pack(anchor='w', padx=6, pady=(12, 2))
        span_frame = ttk.Frame(right)
        span_frame.pack(fill='x', padx=6, pady=2)

        self.page_span_var = tk.StringVar(value='until_next')
        for val, label in [
            ('until_next', 'до следующего маркера любого типа'),
            ('end_of_page', 'до конца текущей страницы'),
            ('page_count', 'фиксированное число страниц'),
        ]:
            ttk.Radiobutton(span_frame, text=label, value=val,
                            variable=self.page_span_var,
                            command=self._on_page_span_change
                            ).pack(anchor='w', pady=1)

        cnt_row = ttk.Frame(span_frame)
        cnt_row.pack(fill='x', padx=(20, 0), pady=(4, 0))
        self.page_span_count_lbl = ttk.Label(
            cnt_row, text="Страниц (включая текущую):")
        self.page_span_count_var = tk.StringVar(value='1')
        self.page_span_count_spin = ttk.Spinbox(
            cnt_row, from_=1, to=999, width=6,
            textvariable=self.page_span_count_var,
            command=self._on_page_span_change)
        self.page_span_count_spin.bind('<Return>',
                                       lambda e: self._on_page_span_change())
        self.page_span_count_spin.bind('<FocusOut>',
                                       lambda e: self._on_page_span_change())

        ttk.Label(right, text="Переменные этого документа "
                              "(настраиваются во вкладке «3. Переменные»):",
                  foreground='#555').pack(anchor='w', padx=6, pady=(12, 2))
        self.detail_vars = tk.Listbox(right, height=6)
        self.detail_vars.pack(fill='both', expand=True, padx=6, pady=4)

    def rebuild_checkboxes(self):
        if not hasattr(self, '_selected_doc'):
            self._selected_doc = None
        for w in self.check_container.winfo_children():
            w.destroy()
        self.check_vars.clear()
        for dt in self.state.doc_library.templates:
            var = tk.BooleanVar(value=(dt.name in self.state.current_bank.doc_type_names))
            cb = ttk.Checkbutton(
                self.check_container, text=dt.name, variable=var,
                command=lambda n=dt.name: self._on_doc_check(n))
            cb.pack(anchor='w', pady=1)
            self.check_vars[dt.name] = var

        if self._selected_doc:
            dt = self.state.doc_library.get_by_name(self._selected_doc)
            if dt:
                self._show_detail(dt)

    def _on_doc_check(self, name: str):
        self.select_doc(name)
        self.toggle_doc(name)

    def toggle_doc(self, name: str):
        enabled = self.check_vars[name].get()
        names = set(self.state.current_bank.doc_type_names)
        if enabled:
            names.add(name)
        else:
            names.discard(name)
        self.state.current_bank.doc_type_names = [
            dt.name for dt in self.state.doc_library.templates if dt.name in names
        ]
        self.app.on_bank_changed()

    def new_doc_type(self):
        name = simpledialog.askstring("Новый тип документа",
                                      "Название (например «Паспорт РФ»):",
                                      parent=self.winfo_toplevel())
        if not name:
            return
        if self.state.doc_library.get_by_name(name):
            messagebox.showerror("Ошибка", f"Тип '{name}' уже есть")
            return
        dt = DocumentTypeTemplate(name=name)
        self.state.doc_library.save(dt)
        self.state.current_bank.doc_type_names.append(name)
        self.rebuild_checkboxes()
        self.select_doc(name)
        self.app.on_bank_changed()
        if messagebox.askyesno("Маркер документа",
                               "Тип создан. Задать маркерную переменную сейчас?\n"
                               "(фраза, по которой документ будет находиться в досье)"):
            self._create_anchor_variable(dt)

    def select_doc(self, name: str):
        self._selected_doc = name
        dt = self.state.doc_library.get_by_name(name)
        if dt:
            self._show_detail(dt)

    def edit_selected(self):
        if not self._selected_doc:
            messagebox.showinfo("Не выбрано", "Выберите тип документа слева")
            return
        dt = self.state.doc_library.get_by_name(self._selected_doc)
        if not dt:
            return

        if dt.name not in self.state.current_bank.doc_type_names:
            if not messagebox.askyesno(
                    "Тип не включён в банк",
                    f"«{dt.name}» не входит в состав банка.\n"
                    f"Включить его и перейти к переменным?"):
                return
            self.state.current_bank.doc_type_names.append(dt.name)
            self.check_vars[dt.name].set(True)
            self.app.on_bank_changed()

        self.state.current_doc = dt
        self.app.goto_tab(3)

        if not dt.variables:
            messagebox.showinfo(
                "Нет переменных",
                f"У типа «{dt.name}» пока нет переменных.\n"
                f"Создайте их кнопкой «➕ Переменная документа».")
            return

        vars_tab = self.app.tabs.get('VariablesTab')
        if vars_tab:
            first_var = next(iter(dt.variables))
            vars_tab.select_pattern(first_var, dt.name, 0)

    def edit_anchor(self):
        """Назначить/сменить маркер документа — выбором обычной переменной."""
        if not self._selected_doc:
            messagebox.showinfo("Не выбрано", "Сначала выберите тип документа слева")
            return
        dt = self.state.doc_library.get_by_name(self._selected_doc)
        if not dt:
            return

        if not dt.variables:
            if messagebox.askyesno(
                    "Нет переменных",
                    "У документа нет переменных.\n"
                    "Создать маркерную переменную сейчас?"):
                self._create_anchor_variable(dt)
            return

        win = tk.Toplevel(self)
        win.title(f"Маркер «{dt.name}»")
        win.transient(self.winfo_toplevel())
        win.resizable(False, False)

        ttk.Label(win, text="Переменная-маркер:").grid(
            row=0, column=0, sticky='w', padx=8, pady=(10, 4))
        names = list(dt.variables.keys())
        cur = dt.anchor_variable if dt.anchor_variable in names else names[0]
        var_sel = tk.StringVar(value=cur)
        combo = ttk.Combobox(win, textvariable=var_sel, values=names,
                             state='readonly', width=42)
        combo.grid(row=0, column=1, sticky='ew', padx=8, pady=(10, 4))

        hint = ttk.Label(win, text="", foreground='#1565c0',
                         wraplength=480, justify='left')
        hint.grid(row=1, column=0, columnspan=2, sticky='w', padx=8, pady=4)

        def refresh_hint(*_):
            v = var_sel.get()
            phrases = [p.start_phrase for p in dt.variables.get(v, [])
                       if p.start_phrase]
            if phrases:
                hint.config(
                    text="Фраза START: " + "; ".join(f"'{p}'" for p in phrases[:3]),
                    foreground='#1565c0')
            else:
                hint.config(text="⚠ У переменной нет фразы START — задайте её "
                                 "во вкладке «3. Переменные»",
                            foreground='#b71c1c')
        var_sel.trace_add('write', refresh_hint)
        refresh_hint()

        btns = ttk.Frame(win)
        btns.grid(row=2, column=0, columnspan=2, sticky='e', padx=8, pady=10)

        def set_anchor():
            v = var_sel.get()
            if not any(p.start_phrase for p in dt.variables.get(v, [])):
                messagebox.showerror(
                    "Нет фразы START",
                    "У переменной нет фразы START.\n"
                    "Задайте её во вкладке «3. Переменные».",
                    parent=win)
                return
            dt.anchor_variable = v
            self.state.doc_library.save(dt)
            win.destroy()
            self._show_detail(dt)

        def add_var():
            self._create_anchor_variable(dt, parent=win)
            combo.config(values=list(dt.variables.keys()))
            refresh_hint()

        def clear_anchor():
            dt.anchor_variable = ""
            self.state.doc_library.save(dt)
            win.destroy()
            self._show_detail(dt)

        ttk.Button(btns, text="📌 Сделать маркером",
                   command=set_anchor).pack(side='left')
        ttk.Button(btns, text="➕ Новая переменная…",
                   command=add_var).pack(side='left', padx=4)
        ttk.Button(btns, text="Снять маркер",
                   command=clear_anchor).pack(side='left')
        ttk.Button(btns, text="Отмена",
                   command=win.destroy).pack(side='left', padx=4)

    def _create_anchor_variable(self, dt, parent=None):
        """Заводит обычную переменную документа и сразу делает её маркером."""
        top = parent or self
        name = simpledialog.askstring(
            "Новая переменная-маркер",
            "Имя переменной (например «Маркер паспорта»):",
            parent=top.winfo_toplevel())
        if not name:
            return
        name = name.strip()
        if not name:
            return
        if name in dt.variables:
            messagebox.showerror("Ошибка", "Такая переменная уже есть")
            return
        phrase = simpledialog.askstring(
            "Фраза маркера",
            "Фраза START, по которой документ определяется в досье:",
            parent=top.winfo_toplevel())
        if not phrase:
            return

        dt.variables[name] = [SearchPattern(
            start_phrase=phrase.strip(),
            include_start=True, include_end=False,
            text_type="Всё", line_mode="До конца строки",
            scope="document", doc_type_name=dt.name)]
        dt.anchor_variable = name
        self.state.doc_library.save(dt)
        self._show_detail(dt)

    def delete_doc_type(self):
        if not self._selected_doc:
            return
        if not messagebox.askyesno("Удалить", f"Удалить тип '{self._selected_doc}' из библиотеки?"):
            return
        name = self._selected_doc
        self.state.doc_library.templates = [
            t for t in self.state.doc_library.templates if t.name != name
        ]
        safe = name.replace('/', '_')
        path = os.path.join(self.state.doc_library.folder, f"{safe}.json")
        if os.path.exists(path):
            os.remove(path)
        if name in self.state.current_bank.doc_type_names:
            self.state.current_bank.doc_type_names.remove(name)
        self._selected_doc = None
        self.rebuild_checkboxes()
        self.detail_name.config(text="(выберите тип слева)")
        self.detail_anchor_lbl.config(text="(не задан)", foreground='#b71c1c')
        self.detail_vars.delete(0, 'end')
        self.app.on_bank_changed()

    def on_show(self):
        self.rebuild_checkboxes()

    def _show_detail(self, dt):
        self.detail_name.config(text=dt.name)
        self._refresh_anchor_info(dt)
        self.detail_vars.delete(0, 'end')
        for v, pats in dt.variables.items():
            mark = "   📌 маркер" if v == dt.anchor_variable else ""
            self.detail_vars.insert('end', f"{v}: {len(pats)} вариант(ов){mark}")

        self.page_span_var.set(getattr(dt, 'page_span_mode', 'until_next'))
        self.page_span_count_var.set(str(getattr(dt, 'page_span_count', 1)))
        self._update_span_visibility()

    def _refresh_anchor_info(self, dt):
        if dt.anchor_variable and dt.anchor_variable in dt.variables:
            phrases = dt.anchor_phrases
            if phrases:
                self.detail_anchor_lbl.config(
                    text=f"📌 «{dt.anchor_variable}» — фразы: "
                         + "; ".join(f"'{p}'" for p in phrases[:3]),
                    foreground='#1565c0')
            else:
                self.detail_anchor_lbl.config(
                    text=f"⚠ «{dt.anchor_variable}» без фразы START — "
                         f"задайте её во вкладке «3. Переменные»",
                    foreground='#b71c1c')
        elif dt.anchor_variable:
            self.detail_anchor_lbl.config(
                text=f"⚠ Маркер «{dt.anchor_variable}» удалён — назначьте другой",
                foreground='#b71c1c')
        else:
            self.detail_anchor_lbl.config(
                text="⚠ Маркер не задан — документ не будет определяться в досье",
                foreground='#b71c1c')

    def _on_page_span_change(self):
        if not self._selected_doc:
            return
        dt = self.state.doc_library.get_by_name(self._selected_doc)
        if not dt:
            return
        dt.page_span_mode = self.page_span_var.get()
        try:
            n = int(self.page_span_count_var.get())
            dt.page_span_count = max(1, n)
        except ValueError:
            dt.page_span_count = 1
            self.page_span_count_var.set("1")
        self.state.doc_library.save(dt)
        self._update_span_visibility()

    def _update_span_visibility(self):
        if self.page_span_var.get() == 'page_count':
            if not self.page_span_count_lbl.winfo_manager():
                self.page_span_count_lbl.pack(side='left')
            if not self.page_span_count_spin.winfo_manager():
                self.page_span_count_spin.pack(side='left', padx=4)
        else:
            if self.page_span_count_lbl.winfo_manager():
                self.page_span_count_lbl.pack_forget()
            if self.page_span_count_spin.winfo_manager():
                self.page_span_count_spin.pack_forget()