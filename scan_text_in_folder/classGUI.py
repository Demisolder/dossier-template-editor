import os
import tkinter as tk
from tkinter import filedialog, ttk, Label, messagebox, IntVar, simpledialog
import time
import openpyxl
import concurrent.futures
import threading
from classPDFDocument import PDFDocument
import json
from tkinter.ttk import Combobox


class SearchPattern:
    def __init__(self, start_phrase="", end_phrase="", include_start=False, include_end=False,
                 text_type="all", exclude_start_patterns=None, exclude_end_patterns=None,
                 ignore_case=True, use_exclude_start=False, use_exclude_end=False,
                 parent_variable=None, line_mode="Между фразами"):
        self.start_phrase = start_phrase
        self.end_phrase = end_phrase
        self.include_start = include_start
        self.include_end = include_end
        self.exclude_start = False
        self.exclude_end = False
        self.text_type = text_type
        self.exclude_start_patterns = exclude_start_patterns or []
        self.exclude_end_patterns = exclude_end_patterns or []
        self.ignore_case = ignore_case
        self.use_exclude_start = use_exclude_start
        self.use_exclude_end = use_exclude_end
        self.parent_variable = parent_variable
        self.line_mode = line_mode

    def to_dict(self):
        return {
            'start_phrase': self.start_phrase,
            'end_phrase': self.end_phrase,
            'include_start': self.include_start,
            'include_end': self.include_end,
            'exclude_start': self.exclude_start,
            'exclude_end': self.exclude_end,
            'text_type': self.text_type,
            'exclude_start_patterns': self.exclude_start_patterns,
            'exclude_end_patterns': self.exclude_end_patterns,
            'ignore_case': self.ignore_case,
            'use_exclude_start': self.use_exclude_start,
            'use_exclude_end': self.use_exclude_end,
            'parent_variable': self.parent_variable,
            "line_mode": self.line_mode
        }

    @classmethod
    def from_dict(cls, data):
        # Если оба флага отключены — включаем include по умолчанию
        if not data.get('include_start', False) and not data.get('exclude_start', False):
            data['include_start'] = True
        if not data.get('include_end', False) and not data.get('exclude_end', False):
            data['include_end'] = True

        sp = cls(
            data.get('start_phrase', ''),
            data.get('end_phrase', ''),
            data.get('include_start', False),
            data.get('include_end', False),
            data.get('text_type', 'all'),
            data.get('exclude_start_patterns', []),
            data.get('exclude_end_patterns', []),
            data.get('ignore_case', True),
            data.get('use_exclude_start', False),
            data.get('use_exclude_end', False),
            data.get('parent_variable', None),
            line_mode=data.get("line_mode", "Между фразами")
        )
        sp.exclude_start = data.get('exclude_start', False)
        sp.exclude_end = data.get('exclude_end', False)
        return sp


