# ui/tabs/paths_tab.py
import os
import re
import tkinter as tk
from tkinter import ttk, filedialog, simpledialog, messagebox
from pathlib import Path

from generator_templates.ui.tabs.base import BaseTab
from generator_templates.scanning.dossier_scanner import scan_root
from generator_templates.scanning.path_parser import parse_path, contract_in_text
from generator_templates.ui.widgets import PathBreakdown


# ─────────────────────────────────────────────────────────────
#  Диалог создания/редактирования правила contract_id
# ─────────────────────────────────────────────────────────────
class RuleDialog(tk.Toplevel):
    def __init__(self, master, initial=None, on_ok=None):
        super().__init__(master)
        self.title("Правило contract_id")
        self.transient(master.winfo_toplevel())
        self.grab_set()
        self.resizable(False, False)
        self.on_ok = on_ok

        initial = initial or {}
        frm = ttk.Frame(self, padding=10)
        frm.pack(fill='both', expand=True)

        ttk.Label(frm, text="source:").grid(row=0, column=0, sticky='w', pady=2)
        self.source_var = tk.StringVar(value=initial.get("source", "filename"))
        ttk.Combobox(frm, textvariable=self.source_var,
                     values=["folder", "filename"],
                     state='readonly', width=15).grid(row=0, column=1, sticky='we', pady=2)

        ttk.Label(frm, text="pattern (regex):").grid(row=1, column=0, sticky='w', pady=2)
        self.pattern_var = tk.StringVar(value=initial.get("pattern", ""))
        ttk.Entry(frm, textvariable=self.pattern_var, width=44).grid(
            row=1, column=1, sticky='we', pady=2)

        ttk.Label(frm, text="group:").grid(row=2, column=0, sticky='w', pady=2)
        self.group_var = tk.IntVar(value=int(initial.get("group", 1)))
        ttk.Spinbox(frm, from_=0, to=10,
                    textvariable=self.group_var, width=5).grid(
            row=2, column=1, sticky='w', pady=2)

        hint = ttk.Label(frm, foreground='#777',
                          text="folder — имя папки (от глубокой к корню)\n"
                               "filename — имя файла\n"
                               "group — номер группы regex (0 = весь матч)")
        hint.grid(row=3, column=0, columnspan=2, sticky='w', pady=(6, 4))

        bf = ttk.Frame(frm)
        bf.grid(row=4, column=0, columnspan=2, pady=(6, 0))
        ttk.Button(bf, text="OK", command=self._ok).pack(side='left', padx=2)
        ttk.Button(bf, text="Отмена", command=self.destroy).pack(side='left', padx=2)

        self.bind('<Return>', lambda e: self._ok())
        self.bind('<Escape>', lambda e: self.destroy())

    def _ok(self):
        pattern = self.pattern_var.get().strip()
        if not pattern:
            messagebox.showerror("Ошибка", "Пустой pattern", parent=self)
            return
        try:
            re.compile(pattern)
        except re.error as e:
            messagebox.showerror("Ошибка", f"Невалидный regex:\n{e}", parent=self)
            return
        rule = {
            "source": self.source_var.get(),
            "pattern": pattern,
            "group": int(self.group_var.get()),
        }
        if self.on_ok:
            self.on_ok(rule)
        self.destroy()


