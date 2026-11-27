import csv
from generator_templates.core.global_variables import GLOBAL_DOC_TYPE
from generator_templates.ui.tabs.base import BaseTab
import tkinter as tk
from tkinter import ttk, messagebox, filedialog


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
        # свободные (глобальные) переменные ищутся в любом досье
        all_vars.update(self.state.global_variables.keys())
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
            # (банк → документы → глобальные; кто первый нашёлся, тот и записывается)
            if detected_bank:
                for var, pats in detected_bank.variables.items():
                    for i in range(len(pats)):
                        entry = found.get((var, None, i))
                        if entry:
                            row[var] = entry[1].get('value', '')
                            break
            for dt in (detected_types or []):
                for var, pats in dt.variables.items():
                    if row.get(var):
                        continue
                    for i in range(len(pats)):
                        entry = found.get((var, dt.name, i))
                        if entry:
                            row[var] = entry[1].get('value', '')
                            break
            # свободные (глобальные) переменные
            for var, pats in self.state.global_variables.items():
                if row.get(var):
                    continue
                for i in range(len(pats)):
                    entry = found.get((var, GLOBAL_DOC_TYPE, i))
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