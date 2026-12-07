import io
from unittest.mock import Mock

import pytest
from PIL import Image

from src.invoice_vision import _amount, _image_bytes, parse_invoice_image


def image_bytes(fmt="PNG"):
    output = io.BytesIO()
    Image.new("RGB", (80, 120), "white").save(output, format=fmt)
    return output.getvalue()


@pytest.mark.parametrize("value, expected", [
    ("11.094.062,4", 11094062), ("11.094.062,6", 11094063),
    ("4,850,064", 4850064), (4850064.5, 4850065),
    (-20, None), ("-20", None), (True, None), ("NaN", None),
    (float("inf"), None), ("MST 123456", None), ({}, None),
    ("999999999999999", None), (None, None),
])
def test_amount(value, expected):
    assert _amount(value) == expected


def test_validate_and_resize_image():
    with Image.open(io.BytesIO(_image_bytes(image_bytes()))) as image:
        assert image.format == "JPEG"
    with pytest.raises(ValueError):
        _image_bytes(b"")
    with pytest.raises(ValueError):
        _image_bytes(b"x" * (20 * 1024 * 1024 + 1))
    with pytest.raises(OSError):
        _image_bytes(b"not an image")


def test_scanned_pdf_first_and_last_pages():
    output = io.BytesIO()
    Image.new("RGB", (80, 120), "white").save(
        output, format="PDF", save_all=True, append_images=[Image.new("RGB", (80, 120), "gray")]
    )
    with Image.open(io.BytesIO(_image_bytes(output.getvalue(), is_pdf=True))) as image:
        assert image.height == 2 * image.width * 120 / 80


def configure(monkeypatch):
    monkeypatch.setenv("XKIRO_API_KEY", "test-secret")
    monkeypatch.setenv("XKIRO_BASE_URL", "https://x.test/v1/")
    monkeypatch.setenv("INVOICE_VISION_MODEL", "removed")
    monkeypatch.setenv("INVOICE_VISION_FALLBACK_MODEL", "working,working")


def reply(content):
    return Mock(ok=True, status_code=200, json=lambda: {"choices": [{"message": {"content": content}}]})


@pytest.mark.parametrize("first", [Mock(ok=False, status_code=404), Mock(ok=False, status_code=429), reply("not JSON"), reply('{"totalPayment": -20}')])
def test_fallback_and_no_ai_bank_account(monkeypatch, first):
    configure(monkeypatch)
    post = Mock(side_effect=[first, reply('```json\n{"sellerName":"VC EXPRESS","totalPayment":"4.850.064","totalBeforeVat":"4.490.800","vatAmount":"359.264","accountNo":"untrusted"}\n```')])
    monkeypatch.setattr("src.invoice_vision.requests.post", post)
    parsed = parse_invoice_image(image_bytes())
    assert parsed.error is None
    assert parsed.seller_name == "VC EXPRESS"
    assert parsed.total_payment == 4850064
    assert parsed.total_before_vat + parsed.vat_amount == parsed.total_payment
    assert not hasattr(parsed, "account_no")
    assert post.call_count == 2
    assert post.call_args.args[0] == "https://x.test/v1/chat/completions"
    assert post.call_args.kwargs["json"]["model"] == "working"
    assert post.call_args.kwargs["timeout"] == (10, 45)


def test_missing_key_never_calls_provider(monkeypatch):
    monkeypatch.delenv("XKIRO_API_KEY", raising=False)
    post = Mock()
    monkeypatch.setattr("src.invoice_vision.requests.post", post)
    assert "XKIRO_API_KEY" in parse_invoice_image(image_bytes()).error
    post.assert_not_called()


def test_bad_key_stops_without_exposing_secret(monkeypatch):
    configure(monkeypatch)
    post = Mock(return_value=Mock(ok=False, status_code=401))
    monkeypatch.setattr("src.invoice_vision.requests.post", post)
    parsed = parse_invoice_image(image_bytes())
    assert parsed.error and "test-secret" not in parsed.error
    assert post.call_count == 1


def test_network_failure_tries_fallback(monkeypatch):
    import requests

    configure(monkeypatch)
    post = Mock(side_effect=[requests.Timeout(), requests.Timeout()])
    monkeypatch.setattr("src.invoice_vision.requests.post", post)
    assert parse_invoice_image(image_bytes()).error
    assert post.call_count == 2


def test_qr_page_reads_image_confirms_and_clears_previous_invoice(monkeypatch):
    from types import SimpleNamespace

    from streamlit.testing.v1 import AppTest

    from src.invoice_pdf_reader import ParsedInvoice
    from src.vietqr import parse_amount_input

    upload = SimpleNamespace(file_id="first", name="invoice.png", size=100, getvalue=image_bytes)
    monkeypatch.setattr("streamlit.page_link", lambda *args, **kwargs: None)
    monkeypatch.setattr("streamlit.file_uploader", lambda *args, **kwargs: upload)
    show_image = Mock()
    monkeypatch.setattr("streamlit.image", show_image)
    reader = Mock(return_value=ParsedInvoice(
        seller_name="VC EXPRESS", total_payment=4850064, total_before_vat=4490800, vat_amount=359264
    ))
    monkeypatch.setattr("src.invoice_vision.parse_invoice_image", reader)
    page = AppTest.from_file("pages/05_tao_qr.py", default_timeout=15).run()
    assert not page.exception
    page.button(key="qr_read_ai").click().run()
    assert not page.exception
    assert parse_amount_input(page.session_state["manual_qr_amount"]) == 4850064
    assert page.button(key="manual-qr-generate-btn").disabled
    page.checkbox(key="qr_ai_confirmed").check().run()
    assert not page.exception
    assert not page.button(key="manual-qr-generate-btn").disabled
    page.button(key="manual-qr-generate-btn").click().run()
    assert not page.exception
    assert "amount=4850064" in show_image.call_args.args[0]
    upload.file_id = "second"
    page.run()
    assert not page.exception
    assert parse_amount_input(page.session_state["manual_qr_amount"]) == 0
    assert page.session_state["manual_qr_account"] == "__manual__"
    assert not page.session_state["qr_ai_confirmed"]
    assert reader.call_count == 1
