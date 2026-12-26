import pytest

AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
PAGES = ["Overview", "Documents", "Ask DocuMind", "Research & Analysis", "Multi-step Research",
         "Knowledge Graph", "Evaluation & Monitoring", "Settings", "Admin Console"]


@pytest.fixture
def app(tmp_path, monkeypatch):
    from documind.config import settings
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setenv("DOCUMIND_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DOCUMIND_ADMIN_PASSWORD", "test-only-password")
    at = AppTest.from_file("../app.py", default_timeout=30).run()
    at.text_input[0].input("admin")
    at.text_input[1].input("test-only-password")
    at.button[0].click().run()
    return at


@pytest.mark.parametrize("page", PAGES)
def test_sidebar_page(app, page):
    app.sidebar.radio[0].set_value(page).run()
    assert not app.exception
    assert app.session_state["page"] == page


@pytest.mark.parametrize("key,page", [("qa_upload", "Documents"), ("qa_ask", "Ask DocuMind"),
                                      ("qa_analyse", "Research & Analysis")])
def test_quick_action(app, key, page):
    app.button(key=key).click().run()
    assert not app.exception
    assert app.session_state["page"] == page
