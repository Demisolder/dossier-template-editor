# template_editor.py
import tkinter as tk
from tkinter import ttk, messagebox

from generator_templates.ui.editor_state import EditorState
from generator_templates.ui.tabs.bank_tab import BankTab
from generator_templates.ui.tabs.documents_tab  import DocumentsTab
from generator_templates.ui.tabs.batch_tab import BatchTab
from generator_templates.ui.tabs.variables_tab import VariablesTab
from generator_templates.ui.tabs.test_tab import TestTab

from generator_templates.ui.tabs.paths_tab import PathsTab


class TemplateEditor:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Редактор шаблонов — банк → документы → переменные")
        self.root.geometry("1500x900")

        self.state = EditorState()

        # верхняя панель с сохранением
        top = ttk.Frame(root)
        top.pack(fill='x', padx=8, pady=6)
        ttk.Label(top, text="Шаблон банка:",
                  font=('', 11, 'bold')).pack(side='left')
        self.bank_lbl = ttk.Label(top, text="(не выбран)", foreground='gray')
        self.bank_lbl.pack(side='left', padx=6)
        ttk.Button(top, text="💾 Сохранить всё",
                   command=self.save_all).pack(side='right')


        # Notebook с 5 вкладками
        self.notebook = ttk.Notebook(root)
        self.notebook.pack(fill='both', expand=True, padx=8, pady=4)

        # создаём вкладки в порядке order
        self.tabs = {}
        tab_classes = [PathsTab, BankTab, DocumentsTab, VariablesTab, TestTab, BatchTab]
        tab_classes.sort(key=lambda c: c.order)
        for cls in tab_classes:
            frame = cls(self.notebook, self.state, self)
            self.notebook.add(frame, text=cls.title)
            self.tabs[cls.__name__] = frame

        self.notebook.bind('<<NotebookTabChanged>>', lambda e: self._on_tab_changed())

    def goto_tab(self, order: int):
        """Переключиться на вкладку с заданным order (1..5)."""
        for i, cls in enumerate(sorted(
                [PathsTab, BankTab, DocumentsTab, VariablesTab, TestTab, BatchTab],
                key=lambda c: c.order)):
            if cls.order == order:
                self.notebook.select(i)
                return

    def _on_tab_changed(self):
        current = self.notebook.nametowidget(self.notebook.select())
        for frame in self.tabs.values():
            if frame is current:
                frame.on_show()
                return

    def on_bank_changed(self):
        """Вызывается из вкладок при смене банка/документов."""
        self.bank_lbl.config(
            text=self.state.current_bank.bank_name or "(не выбран)",
            foreground='black' if self.state.current_bank.bank_name else 'gray')
        # перерисовать зависимые вкладки
        for name in ('VariablesTab', 'DocumentsTab'):
            if name in self.tabs:
                try:
                    self.tabs[name].on_show()
                except Exception:
                    pass

    def save_all(self):
        if not self.state.current_bank.bank_name:
            messagebox.showerror("Ошибка", "Не задано имя банка")
            return
        self.state.bank_library.save(self.state.current_bank)
        for dt in self.state.get_doc_types_for_bank():
            self.state.doc_library.save(dt)
        self.state.save_globals()
        messagebox.showinfo("Сохранено",
                            "Шаблон банка, все типы документов и глобальные переменные сохранены")


def main():
    root = tk.Tk()
    TemplateEditor(root)
    root.mainloop()


if __name__ == '__main__':
    main()