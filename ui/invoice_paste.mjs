export default function ({ parentElement }) {
  const status = parentElement.querySelector('[role="status"]');
  const paste = (event) => {
    const item = Array.from(event.clipboardData?.items || []).find(
      item => item.kind === 'file' && /^image\/(png|jpeg|webp)$/.test(item.type)
    );
    if (!item) return;
    const file = item.getAsFile();
    if (!file) return;
    const input = document.querySelector('[data-testid="stFileUploader"] input[type="file"]');
    if (!input || input.disabled) return;
    event.preventDefault();
    if (file.size > 20 * 1024 * 1024) {
      status.textContent = 'Ảnh quá lớn. Vui lòng dùng ảnh tối đa 20 MB.';
      return;
    }
    // shortcut: dùng input của uploader Streamlit; kiểm tra lại selector khi nâng Streamlit.
    const transfer = new DataTransfer();
    transfer.items.add(file);
    input.files = transfer.files;
    input.dispatchEvent(new Event('change', { bubbles: true }));
    status.textContent = 'Đã dán ảnh. Bấm “Đọc hóa đơn bằng AI” để tiếp tục.';
  };
  document.addEventListener('paste', paste);
  return () => document.removeEventListener('paste', paste);
}
