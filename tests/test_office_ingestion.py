from openpyxl import Workbook
from pptx import Presentation
from pptx.util import Inches
from documind.store import DocumentStore


def test_xlsx_extracts_worksheet_names_and_cells(tmp_path):
    path = tmp_path / "budget.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Annual Budget"
    sheet.append(["Department", "Amount"])
    sheet.append(["Research", 125000])
    workbook.save(path)
    pages = DocumentStore(tmp_path / "store")._extract(path, "xlsx")
    assert len(pages) == 1
    assert pages[0][0] == 1
    assert "WORKSHEET: Annual Budget" in pages[0][1]
    assert "Research | 125000" in pages[0][1]


def test_pptx_extracts_slide_text_and_table(tmp_path):
    path = tmp_path / "briefing.pptx"
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(1))
    box.text = "Quarterly performance overview"
    table_shape = slide.shapes.add_table(2, 2, Inches(1), Inches(2), Inches(5), Inches(1))
    table_shape.table.cell(0, 0).text = "Metric"
    table_shape.table.cell(0, 1).text = "Value"
    table_shape.table.cell(1, 0).text = "Revenue"
    table_shape.table.cell(1, 1).text = "42"
    presentation.save(path)
    pages = DocumentStore(tmp_path / "store")._extract(path, "pptx")
    assert len(pages) == 1
    assert pages[0][0] == 1
    assert "Quarterly performance overview" in pages[0][1]
    assert "Revenue | 42" in pages[0][1]


def test_xlsx_chart_data_is_extracted(tmp_path):
    from openpyxl.chart import BarChart, Reference
    path = tmp_path / "sales_chart.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Sales"
    sheet.append(["Quarter", "Revenue"])
    sheet.append(["Q1", 10])
    sheet.append(["Q2", 20])
    chart = BarChart()
    chart.add_data(Reference(sheet, min_col=2, min_row=1, max_row=3), titles_from_data=True)
    chart.set_categories(Reference(sheet, min_col=1, min_row=2, max_row=3))
    sheet.add_chart(chart, "D2")
    workbook.save(path)
    pages = DocumentStore(tmp_path / "store")._extract(path, "xlsx")
    combined = "\n".join(text for _, text in pages)
    assert "EXCEL CHART" in combined
    assert "Q1: 10" in combined
    assert "Q2: 20" in combined


def test_pptx_chart_data_is_extracted(tmp_path):
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.util import Inches
    path = tmp_path / "chart.pptx"
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[6])
    data = CategoryChartData()
    data.categories = ["North", "South"]
    data.add_series("Orders", (12, 18))
    slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1), Inches(6), Inches(4), data)
    presentation.save(path)
    pages = DocumentStore(tmp_path / "store")._extract(path, "pptx")
    combined = "\n".join(text for _, text in pages)
    assert "POWERPOINT CHART" in combined
    assert "North: 12" in combined
    assert "South: 18" in combined
