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