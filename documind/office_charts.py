"""Deterministic extraction of embedded Excel and PowerPoint chart data."""
import re


def _cell_values(formula, workbook):
    if not formula:
        return []
    match = re.search(r"(?:'([^']+)'|([^!]+))!\$?([A-Z]+)\$?(\d+)(?::\$?([A-Z]+)\$?(\d+))?", str(formula))
    if not match:
        return []
    sheet_name = match.group(1) or match.group(2)
    start_col, start_row, end_col, end_row = match.group(3), int(match.group(4)), match.group(5), int(match.group(6) or match.group(4))
    sheet = workbook[sheet_name]
    from openpyxl.utils.cell import column_index_from_string
    c1, c2 = column_index_from_string(start_col), column_index_from_string(end_col or start_col)
    return [sheet.cell(row, col).value for row in range(start_row, end_row + 1) for col in range(c1, c2 + 1)]


def extract_xlsx_charts(path):
    from openpyxl import load_workbook
    wb_formula = load_workbook(path, read_only=False, data_only=False)
    wb_values = load_workbook(path, read_only=False, data_only=True)
    found = []
    try:
        for sheet in wb_formula.worksheets:
            for index, chart in enumerate(getattr(sheet, "_charts", []), 1):
                series_data = []
                for series in chart.series:
                    val_ref = getattr(getattr(series, "val", None), "numRef", None) or getattr(getattr(series, "val", None), "strRef", None)
                    cat_ref = getattr(getattr(series, "cat", None), "numRef", None) or getattr(getattr(series, "cat", None), "strRef", None)
                    name_ref = getattr(getattr(series, "tx", None), "strRef", None)
                    values = _cell_values(getattr(val_ref, "f", None), wb_values) if val_ref else []
                    categories = _cell_values(getattr(cat_ref, "f", None), wb_values) if cat_ref else []
                    names = _cell_values(getattr(name_ref, "f", None), wb_values) if name_ref else []
                    if not names and getattr(getattr(series, "tx", None), "v", None) is not None:
                        names = [series.tx.v]
                    series_data.append({"name": names[0] if names else f"Series {len(series_data)+1}", "categories": categories, "values": values})
                title = ""
                try:
                    title = " ".join(run.text for para in chart.title.tx.rich.p for run in para.r) if chart.title and chart.title.tx and chart.title.tx.rich else ""
                except Exception:
                    pass
                found.append({"chart": index, "worksheet": sheet.title, "type": type(chart).__name__, "title": title, "series": series_data})
    finally:
        wb_formula.close(); wb_values.close()
    return found


def extract_pptx_charts(path):
    from pptx import Presentation
    presentation = Presentation(path)
    found = []
    for slide_no, slide in enumerate(presentation.slides, 1):
        chart_no = 0
        for shape in slide.shapes:
            if not getattr(shape, "has_chart", False):
                continue
            chart_no += 1
            chart = shape.chart
            series_data = []
            for series in chart.series:
                try:
                    categories = [str(point.label) for point in series.points]
                except Exception:
                    categories = []
                try:
                    values = list(series.values)
                except Exception:
                    values = []
                series_data.append({"name": str(series.name), "categories": categories, "values": values})
            found.append({"chart": chart_no, "slide": slide_no, "type": str(chart.chart_type), "title": "", "series": series_data})
    return found
