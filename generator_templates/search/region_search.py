# search/region_search.py
"""Поиск значения внутри областей (RegionSpec) на страницах OCR.

Две функции:
  search_in_regions(doc, pattern, ...)          — scope='region'
  search_in_document_regions(doc, pattern, ...) — scope='document_region'

doc — объект с полями ._ocr_pages (list[OCRPage]) и ._page_offsets.
Мутаций doc не делают.
"""
from generator_templates.search.text_search import find_text_between_words
from generator_templates.search.field_extractors import apply_text_type
from generator_templates.search.locator import bbox_from_filtered


def _extract_from_region_text(pattern, filtered_lines, region_text,
                              px0, py0, px1, py1):
    use_phrases = getattr(pattern, 'use_phrases_in_region', False)

    if not use_phrases or (not pattern.start_phrase and not pattern.end_phrase):
        if not filtered_lines:
            return ""
        rcx, rcy = (px0 + px1) / 2, (py0 + py1) / 2

        def dist(l):
            w = getattr(l, 'w', 0) or max(l.h * 4, 1.0)
            return abs((l.x + w * 0.5) - rcx) + abs(l.y - rcy)

        if pattern.text_type != "Всё":
            best, best_d = None, float('inf')
            for l in filtered_lines:
                v = apply_text_type(l.text, pattern.text_type)
                if v:
                    d = dist(l)
                    if d < best_d:
                        best, best_d = v, d
            return best or ""
        return (min(filtered_lines, key=dist).text or "").strip()

    # ← главное изменение: явный текст вместо self.text = region_text
    return find_text_between_words(
        region_text,
        pattern.start_phrase, pattern.end_phrase,
        pattern.include_start, pattern.include_end, pattern.ignore_case,
        pattern.exclude_end_patterns or [], pattern.use_exclude_end,
        exclude_start_patterns=pattern.exclude_start_patterns or [],
        use_exclude_start=pattern.use_exclude_start,
        line_mode=getattr(pattern, 'line_mode', 'Между фразами'),
    )


def search_in_regions(doc, pattern, doc_types=None, doc_start_pages=None):
    """scope='region': ищет в областях, страницы которых сдвинуты от начала документа."""
    pages = getattr(doc, '_ocr_pages', None)
    if not pages:
        return None

    doc_start = 1
    if doc_start_pages and pattern.doc_type_name:
        doc_start = doc_start_pages.get(pattern.doc_type_name, 1)
    elif doc_start_pages:
        doc_start = next(iter(doc_start_pages.values()), 1)

    for region in sorted(pattern.regions or [],
                         key=lambda r: -getattr(r, 'weight', 100)):
        rel_page = int(getattr(region, 'page', 1))
        target_page = doc_start + (rel_page - 1)
        if not (1 <= target_page <= len(pages)):
            continue
        page = pages[target_page - 1]
        pw = page.width or 1.0
        ph = page.height or 1.0
        px0, py0 = region.x0 * pw, region.y0 * ph
        px1, py1 = region.x1 * pw, region.y1 * ph

        filtered = [
            l for l in page.lines
            if (l.x <= px1 + 5
                and l.x + (getattr(l, 'w', 0) or l.h * 4) >= px0 - 5
                and l.y - l.h / 2 <= py1 + 5
                and l.y + l.h / 2 >= py0 - 5)
        ]
        if not filtered:
            continue
        region_text = "\n".join(l.text for l in filtered)
        found_text = _extract_from_region_text(
            pattern, filtered, region_text, px0, py0, px1, py1)
        if not found_text:
            continue
        value = apply_text_type(found_text, pattern.text_type)
        if not value:
            continue
        bbox = bbox_from_filtered(filtered, found_text, pw, ph)
        return {
            'value': value,
            'raw': found_text,
            'page': target_page,
            'bbox': bbox,
            'source': 'region',
            'region_weight': int(getattr(region, 'weight', 100)),
        }
    return None


def search_in_document_regions(doc, pattern, doc_types, doc_start_pages=None):
    """scope='document_region': то же, но привязка к сегменту документа.

    Отличается от search_in_regions только вычислением doc_start_page:
    если doc_start_pages не задан — берём страницу начала первого сегмента.
    """
    # Здесь нужен find_document_segments — импорт внутри функции,
    # чтобы не тянуть document_segments раньше времени.
    from generator_templates.search.document_segments import find_document_segments

    segments = find_document_segments(doc.text, doc_types,
                                      getattr(doc, '_page_offsets', []))
    ranges = segments.get(pattern.doc_type_name, [])
    if not ranges:
        return None
    pages = getattr(doc, '_ocr_pages', None)
    page_offsets = getattr(doc, '_page_offsets', [])
    if not pages or not page_offsets:
        return None

    doc_start_page = 1
    if doc_start_pages and pattern.doc_type_name in doc_start_pages:
        doc_start_page = doc_start_pages[pattern.doc_type_name]
    else:
        def page_of(pos):
            for k, (ps, pe) in enumerate(page_offsets):
                if ps <= pos <= pe:
                    return k + 1
            return 1
        doc_start_page = page_of(ranges[0][0])

    for region in sorted(pattern.regions or [],
                         key=lambda r: -getattr(r, 'weight', 100)):
        rel_page = int(getattr(region, 'page', 1))
        target_page = doc_start_page + (rel_page - 1)
        if not (1 <= target_page <= len(pages)):
            continue
        page = pages[target_page - 1]
        pw = page.width or 1.0
        ph = page.height or 1.0
        px0, py0 = region.x0 * pw, region.y0 * ph
        px1, py1 = region.x1 * pw, region.y1 * ph

        filtered = [
            l for l in page.lines
            if (l.x <= px1 + 5
                and l.x + (getattr(l, 'w', 0) or l.h * 4) >= px0 - 5
                and l.y - l.h / 2 <= py1 + 5
                and l.y + l.h / 2 >= py0 - 5)
        ]
        if not filtered:
            continue
        region_text = "\n".join(l.text for l in filtered)
        found_text = _extract_from_region_text(
            pattern, filtered, region_text, px0, py0, px1, py1)
        if not found_text:
            continue
        value = apply_text_type(found_text, pattern.text_type)
        if not value:
            continue
        bbox = bbox_from_filtered(filtered, found_text, pw, ph)
        return {
            'value': value,
            'raw': found_text, 
            'page': target_page,
            'bbox': bbox,
            'source': 'document_region',
            'region_weight': int(getattr(region, 'weight', 100)),
        }
    return None