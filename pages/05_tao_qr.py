"""Trang tạo mã QR VietQR thủ công — chọn tài khoản có sẵn, nhập số tiền và
nội dung chuyển khoản (có thể để trống), rồi tạo QR."""

from __future__ import annotations

import streamlit as st

from src.auth import get_current_user
from src.config import VietQrAccount
from src.invoice_pdf_reader import parse_invoice_pdf
from src.invoice_vision import parse_invoice_image
from src.session import get_config
from src.vietqr import (
    build_vietqr_image_url,
    format_amount_input,
    get_accounts_for_seller,
    parse_amount_input,
)
from ui import apply_global_styles, render_feature_top_bar, render_section_header
from ui.invoice_paste import invoice_paste

# Mã ngân hàng VietQR phổ biến, chỉ để gợi ý khi nhập tài khoản thủ công
# (danh sách đầy đủ: https://api.vietqr.io/v2/banks).
_COMMON_BANK_CODES = (
    "VCB (Vietcombank), MB (MBBank), ACB, TPB (TPBank), VIB, SHB, "
    "VPB (VPBank), MSB, OCB, BIDV, TCB (Techcombank), AGRIBANK, "
    "STB (Sacombank), VBA, ICB (VietinBank)"
)

st.set_page_config(
    page_title="Tạo QR", page_icon="💳", layout="wide", initial_sidebar_state="expanded"
)
apply_global_styles()

config = get_config()
user = get_current_user(config, session_email=st.session_state.get("user_email"))

# Trang này không cần dữ liệu Google Sheets; bỏ qua giá trị trả về (nút Cập nhật).
render_feature_top_bar(active="tao_qr", config=config, user=user)

account_keys = list(config.vietqr.accounts.keys())
_MANUAL_OPTION = "__manual__"
matched_account_keys: list[str] = []


def _format_account(key: str) -> str:
    if key == _MANUAL_OPTION:
        return "✏️ Nhập tài khoản khác..."
    acc = config.vietqr.accounts[key]
    base = acc.label or f"{acc.bank_id} - {acc.account_no}"
    label = f"{base} — {acc.bank_id} {acc.account_no}" if acc.label else base
    label = f"{label} ({acc.account_name})" if acc.account_name else label
    return f"⭐ {label}" if key in matched_account_keys else label


def _reformat_amount() -> None:
    st.session_state["manual_qr_amount"] = format_amount_input(
        parse_amount_input(st.session_state["manual_qr_amount"])
    )


if "manual_qr_amount" not in st.session_state:
    st.session_state["manual_qr_amount"] = format_amount_input(0)

render_section_header(
    "1. Tải hóa đơn lên (tùy chọn)",
    "Chọn PDF hoặc ảnh JPG/PNG/WebP hóa đơn — app đọc số tiền và gợi ý tài khoản, "
    "bạn chỉ cần kiểm tra và bấm Tạo mã QR.",
)

with st.container(border=True):
    uploaded_invoice = st.file_uploader(
        "File PDF hoặc ảnh hóa đơn",
        type=["pdf", "jpg", "jpeg", "png", "webp"],
        key="qr_invoice_upload",
        label_visibility="collapsed",
    )
    invoice_paste(key="qr_invoice_paste", height="content")

    if uploaded_invoice is not None:
        if st.session_state.get("_qr_invoice_file_id") != uploaded_invoice.file_id:
            # File mới (khác lần upload trước) — đọc và điền lại. Nếu cùng file
            # (rerun do thao tác khác trên trang) thì không ghi đè giá trị người
            # dùng đã chỉnh sửa thủ công sau đó.
            st.session_state["_qr_invoice_file_id"] = uploaded_invoice.file_id
            st.session_state["manual_qr_amount"] = format_amount_input(0)
            st.session_state["manual_qr_account"] = _MANUAL_OPTION
            st.session_state["_qr_invoice_ai"] = False
            st.session_state["qr_ai_confirmed"] = False
            is_pdf = uploaded_invoice.name.lower().endswith(".pdf")
            st.session_state["_qr_invoice_parsed"] = (
                parse_invoice_pdf(uploaded_invoice.getvalue()) if is_pdf and uploaded_invoice.size <= 20 * 1024 * 1024 else None
            )
            parsed = st.session_state["_qr_invoice_parsed"]
            if parsed is not None and parsed.error is None:
                if parsed.total_payment is not None:
                    st.session_state["manual_qr_amount"] = format_amount_input(parsed.total_payment)
                matched = get_accounts_for_seller(parsed.seller_name, config)
                if matched:
                    st.session_state["manual_qr_account"] = matched[0].key

        parsed = st.session_state.get("_qr_invoice_parsed")
        needs_ai = parsed is None or parsed.error or not parsed.seller_name or parsed.total_payment is None
        if needs_ai:
            st.caption("AI gửi ảnh hóa đơn tới Xkiro để đọc tên bên bán và số tiền. PDF scan chỉ đọc trang đầu và trang cuối. Tối đa 20 MB, PDF tối đa 30 trang.")
            if st.button("Đọc hóa đơn bằng AI", key="qr_read_ai"):
                with st.spinner("AI đang đọc hóa đơn…"):
                    parsed = parse_invoice_image(
                        uploaded_invoice.getvalue(), is_pdf=uploaded_invoice.name.lower().endswith(".pdf")
                    )
                st.session_state["_qr_invoice_parsed"] = parsed
                st.session_state["_qr_invoice_ai"] = parsed.error is None
                st.session_state["qr_ai_confirmed"] = False
                if parsed.error is None:
                    if parsed.total_payment is not None:
                        st.session_state["manual_qr_amount"] = format_amount_input(parsed.total_payment)
                    matched = get_accounts_for_seller(parsed.seller_name, config)
                    if matched:
                        st.session_state["manual_qr_account"] = matched[0].key
        if parsed is not None and parsed.error:
            st.warning(f"⚠️ {parsed.error}")
        elif parsed is not None:
            matched_account_keys = [acc.key for acc in get_accounts_for_seller(parsed.seller_name, config)]
            info_lines = [f"**Đơn vị bán hàng:** {parsed.seller_name or '(không nhận diện được)'}"]
            if parsed.total_payment is not None:
                info_lines.append(f"**Tổng thanh toán:** {parsed.total_payment:,.0f}đ (đã điền vào ô Số tiền bên dưới)")
            if matched_account_keys:
                info_lines.append(f"**Tài khoản gợi ý (⭐):** {len(matched_account_keys)} tài khoản, đã chọn sẵn tài khoản đầu tiên bên dưới.")
            else:
                info_lines.append("**Tài khoản gợi ý:** không tìm thấy tài khoản khớp với đơn vị bán hàng — vui lòng chọn thủ công bên dưới.")
            st.success("  \n".join(info_lines))
            if parsed.total_payment is not None and parsed.total_before_vat is not None and parsed.vat_amount is not None:
                if abs(parsed.total_payment - parsed.total_before_vat - parsed.vat_amount) > 2:
                    st.warning("Tổng thanh toán không khớp Cộng tiền hàng + Thuế. Đối chiếu hóa đơn và sửa số tiền trước khi tạo QR.")
            if st.session_state.get("_qr_invoice_ai"):
                st.checkbox("Tôi đã đối chiếu số tiền và tài khoản nhận với hóa đơn.", key="qr_ai_confirmed")
    else:
        st.session_state.pop("_qr_invoice_file_id", None)
        st.session_state.pop("_qr_invoice_parsed", None)
        st.session_state.pop("_qr_invoice_ai", None)

