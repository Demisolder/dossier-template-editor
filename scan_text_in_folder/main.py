# main.py
from classPDFProcessor import PDFProcessor
from classGUI import GUI
import json

if __name__ == "__main__":
    # Инициализируем с пустыми колонками, они будут установлены из GUI
    pdf_processor = PDFProcessor([])
    gui = GUI(pdf_processor)
    gui.run()