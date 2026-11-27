# editor_tabs_build.py
import os
import csv
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog

from classBankTemplate import BankTemplate
from classDocumentType import DocumentTypeTemplate
from classDossierScanner import scan_root



class BaseTab(ttk.Frame):
    """Базовый класс вкладки."""
    title = "?"
    order = 99

    def __init__(self, parent, state, app):
        super().__init__(parent)
        self.state = state
        self.app = app
        self.build()

    def build(self):
        raise NotImplementedError

    def on_show(self):
        pass


class BankTab(BaseTab):
    title = "1. Банк"
    order = 1

    def build(self):
        top = ttk.Frame(self)
        top.pack(fill='x', padx=8, pady=6)

        ttk.Label(top, text="Банк:").pack(side='left')
        self.bank_var = tk.StringVar()
        self.bank_combo = ttk.Combobox(top, textvariable=self.bank_var, width=30)
        self.bank_combo.pack(side='left', padx=4)
        self.bank_combo['values'] = [t.bank_name for t in self.state.bank_library.templates]
        self.bank_combo.bind('<<ComboboxSelected>>', lambda e: self.on_select_bank())

        ttk.Button(top, text="➕ Новый", command=self.new_bank).pack(side='left', padx=2)
        ttk.Button(top, text="🗑", width=3, command=self.delete_bank).pack(side='left')

        ttk.Label(top, text="  |  Папка с досье:").pack(side='left', padx=(20, 2))
        ttk.Button(top, text="📂 Открыть",
                   command=self.open_folder).pack(side='left')
        self.folder_lbl = ttk.Label(top, text="(не выбрана)", foreground='gray')
        self.folder_lbl.pack(side='left', padx=6)

        body = ttk.PanedWindow(self, orient='horizontal')
        body.pack(fill='both', expand=True, padx=8, pady=4)

        left = ttk.LabelFrame(body, text="Маркеры банка")
        body.add(left, weight=1)

        ttk.Label(left, text="Фразы для определения банка:",
                  foreground='#555').pack(anchor='w', padx=4, pady=2)

        self.markers_list = tk.Listbox(left, height=10)
        self.markers_list.pack(fill='x', padx=4, pady=2)

        bf = ttk.Frame(left)
        bf.pack(fill='x', padx=4, pady=4)
        ttk.Button(bf, text="➕ Добавить вручную",
                   command=self.add_marker_manual).pack(side='left')
        ttk.Button(bf, text="🗑 Удалить",
                   command=self.remove_marker).pack(side='left', padx=2)

        ttk.Label(left, text="Или выделите фразу в тексте\nи нажмите «📌 Из выделения».",
                  foreground='#777').pack(anchor='w', padx=4, pady=(10, 2))
        ttk.Button(left, text="📌 Из выделения в предпросмотре",
                   command=self.add_marker_from_text).pack(anchor='w', padx=4, pady=4)

        right = ttk.LabelFrame(body, text="Досье (для выделения фраз)")
        body.add(right, weight=3)

        doss_frame = ttk.Frame(right)
        doss_frame.pack(fill='x', padx=4, pady=2)
        ttk.Label(doss_frame, text="Досье:").pack(side='left')
        self.dossier_var = tk.StringVar()
        self.dossier_combo = ttk.Combobox(doss_frame, textvariable=self.dossier_var,
                                          state='readonly', width=50)
        self.dossier_combo.pack(side='left', padx=4)
        self.dossier_combo.bind('<<ComboboxSelected>>', lambda e: self.on_dossier_change())

        text_frame = ttk.Frame(right)
        text_frame.pack(fill='both', expand=True, padx=4, pady=4)
        vsb = ttk.Scrollbar(text_frame, orient='vertical')
        vsb.pack(side='right', fill='y')
        self.preview_text = tk.Text(text_frame, wrap='none', font=('Consolas', 10),
                                    yscrollcommand=vsb.set)
        self.preview_text.pack(side='left', fill='both', expand=True)
        vsb.config(command=self.preview_text.yview)

    def new_bank(self):
        name = simpledialog.askstring("Новый банк", "Название банка:",
                                      parent=self.winfo_toplevel())
        if not name:
            return
        if self.state.bank_library.get_by_name(name):
            messagebox.showerror("Ошибка", f"Банк '{name}' уже есть")
            return
        self.state.current_bank = BankTemplate(bank_name=name)
        self._refresh_all()
        self.app.on_bank_changed()

    def delete_bank(self):
        name = self.bank_var.get()
        if not name or not messagebox.askyesno("Удалить", f"Удалить шаблон банка '{name}'?"):
            return
        safe = name.replace('/', '_').replace('\\', '_')
        path = os.path.join(self.state.bank_library.folder, f"{safe}.json")
        if os.path.exists(path):
            os.remove(path)
        self.state.bank_library.load_all()
        self.state.current_bank = BankTemplate()
        self._refresh_all()
        self.app.on_bank_changed()

    def on_select_bank(self):
        tpl = self.state.bank_library.get_by_name(self.bank_var.get())
        if tpl:
            self.state.current_bank = tpl
        self._refresh_all()
        self.app.on_bank_changed()

    def open_folder(self):
        folder = filedialog.askdirectory(title="Папка с досье")
        if not folder:
            return
        self.state.dossiers = scan_root(folder)
        self.folder_lbl.config(text=folder, foreground='black')
        names = [f"{d.dossier_id} ({len(d.files)} файл.)" for d in self.state.dossiers]
        self.dossier_combo['values'] = names
        if names:
            self.dossier_combo.current(0)
            self.on_dossier_change()

    def on_dossier_change(self):
        i = self.dossier_combo.current()
        if i < 0 or i >= len(self.state.dossiers):
            return
        d = self.state.dossiers[i]
        self.state.current_dossier = d
        if not d.files:
            return
        first = d.files[0]
        self.state.current_file = first
        # ← исправлено: OCR только первой страницы (было — всех страниц)
        try:
            page = self.state.get_page(first, 1)
            text = page.text if page else ""
        except Exception as e:
            text = f"Ошибка: {e}"
        self.preview_text.delete('1.0', 'end')
        self.preview_text.insert('1.0', text)

        self.state._page_cache.clear()
        self.state.img_cache.clear()

    def add_marker_manual(self):
        m = simpledialog.askstring("Маркер", "Фраза для определения банка:",
                                   parent=self.winfo_toplevel())
        if m and m not in self.state.current_bank.bank_markers:
            self.state.current_bank.bank_markers.append(m)
            self._refresh_markers()

    def add_marker_from_text(self):
        try:
            sel = self.preview_text.get('sel.first', 'sel.last').strip()
        except tk.TclError:
            sel = ''
        if not sel:
            messagebox.showinfo("Нет выделения", "Выделите фразу в тексте справа")
            return
        sel = ' '.join(sel.split())
        if sel not in self.state.current_bank.bank_markers:
            self.state.current_bank.bank_markers.append(sel)
            self._refresh_markers()

    def remove_marker(self):
        i = self.markers_list.curselection()
        if not i:
            return
        del self.state.current_bank.bank_markers[i[0]]
        self._refresh_markers()

    def _refresh_markers(self):
        self.markers_list.delete(0, 'end')
        for m in self.state.current_bank.bank_markers:
            self.markers_list.insert('end', m)

    def _refresh_all(self):
        self.bank_var.set(self.state.current_bank.bank_name or "")
        self.bank_combo['values'] = [t.bank_name for t in self.state.bank_library.templates]
        self._refresh_markers()

    def on_show(self):
        self._refresh_all()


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
        from classSearchPattern import SearchPattern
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


