
from dataclasses import dataclass


@dataclass
class RegionSpec:
    """... page = номер страницы ОТНОСИТЕЛЬНО страницы якоря документа
        (1 = та же страница, где найден маркер документа)."""
    page: int = 1
    x0: float = 0.0
    y0: float = 0.0
    x1: float = 1.0
    y1: float = 1.0
    weight: int = 100
    strict: bool = False
    label: str = ""

    def to_dict(self) -> dict:
        return {
            'page': self.page,
            'x0': self.x0,
            'y0': self.y0,
            'x1': self.x1,
            'y1': self.y1,
            'weight': self.weight,
            'strict': self.strict,
            'label': self.label,
        }

    @classmethod
    def from_dict(cls, d) -> "RegionSpec":
        if isinstance(d, RegionSpec):
            return d
        if not isinstance(d, dict):
            return cls()
        return cls(
            page=int(d.get('page', 1)),
            x0=float(d.get('x0', 0.0)),
            y0=float(d.get('y0', 0.0)),
            x1=float(d.get('x1', 1.0)),
            y1=float(d.get('y1', 1.0)),
            weight=int(d.get('weight', 100)),
            strict=bool(d.get('strict', False)),
            label=str(d.get('label', '')),
        )


class SearchPattern:
    def __init__(self, start_phrase="", end_phrase="", include_start=False, include_end=False,
                 text_type="all", exclude_start_patterns=None, exclude_end_patterns=None,
                 ignore_case=True, use_exclude_start=False, use_exclude_end=False,
                 parent_variable=None, line_mode="Между фразами",
                 regions=None, use_region_only=True,
                 scope="whole",  #  whole | document | region
                 doc_type_name="",
                 use_phrases_in_region=False,):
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
        self.regions = [RegionSpec.from_dict(r) for r in (regions or [])]
        self.use_region_only = use_region_only
        self.scope = scope
        self.doc_type_name = doc_type_name
        self.use_phrases_in_region = use_phrases_in_region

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
            "line_mode": self.line_mode,
            "regions": [r.to_dict() for r in self.regions],
            "use_region_only": self.use_region_only,
            'scope': self.scope,
            'doc_type_name': self.doc_type_name,
            'use_phrases_in_region': self.use_phrases_in_region,
        }

    @classmethod
    def from_dict(cls, data):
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
            line_mode=data.get("line_mode", "Между фразами"),
            regions=data.get("regions", []),
            use_region_only=data.get("use_region_only", True),
            scope=data.get("scope", "whole"),
            doc_type_name=data.get("doc_type_name", ""),
            use_phrases_in_region=data.get('use_phrases_in_region', False),
        )
        sp.exclude_start = data.get('exclude_start', False)
        sp.exclude_end = data.get('exclude_end', False)
        return sp