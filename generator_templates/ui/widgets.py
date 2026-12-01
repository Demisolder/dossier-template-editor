# ui/widgets.py
"""Мелкие переиспользуемые виджеты и утилиты интерфейса."""
import tkinter as tk


class Tooltip:
    """Простой tooltip на tkinter: показывается при наведении, прячется при уходе."""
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


class PathBreakdown(tk.Text):
    """Путь с подсветкой: alias/contract/ignored + подписи под каждым сегментом."""
    def show(self, segments, alias_len, contract_idx):
        self.config(state='normal')
        self.delete('1.0', 'end')
        self.tag_config('bank',     foreground='#0a7a0a',
                         font=('Consolas', 10, 'bold'))
        self.tag_config('contract', foreground='#1550b0',
                         font=('Consolas', 10, 'bold'))
        self.tag_config('ignored',  foreground='#888',
                         font=('Consolas', 10))

        for i, seg in enumerate(segments):
            tag = 'bank' if i < alias_len else (
                'contract' if i == contract_idx else 'ignored')
            self.insert('end', seg, tag)
            if i < len(segments) - 1:
                self.insert('end', ' / ', 'ignored')

        self.insert('end', '\n')

        for i, seg in enumerate(segments):
            if i < alias_len:
                label, tag = 'банк', 'bank'
            elif i == contract_idx:
                label, tag = 'контракт', 'contract'
            else:
                label, tag = ' ', 'ignored'
            self.insert('end', label.center(len(seg)), tag)
            if i < len(segments) - 1:
                self.insert('end', '   ', 'ignored')

        self.config(state='disabled')