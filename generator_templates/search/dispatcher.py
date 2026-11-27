# search/dispatcher.py
"""Маршрутизация поиска по pattern.scope.

search_with_location — единственная точка входа, которую дергают
editor_state.parse_dossier и PDFDocument.search_with_location.
"""
from generator_templates.search.text_search import find_text_between_words
from generator_templates.search.field_extractors import apply_text_type
from generator_templates.search.locator import locate_full_text
from generator_templates.search.region_search import search_in_regions, search_in_document_regions
from generator_templates.search.document_search import search_in_document


def _search_whole(doc, pattern):
    found = find_text_between_words(
        doc.text,
        pattern.start_phrase, pattern.end_phrase,
        pattern.include_start, pattern.include_end, pattern.ignore_case,
        pattern.exclude_end_patterns, pattern.use_exclude_end,
        exclude_start_patterns=pattern.exclude_start_patterns,
        use_exclude_start=pattern.use_exclude_start,
        line_mode=getattr(pattern, 'line_mode', 'Между фразами'),
    )
    if not found:
        return None
    value = apply_text_type(found, pattern.text_type)
    if not value:
        return None
    loc = (locate_full_text(getattr(doc, '_ocr_pages', []), value)
           or locate_full_text(getattr(doc, '_ocr_pages', []), found))
    if loc:
        return {'value': value, 'page': loc[0], 'bbox': loc[1], 'source': 'whole'}
    return {
        'value': value,
        'raw': found,
        'page': loc[0] if loc else None,
        'bbox': loc[1] if loc else None,
        'source': 'whole',
    }

def search_with_location(doc, pattern, doc_types=None, doc_start_pages=None,
                         parent_raw=None, parent_location=None):
    scope = getattr(pattern, 'scope', 'whole')
    # Если задан parent и передан его текст — ищем внутри него
    if parent_raw is not None:
        from generator_templates.search.parent_search import search_in_parent_text
        return search_in_parent_text(pattern, parent_raw, parent_location)

    # Backward-compat: scope=whole + регионы → трактуем как region
    if scope == 'whole' and getattr(pattern, 'regions', None):
        scope = 'region'

    if scope == 'global':
        # свободная переменная: поиск по всему тексту досье,
        # не зависит от банка/документов
        r = _search_whole(doc, pattern)
        if r:
            r['source'] = 'global'
        return r

    if scope == 'region':
        if not pattern.regions:
            return None
        if getattr(doc, '_ocr_pages', None):
            r = search_in_regions(doc, pattern, doc_types, doc_start_pages)
            if r:
                return r
            if getattr(pattern, 'use_region_only', True):
                return None
        # fallback в whole — как в оригинале

    if scope == 'document_region' and doc_types:
        if not pattern.regions:
            return search_in_document(doc, pattern, doc_types)
        return search_in_document_regions(doc, pattern, doc_types,
                                          doc_start_pages)

    if scope == 'document' and doc_types:
        return search_in_document(doc, pattern, doc_types)

    return _search_whole(doc, pattern)