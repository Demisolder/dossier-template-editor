import os
import csv
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog

from generator_templates.core.bank_template import BankTemplate
from generator_templates.scanning.dossier_scanner import scan_root
from generator_templates.ui.tabs.base import BaseTab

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

        # ИСПРАВЛЕНО: передаем self.state.bank_library и распаковываем errors
        self.state.dossiers, errors = scan_root(folder, self.state.bank_library)

        self.folder_lbl.config(text=folder, foreground='black')

        # Теперь в списке отображается и Банк, и Контракт
        names = [f"{d.bank_name or '?'} / {d.contract_id} ({len(d.files)} файл.)"
                 for d in self.state.dossiers]
        self.dossier_combo['values'] = names

        if names:
            self.dossier_combo.current(0)
            self.on_dossier_change()  # Вызовет отрисовку первой страницы

        if errors:
            messagebox.showwarning(
                "Файлы без банка/контракта",
                f"Пропущено {len(errors)} файлов.\n"
                f"Первые 5:\n" + "\n".join(e['file'] for e in errors[:5])
            )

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