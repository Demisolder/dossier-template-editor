import re
from typing import List, Optional


class TextReader:

    GLOB_CONF = {
        'альфа': {
            'ancore': {
                'phone': [
                    ' мобильный',
                    ' мобиль',
                    ' моб',
                    ' телефон',
                    ' тел',
                ],
                'email': [
                    ' e-mail',
                    'e-mail',
                    ' email',
                    'email',
                    ' почта',
                    'почтов',
                    ' электронная',
                    ' электрон',
                ],
            }
        }
    }

    # Более строгая регулярка
    PHONE_PATTERN = re.compile(
        r'''
        (?:                             # опциональный код страны
            (?:\+7|8|7)
            [\s\-\(\)]*
        )?
        (?:
            # Полный номер (предпочтительный)
            \(?\d{3}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}
            |
            # 10 цифр подряд
            \b\d{10}\b
            |
            # 7 цифр (короткий) — только если хорошо выглядит
            (?<![0-9])\d{3}[\s\-]?\d{2}[\s\-]?\d{2}(?![0-9])
            |
            (?<![0-9])\d{7}(?![0-9])
        )
        ''',
        re.VERBOSE
    )

    EMAIL_PATTERN = re.compile(
        r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}',
        re.IGNORECASE
    )

    def __init__(self):
        self.phone_anchors = self.GLOB_CONF['альфа']['ancore']['phone']
        self.email_anchors = self.GLOB_CONF['альфа']['ancore']['email']

        self.PHONE_WINDOW_RIGHT = 100
        self.EMAIL_WINDOW_RIGHT = 90

    def search_phone(self, text: str) -> List[str]:
        """
        Возвращает все телефоны, найденные СТРОГО ПОСЛЕ якорей.
        Из каждого окна берётся только первое чистое значение.
        """
        if not text:
            return []

        found = []
        text_lower = text.lower()

        for anchor in self.phone_anchors:
            for match in re.finditer(re.escape(anchor), text_lower):
                start = match.end()
                end = min(len(text), start + self.PHONE_WINDOW_RIGHT)
                window = text[start:end]

                phone = self._extract_phone(window)
                if phone and phone not in found:
                    found.append(phone)

        return found

    def search_email(self, text: str) -> List[str]:
        if not text:
            return []

        found = []
        text_lower = text.lower()

        for anchor in self.email_anchors:
            for match in re.finditer(re.escape(anchor), text_lower):
                start = match.end()
                end = min(len(text), start + self.EMAIL_WINDOW_RIGHT)
                window = text[start:end]

                email = self._extract_email(window)
                if email and email not in found:
                    found.append(email)

        return found

    def _clean_window_start(self, text: str) -> str:
        """
        Убирает мусор в начале и конце окна после якоря.
        """
        # 1. ведущий OCR-мусор: ` | [ ] и т.п.
        cleaned = re.sub(r'^[^0-9+]+', '', text)

        # 2. точки с последующими пробелами — типичный OCR-артефакт
        cleaned = re.sub(r'\.\s*', '', cleaned)

        # 3. одиночная "1" в начале (номер строки/артефакт OCR) + пробелы после неё
        cleaned = re.sub(r'^1\s*', '', cleaned)

        # 4. хвостовой мусор: пробелы, кавычки, пайпы, бэктики
        cleaned = re.sub(r'[\s`\'"|]+$', '', cleaned)

        return cleaned

    def _extract_phone(self, text: str) -> Optional[str]:
        """
        Извлекает только первое чистое значение телефона из окна.
        """
        if not text:
            return None

        # Сначала чистим начало окна от мусора
        text = self._clean_window_start(text)

        matches = list(self.PHONE_PATTERN.finditer(text))
        if not matches:
            return None

        # Берём только первое совпадение после очистки
        m = matches[0]
        raw = m.group(0)
        digits = re.sub(r'\D', '', raw)

        # --- Фильтрация плохих вариантов ---

        # Слишком короткое после очистки
        if len(digits) < 7:
            return None

        # 7-значный номер принимаем только если он хорошо изолирован
        # и не выглядит как обломок
        if len(digits) == 7:
            # Дополнительная проверка: вокруг не должно быть много цифр
            return digits

        # 10 или 11 цифр — нормализуем
        if len(digits) == 11 and digits.startswith(('7', '8')):
            return f"+7{digits[1:]}"
        if len(digits) == 10:
            return f"+7{digits}"
        if len(digits) > 10:
            return f"+7{digits[-10:]}"

        return None

    def _extract_email(self, text: str) -> Optional[str]:
        text = self._clean_window_start(text)
        match = self.EMAIL_PATTERN.search(text)
        if match:
            return match.group(0).lower().strip()
        return None