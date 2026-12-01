# cli.py
import argparse, logging, sys
from generator_templates.core.bank_template import TemplateLibrary
from generator_templates.core.document_type import DocumentTypeLibrary
from generator_templates.scanning.dossier_scanner import scan_root
from generator_templates.scanning.batch_runner import run_dossiers
from generator_templates.report.xlsx_writer import write_xlsx
from generator_templates.ui.editor_state import EditorState   # ← импорт без tkinter


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--templates", default="templates")
    ap.add_argument("--doc-types", default="doc_types")
    ap.add_argument("--cache", default=".ocr_cache")
    ap.add_argument("--log", default="run.log")
    args = ap.parse_args(argv)

    logging.basicConfig(filename=args.log, level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")

    state = EditorState()   # внутри уже свои TemplateLibrary и OCR
    # ⚠️ проверить, что EditorState.__init__ не тянет Tk — сейчас не тянет,
    #    только UnifiedOCR и *Library. Это ок.
    dossiers, errors = scan_root(args.input, state.bank_library)
    logging.info("dossiers=%d errors=%d", len(dossiers), len(errors))

    rows, run_errors = run_dossiers(state, dossiers)
    write_xlsx(rows, errors + run_errors, args.output)
    logging.info("rows=%d output=%s", len(rows), args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())