class GUI:
    def __init__(self, pdf_processor):
        self.pdf_processor = pdf_processor
        self.root = tk.Tk()
        self.root.geometry("1200x600")
        self.root.title("Обработка PDF-файлов")
        self.widgets = {}
        self.search_patterns = {}
        self.variable_start_row = 12
        self.current_row = self.variable_start_row
        self.variable_order = []

        # --- Создание Canvas и Scrollbar ---
        self.canvas = tk.Canvas(self.root)
        self.scrollbar = ttk.Scrollbar(self.root, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.scrollbar.grid(row=0, column=1, sticky="ns")

        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)

        self.scrollable_frame = ttk.Frame(self.canvas)
        self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")

        self.scrollable_frame.bind("<Configure>", self.configure_scroll_region)

        # --- Привязка событий прокрутки мышью ---
        self._bind_mouse_scroll()

        # --- Привязка горячих клавиш копирования/вставки ---
        self._bind_copy_paste()

        # --- Стиль для кнопок ---
        style = ttk.Style()
        style.configure("TButton", width=25)

        # --- Размещение элементов интерфейса внутри scrollable_frame ---
        self.folder_path_label = Label(self.scrollable_frame, text="Путь к папке:")
        self.folder_path_label.grid(row=0, column=0, sticky="w")

        self.folder_path_entry = tk.Entry(self.scrollable_frame, width=60)
        self.folder_path_entry.grid(row=0, column=1, sticky="ew")

        self.folder_button = ttk.Button(self.scrollable_frame, text="📁 Выбрать", command=self.select_folder)
        self.folder_button.grid(row=0, column=2)

        # --- Выбор файла ---
        self.file_name_label = Label(self.scrollable_frame, text="Имя файла:")
        self.file_name_label.grid(row=1, column=0, sticky="w")

        self.file_name_entry = tk.Entry(self.scrollable_frame, width=60)
        self.file_name_entry.grid(row=1, column=1, sticky="ew")

        self.file_button = ttk.Button(self.scrollable_frame, text="📄 Добавить", command=self.select_file)
        self.file_button.grid(row=1, column=2)

        self.selected_files = []

        # --- Выбор папки для сохранения ---
        self.save_folder_label = Label(self.scrollable_frame, text="Папка для сохранения:")
        self.save_folder_label.grid(row=2, column=0, sticky="w")

        self.save_folder_entry = tk.Entry(self.scrollable_frame, width=60)
        self.save_folder_entry.grid(row=2, column=1, sticky="ew")

        # Переключатель режимов сканирования
        self.scan_mode_var = tk.StringVar(value="recursive")

        mode_frame = ttk.Frame(self.scrollable_frame)
        mode_frame.grid(row=3, column=0, columnspan=3, sticky="w", pady=5)

        recursive_rb = ttk.Radiobutton(mode_frame, text="Рекурсивно все PDF (Excel в папке с PDF)",
                                       variable=self.scan_mode_var, value="recursive",
                                       command=self.toggle_save_folder_state)
        recursive_rb.grid(row=0, column=0, sticky="w")

        subfolders_rb = ttk.Radiobutton(mode_frame, text="По подпапкам (Excel в указанной папке)",
                                        variable=self.scan_mode_var, value="subfolders",
                                        command=self.toggle_save_folder_state)
        subfolders_rb.grid(row=0, column=1, sticky="w", padx=20)

        self.save_folder_button = ttk.Button(self.scrollable_frame, text="📂 Выбрать", command=self.select_save_folder)
        self.save_folder_button.grid(row=2, column=2)

        # --- ВАЖНО: ВЫЗЫВАЕМ ПЕРЕКЛЮЧЕНИЕ СОСТОЯНИЯ ПРИ СТАРТЕ ---
        self.toggle_save_folder_state()

        # --- Количество потоков ---
        self.num_threads_label = Label(self.scrollable_frame, text="Количество потоков:")
        self.num_threads_label.grid(row=4, column=0, sticky="w")

        self.num_threads_var = IntVar(value=4)
        self.num_threads_entry = tk.Entry(self.scrollable_frame, width=10, textvariable=self.num_threads_var)
        self.num_threads_entry.grid(row=4, column=1, sticky="w")

        # --- Прогресс бар ---
        self.progress_bar = ttk.Progressbar(self.scrollable_frame, mode="determinate")
        self.progress_bar.grid(row=5, column=0, columnspan=3, pady=20, sticky="we")

        self.processed_count_label = Label(self.scrollable_frame, text="Обработанных папок: 0")
        self.processed_count_label.grid(row=6, column=0, sticky="w")

        self.remaining_count_label = Label(self.scrollable_frame, text="Оставшихся папок: 0")
        self.remaining_count_label.grid(row=7, column=0, sticky="w")

        # --- Кнопки управления ---
        self.start_button = ttk.Button(self.scrollable_frame, text="▶️ Старт", command=self.start_processing)
        self.start_button.grid(row=8, column=0)

        self.pause_button = ttk.Button(self.scrollable_frame, text="⏸️ Пауза", command=self.pause_processing)
        self.pause_button.grid(row=8, column=1)
        self.pause_button["state"] = "disabled"

        self.stop_button = ttk.Button(self.scrollable_frame, text="⏹️ Стоп", command=self.stop_processing)
        self.stop_button.grid(row=8, column=2)

        self.exit_button = ttk.Button(self.scrollable_frame, text="❌ Выход", command=self.root.quit)
        self.exit_button.grid(row=8, column=3, pady=10)

        # --- Примерное время окончания обработки
        self.estimated_time_label = Label(self.scrollable_frame, text="Примерное время окончания: -")
        self.estimated_time_label.grid(row=9, column=0, columnspan=3, sticky="w")

        # --- Флаги и переменные ---
        self.stop_processing_flag = False
        self.pause_processing_flag = False
        self.processing_thread = None

        self.folder_path = None
        self.file_name = None
        self.save_folder = None
        self.excel_file_path = None
        self.processed_folders = None
        self.total_files = None
        self.subdirectories = None

        self.columns = self.pdf_processor.full_columns
        self.full_columns = self.pdf_processor.full_columns
        self.visible_columns = self.pdf_processor.visible_columns

        self.scrollable_frame.grid_columnconfigure(1, weight=1)
        self.excel_lock = threading.Lock()

        self.files_to_process = []
        self.search_patterns = {}
        self.collapsed_states = {}

        # --- Кнопки для сохранения и загрузки шаблонов ---
        self.save_template_button = ttk.Button(self.scrollable_frame, text="💾 Сохранить шаблон",
                                               command=self.save_template)
        self.save_template_button.grid(row=10, column=0, pady=10)

        self.load_template_button = ttk.Button(self.scrollable_frame, text="📂 Загрузить шаблон",
                                               command=self.load_template)
        self.load_template_button.grid(row=10, column=1, pady=10)

        self.add_empty_variable_button = ttk.Button(self.scrollable_frame, text="➕ Добавить переменную",
                                                    command=self.add_empty_variable)
        self.add_empty_variable_button.grid(row=10, column=2, pady=10)

        self.test_button = ttk.Button(self.scrollable_frame, text="🔍 Тест паттерна", command=self.test_pattern)
        self.test_button.grid(row=10, column=3, pady=10)

        self.remove_variable_buttons = {}
        self.hidden_variables = {}

    # === МЕТОДЫ: Прокрутка мышью ===
    def _bind_mouse_scroll(self):
        """Привязывает прокрутку колёсиком мыши к Canvas."""
        self.canvas.bind_all("<MouseWheel>", self._on_mouse_scroll)
        self.canvas.bind_all("<Button-4>", self._on_mouse_scroll_linux)
        self.canvas.bind_all("<Button-5>", self._on_mouse_scroll_linux)

    def _on_mouse_scroll(self, event):
        """Обработчик прокрутки для Windows/macOS."""
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def _on_mouse_scroll_linux(self, event):
        """Обработчик прокрутки для Linux."""
        if event.num == 4:
            self.canvas.yview_scroll(-1, "units")
        elif event.num == 5:
            self.canvas.yview_scroll(1, "units")

    # === МЕТОДЫ: Копирование/вставка ===
    def _bind_copy_paste(self):
        """Привязывает Ctrl+C / Ctrl+V / Ctrl+X / Ctrl+A ко всем Entry и Text."""
        self.scrollable_frame.bind_all("<Control-c>", self._on_copy)
        self.scrollable_frame.bind_all("<Control-C>", self._on_copy)
        self.scrollable_frame.bind_all("<Control-v>", self._on_paste)
        self.scrollable_frame.bind_all("<Control-V>", self._on_paste)
        self.scrollable_frame.bind_all("<Control-x>", self._on_cut)
        self.scrollable_frame.bind_all("<Control-X>", self._on_cut)
        self.scrollable_frame.bind_all("<Control-a>", self._on_select_all)
        self.scrollable_frame.bind_all("<Control-A>", self._on_select_all)

    def _on_copy(self, event):
        """Ctrl+C — копировать выделенный текст."""
        widget = event.widget
        try:
            if isinstance(widget, (tk.Entry, ttk.Entry)):
                if widget.selection_present():
                    selected = widget.selection_get()
                    self.root.clipboard_clear()
                    self.root.clipboard_append(selected)
                return "break"
            elif isinstance(widget, tk.Text):
                try:
                    selected = widget.get(tk.SEL_FIRST, tk.SEL_LAST)
                    self.root.clipboard_clear()
                    self.root.clipboard_append(selected)
                except tk.TclError:
                    pass
                return "break"
        except Exception:
            pass
        return None

    def _on_paste(self, event):
        """Ctrl+V — вставить текст из буфера."""
        widget = event.widget
        try:
            clipboard_text = self.root.clipboard_get()
            if isinstance(widget, (tk.Entry, ttk.Entry)):
                if widget.selection_present():
                    widget.delete(tk.SEL_FIRST, tk.SEL_LAST)
                widget.insert(tk.INSERT, clipboard_text)
                return "break"
            elif isinstance(widget, tk.Text):
                try:
                    widget.delete(tk.SEL_FIRST, tk.SEL_LAST)
                except tk.TclError:
                    pass
                widget.insert(tk.INSERT, clipboard_text)
                return "break"
        except tk.TclError:
            pass
        return None

    def _on_cut(self, event):
        """Ctrl+X — вырезать выделенный текст."""
        widget = event.widget
        try:
            if isinstance(widget, (tk.Entry, ttk.Entry)):
                if widget.selection_present():
                    selected = widget.selection_get()
                    self.root.clipboard_clear()
                    self.root.clipboard_append(selected)
                    widget.delete(tk.SEL_FIRST, tk.SEL_LAST)
                return "break"
            elif isinstance(widget, tk.Text):
                try:
                    selected = widget.get(tk.SEL_FIRST, tk.SEL_LAST)
                    self.root.clipboard_clear()
                    self.root.clipboard_append(selected)
                    widget.delete(tk.SEL_FIRST, tk.SEL_LAST)
                except tk.TclError:
                    pass
                return "break"
        except Exception:
            pass
        return None

    def _on_select_all(self, event):
        """Ctrl+A — выделить всё."""
        widget = event.widget
        try:
            if isinstance(widget, (tk.Entry, ttk.Entry)):
                widget.select_range(0, tk.END)
                widget.icursor(tk.END)
                return "break"
            elif isinstance(widget, tk.Text):
                widget.tag_add(tk.SEL, "1.0", tk.END)
                widget.mark_set(tk.INSERT, "1.0")
                widget.see(tk.INSERT)
                return "break"
        except Exception:
            pass
        return None

    def toggle_save_folder_state(self):
        """Переключает состояние полей в зависимости от режима сканирования."""
        if self.scan_mode_var.get() == "recursive":
            self.save_folder_entry.config(state="disabled")
            self.save_folder_button.config(state="disabled")
            self.file_name_entry.config(state="disabled")
            self.file_button.config(state="disabled")
        else:
            self.save_folder_entry.config(state="normal")
            self.save_folder_button.config(state="normal")
            self.file_name_entry.config(state="normal")
            self.file_button.config(state="normal")
        self.update_columns()

    def configure_scroll_region(self, event):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def add_empty_variable(self):
        base_name = "Новая_переменная"
        counter = 1
        new_name = f"{base_name}_{counter}"

        while new_name in self.search_patterns:
            counter += 1
            new_name = f"{base_name}_{counter}"

        self.search_patterns[new_name] = [SearchPattern()]
        self.variable_order.append(new_name)

        saved_states = self.collapsed_states.copy()
        self.update_display_preserve_states(saved_states)
        self.update_scroll_region()

    def _add_exclude_field(self, container, fields_list, initial_value=''):
        """Добавляет поле для исключения"""
        row = len(fields_list)
        entry = tk.Entry(container, width=20)
        entry.insert(0, initial_value)
        entry.grid(row=row, column=0, pady=2, padx=2)

        remove_btn = ttk.Button(container, text="✕", width=3,
                                command=lambda: self._remove_exclude_field(container, fields_list, entry, remove_btn))
        remove_btn.grid(row=row, column=1, pady=2, padx=2)

        fields_list.append(entry)
        self.update_scroll_region()

    def _remove_exclude_field(self, container, fields_list, entry, remove_btn):
        """Удаляет поле исключения"""
        entry.destroy()
        remove_btn.destroy()
        if entry in fields_list:
            fields_list.remove(entry)

        for i, remaining_entry in enumerate(fields_list):
            remaining_entry.grid(row=i, column=0, pady=2, padx=2)

        self.update_scroll_region()

    def add_new_pattern(self, variable):
        if variable in self.search_patterns:
            self.search_patterns[variable].append(SearchPattern())
            self.update_display()
        else:
            messagebox.showerror("Ошибка", f"Переменная {variable} не найдена.")

    def display_variable_patterns(self, variable):
        """Отображает паттерны для переменной (всегда начинается свернутым)"""
        variable_frame = ttk.Frame(self.scrollable_frame)
        variable_frame.grid(row=self.current_row, column=0, columnspan=6, sticky="ew", pady=5)

        if variable not in self.widgets:
            self.widgets[variable] = {}
        self.widgets[variable]['frame'] = variable_frame
        self.current_row += 1

        self.collapsed_states[variable] = True

        header_frame = ttk.Frame(variable_frame)
        header_frame.grid(row=0, column=0, columnspan=6, sticky="ew", pady=2)
        header_frame.configure(relief="solid", borderwidth=1)

        name_var = tk.StringVar(value=variable)
        name_entry = tk.Entry(header_frame, textvariable=name_var, font=("Arial", 10, "bold"), width=20)
        name_entry.grid(row=0, column=0, sticky="w", padx=5)

        save_name_button = ttk.Button(header_frame, text="💾", width=3,
                                      command=lambda: self.rename_variable(variable, name_var.get()))
        save_name_button.grid(row=0, column=1, padx=2)

        toggle_button = ttk.Button(header_frame, text="📂 Развернуть", width=12,
                                   command=lambda: self.toggle_variable(variable))
        toggle_button.grid(row=0, column=2, padx=2)
        self.widgets[variable]['toggle_button'] = toggle_button

        if not hasattr(self, 'hidden_variables'):
            self.hidden_variables = {}

        hidden_button = ttk.Button(header_frame,
                                   text="👁️ Скрыть" if not self.hidden_variables.get(variable,
                                                                                     False) else "👁️ Показать",
                                   command=lambda v=variable: self.toggle_hidden_variable(v))
        hidden_button.grid(row=0, column=7, sticky="w", padx=2)
        self.widgets[variable]['hidden_button'] = hidden_button

        move_up_button = ttk.Button(header_frame, text="⬆️", width=3,
                                    command=lambda: self.move_variable_up(variable))
        move_up_button.grid(row=0, column=3, padx=2)

        move_down_button = ttk.Button(header_frame, text="⬇️", width=3,
                                      command=lambda: self.move_variable_down(variable))
        move_down_button.grid(row=0, column=4, padx=2)

        add_pattern_button = ttk.Button(header_frame, text="➕ Вариант",
                                        command=lambda: self.add_pattern(variable))
        add_pattern_button.grid(row=0, column=5, padx=2)

        remove_variable_button = ttk.Button(header_frame, text="🗑️", width=3,
                                            command=lambda: self.remove_variable(variable))
        remove_variable_button.grid(row=0, column=6, padx=2)
        self.remove_variable_buttons[variable] = remove_variable_button

        self.widgets[variable]['name_var'] = name_var
        self.widgets[variable]['name_entry'] = name_entry
        self.widgets[variable]['save_name_button'] = save_name_button

        patterns_container = ttk.Frame(variable_frame)
        patterns_container.grid(row=1, column=0, columnspan=6, sticky="ew")
        patterns_container.grid_remove()
        self.widgets[variable]['patterns_container'] = patterns_container

        for index in range(len(self.search_patterns[variable])):
            self.display_pattern_widgets(variable, index)

        self.update_all_comboboxes()
        self.update_scroll_region()

    def toggle_hidden_variable(self, variable):
        """Переключает состояние скрытия переменной"""
        if not hasattr(self, 'hidden_variables'):
            self.hidden_variables = {}

        current_state = self.hidden_variables.get(variable, False)
        self.hidden_variables[variable] = not current_state

        if variable in self.widgets and 'hidden_button' in self.widgets[variable]:
            button_text = "👁️ Показать" if not current_state else "👁️ Скрыть"
            self.widgets[variable]['hidden_button'].config(text=button_text)

        self.update_columns()

    def toggle_variable(self, variable):
        """Переключает состояние свернуто/развернуто для переменной"""
        container = self.widgets[variable]['patterns_container']
        toggle_button = self.widgets[variable]['toggle_button']

        if self.collapsed_states[variable]:
            container.grid()
            toggle_button.config(text="📁 Свернуть")
            self.collapsed_states[variable] = False
        else:
            container.grid_remove()
            toggle_button.config(text="📂 Развернуть")
            self.collapsed_states[variable] = True

        self.update_scroll_region()

    def move_variable_up(self, variable):
        """Перемещает переменную вверх в порядке"""
        if variable in self.variable_order:
            index = self.variable_order.index(variable)
            if index > 0:
                saved_states = self.collapsed_states.copy()
                self.variable_order[index], self.variable_order[index - 1] = self.variable_order[index - 1], \
                    self.variable_order[index]
                self.update_display_preserve_states(saved_states)
                self.update_columns()

    def move_variable_down(self, variable):
        """Перемещает переменную вниз в порядке"""
        if variable in self.variable_order:
            index = self.variable_order.index(variable)
            if index < len(self.variable_order) - 1:
                saved_states = self.collapsed_states.copy()
                self.variable_order[index], self.variable_order[index + 1] = self.variable_order[index + 1], \
                    self.variable_order[index]
                self.update_display_preserve_states(saved_states)
                self.update_columns()

    def update_display_preserve_states(self, saved_states=None):
        """Обновляет отображение с сохранением состояний свернутости"""
        if saved_states is None:
            saved_states = self.collapsed_states.copy()

        current_states = {}
        for variable in self.variable_order:
            if variable in self.collapsed_states:
                current_states[variable] = self.collapsed_states[variable]
            else:
                current_states[variable] = True

        for variable, state in saved_states.items():
            if variable in self.variable_order:
                current_states[variable] = state

        for variable in list(self.widgets.keys()):
            if variable in self.widgets:
                try:
                    self.widgets[variable]['frame'].destroy()
                except:
                    pass
                del self.widgets[variable]

        self.current_row = self.variable_start_row
        self.collapsed_states = {}

        for variable in self.variable_order:
            if variable in self.search_patterns:
                self.display_variable_patterns(variable)

                if variable in current_states and not current_states[variable]:
                    self.toggle_variable(variable)
                else:
                    self.collapsed_states[variable] = True

        self.update_scroll_region()

    def add_pattern(self, variable):
        self.search_patterns[variable].append(SearchPattern())
        self.display_pattern_widgets(variable, len(self.search_patterns[variable]) - 1)
        self.update_all_comboboxes()
        self.update_scroll_region()

    def remove_pattern(self, variable, index):
        if len(self.search_patterns[variable]) > 1:
            self.search_patterns[variable].pop(index)
            if variable in self.widgets and index in self.widgets[variable]:
                self.widgets[variable][index]['frame'].destroy()
                del self.widgets[variable][index]
            self.update_display()
        else:
            messagebox.showwarning("Предупреждение", "Нельзя удалить последний паттерн!")

    def display_pattern_widgets(self, variable, index):
        """Отображает виджеты паттерна с однозначной логикой"""
        container = self.widgets[variable]['patterns_container']

        pattern_frame = ttk.Frame(container)
        pattern_frame.grid(row=index, column=0, columnspan=6, sticky="ew", pady=2)
        pattern_frame.configure(relief="solid", borderwidth=1)
        if index not in self.widgets[variable]:
            self.widgets[variable][index] = {}
        self.widgets[variable][index]['frame'] = pattern_frame

        # === Строка 0: Начальная фраза + Радиокнопки ===
        start_label = Label(pattern_frame, text="Начальная фраза:")
        start_label.grid(row=0, column=0, sticky="w", padx=5)
        start_entry = tk.Entry(pattern_frame, width=30)
        start_entry.insert(0, self.search_patterns[variable][index].start_phrase)
        start_entry.grid(row=0, column=1, sticky="ew", padx=5)
        start_entry.bind("<KeyRelease>", lambda e: self.update_pattern(variable, index))
        self.widgets[variable][index]['start_entry'] = start_entry

        # Радиокнопки для начальной фразы: Включить / Исключить / Не использовать
        start_action_var = tk.StringVar(value=self._get_start_action(variable, index))
        self.widgets[variable][index]['start_action_var'] = start_action_var
        start_action_frame = ttk.Frame(pattern_frame)
        start_action_frame.grid(row=0, column=2, columnspan=2, sticky="w", padx=5)

        ttk.Radiobutton(start_action_frame, text="Вкл.", variable=start_action_var, value="include",
                        command=lambda: self._on_start_action_change(variable, index)).pack(side=tk.LEFT)
        ttk.Radiobutton(start_action_frame, text="Искл.", variable=start_action_var, value="exclude",
                        command=lambda: self._on_start_action_change(variable, index)).pack(side=tk.LEFT)

        # === Строка 1: Конечная фраза + Радиокнопки ===
        end_label = Label(pattern_frame, text="Конечная фраза:")
        end_label.grid(row=1, column=0, sticky="w", padx=5)
        end_entry = tk.Entry(pattern_frame, width=30)
        end_entry.insert(0, self.search_patterns[variable][index].end_phrase)
        end_entry.grid(row=1, column=1, sticky="ew", padx=5)
        end_entry.bind("<KeyRelease>", lambda e: self.update_pattern(variable, index))
        self.widgets[variable][index]['end_entry'] = end_entry

        # Радиокнопки для конечной фразы
        end_action_var = tk.StringVar(value=self._get_end_action(variable, index))
        self.widgets[variable][index]['end_action_var'] = end_action_var
        end_action_frame = ttk.Frame(pattern_frame)
        end_action_frame.grid(row=1, column=2, columnspan=2, sticky="w", padx=5)

        ttk.Radiobutton(end_action_frame, text="Вкл.", variable=end_action_var, value="include",
                        command=lambda: self._on_end_action_change(variable, index)).pack(side=tk.LEFT)
        ttk.Radiobutton(end_action_frame, text="Искл.", variable=end_action_var, value="exclude",
                        command=lambda: self._on_end_action_change(variable, index)).pack(side=tk.LEFT)

        # === Строка 2: Тип, Режим, Игнор регистр ===
        type_label = Label(pattern_frame, text="Тип:")
        type_label.grid(row=2, column=0, sticky="w", padx=5)
        type_var = tk.StringVar(value=self.search_patterns[variable][index].text_type)
        type_combo = ttk.Combobox(pattern_frame, textvariable=type_var,
                                  values=["Всё", "Только цифры и знаки", "Только буквы и знаки",
                                          "Дата", "ФИО", "ИНН", "Почтовый индекс",
                                          "Адрес", "Паспорт", "Телефон", "Email"],
                                  width=25)
        type_combo.grid(row=2, column=1, padx=5, sticky="w")
        type_combo.bind("<<ComboboxSelected>>", lambda e: self.update_pattern(variable, index))
        self.widgets[variable][index]['type_var'] = type_var

        ttk.Label(pattern_frame, text="Режим:").grid(row=2, column=2, sticky="e", padx=5)
        line_mode_var = tk.StringVar(value=self.search_patterns[variable][index].line_mode)
        line_mode_combo = ttk.Combobox(pattern_frame, textvariable=line_mode_var,
                                       values=["Между фразами", "До конца строки", "До конца абзаца",
                                               "Следующая строка", "Вся текущая строка"],
                                       width=20, state="readonly")
        line_mode_combo.grid(row=2, column=3, padx=5, sticky="w")
        line_mode_combo.bind("<<ComboboxSelected>>",
                             lambda e: self._on_line_mode_change(variable, index))
        self.widgets[variable][index]['line_mode_var'] = line_mode_var

        ignore_case_var = tk.BooleanVar(value=self.search_patterns[variable][index].ignore_case)
        ignore_case_check = tk.Checkbutton(pattern_frame, text="Игнор. регистр", variable=ignore_case_var,
                                           command=lambda: self.update_pattern(variable, index))
        ignore_case_check.grid(row=2, column=4, padx=5)
        self.widgets[variable][index]['ignore_case_var'] = ignore_case_var

        # === Строка 3-4: Исключения начала ===
        ttk.Label(pattern_frame, text="Игнорировать если начинается с:").grid(row=3, column=0, sticky="w", padx=5)
        exclude_start_container = ttk.Frame(pattern_frame)
        exclude_start_container.grid(row=4, column=0, columnspan=3, sticky="ew", padx=5)

        exclude_start_fields = []
        for exclude in self.search_patterns[variable][index].exclude_start_patterns:
            self._add_exclude_field(exclude_start_container, exclude_start_fields, exclude)

        add_start_btn = ttk.Button(pattern_frame, text="➕ Искл. начала",
                                   command=lambda: self._add_exclude_field(exclude_start_container,
                                                                           exclude_start_fields))
        add_start_btn.grid(row=4, column=3, sticky="w", padx=5)

        self.widgets[variable][index]['exclude_start_container'] = exclude_start_container
        self.widgets[variable][index]['exclude_start_fields'] = exclude_start_fields
        self.widgets[variable][index]['add_start_btn'] = add_start_btn

        # === Строка 5-6: Исключения конца ===
        ttk.Label(pattern_frame, text="Игнорировать если заканчивается на:").grid(row=5, column=0, sticky="w", padx=5)
        exclude_end_container = ttk.Frame(pattern_frame)
        exclude_end_container.grid(row=6, column=0, columnspan=3, sticky="ew", padx=5)

        exclude_end_fields = []
        for exclude in self.search_patterns[variable][index].exclude_end_patterns:
            self._add_exclude_field(exclude_end_container, exclude_end_fields, exclude)

        add_end_btn = ttk.Button(pattern_frame, text="➕ Искл. конца",
                                 command=lambda: self._add_exclude_field(exclude_end_container, exclude_end_fields))
        add_end_btn.grid(row=6, column=3, sticky="w", padx=5)

        self.widgets[variable][index]['exclude_end_container'] = exclude_end_container
        self.widgets[variable][index]['exclude_end_fields'] = exclude_end_fields
        self.widgets[variable][index]['add_end_btn'] = add_end_btn

        # === Строка 7: Родительская переменная и кнопка удаления ===
        ttk.Label(pattern_frame, text="Родительская:").grid(row=7, column=0, sticky="w", padx=5)
        all_variables = [v for v in self.search_patterns.keys() if v != variable]
        parent_var = tk.StringVar(value=self.search_patterns[variable][index].parent_variable or "")
        parent_combo = ttk.Combobox(pattern_frame, textvariable=parent_var, values=all_variables, width=15)
        parent_combo.grid(row=7, column=1, padx=5, sticky="w")
        parent_combo.bind("<<ComboboxSelected>>", lambda e: self.update_pattern(variable, index))
        self.widgets[variable][index]['parent_var'] = parent_var
        self.widgets[variable][index]['parent_combo'] = parent_combo

        remove_pattern_button = ttk.Button(pattern_frame, text="🗑️ Удалить",
                                           command=lambda: self.remove_pattern(variable, index))
        remove_pattern_button.grid(row=7, column=4, padx=5, sticky="e")

        # === Применяем начальное состояние активности полей ===
        self._update_pattern_field_states(variable, index)

    def _get_start_action(self, variable, index):
        """Возвращает текущее действие для начальной фразы"""
        p = self.search_patterns[variable][index]
        if p.exclude_start:
            return "exclude"
        else:  # по умолчанию include
            return "include"

    def _get_end_action(self, variable, index):
        """Возвращает текущее действие для конечной фразы"""
        p = self.search_patterns[variable][index]
        if p.exclude_end:
            return "exclude"
        else:
            return "include"

    def _on_start_action_change(self, variable, index):
        """Обработчик изменения действия для начальной фразы"""
        action = self.widgets[variable][index]['start_action_var'].get()
        p = self.search_patterns[variable][index]
        if action == "include":
            p.include_start = True
            p.exclude_start = False
        elif action == "exclude":
            p.include_start = False
            p.exclude_start = True
        self.update_pattern(variable, index)

    def _on_end_action_change(self, variable, index):
        """Обработчик изменения действия для конечной фразы"""
        action = self.widgets[variable][index]['end_action_var'].get()
        p = self.search_patterns[variable][index]
        if action == "include":
            p.include_end = True
            p.exclude_end = False
        elif action == "exclude":
            p.include_end = False
            p.exclude_end = True
        self.update_pattern(variable, index)

    def _on_line_mode_change(self, variable, index):
        """Обработчик изменения режима строки"""
        self.update_pattern(variable, index)
        self._update_pattern_field_states(variable, index)

    def _update_pattern_field_states(self, variable, index):
        """Обновляет состояние активности полей в зависимости от режима"""
        widgets = self.widgets[variable][index]
        line_mode = widgets['line_mode_var'].get()
        is_between = (line_mode == "Между фразами")

        # Конечная фраза: активна только в режиме "Между фразами"
        widgets['end_entry'].config(state="normal" if is_between else "disabled")

        # Радиокнопки конечной фразы: активны только в режиме "Между фразами"
        pattern_frame = widgets['frame']
        for child in pattern_frame.grid_slaves(row=1, column=2):
            if isinstance(child, ttk.Frame):
                for rb in child.winfo_children():
                    rb.config(state="normal" if is_between else "disabled")

        # Исключения: активны только в режиме "Между фразами"
        for container_key in ['exclude_start_container', 'exclude_end_container']:
            container = widgets.get(container_key)
            if container:
                for child in container.winfo_children():
                    child.config(state="normal" if is_between else "disabled")

        for btn_key in ['add_start_btn', 'add_end_btn']:
            btn = widgets.get(btn_key)
            if btn:
                btn.config(state="normal" if is_between else "disabled")

    def update_pattern(self, variable, index):
        """Обновляет объект SearchPattern на основе виджетов"""
        widgets = self.widgets.get(variable, {}).get(index, {})
        if not widgets:
            return

        exclude_start_list = [entry.get().strip() for entry in widgets.get('exclude_start_fields', []) if
                              entry.get().strip()]
        exclude_end_list = [entry.get().strip() for entry in widgets.get('exclude_end_fields', []) if
                            entry.get().strip()]

        start_action = widgets.get('start_action_var', tk.StringVar(value="none")).get()
        end_action = widgets.get('end_action_var', tk.StringVar(value="none")).get()

        include_start = (start_action == "include")
        exclude_start = (start_action == "exclude")
        include_end = (end_action == "include")
        exclude_end = (end_action == "exclude")

        line_mode = widgets.get('line_mode_var', tk.StringVar(value='Между фразами')).get()
        is_between = (line_mode == "Между фразами")

        self.search_patterns[variable][index] = SearchPattern(
            start_phrase=widgets['start_entry'].get(),
            end_phrase=widgets['end_entry'].get(),
            include_start=include_start,
            include_end=include_end,
            text_type=widgets['type_var'].get(),
            exclude_start_patterns=exclude_start_list if is_between else [],
            exclude_end_patterns=exclude_end_list if is_between else [],
            ignore_case=widgets['ignore_case_var'].get(),
            use_exclude_start=bool(exclude_start_list) and is_between,
            use_exclude_end=bool(exclude_end_list) and is_between,
            parent_variable=widgets['parent_var'].get() or None,
            line_mode=line_mode
        )
        self.search_patterns[variable][index].exclude_start = exclude_start
        self.search_patterns[variable][index].exclude_end = exclude_end

    def update_all_comboboxes(self):
        """Обновляет все Combobox родительских переменных"""
        for variable in self.widgets:
            for index in [k for k in self.widgets[variable].keys() if isinstance(k, int)]:
                all_variables = [v for v in self.search_patterns.keys() if v != variable]
                if 'parent_combo' in self.widgets[variable][index]:
                    self.widgets[variable][index]['parent_combo']['values'] = all_variables

    def check_cyclic_dependencies(self):
        from collections import defaultdict
        graph = defaultdict(list)
        for var, patterns in self.search_patterns.items():
            for pattern in patterns:
                if pattern.parent_variable:
                    graph[var].append(pattern.parent_variable)

        def has_cycle(node, visited, rec_stack):
            visited.add(node)
            rec_stack.add(node)
            for neighbor in graph[node]:
                if neighbor not in visited:
                    if has_cycle(neighbor, visited, rec_stack):
                        return True
                elif neighbor in rec_stack:
                    return True
            rec_stack.remove(node)
            return False

        visited, rec_stack = set(), set()
        for node in self.search_patterns.keys():
            if node not in visited:
                if has_cycle(node, visited, rec_stack):
                    return True
        return False

    def remove_variable(self, variable):
        if variable in self.search_patterns:
            del self.search_patterns[variable]
        if variable in self.widgets:
            self.widgets[variable]['frame'].destroy()
            del self.widgets[variable]
        if variable in self.variable_order:
            self.variable_order.remove(variable)
        if variable in self.collapsed_states:
            del self.collapsed_states[variable]

        self.update_display()
        self.update_all_comboboxes()
        self.update_columns()
        self.update_scroll_region()

    def update_display(self):
        """Полностью обновляет отображение всех переменных"""
        for variable in list(self.widgets.keys()):
            if variable in self.widgets:
                try:
                    self.widgets[variable]['frame'].destroy()
                except:
                    pass
                del self.widgets[variable]

        self.current_row = self.variable_start_row
        self.collapsed_states = {}

        for variable in self.variable_order:
            if variable in self.search_patterns:
                self.display_variable_patterns(variable)
                self.collapsed_states[variable] = True

        self.update_scroll_region()

    def update_columns(self):
        """Обновляет колонки в соответствии с порядком переменных и режимом сканирования."""
        if self.scan_mode_var.get() == "recursive":
            self.full_columns = ["Путь", "Имя файла"] + self.variable_order
            visible_columns = ["Путь", "Имя файла"]
        else:
            self.full_columns = ["Папка"] + self.variable_order
            visible_columns = ["Папка"]

        for var in self.variable_order:
            if not self.hidden_variables.get(var, False):
                visible_columns.append(var)

        self.visible_columns = visible_columns
        self.pdf_processor.set_columns(self.full_columns)
        self.pdf_processor.set_visible_columns(self.visible_columns)

    def update_scroll_region(self):
        self.canvas.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def rename_variable(self, old_name, new_name):
        """Переименовывает переменную"""
        if not new_name or new_name == old_name:
            return

        if new_name in self.search_patterns:
            messagebox.showerror("Ошибка", f"Переменная с именем '{new_name}' уже существует!")
            return

        try:
            self.search_patterns[new_name] = self.search_patterns.pop(old_name)
            self.widgets[new_name] = self.widgets.pop(old_name)

            if old_name in self.variable_order:
                idx = self.variable_order.index(old_name)
                self.variable_order[idx] = new_name

            if old_name in self.collapsed_states:
                self.collapsed_states[new_name] = self.collapsed_states.pop(old_name)

            for var_name, patterns in self.search_patterns.items():
                for pattern in patterns:
                    if pattern.parent_variable == old_name:
                        pattern.parent_variable = new_name

            self.update_display()
            self.update_all_comboboxes()
            self.update_columns()

        except Exception as e:
            messagebox.showerror("Ошибка", f"Ошибка при переименовании: {str(e)}")

    def save_template(self):
        template_path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON files", "*.json")]
        )
        if not template_path:
            return

        template_data = {
            "variable_order": self.variable_order,
            "patterns": {},
            "hidden_variables": self.hidden_variables if hasattr(self, 'hidden_variables') else {}
        }

        for variable in self.variable_order:
            patterns = self.search_patterns[variable]
            template_data["patterns"][variable] = []
            for i, pattern in enumerate(patterns):
                widgets = self.widgets.get(variable, {}).get(i, {})
                if widgets:
                    exclude_start_patterns = [entry.get().strip() for entry in widgets.get('exclude_start_fields', [])
                                              if entry.get().strip()]
                    exclude_end_patterns = [entry.get().strip() for entry in widgets.get('exclude_end_fields', [])
                                            if entry.get().strip()]

                    pattern_data = {
                        'start_phrase': widgets['start_entry'].get(),
                        'end_phrase': widgets['end_entry'].get(),
                        'include_start': widgets['start_action_var'].get() == "include",
                        'include_end': widgets['end_action_var'].get() == "include",
                        'exclude_start': widgets['start_action_var'].get() == "exclude",
                        'exclude_end': widgets['end_action_var'].get() == "exclude",
                        'text_type': widgets['type_var'].get(),
                        'exclude_start_patterns': exclude_start_patterns,
                        'exclude_end_patterns': exclude_end_patterns,
                        'ignore_case': widgets['ignore_case_var'].get(),
                        'use_exclude_start': bool(exclude_start_patterns),
                        'use_exclude_end': bool(exclude_end_patterns),
                        'parent_variable': widgets['parent_var'].get() or None,
                        'line_mode': widgets.get('line_mode_var', tk.StringVar(value='Между фразами')).get()
                    }
                    template_data["patterns"][variable].append(pattern_data)
                else:
                    template_data["patterns"][variable].append(pattern.to_dict())

        with open(template_path, 'w', encoding='utf-8') as f:
            json.dump(template_data, f, ensure_ascii=False, indent=2)

        messagebox.showinfo("Успех", f"Шаблон сохранен в {template_path}")

    def load_template(self):
        file_path = filedialog.askopenfilename(title="Загрузить шаблон", filetypes=[("JSON files", "*.json")])
        if file_path:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            if "variable_order" in data and "patterns" in data:
                self.variable_order = data["variable_order"]
                patterns_data = data["patterns"]
                if "hidden_variables" in data:
                    self.hidden_variables = data["hidden_variables"]
                else:
                    self.hidden_variables = {}
            else:
                self.variable_order = list(data.keys())
                patterns_data = data
                self.hidden_variables = {}

            self.search_patterns = {}
            for var in self.variable_order:
                if var in patterns_data:
                    converted_patterns = []
                    for pattern_data in patterns_data[var]:
                        if 'include_start' not in pattern_data:
                            # старый формат — определяем по флагам
                            if pattern_data.get('exclude_start', False):
                                pattern_data['include_start'] = False
                                pattern_data['exclude_start'] = True
                            else:
                                pattern_data['include_start'] = True
                                pattern_data['exclude_start'] = False
                        if 'include_end' not in pattern_data:
                            if pattern_data.get('exclude_end', False):
                                pattern_data['include_end'] = False
                                pattern_data['exclude_end'] = True
                            else:
                                pattern_data['include_end'] = True
                                pattern_data['exclude_end'] = False
                        if 'parse_as_date' in pattern_data:
                            if pattern_data['parse_as_date']:
                                pattern_data['text_type'] = 'date'
                            del pattern_data['parse_as_date']
                        converted_patterns.append(SearchPattern.from_dict(pattern_data))
                    self.search_patterns[var] = converted_patterns

            self.update_display_preserve_states()
            self.update_all_comboboxes()
            self.update_columns()
            self.update_scroll_region()

    def select_folder(self):
        self.folder_path = filedialog.askdirectory(title='Выберите папку:', parent=self.root)
        if self.folder_path:
            self.folder_path_entry.delete(0, tk.END)
            self.folder_path_entry.insert(0, self.folder_path)

    def select_file(self):
        if self.folder_path:
            file_path = filedialog.askopenfilename(initialdir=self.folder_path, title='Выберите PDF-файл:',
                                                   parent=self.root)
            if file_path:
                file_name = os.path.basename(file_path)
                self.selected_files.append(file_name)
                self.file_button.config(text="Добавить")
                self.file_name_entry.delete(0, tk.END)
                self.file_name_entry.insert(0, ", ".join(self.selected_files))

    def select_save_folder(self):
        self.save_folder = filedialog.askdirectory(title='Выберите папку для сохранения:', parent=self.root)
        if self.save_folder:
            self.save_folder_entry.delete(0, tk.END)
            self.save_folder_entry.insert(0, self.save_folder)

    def append_data_to_excel(self, data):
        with self.excel_lock:
            max_retries = 3
            retry_delay = 1

            for attempt in range(max_retries):
                try:
                    if os.path.exists(self.excel_file_path):
                        wb = openpyxl.load_workbook(self.excel_file_path)
                        ws = wb.active
                    else:
                        wb = openpyxl.Workbook()
                        ws = wb.active
                        if ws.max_row == 1 and ws.max_column == 1 and ws['A1'].value is None:
                            ws.append(self.visible_columns)

                    filtered_data = []
                    for i, col in enumerate(self.full_columns):
                        if col in self.visible_columns:
                            filtered_data.append(data[i] if i < len(data) else "")

                    ws.append(filtered_data)
                    wb.save(self.excel_file_path)
                    break

                except PermissionError as e:
                    if attempt < max_retries - 1:
                        print(f"Файл занят, повторная попытка {attempt + 1} через {retry_delay} сек...")
                        time.sleep(retry_delay)
                    else:
                        print(f"Ошибка доступа к файлу после {max_retries} попыток: {e}")
                        if self.scan_mode_var.get() == "recursive":
                            backup_dir = self.folder_path
                        else:
                            backup_dir = self.save_folder
                        backup_path = os.path.join(backup_dir, f"Baza_backup_{int(time.time())}.xlsx")
                        try:
                            wb = openpyxl.Workbook()
                            ws = wb.active
                            ws.append(self.full_columns)
                            ws.append(data)
                            wb.save(backup_path)
                            print(f"Создан резервный файл: {backup_path}")
                        except Exception as backup_error:
                            print(f"Не удалось создать резервный файл: {backup_error}")

                except Exception as e:
                    print(f"Ошибка при сохранении в Excel: {e}")
                    if attempt < max_retries - 1:
                        time.sleep(retry_delay)
                    else:
                        print(f"Не удалось сохранить данные после {max_retries} попыток")

    def list_subdirectories(self):
        if self.folder_path:
            self.subdirectories = [d for d in os.listdir(self.folder_path) if
                                   os.path.isdir(os.path.join(self.folder_path, d))]
            return self.subdirectories
        else:
            return []

    def load_processed_folders(self, file_path):
        processed_folders = set()
        try:
            if os.path.exists(file_path):
                wb = openpyxl.load_workbook(file_path)
                ws = wb.active
                for row in ws.iter_rows(min_row=2, values_only=True):
                    if row and row[0]:
                        processed_folders.add(row[0])
            else:
                print(f"Файл {file_path} не найден. Будет создан новый файл при обработке.")
        except Exception as e:
            print(f"Ошибка при загрузке обработанных папок из {file_path}: {e}")
        return processed_folders

    def start_processing(self):
        if self.processing_thread and self.processing_thread.is_alive():
            return

        if self.check_cyclic_dependencies():
            messagebox.showerror("Ошибка", "Обнаружена циклическая зависимость в родительских переменных!")
            return

        self.stop_processing_flag = False
        self.pause_processing_flag = False

        self.folder_path = self.folder_path_entry.get()
        self.file_name = self.file_name_entry.get()
        self.save_folder = self.save_folder_entry.get()

        if not self.folder_path:
            messagebox.showerror("Ошибка", "Необходимо выбрать папку с документами.")
            return

        if self.scan_mode_var.get() == "recursive":
            self.excel_file_path = os.path.join(self.folder_path, "Baza.xlsx")
            all_pdfs = self.find_all_pdfs(self.folder_path)
            processed = self.load_processed_files(self.excel_file_path)
            self.files_to_process = [f for f in all_pdfs if f not in processed]
            self.total_files = len(self.files_to_process)
            self.progress_bar["maximum"] = self.total_files
            self.progress_bar["value"] = 0

            if self.total_files == 0:
                messagebox.showinfo("Информация", "Нет новых PDF-файлов для обработки.")
                return

            num_threads = self.num_threads_var.get()
            if num_threads <= 0:
                messagebox.showerror("Ошибка", "Количество потоков должно быть больше 0.")
                return

            self.start_button["state"] = "disabled"
            self.pause_button["state"] = "normal"
            self.stop_button["state"] = "normal"

            self.pdf_processor.search_patterns = {}
            for variable, patterns in self.search_patterns.items():
                self.pdf_processor.search_patterns[variable] = []
                for i in range(len(patterns)):
                    widgets = self.widgets.get(variable, {}).get(i, {})
                    if widgets:
                        exclude_start_list = [e.get().strip() for e in widgets.get('exclude_start_fields', []) if
                                              e.get().strip()]
                        exclude_end_list = [e.get().strip() for e in widgets.get('exclude_end_fields', []) if
                                            e.get().strip()]
                        start_action = widgets.get('start_action_var', tk.StringVar(value="none")).get()
                        end_action = widgets.get('end_action_var', tk.StringVar(value="none")).get()
                        pattern = SearchPattern(
                            start_phrase=widgets['start_entry'].get(),
                            end_phrase=widgets['end_entry'].get(),
                            include_start=(start_action == "include"),
                            include_end=(end_action == "include"),
                            text_type=widgets['type_var'].get(),
                            exclude_start_patterns=exclude_start_list,
                            exclude_end_patterns=exclude_end_list,
                            ignore_case=widgets['ignore_case_var'].get(),
                            use_exclude_start=bool(exclude_start_list),
                            use_exclude_end=bool(exclude_end_list),
                            parent_variable=widgets['parent_var'].get() or None,
                            line_mode=widgets.get('line_mode_var', tk.StringVar(value='Между фразами')).get()
                        )
                        pattern.exclude_start = (start_action == "exclude")
                        pattern.exclude_end = (end_action == "exclude")
                        self.pdf_processor.search_patterns[variable].append(pattern)
                    else:
                        self.pdf_processor.search_patterns[variable].append(
                            SearchPattern.from_dict(patterns[i].to_dict()))

            def process_recursive_thread():
                start_time = time.time()
                processed_count = 0
                with concurrent.futures.ThreadPoolExecutor(max_workers=num_threads) as executor:
                    futures = {executor.submit(self._process_single_pdf_file, pdf_path): pdf_path
                               for pdf_path in self.files_to_process}
                    for future in concurrent.futures.as_completed(futures):
                        if self.stop_processing_flag:
                            executor.shutdown(wait=False)
                            break
                        if self.pause_processing_flag:
                            while self.pause_processing_flag:
                                time.sleep(1)
                        try:
                            data_row = future.result()
                            self.append_data_to_excel(data_row)
                            processed_count += 1
                            elapsed = time.time() - start_time
                            if processed_count > 0:
                                avg = elapsed / processed_count
                                remaining = self.total_files - processed_count
                                est_sec = avg * remaining
                                est_time = time.time() + est_sec
                                formatted = time.strftime("%d.%m.%Y %H:%M:%S", time.localtime(est_time))
                                self.root.after(0, self.estimated_time_label.config,
                                                {"text": f"Примерное время окончания: {formatted}"})
                            self.root.after(0, self.processed_count_label.config,
                                            {"text": f"Обработано файлов: {processed_count}"})
                            self.root.after(0, self.remaining_count_label.config,
                                            {"text": f"Осталось файлов: {self.total_files - processed_count}"})
                            self.root.after(0, self.progress_bar.config, {"value": processed_count})
                        except Exception as e:
                            print(f"Ошибка при обработке файла: {e}")

                self.start_button["state"] = "normal"
                self.pause_button["state"] = "disabled"
                self.stop_button["state"] = "disabled"
                messagebox.showinfo("Завершено", "Обработка PDF-файлов завершена.")

            self.processing_thread = threading.Thread(target=process_recursive_thread)
            self.processing_thread.start()

        else:
            if not (self.file_name and self.save_folder):
                messagebox.showerror("Ошибка",
                                     "Для режима 'По подпапкам' необходимо указать имя файла и папку для сохранения.")
                return
            if not self.selected_files:
                messagebox.showerror("Ошибка", "Необходимо выбрать хотя бы один PDF файл.")
                return

            self.excel_file_path = os.path.join(self.save_folder, "Baza.xlsx")
            self.subdirectories = self.list_subdirectories()
            self.processed_folders = self.load_processed_folders(self.excel_file_path)
            self.total_files = len(self.subdirectories) - len(self.processed_folders)
            self.progress_bar["maximum"] = self.total_files
            self.progress_bar["value"] = 0

            num_threads = self.num_threads_var.get()
            if num_threads <= 0:
                messagebox.showerror("Ошибка", "Количество потоков должно быть больше 0.")
                return

            self.start_button["state"] = "disabled"
            self.pause_button["state"] = "normal"
            self.stop_button["state"] = "normal"

            self.pdf_processor.search_patterns = {}
            for variable, patterns in self.search_patterns.items():
                self.pdf_processor.search_patterns[variable] = []
                for i in range(len(patterns)):
                    widgets = self.widgets.get(variable, {}).get(i, {})
                    if widgets:
                        exclude_start_list = [e.get().strip() for e in widgets.get('exclude_start_fields', []) if
                                              e.get().strip()]
                        exclude_end_list = [e.get().strip() for e in widgets.get('exclude_end_fields', []) if
                                            e.get().strip()]
                        start_action = widgets.get('start_action_var', tk.StringVar(value="none")).get()
                        end_action = widgets.get('end_action_var', tk.StringVar(value="none")).get()
                        pattern = SearchPattern(
                            start_phrase=widgets['start_entry'].get(),
                            end_phrase=widgets['end_entry'].get(),
                            include_start=(start_action == "include"),
                            include_end=(end_action == "include"),
                            text_type=widgets['type_var'].get(),
                            exclude_start_patterns=exclude_start_list,
                            exclude_end_patterns=exclude_end_list,
                            ignore_case=widgets['ignore_case_var'].get(),
                            use_exclude_start=bool(exclude_start_list),
                            use_exclude_end=bool(exclude_end_list),
                            parent_variable=widgets['parent_var'].get() or None,
                            line_mode=widgets.get('line_mode_var', tk.StringVar(value='Между фразами')).get()
                        )
                        pattern.exclude_start = (start_action == "exclude")
                        pattern.exclude_end = (end_action == "exclude")
                        self.pdf_processor.search_patterns[variable].append(pattern)
                    else:
                        self.pdf_processor.search_patterns[variable].append(
                            SearchPattern.from_dict(patterns[i].to_dict()))

            def process_subfolders_thread():
                start_time = time.time()
                processed_count = 0
                with concurrent.futures.ThreadPoolExecutor(max_workers=num_threads) as executor:
                    futures = [executor.submit(self._process_single_pdf, subdir)
                               for subdir in self.subdirectories if subdir not in self.processed_folders]
                    for future in concurrent.futures.as_completed(futures):
                        if self.stop_processing_flag:
                            executor.shutdown(wait=False)
                            break
                        if self.pause_processing_flag:
                            while self.pause_processing_flag:
                                time.sleep(1)
                        try:
                            subdir, data, error = future.result()
                            self.append_data_to_excel(data)
                            if error:
                                print(error)
                            else:
                                print(f"Папка {subdir} обработана.")
                            processed_count += 1
                            elapsed = time.time() - start_time
                            if processed_count > 0:
                                avg = elapsed / processed_count
                                remaining = self.total_files - processed_count
                                est_sec = avg * remaining
                                est_time = time.time() + est_sec
                                formatted = time.strftime("%d.%m.%Y %H:%M:%S", time.localtime(est_time))
                                self.root.after(0, self.estimated_time_label.config,
                                                {"text": f"Примерное время окончания: {formatted}"})
                            self.root.after(0, self.processed_count_label.config,
                                            {"text": f"Обработанных папок: {processed_count}"})
                            self.root.after(0, self.remaining_count_label.config,
                                            {"text": f"Оставшихся папок: {self.total_files - processed_count}"})
                            self.root.after(0, self.progress_bar.config, {"value": processed_count})
                        except Exception as e:
                            print(f"Ошибка при сохранении результатов: {e}")

                self.start_button["state"] = "normal"
                self.pause_button["state"] = "disabled"
                self.stop_button["state"] = "disabled"
                messagebox.showinfo("Завершено", "Обработка PDF-файлов завершена.")

            self.processing_thread = threading.Thread(target=process_subfolders_thread)
            self.processing_thread.start()

    def find_all_pdfs(self, root_dir):
        """Рекурсивно находит все PDF-файлы в root_dir и подпапках."""
        pdf_files = []
        for dirpath, dirnames, filenames in os.walk(root_dir):
            for f in filenames:
                if f.lower().endswith('.pdf'):
                    full_path = os.path.join(dirpath, f)
                    pdf_files.append(full_path)
        return pdf_files

    def load_processed_files(self, excel_path):
        """Загружает уже обработанные полные пути к PDF-файлам из Excel."""
        processed = set()
        if os.path.exists(excel_path):
            try:
                wb = openpyxl.load_workbook(excel_path)
                ws = wb.active
                for row in ws.iter_rows(min_row=2, values_only=True):
                    if row and row[0]:
                        processed.add(row[0])
            except Exception as e:
                print(f"Ошибка загрузки обработанных файлов: {e}")
        return processed

    def _process_single_pdf_file(self, pdf_path):
        """Обрабатывает один PDF-файл и возвращает данные для Excel."""
        try:
            pdf_document = PDFDocument(pdf_path)
            data = self.pdf_processor.process_pdf(pdf_document, self.pdf_processor.search_patterns)
            return [pdf_path, os.path.basename(pdf_path)] + data
        except Exception as e:
            error_msg = f"Ошибка обработки {pdf_path}: {e}"
            print(error_msg)
            return [pdf_path, os.path.basename(pdf_path)] + [error_msg] + [""] * (len(self.full_columns) - 2)

    def pause_processing(self):
        self.pause_processing_flag = not self.pause_processing_flag
        if self.pause_processing_flag:
            self.pause_button["text"] = "Продолжить"
        else:
            self.pause_button["text"] = "Пауза"

    def stop_processing(self):
        self.stop_processing_flag = True
        self.pause_processing_flag = False
        self.pause_button["text"] = "Пауза"

        if self.processing_thread and self.processing_thread.is_alive():
            self.processing_thread.join()

        self.start_button["state"] = "normal"
        self.pause_button["state"] = "disabled"
        self.stop_button["state"] = "disabled"

    def _process_single_pdf(self, subdirectory):
        try:
            for file_name in self.selected_files:
                pdf_path = os.path.join(self.folder_path, subdirectory, file_name)
                if os.path.exists(pdf_path):
                    pdf_document = PDFDocument(pdf_path)
                    data = [subdirectory] + self.pdf_processor.process_pdf(pdf_document,
                                                                           self.pdf_processor.search_patterns)
                    return subdirectory, data, None

            error_message = f"Ни один из выбранных файлов не найден в папке {subdirectory}"
            print(error_message)
            data = [subdirectory] + [error_message] + [""] * (len(self.full_columns) - 2)
            return subdirectory, data, error_message

        except Exception as e:
            error_message = f"Непредвиденная ошибка при обработке папки {subdirectory}: {e}"
            print(error_message)
            data = [subdirectory] + [error_message] + [""] * (len(self.full_columns) - 2)
            return subdirectory, data, error_message

    def test_pattern(self):
        file_path = filedialog.askopenfilename(title='Выберите тестовый PDF', filetypes=[("PDF files", "*.pdf")])
        if not file_path:
            return

        try:
            pdf_doc = PDFDocument(file_path)
            results = {}

            for variable in self.variable_order:
                patterns = self.search_patterns[variable]
                found_value = None

                for pattern in patterns:
                    if pattern.parent_variable:
                        continue

                    found_value = pdf_doc.search_text_with_params(pattern)
                    if found_value:
                        results[variable] = found_value
                        break

                if variable not in results:
                    results[variable] = None

            changed = True
            level = 1
            while changed and level <= 10:
                changed = False
                for variable in self.variable_order:
                    if results[variable] is not None:
                        continue

                    patterns = self.search_patterns[variable]
                    for pattern in patterns:
                        if not pattern.parent_variable:
                            continue

                        parent_value = results.get(pattern.parent_variable)
                        if parent_value:
                            found_value = pdf_doc.search_in_extracted_text(parent_value, pattern)
                            if found_value:
                                results[variable] = found_value
                                changed = True
                                break
                level += 1

            for variable in self.variable_order:
                if results.get(variable) is None:
                    results[variable] = ""

            self.show_test_results(results, file_path)

        except Exception as e:
            messagebox.showerror("Ошибка", f"Ошибка при тестировании: {str(e)}")

    def show_test_results(self, results, file_path):
        """Показывает результаты теста в красивом окне"""
        result_window = tk.Toplevel(self.root)
        result_window.title(f"Результаты тестирования - {os.path.basename(file_path)}")
        result_window.geometry("800x600")

        main_frame = ttk.Frame(result_window)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        title_label = Label(main_frame, text="Результаты поиска:", font=("Arial", 12, "bold"))
        title_label.pack(pady=(0, 10))

        results_frame = ttk.Frame(main_frame)
        results_frame.pack(fill=tk.BOTH, expand=True)

        results_canvas = tk.Canvas(results_frame)
        scrollbar = ttk.Scrollbar(results_frame, orient="vertical", command=results_canvas.yview)
        results_canvas.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        results_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        content_frame = ttk.Frame(results_canvas)
        results_canvas.create_window((0, 0), window=content_frame, anchor="nw")

        row = 0
        for variable in self.variable_order:
            result = results.get(variable, "")

            var_frame = ttk.Frame(content_frame, relief="solid", borderwidth=1)
            var_frame.grid(row=row, column=0, sticky="ew", pady=2, padx=5)
            var_frame.grid_columnconfigure(1, weight=1)

            name_label = Label(var_frame, text=f"{variable}:", font=("Arial", 10, "bold"), width=20)
            name_label.grid(row=0, column=0, sticky="w", padx=5, pady=5)

            result_text = str(result) if result else ""
            result_label = Label(var_frame, text=result_text, wraplength=500, justify=tk.LEFT)
            result_label.grid(row=0, column=1, sticky="w", padx=5, pady=5)

            if result and result != "":
                var_frame.configure(style="Success.TFrame")
                result_label.configure(foreground="green")
            else:
                result_label.configure(foreground="red")

            row += 1

        content_frame.update_idletasks()
        results_canvas.configure(scrollregion=results_canvas.bbox("all"))

        close_button = ttk.Button(main_frame, text="Закрыть", command=result_window.destroy)
        close_button.pack(pady=10)

        style = ttk.Style()
        style.configure("Success.TFrame", background="#f0fff0")

    def run(self):
        try:
            self.root.mainloop()
        except KeyboardInterrupt:
            print("Программа прервана пользователем (Ctrl+C). Закрываем GUI...")
            self.root.quit()
            self.root.destroy()
        except Exception as e:
            messagebox.showerror("Ошибка", f"Произошла ошибка: {str(e)}")
            self.root.quit()
            self.root.destroy()