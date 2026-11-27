# search/document_search.py
"""Поиск значения внутри сегмента документа (scope='document')."""
from generator_templates.search.text_search import find_text_between_words
from generator_templates.search.field_extractors import apply_text_type
from generator_templates.search.locator import locate_full_text
from generator_templates.search.document_segments import find_document_segments


def search_in_document(doc, pattern, doc_types):
    segments = find_document_segments(
        doc.text, doc_types, getattr(doc, '_page_offsets', []))
    ranges = segments.get(pattern.doc_type_name, [])
    if not ranges:
        return None

    for (start, end) in ranges:
        segment_text = doc.text[start:end]
        found = find_text_between_words(
            segment_text,
            pattern.start_phrase, pattern.end_phrase,
            pattern.include_start, pattern.include_end, pattern.ignore_case,
            pattern.exclude_end_patterns or [], pattern.use_exclude_end,
            exclude_start_patterns=pattern.exclude_start_patterns or [],
            use_exclude_start=pattern.use_exclude_start,
            line_mode=getattr(pattern, 'line_mode', 'Между фразами'),
        )
        if not found:
            continue
        value = apply_text_type(found, pattern.text_type)
        if not value:
            continue
        loc = locate_full_text(getattr(doc, '_ocr_pages', []), value)
        return {
            'value': value,
            'raw': found,
            'page': loc[0] if loc else None,
            'bbox': loc[1] if loc else None,
            'source': 'document',
        }
    return None