class BatchTab(BaseTab):
    title = "5. Прогон"
    order = 5

    def build(self):
        top = ttk.Frame(self)
        top.pack(fill='x', padx=8, pady=8)

        ttk.Label(top, text="Пакетная обработка всех досье из папки",
                  font=('', 11, 'bold')).pack(anchor='w')
        ttk.Label(top, text="Шаблоны банков применяются по маркерам. "
                            "CSV содержит: dossier | bank | files | переменные…",
                  foreground='#666').pack(anchor='w', pady=(2, 8))

        # ─── НОВОЕ: режим определения банка ───
        bank_frame = ttk.LabelFrame(top, text="Банк для прогона")
        bank_frame.pack(fill='x', pady=(0, 8))

        self.auto_bank_var = tk.BooleanVar(value=True)

        ttk.Radiobutton(
            bank_frame, text="Автоопределение по маркерам (как раньше)",
            variable=self.auto_bank_var, value=True,
            command=self._on_bank_mode_change
        ).pack(anchor='w', padx=6, pady=2)

        manual_row = ttk.Frame(bank_frame)
        manual_row.pack(fill='x', padx=6, pady=(2, 6))
        ttk.Radiobutton(
            manual_row, text="Использовать шаблон:",
            variable=self.auto_bank_var, value=False,
            command=self._on_bank_mode_change
        ).pack(side='left')

        self.batch_bank_var = tk.StringVar()
        self.batch_bank_combo = ttk.Combobox(
            manual_row, textvariable=self.batch_bank_var,
            state='disabled', width=32)
        self.batch_bank_combo.pack(side='left', padx=6)

        self.dossiers_count = ttk.Label(top, text="Досье загружено: 0")
        self.dossiers_count.pack(anchor='w')

        bf = ttk.Frame(top)
        bf.pack(fill='x', pady=8)
        ttk.Button(bf, text="📊 Запустить прогон",
                   command=self.run_batch).pack(side='left')

        self.log = tk.Text(self, height=15, font=('Consolas', 9))
        self.log.pack(fill='both', expand=True, padx=8, pady=8)

    def on_show(self):
        self.dossiers_count.config(
            text=f"Досье загружено: {len(self.state.dossiers)}")
        # обновляем список банков (могли добавить/удалить во вкладке «1. Банк»)
        names = [b.bank_name for b in self.state.bank_library.templates]
        self.batch_bank_combo['values'] = names
        if names and self.batch_bank_var.get() not in names:
            self.batch_bank_var.set(names[0])
        self._on_bank_mode_change()

    def _on_bank_mode_change(self):
        """Включает/выключает выпадающий список банков по радиокнопке."""
        state = 'disabled' if self.auto_bank_var.get() else 'readonly'
        self.batch_bank_combo.configure(state=state)

    def run_batch(self):
        if not self.state.dossiers:
            messagebox.showinfo("Нет досье", "Сначала откройте папку во вкладке «1. Банк»")
            return
        out_path = filedialog.asksaveasfilename(
            defaultextension='.csv', filetypes=[('CSV', '*.csv')], initialfile='batch_results.csv')
        if not out_path:
            return

        forced_bank = None
        if not self.auto_bank_var.get():
            bank_name = self.batch_bank_var.get().strip()
            forced_bank = self.state.bank_library.get_by_name(bank_name)
            if forced_bank is None:
                messagebox.showerror("Банк не выбран", "Выберите банк из списка или включите автоопределение")
                return

        all_vars = set()
        banks_for_vars = [forced_bank] if forced_bank else self.state.bank_library.templates
        for bank in banks_for_vars:
            all_vars.update(bank.variables.keys())
            for dt_name in bank.doc_type_names:
                dt = self.state.doc_library.get_by_name(dt_name)
                if dt:
                    all_vars.update(dt.variables.keys())
        var_list = sorted(all_vars)

        rows = []
        bank_stats = {}
        self.log.delete('1.0', 'end')
        self.log.insert('end', f"Обработка {len(self.state.dossiers)} досье...\n")

        for d in self.state.dossiers:
            if not d.files:
                continue
            first = d.files[0]

            # Единый движок
            found, detected_bank, detected_types, scanned, total = self.state.parse_dossier(first, forced_bank)

            # Запись в CSV
            row = {'dossier': d.dossier_id, 'bank': detected_bank.bank_name if detected_bank else '',
                   'files': len(d.files)}
            for var in var_list:
                row[var] = ''

            if detected_bank:
                bank_stats[detected_bank.bank_name] = bank_stats.get(detected_bank.bank_name, 0) + 1

                # Берем первый найденный вариант для каждой переменной
                for var, pats in detected_bank.variables.items():
                    for i in range(len(pats)):
                        entry = found.get((var, None, i))
                        if entry:
                            row[var] = entry[1].get('value', '')
                            break
                for dt in (detected_types or []):
                    for var, pats in dt.variables.items():
                        if row.get(var): continue
                        for i in range(len(pats)):
                            entry = found.get((var, dt.name, i))
                            if entry:
                                row[var] = entry[1].get('value', '')
                                break

            rows.append(row)
            self.state.clear_page_cache_for(first)

            bank_label = detected_bank.bank_name if detected_bank else "банк не определён"
            self.log.insert('end', f"  {d.dossier_id}: {bank_label} ({scanned}/{total} стр.)\n")
            self.log.update_idletasks()

        try:
            with open(out_path, 'w', encoding='utf-8-sig', newline='') as f:
                w = csv.DictWriter(f, fieldnames=['dossier', 'bank', 'files'] + var_list, delimiter=';')
                w.writeheader()
                w.writerows(rows)
            self.log.insert('end', f"\nГотово: {out_path}\n")
            self.log.insert('end', "\nРаспознанные банки:\n")
            for b, n in sorted(bank_stats.items()):
                self.log.insert('end', f"  {b}: {n}\n")
        except Exception as e:
            messagebox.showerror("Ошибка записи", f"Не удалось сохранить CSV:\n{e}")