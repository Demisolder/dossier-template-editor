# import fitz
import re
import openpyxl
from classPDFDocument import PDFDocument




class PDFProcessor:
    def __init__(self, columns):
        self.full_columns = columns  # Все колонки
        self.visible_columns = columns  # Видимые колонки
        self.search_phrases = {}
        self.search_patterns = {}

    def set_columns(self, columns):
        """Устанавливает новые колонки"""
        self.full_columns = columns
        self.visible_columns = columns

    def set_visible_columns(self, visible_columns):
        """Устанавливает видимые колонки"""
        self.visible_columns = visible_columns

    def set_search_phrases(self, search_phrases):
        """Устанавливает словарь фраз для поиска."""
        self.search_phrases = search_phrases

    def save_to_excel(self, data, file_path):
        """Сохраняет данные в Excel, фильтруя скрытые колонки"""
        try:
            # Фильтруем данные по видимым колонкам
            filtered_data = []
            for i, col in enumerate(self.full_columns):
                if col in self.visible_columns:
                    filtered_data.append(data[i] if i < len(data) else "")

            wb = openpyxl.load_workbook(file_path)
            ws = wb.active
        except FileNotFoundError:
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.append(self.visible_columns)  # Используем только видимые колонки для заголовков

        ws.append(filtered_data)  # Добавляем отфильтрованную строку
        wb.save(file_path)

    def process_pdf(self, pdf_document, search_patterns):
        # print(f"DEBUG: process_pdf вызван. Количество переменных для поиска: {len(search_patterns)}")

        # Сначала извлекаем все данные (включая скрытые)
        all_data = []
        extracted_values = {}  # Словарь для хранения найденных значений

        try:
            # Первый проход - только переменные БЕЗ родительских
            for variable, patterns in search_patterns.items():
                # print(f"DEBUG: Обработка переменной уровня 0: {variable}")
                found_value = None
                for i, pattern in enumerate(patterns):
                    if pattern.parent_variable:  # Пропускаем вложенные
                        continue
                    # print(f"DEBUG: Попытка паттерна {i + 1} для {variable}")
                    found_value = pdf_document.search_text_with_params(pattern)
                    if found_value:
                        print(f"DEBUG: Значение найдено для {variable}: '{found_value}'")
                        extracted_values[variable] = found_value
                        break
                all_data.append(found_value or f"")
                extracted_values[variable] = found_value  # Сохраняем даже если None

            # Итеративный проход для вложенных уровней (1, 2, ...)
            changed = True
            level = 1
            max_levels = 10

            while changed and level <= max_levels:
                changed = False
                # print(f"DEBUG: Начало прохода для уровня {level}")
                for variable, patterns in search_patterns.items():
                    if extracted_values.get(variable) is not None:  # Уже найдено? Скип
                        continue
                    for i, pattern in enumerate(patterns):
                        if not pattern.parent_variable:  # Только вложенные
                            continue
                        parent_value = extracted_values.get(pattern.parent_variable)
                        if not parent_value:  # Parent не найден? Скип
                            # print(f"DEBUG: Родитель {pattern.parent_variable} не найдена для {variable} на уровне {level}")
                            continue
                        # print(f"DEBUG: Вложенный поиск для {variable} в {pattern.parent_variable} на уровне {level}")
                        found_value = pdf_document.search_in_extracted_text(parent_value, pattern)
                        if found_value:
                            # print(f"DEBUG: Значение найдено для {variable}: '{found_value}' на уровне {level}")
                            # Обновляем data и extracted_values
                            var_index = list(search_patterns.keys()).index(variable)
                            all_data[var_index] = found_value
                            extracted_values[variable] = found_value
                            changed = True
                            break  # Нашли — выходим из паттернов для этой переменной
                level += 1

        except Exception as e:
            print(f"DEBUG: Ошибка при обработке PDF: {str(e)}")
            all_data = [f"Ошибка обработки: {str(e)}"] * len(self.full_columns)

        return all_data  # Возвращаем все данные, фильтрация будет при сохранении

    def _build_search_patterns(self, search_phrases):
        patterns = []
        pattern_keys = {}
        for key, phrase in search_phrases.items():
            pattern_name = key.rsplit('_', 1)[0]  # Получаем имя переменной без индекса
            if pattern_name not in pattern_keys:
                pattern_keys[pattern_name] = []
            pattern_keys[pattern_name].append(phrase)
        for key in pattern_keys:
            patterns.append({'phrases': pattern_keys[key]})
        return patterns

    def load_processed_folders(self, file_path):
        processed_folders = set()
        try:
            wb = openpyxl.load_workbook(file_path)
            ws = wb.active
            for row in ws.iter_rows(min_row=2, values_only=True):
                if row and row[0]:  # проверяем, что строка не пустая и первый элемент существует
                    processed_folders.add(row[0])
        except FileNotFoundError:
            print(f"Файл {file_path} не найден. Будет создан новый файл.")  # Информационное сообщение
        except Exception as e:
            print(f"Ошибка при загрузке обработанных папок из {file_path}: {e}")

        return processed_folders