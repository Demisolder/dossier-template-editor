# search/document_segments.py
"""Границы сегментов документов в общем тексте досье.

find_document_segments(text, doc_types, page_offsets) -> {name: [(start,end),...]}
compute_segment_end(...) — сколько тянется документ от своего маркера.
"""


def compute_segment_end(text_len, start_pos, doc_type, boundaries, idx,
                        page_offsets):
    """Конец сегмента документа с учётом page_span_mode и ближайшего следующего маркера."""
    mode = getattr(doc_type, 'page_span_mode', 'until_next')
    count = getattr(doc_type, 'page_span_count', 1) or 1

    next_boundary = None
    for j in range(idx + 1, len(boundaries)):
        if boundaries[j][0] > start_pos:
            next_boundary = boundaries[j][0]
            break
    default_end = next_boundary if next_boundary is not None else text_len

    if mode == 'until_next' or not page_offsets:
        return default_end

    page_idx = None
    for k, (ps, pe) in enumerate(page_offsets):
        if ps <= start_pos <= pe:
            page_idx = k
            break
    if page_idx is None:
        return default_end

    if mode == 'end_of_page':
        hard_end = page_offsets[page_idx][1]
    elif mode == 'page_count':
        target = min(page_idx + count - 1, len(page_offsets) - 1)
        hard_end = page_offsets[target][1]
    else:
        hard_end = default_end
    return min(hard_end, default_end)


def find_document_segments(text, doc_types, page_offsets=None):
    """Возвращает {doc_type_name: [(start_idx, end_idx), ...]}."""
    if not doc_types or not text:
        return {}
    text_lower = text.lower()

    boundaries = []
    for dt in doc_types:
        pats = dt.variables.get(dt.anchor_variable, [])
        if not pats or not pats[0].start_phrase:
            continue
        ml = pats[0].start_phrase.lower()
        pos = text_lower.find(ml)
        while pos >= 0:
            boundaries.append((pos, dt.name, dt))
            pos = text_lower.find(ml, pos + 1)
    boundaries.sort(key=lambda x: x[0])

    segments: dict = {}
    for i, (start_pos, name, dt) in enumerate(boundaries):
        end = compute_segment_end(len(text), start_pos, dt,
                                  boundaries, i, page_offsets)
        segments.setdefault(name, []).append((start_pos, end))
    return segments