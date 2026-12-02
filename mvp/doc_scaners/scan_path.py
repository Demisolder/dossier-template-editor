from pathlib import Path
from collections import defaultdict


class PathScaner:

    # Расширения, которые считаем «файлами библиотеки»
    DEFAULT_EXTS = {
        ".pdf", ".jpg", ".jpeg", ".png", ".tiff",
    }

    def scan_library(self, root: Path) -> dict[str, list[tuple[str, Path]]]:
        """Рекурсивно сканирует root и собирает {имя_папки: [имена_файлов]}."""
        exts = {e.lower() for e in self.DEFAULT_EXTS}
        library: dict[str, list[tuple[str, Path]]] = defaultdict(list)

        for file in root.rglob("*"):
            if file.is_file() and file.suffix.lower() in exts:
                library[file.parent.name].append((file.name, file))

        # сортировка для удобства
        return {folder: sorted(files) for folder, files in library.items()}


# if __name__ == "__main__":
#     ps = PathScaner()
#     path = Path(input("Укажите путь: ").strip())
#     library = ps.scan_library(path)
#
#     for folder, files in library.items():
#         print(f"\n[{folder}]  ({len(files)} файл(ов))")
#         for name in files:
#             print(f"  - {name}")