render_section_header("2. Thông tin QR", "Chọn tài khoản nhận tiền, nhập số tiền và nội dung chuyển khoản.")

with st.container(border=True):
    # Tài khoản khớp với hóa đơn vừa tải lên (nếu có) được đẩy lên đầu danh sách
    # để dễ chọn; tài khoản cá nhân vẫn hiện đầy đủ phía sau cho lựa chọn thủ công.
    ordered_account_keys = matched_account_keys + [k for k in account_keys if k not in matched_account_keys]
    selected_account_key = st.selectbox(
        "Tài khoản nhận tiền",
        [_MANUAL_OPTION] + ordered_account_keys,
        format_func=_format_account,
        key="manual_qr_account",
    )

    manual_bank_id = manual_account_no = manual_account_name = ""
    if selected_account_key == _MANUAL_OPTION:
        st.caption(f"Mã ngân hàng VietQR thường gặp: {_COMMON_BANK_CODES}.")
        manual_col1, manual_col2 = st.columns([1, 2])
        with manual_col1:
            manual_bank_id = st.text_input(
                "Mã ngân hàng (VD: VCB, MB, ACB...)", key="manual_qr_bank_id"
            ).strip()
        with manual_col2:
            manual_account_no = st.text_input(
                "Số tài khoản", key="manual_qr_account_no"
            ).strip()
        manual_account_name = st.text_input(
            "Tên chủ tài khoản (tùy chọn)", key="manual_qr_account_name"
        ).strip()

    st.text_input(
        "Số tiền",
        key="manual_qr_amount",
        on_change=_reformat_amount,
    )
    transfer_content = st.text_input(
        "Nội dung chuyển khoản (để trống cũng được)",
        key="manual_qr_content",
    )

    manual_invalid = selected_account_key == _MANUAL_OPTION and not (
        manual_bank_id and manual_account_no
    )
    generate_clicked = st.button(
        "🔲 Tạo mã QR",
        type="primary",
        key="manual-qr-generate-btn",
        disabled=manual_invalid or (st.session_state.get("_qr_invoice_ai", False) and not st.session_state.get("qr_ai_confirmed", False)),
    )
    if manual_invalid:
        st.caption("⚠️ Nhập đủ Mã ngân hàng và Số tài khoản để tạo QR.")

if generate_clicked:
    amount = parse_amount_input(st.session_state["manual_qr_amount"])
    if selected_account_key == _MANUAL_OPTION:
        account = VietQrAccount(
            key=_MANUAL_OPTION,
            bank_id=manual_bank_id,
            account_no=manual_account_no,
            account_name=manual_account_name,
        )
        account_label = f"{manual_bank_id} - {manual_account_no}"
        if manual_account_name:
            account_label += f" ({manual_account_name})"
    else:
        account = config.vietqr.accounts[selected_account_key]
        account_label = _format_account(selected_account_key)

    url = build_vietqr_image_url(
        account,
        amount=amount,
        add_info=transfer_content.strip(),
        template=config.vietqr.template,
    )
    render_section_header("Kết quả")
    caption = f"{account_label} — {amount:,.0f}đ"
    if transfer_content.strip():
        caption += f" — {transfer_content.strip()}"
    st.image(url, caption=caption)
