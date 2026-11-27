# search/locator.py
"""Сопоставление найденного текста с координатами на странице.

Даёт (page_num, bbox_norm 0..1) для подсветки в RegionCanvas.
"""


def bbox_from_filtered(lines, needle, page_w, page_h):
    """bbox (0..1) по строкам, где встречается needle. Если не нашли — по всем строкам."""
    if not lines:
        return None
    n = ' '.join(needle.split()).lower()
    if not n:
        return None
    matched = []
    for l in lines:
        ln = ' '.join(l.text.split()).lower()
        if n in ln or ln in n:
            matched.append(l)
        elif len(n) > 10 and n[:10] in ln:
            matched.append(l)
    if not matched:
        matched = lines
    px0 = min(l.x for l in matched)
    px1 = max(l.x + (getattr(l, 'w', 0) or l.h * 4) for l in matched)
    py0 = min(l.y - l.h / 2 for l in matched)
    py1 = max(l.y + l.h / 2 for l in matched)
    return (
        max(0.0, px0 / page_w), max(0.0, py0 / page_h),
        min(1.0, px1 / page_w), min(1.0, py1 / page_h),
    )


def locate_full_text(pages, found_text):
    """Ищет found_text в OCRLine по всем страницам. (page_num, bbox_norm) | None."""
    if not pages:
        return None
    needle = ' '.join(found_text.split()).lower()
    if not needle:
        return None
    variants = [needle]
    first_line = needle.split('\n')[0].strip()
    if first_line and first_line != needle:
        variants.append(first_line)
    if len(needle) > 20:
        variants.append(needle[:20])
    for page in pages:
        pw = page.width or 1.0
        ph = page.height or 1.0
        for line in page.lines:
            ln = ' '.join(line.text.split()).lower()
            for v in variants:
                if v in ln:
                    x1 = line.x + (getattr(line, 'w', 0) or line.h * 4)
                    return (page.page_num, (
                        max(0.0, line.x / pw),
                        max(0.0, (line.y - line.h / 2) / ph),
                        min(1.0, x1 / pw),
                        min(1.0, (line.y + line.h / 2) / ph),
                    ))
    return None