# ─────────────────────────────────────────────────────────────
#  Вкладка «0. Пути»
# ─────────────────────────────────────────────────────────────
class PathsTab(BaseTab):
    title = "0. Пути"
    order = 0

    def build(self):
        self._tree_data = {}      # item_id → {file|contract|bank_only}
        self._last_file = None

        # ─── верхняя панель ───
        top = ttk.Frame(self)
        top.pack(fill='x', padx=8, pady=6)
        ttk.Label(top, text="Папка «Досье»:").pack(side='left')
        self.root_var = tk.StringVar(value="(не выбрана)")
        ttk.Label(top, textvariable=self.root_var).pack(side='left', padx=6)
        ttk.Button(top, text="📂 Открыть", command=self.pick_root).pack(side='left')
        ttk.Button(top, text="🔄 Просканировать",
                   command=self.rescan).pack(side='left', padx=4)

        # ─── тело ───
        body = ttk.PanedWindow(self, orient='horizontal')
        body.pack(fill='both', expand=True)

        left = ttk.LabelFrame(body, text="Дерево файлов (реальный скан)")
        body.add(left, weight=3)
        self.tree = ttk.Treeview(left, columns=('role',), show='tree headings')
        self.tree.heading('#0', text='путь')
        self.tree.heading('role', text='роль')
        self.tree.column('#0', width=380)
        self.tree.column('role', width=90)
        self.tree.pack(fill='both', expand=True)
        self.tree.tag_configure('bank',     foreground='#0a7a0a')
        self.tree.tag_configure('contract', foreground='#1550b0')
        self.tree.tag_configure('file',     foreground='#222222')
        self.tree.tag_configure('warning',  foreground='#b07000')
        self.tree.tag_configure('error',    foreground='#c00000')
        self.tree.bind('<<TreeviewSelect>>', self._on_tree_select)

        right = ttk.LabelFrame(body, text="Шаблон и разбор пути")
        body.add(right, weight=2)

        # ─── выбор банка ───
        row = ttk.Frame(right)
        row.pack(fill='x', padx=4, pady=4)
        ttk.Label(row, text="Банк:").pack(side='left')
        self.bank_var = tk.StringVar()
        self.bank_combo = ttk.Combobox(row, textvariable=self.bank_var,
                                        state='readonly', width=24)
        self.bank_combo.pack(side='left', padx=4)
        self.bank_combo.bind('<<ComboboxSelected>>',
                              lambda e: self._on_bank_selected())
        ttk.Button(row, text="➕", width=3,
                   command=self.new_bank).pack(side='left')

        # ─── aliases ───
        ttk.Label(right, text="Aliases (папки):").pack(anchor='w', padx=4)
        self.alias_list = tk.Listbox(right, height=4)
        self.alias_list.pack(fill='x', padx=4, pady=2)
        af = ttk.Frame(right)
        af.pack(fill='x', padx=4)
        ttk.Button(af, text="➕", width=3,
                   command=self.add_alias).pack(side='left')
        ttk.Button(af, text="🗑", width=3,
                   command=self.remove_alias).pack(side='left', padx=2)

        # ─── contract rules ───
        ttk.Label(right, text="Contract rules (сверху — приоритетнее):").pack(
            anchor='w', padx=4, pady=(10, 0))
        self.rules_tree = ttk.Treeview(
            right, columns=('source', 'pattern', 'group'),
            show='headings', height=6)
        for c, h, w in [('source', 'source', 80),
                         ('pattern', 'pattern', 240),
                         ('group', 'group', 50)]:
            self.rules_tree.heading(c, text=h)
            self.rules_tree.column(c, width=w, anchor='w')
        self.rules_tree.pack(fill='both', padx=4, pady=2)
        self.rules_tree.bind('<Double-1>', self.edit_rule)

        rf = ttk.Frame(right)
        rf.pack(fill='x', padx=4)
        ttk.Button(rf, text="➕ Правило",
                   command=self.add_rule).pack(side='left')
        ttk.Button(rf, text="🗑", width=3,
                   command=self.remove_rule).pack(side='left', padx=2)
        ttk.Button(rf, text="↑", width=3,
                   command=lambda: self.move_rule(-1)).pack(side='left')
        ttk.Button(rf, text="↓", width=3,
                   command=lambda: self.move_rule(1)).pack(side='left', padx=2)
        ttk.Label(rf, text="(двойной клик — редактировать)",
                  foreground='#777').pack(side='left', padx=6)

        # ─── проверка пути ───
        ttk.Label(right, text="Проверить путь:").pack(anchor='w', padx=4,
                                                       pady=(10, 0))
        self.test_var = tk.StringVar()
        e = ttk.Entry(right, textvariable=self.test_var)
        e.pack(fill='x', padx=4)
        e.bind('<Return>', lambda ev: self.test_path())

        tf = ttk.Frame(right)
        tf.pack(fill='x', padx=4, pady=4)
        ttk.Button(tf, text="Проверить путь",
                   command=self.test_path).pack(side='left')
        ttk.Button(tf, text="✓ Контракт в тексте",
                   command=self.check_in_text).pack(side='left', padx=4)

        self.breakdown = PathBreakdown(right, height=3, wrap='none',
                                        font=('Consolas', 10))
        self.breakdown.pack(fill='x', padx=4, pady=4)

        self.result_lbl = ttk.Label(right, foreground='#333',
                                     justify='left', wraplength=400)
        self.result_lbl.pack(fill='x', padx=4, pady=(0, 6))

    # ─────────────────────────────────────────────
    #  Жизненный цикл
    # ─────────────────────────────────────────────
    def on_show(self):
        self._refresh_bank_combo()

    def _refresh_bank_combo(self):
        names = [t.bank_name for t in self.state.bank_library.templates]
        self.bank_combo['values'] = names
        cur = self.state.current_bank.bank_name if self.state.current_bank else ""
        if cur and cur in names:
            self.bank_var.set(cur)
        elif names and self.bank_var.get() not in names:
            self.bank_var.set(names[0])
        elif not names:
            self.bank_var.set("")
        self._load_rules()

    def _current_tpl(self):
        name = self.bank_var.get()
        if not name:
            return None
        return self.state.bank_library.get_by_name(name)

    def _save(self, tpl):
        self.state.bank_library.save(tpl)

    def _on_bank_selected(self):
        tpl = self._current_tpl()
        if tpl:
            self.state.current_bank = tpl
        self._load_rules()

    # ─────────────────────────────────────────────
    #  Дерево
    # ─────────────────────────────────────────────
    def pick_root(self):
        folder = filedialog.askdirectory(title="Папка «Досье»")
        if folder:
            self.root_var.set(folder)
            self.rescan()

    def rescan(self):
        folder = self.root_var.get()
        if not folder or folder == "(не выбрана)":
            return

        # 1. Сканируем
        dossiers, errors = scan_root(folder, self.state.bank_library)

        # 2. САМОЕ ВАЖНОЕ: сохраняем досье в общее состояние!
        self.state.dossiers = dossiers

        # 3. Если есть досье, автоматически выбираем первое для вкладки "Тест"
        if dossiers and dossiers[0].files:
            self.state.current_dossier = dossiers[0]
            self.state.current_file = dossiers[0].files[0]

        self.tree.delete(*self.tree.get_children())
        self._tree_data.clear()

        dossiers, errors = scan_root(folder, self.state.bank_library)

        by_bank = {}
        for d in dossiers:
            by_bank.setdefault(d.bank_name or "???", []).append(d)

        for bank, ds in sorted(by_bank.items()):
            bank_node = self.tree.insert(
                '', 'end', text=f"📁 {bank}",
                values=('bank',), tags=('bank',))
            self._tree_data[bank_node] = {"bank_only": bank}
            for d in ds:
                cnode = self.tree.insert(
                    bank_node, 'end',
                    text=f"  {d.contract_id}  ({len(d.files)} файл.)",
                    values=('contract',), tags=('contract',))
                self._tree_data[cnode] = {"contract": d, "bank": bank}
                for f in d.files:
                    self.tree.insert(
                        cnode, 'end',
                        text=f"    {Path(f).name}",
                        values=('file',), tags=('file',))
                    # item id после insert
                    fid = self.tree.get_children(cnode)[-1]
                    self._tree_data[fid] = {"file": f, "bank": bank}

        err_node = self.tree.insert(
            '', 'end', text=f"⚠ Ошибки ({len(errors)})",
            values=('error',), tags=('error',))
        for e in errors:
            self.tree.insert(err_node, 'end',
                             text=f"{e['file']}  [{e['reason']}]",
                             values=(e['reason'],), tags=('warning',))

        self.result_lbl.config(
            text=f"Досье: {len(dossiers)}, ошибок: {len(errors)}")

    def _on_tree_select(self, event=None):
        sel = self.tree.selection()
        if not sel:
            return
        data = self._tree_data.get(sel[0])
        if not data:
            return
        root = self.root_var.get()

        if "bank_only" in data:
            name = data["bank_only"]
            if name and name in self.bank_combo['values']:
                self.bank_var.set(name)
                self._load_rules()
            return

        file_path = None
        if "file" in data:
            file_path = data["file"]
        elif "contract" in data:
            d = data["contract"]
            if d.files:
                file_path = d.files[0]
        if not file_path:
            return

        # Если путь относительный (не начинается с диска C:/...), склеиваем с корнем
        if not os.path.isabs(file_path):
            file_path = os.path.abspath(os.path.join(root, file_path))

        self._last_file = file_path
        try:
            rel = str(Path(file_path).relative_to(root))
        except ValueError:
            rel = file_path
        self.test_var.set(rel.replace('\\', '/'))

        bank = data.get("bank")
        if bank and bank in self.bank_combo['values']:
            self.bank_var.set(bank)
            self._load_rules()

    # ─────────────────────────────────────────────
    #  Aliases
    # ─────────────────────────────────────────────
    def add_alias(self):
        tpl = self._current_tpl()
        if not tpl:
            messagebox.showwarning("Нет банка", "Сначала выберите банк")
            return
        s = simpledialog.askstring("Alias", "Папка или путь (например «ВТБ» или «Коала/Мани Мен»):",
                                    parent=self.winfo_toplevel())
        if not s:
            return
        s = s.strip()
        if s and s not in tpl.path_aliases:
            tpl.path_aliases.append(s)
            self._save(tpl)
            self._load_rules()

    def remove_alias(self):
        tpl = self._current_tpl()
        if not tpl:
            return
        sel = self.alias_list.curselection()
        if not sel:
            return
        idx = sel[0]
        if 0 <= idx < len(tpl.path_aliases):
            del tpl.path_aliases[idx]
            self._save(tpl)
            self._load_rules()

    # ─────────────────────────────────────────────
    #  Contract rules
    # ─────────────────────────────────────────────
    def add_rule(self):
        tpl = self._current_tpl()
        if not tpl:
            messagebox.showwarning("Нет банка", "Сначала выберите банк")
            return

        def _ok(rule):
            tpl.contract_rules.append(rule)
            self._save(tpl)
            self._load_rules()

        RuleDialog(self, on_ok=_ok)

    def edit_rule(self, event=None):
        tpl = self._current_tpl()
        if not tpl:
            return
        sel = self.rules_tree.selection()
        if not sel:
            return
        idx = self.rules_tree.index(sel[0])
        if not (0 <= idx < len(tpl.contract_rules)):
            return
        cur = tpl.contract_rules[idx]

        def _ok(rule):
            tpl.contract_rules[idx] = rule
            self._save(tpl)
            self._load_rules()
            children = self.rules_tree.get_children()
            if idx < len(children):
                self.rules_tree.selection_set(children[idx])

        RuleDialog(self, initial=cur, on_ok=_ok)

    def remove_rule(self):
        tpl = self._current_tpl()
        if not tpl:
            return
        sel = self.rules_tree.selection()
        if not sel:
            return
        idx = self.rules_tree.index(sel[0])
        if 0 <= idx < len(tpl.contract_rules):
            del tpl.contract_rules[idx]
            self._save(tpl)
            self._load_rules()

    def move_rule(self, delta: int):
        tpl = self._current_tpl()
        if not tpl:
            return
        sel = self.rules_tree.selection()
        if not sel:
            return
        idx = self.rules_tree.index(sel[0])
        new_idx = idx + delta
        if not (0 <= new_idx < len(tpl.contract_rules)):
            return
        tpl.contract_rules[idx], tpl.contract_rules[new_idx] = \
            tpl.contract_rules[new_idx], tpl.contract_rules[idx]
        self._save(tpl)
        self._load_rules()
        children = self.rules_tree.get_children()
        if new_idx < len(children):
            self.rules_tree.selection_set(children[new_idx])

    # ─────────────────────────────────────────────
    #  Загрузка в UI
    # ─────────────────────────────────────────────
    def _load_rules(self):
        tpl = self._current_tpl()
        # aliases
        self.alias_list.delete(0, 'end')
        if tpl:
            for a in tpl.path_aliases:
                self.alias_list.insert('end', a)
        # rules
        self.rules_tree.delete(*self.rules_tree.get_children())
        if tpl:
            for r in tpl.contract_rules:
                self.rules_tree.insert(
                    '', 'end',
                    values=(r.get("source", ""),
                            r.get("pattern", ""),
                            r.get("group", 1)))

    # ─────────────────────────────────────────────
    #  Новый банк
    # ─────────────────────────────────────────────
    def new_bank(self):
        name = simpledialog.askstring(
            "Новый банк", "Название банка:", parent=self.winfo_toplevel())
        if not name:
            return
        name = name.strip()
        if not name:
            return
        if self.state.bank_library.get_by_name(name):
            messagebox.showerror("Ошибка", f"Банк '{name}' уже есть")
            return
        from generator_templates.core.bank_template import BankTemplate
        tpl = BankTemplate(bank_name=name)
        self.state.bank_library.save(tpl)
        self.state.current_bank = tpl
        self._refresh_bank_combo()
        self.bank_var.set(name)
        self._load_rules()

    # ─────────────────────────────────────────────
    #  Проверка пути
    # ─────────────────────────────────────────────
    def test_path(self):
        p = self.test_var.get().strip()
        if not p:
            return
        segments = [s for s in p.replace('\\', '/').split('/') if s]
        res = parse_path(segments, self.state.bank_library)
        self.breakdown.show(segments, res.alias_seg_count, res.contract_seg_idx)

        lines = []
        lines.append(f"банк:     {res.bank_name or '—'}"
                     + (f"   (alias: {res.matched_alias}, "
                        f"сегментов {res.alias_seg_count})"
                        if res.matched_alias else ""))
        if res.matched_rule:
            lines.append(f"правило:  {res.matched_rule['source']}  "
                          f"{res.matched_rule['pattern']}  "
                          f"→ группа {res.matched_rule.get('group', 1)}")
        lines.append(f"контракт: {res.contract_id or '—'}")
        if res.error:
            lines.append(f"⚠ {res.error}")
        self.result_lbl.config(text="\n".join(lines))

    def check_in_text(self):
        if not self._last_file:
            messagebox.showinfo("Нет файла",
                                "Выберите файл в дереве или укажите путь вручную "
                                "(кнопка работает только для файла на диске)")
            return
        p = self.test_var.get().strip()
        if not p:
            return
        segments = [s for s in p.replace('\\', '/').split('/') if s]
        res = parse_path(segments, self.state.bank_library)
        if not res.contract_id:
            self.result_lbl.config(text="Контракт не извлечён из пути — нечего проверять")
            return

        try:
            pages = self.state.get_pages_for_file(self._last_file)
        except Exception as e:
            messagebox.showerror("OCR", f"Не удалось распознать файл:\n{e}")
            return

        text = "\n".join(pg.text for pg in pages)
        ok = contract_in_text(res.contract_id, text)
        prev = self.result_lbl.cget("text")
        mark = "✓ контракт найден в тексте" if ok else "✗ контракта нет в тексте"
        self.result_lbl.config(text=f"{prev}\n{mark}")