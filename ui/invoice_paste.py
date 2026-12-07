"""Dán ảnh vào uploader sẵn có, dùng cùng luồng đọc hóa đơn như chọn file."""

from pathlib import Path

from streamlit.components.v2 import component

invoice_paste = component(
    "qr_invoice_paste",
    html='<p role="status" aria-live="polite">📋 Dán ảnh hóa đơn bằng Ctrl+V (Mac: ⌘V) ở bất kỳ đâu trên trang.</p>',
    css="p { margin: 0; color: var(--st-text-color); font-size: 0.875rem; }",
    js=Path(__file__).with_suffix(".mjs").read_text(encoding="utf-8"),
)
