from tkinter import ttk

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