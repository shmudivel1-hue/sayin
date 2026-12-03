"""Буфер обмена: сохранить всё → положить наш текст → вернуть как было.

Сохраняются все форматы на памяти HGLOBAL (текст, HTML, RTF, картинка CF_DIB/CF_DIBV5/PNG,
файлы CF_HDROP и т. п.). Форматы на GDI-дескрипторах (CF_BITMAP, метафайлы, палитра) не копируются —
Windows сама синтезирует CF_BITMAP из CF_DIB при возврате.
Наш текст и возврат помечаются форматами, которые просят историю Win+V, облачный буфер и
менеджеры буфера не учитывать эту запись.
"""
import ctypes
import logging
import time

from . import win32_api as w

log = logging.getLogger('diktovka.clipboard_guard')

GDI_HANDLE_FORMATS = {w.CF_BITMAP, w.CF_METAFILEPICT, w.CF_PALETTE, w.CF_ENHMETAFILE,
                      w.CF_OWNERDISPLAY, w.CF_DSPBITMAP, w.CF_DSPMETAFILEPICT, w.CF_DSPENHMETAFILE}
HISTORY_OPT_OUT_FORMATS = ('ExcludeClipboardContentFromMonitorProcessing',
                           'CanIncludeInClipboardHistory', 'CanUploadToCloudClipboard')
OPEN_RETRIES, OPEN_RETRY_SEC = 40, 0.01


class ClipboardBusy(OSError):
    pass


class _OpenClipboard:
    def __enter__(self):
        for _ in range(OPEN_RETRIES):
            if w.user32.OpenClipboard(None):
                return self
            time.sleep(OPEN_RETRY_SEC)
        raise ClipboardBusy(f'OpenClipboard failed, error {ctypes.get_last_error()}')

    def __exit__(self, *exc):
        w.user32.CloseClipboard()


def _global_bytes(handle) -> bytes | None:
    size = w.kernel32.GlobalSize(handle)
    pointer = w.kernel32.GlobalLock(handle)
    if not pointer:
        return None
    try:
        return ctypes.string_at(pointer, size)
    finally:
        w.kernel32.GlobalUnlock(handle)


def _put_bytes(format_id: int, data: bytes) -> bool:
    handle = w.kernel32.GlobalAlloc(w.GMEM_MOVEABLE, max(len(data), 1))
    if not handle:
        return False
    pointer = w.kernel32.GlobalLock(handle)
    ctypes.memmove(pointer, data, len(data))
    w.kernel32.GlobalUnlock(handle)
    if w.user32.SetClipboardData(format_id, handle):
        return True                       # память теперь принадлежит системе
    w.kernel32.GlobalFree(handle)
    return False


def _mark_history_opt_out() -> None:
    zero_dword = (0).to_bytes(4, 'little')
    for name in HISTORY_OPT_OUT_FORMATS:
        _put_bytes(w.user32.RegisterClipboardFormatW(name), zero_dword)


def snapshot_clipboard() -> list[tuple[int, bytes]]:
    """Все форматы, которые можно скопировать байтами, в исходном порядке."""
    saved = []
    with _OpenClipboard():
        format_id = w.user32.EnumClipboardFormats(0)
        while format_id:
            if format_id not in GDI_HANDLE_FORMATS:
                handle = w.user32.GetClipboardData(format_id)
                data = _global_bytes(handle) if handle else None
                if data is not None:
                    saved.append((format_id, data))
            format_id = w.user32.EnumClipboardFormats(format_id)
    return saved


def restore_clipboard(saved: list[tuple[int, bytes]]) -> int:
    restored = 0
    with _OpenClipboard():
        w.user32.EmptyClipboard()
        for format_id, data in saved:
            restored += _put_bytes(format_id, data)
        if saved:
            _mark_history_opt_out()
    return restored


def put_text(text: str) -> None:
    with _OpenClipboard():
        w.user32.EmptyClipboard()
        if not _put_bytes(w.CF_UNICODETEXT, (text + '\0').encode('utf-16-le')):
            raise OSError(f'SetClipboardData failed, error {ctypes.get_last_error()}')
        _mark_history_opt_out()


def read_text() -> str | None:
    with _OpenClipboard():
        handle = w.user32.GetClipboardData(w.CF_UNICODETEXT)
        data = _global_bytes(handle) if handle else None
    return data.decode('utf-16-le').split('\0', 1)[0] if data is not None else None


def format_name(format_id: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    if w.user32.GetClipboardFormatNameW(format_id, buf, 256):
        return buf.value
    return {w.CF_TEXT: 'CF_TEXT', w.CF_UNICODETEXT: 'CF_UNICODETEXT', w.CF_HDROP: 'CF_HDROP',
            8: 'CF_DIB', 17: 'CF_DIBV5', 7: 'CF_OEMTEXT', 16: 'CF_LOCALE'}.get(format_id, f'#{format_id}')


class ClipboardGuard:
    """with ClipboardGuard(): put_text(...); Ctrl+V — на выходе буфер возвращается как был."""

    def __enter__(self):
        self.saved = snapshot_clipboard()
        log.info('EVENT=clipboard_saved FORMATS=%d BYTES=%d', len(self.saved), sum(len(d) for _, d in self.saved))
        return self

    def __exit__(self, *exc):
        restored = restore_clipboard(self.saved)
        log.info('EVENT=clipboard_restored FORMATS=%d', restored)
