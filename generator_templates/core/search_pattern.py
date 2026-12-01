


class SearchPattern:
    def __init__(self, start_phrase="", end_phrase="", include_start=False, include_end=False,
                 text_type="all", exclude_start_patterns=None, exclude_end_patterns=None,
                 ignore_case=True, use_exclude_start=False, use_exclude_end=False,
                 parent_variable=None, line_mode="Между фразами",
                 scope="whole",  # whole | document | global
                 doc_type_name=""):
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
        self.scope = scope
        self.doc_type_name = doc_type_name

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
            'scope': self.scope,
            'doc_type_name': self.doc_type_name,
        }

    @classmethod
    def from_dict(cls, data):
        if not data.get('include_start', False) and not data.get('exclude_start', False):
            data['include_start'] = True
        if not data.get('include_end', False) and not data.get('exclude_end', False):
            data['include_end'] = True

        # Старые шаблоны могли иметь scope=region/document_region — приводим к document/whole
        scope = data.get('scope', 'whole')
        if scope in ('region', 'document_region'):
            scope = 'document' if data.get('doc_type_name') else 'whole'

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
            scope=scope,
            doc_type_name=data.get("doc_type_name", ""),
        )
        sp.exclude_start = data.get('exclude_start', False)
        sp.exclude_end = data.get('exclude_end', False)
        return sp
