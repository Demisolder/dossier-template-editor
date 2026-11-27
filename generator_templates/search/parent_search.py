# search/parent_search.py
"""Поиск значения внутри уже найденного значения другой переменной.

Используется, когда у SearchPattern задан parent_variable.
Регионы и scope игнорируются — поиск идёт по parent_raw (сырому тексту,
который нашёл родитель ДО apply_text_type).
"""
from pydoc import doc
from generator_templates.search.text_search import find_text_between_words
from generator_templates.search.field_extractors import apply_text_type
from generator_templates.search.locator import locate_full_text


def search_in_parent_text(pattern, parent_raw, parent_location):
    """Ищет pattern внутри parent_raw.

    parent_raw — то, что вернул find_text_between_words для родителя
                 (до apply_text_type).
    parent_location — dict {'page', 'bbox'} от родителя, чтобы пробросить
                      их в результат (для подсветки).
    """
    if not parent_raw:
        return None
    found = find_text_between_words(
        parent_raw,
        pattern.start_phrase, pattern.end_phrase,
        pattern.include_start, pattern.include_end, pattern.ignore_case,
        pattern.exclude_end_patterns or [], pattern.use_exclude_end,
        exclude_start_patterns=pattern.exclude_start_patterns or [],
        use_exclude_start=pattern.use_exclude_start,
        line_mode=getattr(pattern, 'line_mode', 'Между фразами'),
    )
    if not found:
        return None
    value = apply_text_type(found, pattern.text_type)
    if not value:
        return None

    loc = locate_full_text(getattr(doc, '_ocr_pages', []), value)
    if loc:
        return {'value': value, 'raw': found,
                'page': loc[0], 'bbox': loc[1], 'source': 'parent'}
    # fallback на bbox родителя
    return {'value': value, 'raw': found,
            'page': (parent_location or {}).get('page'),
            'bbox': (parent_location or {}).get('bbox'),
            'source': 'parent'}
