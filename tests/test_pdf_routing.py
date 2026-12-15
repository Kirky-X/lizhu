"""Offline checks for the PDF upload boundary; never contact MinerU."""

import importlib.util
from pathlib import Path
import sys
from unittest.mock import MagicMock, Mock

import pytest


@pytest.fixture
def parser(monkeypatch):
    path = Path(__file__).resolve().parents[1] / "scripts/pdf-parse/main.py"
    spec = importlib.util.spec_from_file_location("lizhu_pdf", path)
    module = importlib.util.module_from_spec(spec)
    # Keep the routing tests runnable even if PDF dependencies aren't installed.
    monkeypatch.setitem(sys.modules, "pymupdf", Mock())
    monkeypatch.setitem(sys.modules, "requests", None)
    spec.loader.exec_module(module)
    module.MINERU_API_KEY = "test-key"
    module.parse_with_mineru = Mock(return_value="remote")
    return module


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "paper.pdf"
    path.write_bytes(b"%PDF")
    return str(path)


@pytest.mark.parametrize("mode", ["light", "auto"])
def test_empty_page_is_not_success_and_does_not_upload(parser, source, mode, tmp_path):
    out = tmp_path / "existing.md"
    out.write_text("keep")
    page = Mock()
    page.get_text.return_value = " "
    page.get_links.return_value = []
    doc = MagicMock()
    doc.__len__.return_value = 1
    doc.__getitem__.side_effect = lambda i: [page][i]
    parser.fitz.open.return_value = doc
    assert parser.parse_pdf(source, mode, output_path=str(out), extract_images=False) == ""
    parser.parse_with_mineru.assert_not_called()
    assert out.read_text() == "keep"


def recommend(parser, mode):
    parser.detect_document_type = Mock(return_value={
        "type": "paper", "text_quality": "poor", "recommended_mode": mode,
        "has_images": False, "has_formulas": True,
    })


@pytest.mark.parametrize("recommended", ["mineru-light", "mineru-precision"])
def test_remote_recommendation_is_not_permission(parser, source, recommended):
    recommend(parser, recommended)
    parser.parse_with_pymupdf = Mock(return_value="local")
    assert parser.parse_pdf(source) == "local"
    parser.parse_with_mineru.assert_not_called()


@pytest.mark.parametrize(("mode", "remote"), [
    ("mineru-light", "light"), ("mineru-precision", "precision"),
])
def test_explicit_remote_still_works(parser, source, mode, remote):
    assert parser.parse_pdf(source, mode, language="en") == "remote"
    parser.parse_with_mineru.assert_called_once_with(source, remote, "en", None)


@pytest.mark.parametrize("recommended", ["light", "mineru-precision"])
def test_authorized_auto_uses_remote_once(parser, source, recommended):
    recommend(parser, recommended)
    parser.parse_with_pymupdf = Mock(return_value="")
    assert parser.parse_pdf(source, allow_remote=True, language="en") == "remote"
    parser.parse_with_mineru.assert_called_once_with(source, "precision", "en", None)


def test_light_mode_cannot_be_overridden(parser, source, monkeypatch):
    parser.parse_with_pymupdf = Mock(return_value="")
    assert parser.parse_pdf(source, "light", allow_remote=True) == ""
    monkeypatch.setattr(sys, "argv", ["main.py", source, "--mode", "light", "--allow-remote"])
    with pytest.raises(SystemExit) as result:
        parser.main()
    assert result.value.code == 2
    parser.parse_with_mineru.assert_not_called()
