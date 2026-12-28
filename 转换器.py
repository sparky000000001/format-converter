# -*- coding: utf-8 -*-
"""图片格式转换：批量把图片转成 PNG / JPG / WEBP / BMP / TIFF / GIF / ICO。"""
import ctypes
import json
import math
import os
import re
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from PIL import Image, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS_PATH = os.path.join(HERE, '设置.json')

FORMATS = [('PNG', 'png'), ('JPEG', 'jpg'), ('WEBP', 'webp'),
           ('BMP', 'bmp'), ('TIFF', 'tiff'), ('GIF', 'gif'), ('ICO', 'ico'),
           ('PDF', 'pdf')]
EXT_TO_FORMAT = {'.png': 'PNG', '.jpg': 'JPEG', '.jpeg': 'JPEG',
                 '.webp': 'WEBP', '.bmp': 'BMP', '.tif': 'TIFF',
                 '.tiff': 'TIFF', '.gif': 'GIF', '.ico': 'ICO'}
IMAGE_EXTS = tuple(EXT_TO_FORMAT.keys())
PDF_EXTS = ('.pdf',)
INPUT_EXTS = IMAGE_EXTS + PDF_EXTS

# 设计令牌参考 C:\Users\27071\Desktop\LeiBox-main\LeiBox-main\src\app\globals.css
# （LeiBox 浅色中性色板 + 10px 圆角 + 150ms ease-out 微交互）
UI_FONT = 'Microsoft YaHei UI'
BG = '#f4f4f5'
CARD = '#ffffff'
LINE = '#e4e4e7'
MUTED = '#71717a'
SUBTLE = '#a1a1aa'
INK = '#18181b'
ACCENT = '#18181b'
SELECT = '#ececee'


def load_settings():
    try:
        with open(SETTINGS_PATH, encoding='utf-8') as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(data):
    try:
        with open(SETTINGS_PATH, 'w', encoding='utf-8') as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
    except OSError:
        pass


def human_size(num):
    for unit in ('B', 'KB', 'MB', 'GB'):
        if num < 1024 or unit == 'GB':
            return ('%d %s' % (num, unit)) if unit == 'B' else ('%.1f %s' % (num, unit))
        num /= 1024.0


def unique_path(folder, stem, ext):
    candidate = os.path.join(folder, stem + ext)
    index = 1
    while os.path.exists(candidate):
        candidate = os.path.join(folder, '%s_%d%s' % (stem, index, ext))
        index += 1
    return candidate


INVALID_NAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
KNOWN_EXTS = {'.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tiff', '.tif',
              '.gif', '.ico', '.pdf'}


def sanitize_out_name(raw, ext=''):
    """把用户预先填的输出文件名清成合法的 Windows 文件名主干（不带扩展名）。"""
    text = INVALID_NAME_RE.sub('_', str(raw or '').strip())
    text = text.strip().rstrip('. ')
    if ext and text.lower().endswith('.' + ext.lower()):
        text = text[:-(len(ext) + 1)].rstrip()
    else:
        stem, dot, suffix = text.rpartition('.')
        if dot and stem and ('.' + suffix.lower()) in KNOWN_EXTS:
            text = stem.rstrip()
    return text[:80]


def _prepare_image(image, fmt, max_edge=0):
    if max_edge and max(image.size) > max_edge:
        image.thumbnail((max_edge, max_edge), Image.LANCZOS)
    if fmt in ('JPEG', 'BMP', 'ICO', 'PDF'):
        if image.mode in ('RGBA', 'LA', 'P'):
            rgba = image.convert('RGBA')
            background = Image.new('RGB', rgba.size, 'white')
            background.paste(rgba, mask=rgba.split()[-1])
            image = background
        else:
            image = image.convert('RGB')
    elif fmt == 'WEBP':
        if image.mode == 'P':
            image = image.convert('RGBA')
    elif fmt in ('PNG', 'TIFF', 'GIF'):
        if image.mode == 'P' and 'transparency' not in image.info:
            image = image.convert('RGB')
    return image


def save_image(image, dst, fmt, quality=90):
    kwargs = {}
    if fmt in ('JPEG', 'WEBP'):
        kwargs['quality'] = int(quality)
    if fmt == 'JPEG':
        kwargs['optimize'] = True
    if fmt == 'WEBP':
        kwargs['method'] = 4
    if fmt == 'ICO':
        image.save(dst, format='ICO',
                   sizes=[(256, 256), (128, 128), (64, 64), (32, 32), (16, 16)])
    else:
        image.save(dst, format=fmt, **kwargs)


def convert_image(src, dst, fmt, quality=90, max_edge=0):
    """把 src 转成 fmt 格式存到 dst。透明图转不支持透明的格式时铺白底。"""
    with Image.open(src) as opened:
        image = _prepare_image(ImageOps.exif_transpose(opened), fmt, max_edge)
        save_image(image, dst, fmt, quality)


def pdf_page_count(path):
    try:
        import pymupdf
        doc = pymupdf.open(path)
        try:
            return doc.page_count
        finally:
            doc.close()
    except Exception:
        return 0


def enable_file_drop(root, on_files):
    """让窗口接受从资源管理器拖入的文件（Windows WM_DROPFILES，纯 ctypes 实现）。"""
    if sys.platform != 'win32':
        return False
    try:
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32

        root.update_idletasks()
        child = root.winfo_id()
        hwnd = user32.GetParent(child) or child

        shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
        shell32.DragAcceptFiles.restype = None
        shell32.DragQueryFileW.argtypes = [wintypes.HANDLE, wintypes.UINT,
                                           wintypes.LPWSTR, wintypes.UINT]
        shell32.DragQueryFileW.restype = wintypes.UINT
        shell32.DragFinish.argtypes = [wintypes.HANDLE]
        shell32.DragFinish.restype = None

        if ctypes.sizeof(ctypes.c_void_p) == 8:
            get_long = user32.GetWindowLongPtrW
            set_long = user32.SetWindowLongPtrW
        else:
            get_long = user32.GetWindowLongW
            set_long = user32.SetWindowLongW
        get_long.argtypes = [wintypes.HWND, ctypes.c_int]
        get_long.restype = ctypes.c_void_p
        set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
        set_long.restype = ctypes.c_void_p
        user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND,
                                           wintypes.UINT, wintypes.WPARAM,
                                           wintypes.LPARAM]
        user32.CallWindowProcW.restype = ctypes.c_ssize_t

        GWLP_WNDPROC = -4
        WM_DROPFILES = 0x0233
        WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND,
                                     wintypes.UINT, wintypes.WPARAM,
                                     wintypes.LPARAM)

        old_proc = get_long(hwnd, GWLP_WNDPROC)
        if not old_proc:
            return False

        pending = []

        def poll_pending():
            while pending:
                items = pending.pop(0)
                try:
                    on_files(items)
                except Exception:
                    pass
            try:
                root.after(120, poll_pending)
            except Exception:
                pass

        def window_proc(h, msg, wparam, lparam):
            if msg == WM_DROPFILES:
                paths = []
                try:
                    hdrop = ctypes.c_void_p(wparam)
                    count = shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0)
                    for index in range(count):
                        length = shell32.DragQueryFileW(hdrop, index, None, 0)
                        buf = ctypes.create_unicode_buffer(length + 1)
                        shell32.DragQueryFileW(hdrop, index, buf, length + 1)
                        paths.append(buf.value)
                    shell32.DragFinish(hdrop)
                except Exception:
                    paths = []
                if paths:
                    pending.append(paths)
                return 0
            return user32.CallWindowProcW(old_proc, h, msg, wparam, lparam)

        new_proc = WNDPROC(window_proc)
        if not set_long(hwnd, GWLP_WNDPROC,
                        ctypes.cast(new_proc, ctypes.c_void_p)):
            return False
        shell32.DragAcceptFiles(hwnd, True)
        # 保持回调对象存活，避免被垃圾回收
        root.after(120, poll_pending)
        root._drop_window_proc = new_proc
        root._drop_old_window_proc = old_proc
        root._drop_hwnd = hwnd
        return True
    except Exception:
        return False


def refresh_file_drop(root):
    """Tk 修改窗口透明度会重写扩展样式并清掉 WS_EX_ACCEPTFILES，变化后要重新注册拖放。"""
    if sys.platform != 'win32':
        return False
    hwnd = getattr(root, '_drop_hwnd', None)
    if not hwnd:
        return False
    try:
        from ctypes import wintypes
        shell32 = ctypes.windll.shell32
        shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
        shell32.DragAcceptFiles.restype = None
        shell32.DragAcceptFiles(wintypes.HWND(hwnd), True)
        return True
    except Exception:
        return False


# ------------------------------------------------------------------ 界面小部件
# 参考 LeiBox 组件（C:\Users\27071\Desktop\LeiBox-main）：深色主按钮 / 细边次按钮 / 静默按钮
# 的悬停过渡与按下位移、输入框聚焦描边、胶囊计数、轻量勾选/单选、圆角进度条、卡片容器。
def _hex_rgb(color):
    color = str(color or '#000000').lstrip('#')
    if len(color) == 3:
        color = ''.join(ch * 2 for ch in color)
    try:
        return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return (0, 0, 0)


def _rgb_hex(rgb):
    return '#%02x%02x%02x' % tuple(max(0, min(255, int(round(v)))) for v in rgb)


def _mix_color(c1, c2, t):
    a = _hex_rgb(c1)
    b = _hex_rgb(c2)
    t = max(0.0, min(1.0, float(t)))
    return _rgb_hex(tuple(a[i] + (b[i] - a[i]) * t for i in range(3)))


def _parent_bg(widget):
    try:
        return str(widget.cget('bg'))
    except Exception:
        return BG


def _rounded_points(x1, y1, x2, y2, r, steps=8):
    r = max(0.0, min(float(r), (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    pts = []
    for cx, cy, start in ((x1 + r, y1 + r, 180), (x2 - r, y1 + r, 270),
                          (x2 - r, y2 - r, 0), (x1 + r, y2 - r, 90)):
        for i in range(steps + 1):
            a = math.radians(start + 90.0 * i / steps)
            pts.extend((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _round_rect(canvas, x1, y1, x2, y2, r, **kwargs):
    return canvas.create_polygon(_rounded_points(x1, y1, x2, y2, r), **kwargs)


class RoundedButton(tk.Canvas):
    THEMES = {
        'primary': {'fill': INK, 'hover': '#2f2f35', 'press': '#0f0f10',
                    'fg': '#fafafa', 'border': INK, 'border_hover': INK,
                    'dis_fill': '#e4e4e7', 'dis_fg': SUBTLE, 'dis_border': '#e4e4e7'},
        'secondary': {'fill': CARD, 'hover': '#f4f4f5', 'press': '#e9e9ec',
                      'fg': INK, 'border': LINE, 'border_hover': '#c9c9cc',
                      'dis_fill': '#fafafa', 'dis_fg': SUBTLE, 'dis_border': '#ececee'},
        'ghost': {'fill': None, 'hover': '#e7e7ea', 'press': '#ddddE1',
                  'fg': '#3f3f46', 'border': None, 'border_hover': None,
                  'dis_fill': None, 'dis_fg': SUBTLE, 'dis_border': None},
    }

    def __init__(self, parent, text='', command=None, kind='secondary',
                 font=None, height=34, padx=14, min_width=0, radius=10,
                 state='normal'):
        self._parent_bg = _parent_bg(parent)
        super().__init__(parent, width=10, height=height, bg=self._parent_bg,
                         highlightthickness=0, bd=0, cursor='hand2', takefocus=1)
        self._kind = kind
        self._font = font or (UI_FONT, 9)
        self._text = str(text or '')
        self._command = command
        self._height = int(height)
        self._padx = int(padx)
        self._min_width = int(min_width)
        self._radius = int(radius)
        self._state = 'disabled' if str(state) == 'disabled' else 'normal'
        self._hover = False
        self._pressed = False
        self._focused = False
        self._anim_job = None
        self._fill_anim_from = self._theme_fill(self._target_fill())
        self._fill_now = self._fill_anim_from
        self._width = max(self._min_width, 20)
        self.bind('<Enter>', self._on_enter)
        self.bind('<Leave>', self._on_leave)
        self.bind('<ButtonPress-1>', self._on_press)
        self.bind('<ButtonRelease-1>', self._on_release)
        self.bind('<Return>', lambda _e: self.invoke())
        self.bind('<space>', lambda _e: self.invoke())
        self.bind('<FocusIn>', self._on_focus_in)
        self.bind('<FocusOut>', self._on_focus_out)
        self._relayout()

    def _theme(self):
        return self.THEMES.get(self._kind, self.THEMES['secondary'])

    def _theme_fill(self, color):
        if color is None:
            return self._parent_bg
        return color

    def _target_fill(self):
        th = self._theme()
        if self._state == 'disabled':
            return th['dis_fill']
        if self._pressed:
            return th['press']
        if self._hover:
            return th['hover']
        return th['fill']

    def _relayout(self):
        try:
            fnt = tkfont.Font(font=self._font)
            text_w = fnt.measure(self._text)
        except Exception:
            text_w = len(self._text) * 12
        self._width = max(self._min_width, text_w + 2 * self._padx)
        try:
            super().configure(width=self._width, height=self._height)
        except Exception:
            pass
        self._redraw()

    def _animate_fill(self):
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
        self._fill_anim_from = self._fill_now
        self._anim_start = time.time()
        self._anim_to = self._theme_fill(self._target_fill())
        self._anim_step()

    def _anim_step(self):
        t = (time.time() - self._anim_start) / 0.14
        if t >= 1.0:
            self._fill_now = self._anim_to
            self._anim_job = None
        else:
            eased = 1.0 - (1.0 - t) ** 3
            self._fill_now = _mix_color(self._fill_anim_from, self._anim_to, eased)
            self._anim_job = self.after(16, self._anim_step)
        self._redraw()

    def _redraw(self):
        try:
            self.delete('all')
            th = self._theme()
            disabled = self._state == 'disabled'
            w, h = self._width, self._height
            off = 1 if (self._pressed and not disabled) else 0
            fill = self._fill_now
            border = th['dis_border'] if disabled else (
                th['border_hover'] if (self._hover and not disabled) else th['border'])
            border = self._theme_fill(border)
            _round_rect(self, 0.5, 0.5 + off, w - 0.5, h - 0.5 + off, self._radius,
                        fill=fill, outline=border, width=1)
            fg = th['dis_fg'] if disabled else th['fg']
            self.create_text(w / 2.0, (h - 1) / 2.0 + off, text=self._text, fill=fg,
                             font=self._font)
            if self._focused and not disabled:
                _round_rect(self, 1.5, 1.5, w - 1.5, h - 1.5, self._radius - 1,
                            fill='', outline='#a1a1aa', width=1)
        except Exception:
            pass

    def _on_enter(self, _e=None):
        self._hover = True
        if self._state != 'disabled':
            self._animate_fill()

    def _on_leave(self, _e=None):
        self._hover = False
        self._pressed = False
        self._animate_fill()

    def _on_press(self, _e=None):
        if self._state == 'disabled':
            return
        self._pressed = True
        self._animate_fill()

    def _on_release(self, event):
        if self._state == 'disabled' or not self._pressed:
            return
        self._pressed = False
        inside = (0 <= event.x <= self._width and 0 <= event.y <= self._height)
        self._hover = bool(inside)
        self._animate_fill()
        if inside:
            self.invoke()

    def _on_focus_in(self, _e=None):
        self._focused = True
        self._redraw()

    def _on_focus_out(self, _e=None):
        self._focused = False
        self._redraw()

    def invoke(self):
        if self._state == 'disabled':
            return None
        if callable(self._command):
            return self._command()
        return None

    def configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = dict(cnf, **kw)
            cnf = None
        changed = False
        if 'text' in kw:
            self._text = str(kw.pop('text') or '')
            changed = True
        if 'state' in kw:
            self._state = 'disabled' if str(kw.pop('state')) == 'disabled' else 'normal'
            changed = True
            try:
                super().configure(cursor='arrow' if self._state == 'disabled' else 'hand2')
            except Exception:
                pass
        if 'command' in kw:
            self._command = kw.pop('command')
        if changed:
            self._hover = False
            self._pressed = False
            self._fill_now = self._theme_fill(self._target_fill())
            self._relayout()
            if kw:
                super().configure(**kw)
            return None
        if cnf is not None and not kw:
            return super().configure(cnf)
        if kw:
            return super().configure(**kw)
        return super().configure()

    config = configure


class PillLabel(tk.Canvas):
    def __init__(self, parent, text='', font=None, height=28, padx=12,
                 fill=CARD, border=LINE, fg=MUTED):
        self._parent_bg = _parent_bg(parent)
        super().__init__(parent, width=10, height=height, bg=self._parent_bg,
                         highlightthickness=0, bd=0)
        self._font = font or (UI_FONT, 9)
        self._height = int(height)
        self._padx = int(padx)
        self._fill = fill
        self._border = border
        self._fg = fg
        self._text = str(text or '')
        self._width = 30
        self.bind('<Configure>', lambda _e: self._redraw())
        self.set_text(self._text)

    def set_text(self, text):
        self._text = str(text or '')
        try:
            fnt = tkfont.Font(font=self._font)
            w = fnt.measure(self._text) + 2 * self._padx
        except Exception:
            w = len(self._text) * 12 + 2 * self._padx
        self._width = max(24, w)
        try:
            super().configure(width=self._width, height=self._height)
        except Exception:
            pass
        self._redraw()

    def _redraw(self):
        try:
            self.delete('all')
            w = max(self._width, self.winfo_width())
            h = self._height
            _round_rect(self, 0.5, 0.5, w - 0.5, h - 0.5, h / 2.0,
                        fill=self._fill, outline=self._border, width=1)
            self.create_text(w / 2.0, h / 2.0, text=self._text, fill=self._fg,
                             font=self._font)
        except Exception:
            pass


class RoundedEntry(tk.Canvas):
    def __init__(self, parent, textvariable=None, width_chars=30, font=None,
                 height=32, radius=8):
        self._parent_bg = _parent_bg(parent)
        f = font or (UI_FONT, 9)
        try:
            w = max(90, tkfont.Font(font=f).measure('0') * int(width_chars) + 24)
        except Exception:
            w = int(width_chars) * 9 + 24
        super().__init__(parent, width=w, height=height, bg=self._parent_bg,
                         highlightthickness=0, bd=0, cursor='xterm', takefocus=0)
        self._cw = int(w)
        self._h = int(height)
        self._radius = int(radius)
        self._hover = False
        self._focused = False
        self._border_now = LINE
        self._anim_job = None
        self.entry = tk.Entry(self, textvariable=textvariable, bd=0, relief='flat',
                              highlightthickness=0, bg=CARD, fg=INK,
                              insertbackground=INK, font=f,
                              selectbackground=INK, selectforeground='#ffffff',
                              disabledbackground='#fafafa', disabledforeground=SUBTLE)
        self._cwin = self.create_window(12, self._h // 2, window=self.entry,
                                       anchor='w', width=self._cw - 24)
        self.entry.bind('<FocusIn>', self._on_focus_in, add='+')
        self.entry.bind('<FocusOut>', self._on_focus_out, add='+')
        self.bind('<Enter>', self._on_enter)
        self.bind('<Leave>', self._on_leave)
        self.bind('<Button-1>', lambda _e: self.entry.focus_set())
        self.bind('<Configure>', self._on_configure)
        self._redraw()

    def _on_configure(self, event):
        try:
            w = max(20, event.width)
            self._cw = w
            self.coords(self._cwin, 12, self._h // 2)
            self.itemconfigure(self._cwin, width=max(10, w - 24))
            self._redraw()
        except Exception:
            pass

    def _target_border(self):
        if self._focused:
            return INK
        if self._hover:
            return '#c9c9cc'
        return LINE

    def _animate_border(self):
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
        self._border_from = self._border_now
        self._border_to = self._target_border()
        self._border_start = time.time()
        self._border_step()

    def _border_step(self):
        t = (time.time() - self._border_start) / 0.14
        if t >= 1.0:
            self._border_now = self._border_to
            self._anim_job = None
        else:
            eased = 1.0 - (1.0 - t) ** 3
            self._border_now = _mix_color(self._border_from, self._border_to, eased)
            self._anim_job = self.after(16, self._border_step)
        self._redraw()

    def _redraw(self):
        try:
            tk.Canvas.delete(self, 'bg')
            w = max(self._cw, self.winfo_width()) if self.winfo_width() > 1 else self._cw
            h = self._h
            _round_rect(self, 0.5, 0.5, w - 0.5, h - 0.5, self._radius,
                        fill=CARD, outline=self._border_now, width=1, tags='bg')
            self.tag_lower('bg')
        except Exception:
            pass

    def _on_enter(self, _e=None):
        self._hover = True
        self._animate_border()

    def _on_leave(self, _e=None):
        self._hover = False
        self._animate_border()

    def _on_focus_in(self, _e=None):
        self._focused = True
        self._animate_border()

    def _on_focus_out(self, _e=None):
        self._focused = False
        self._animate_border()

    def get(self):
        return self.entry.get()

    def delete(self, first, last=None):
        return self.entry.delete(first, last)

    def insert(self, index, text):
        return self.entry.insert(index, text)

    def focus_set(self):
        return self.entry.focus_set()

    def bind_entry(self, sequence, func, add=None):
        return self.entry.bind(sequence, func, add)


class _ToggleBase(tk.Canvas):
    def __init__(self, parent, text, variable, value=None, font=None):
        self._parent_bg = _parent_bg(parent)
        super().__init__(parent, width=10, height=26, bg=self._parent_bg,
                         highlightthickness=0, bd=0, cursor='hand2', takefocus=1)
        self._text = str(text or '')
        self._variable = variable
        self._value = value
        self._font = font or (UI_FONT, 9)
        self._enabled = True
        self._hover = False
        self._anim_job = None
        try:
            text_w = tkfont.Font(font=self._font).measure(self._text)
        except Exception:
            text_w = len(self._text) * 12
        self._width = 20 + 8 + text_w + 2
        super().configure(width=self._width, height=26)
        try:
            self._trace_id = variable.trace_add('write', self._on_var_change)
        except Exception:
            self._trace_id = None
        self.bind('<Button-1>', self._on_click)
        self.bind('<Enter>', self._on_enter)
        self.bind('<Leave>', self._on_leave)
        self.bind('<Return>', lambda _e: self._toggle())
        self.bind('<space>', lambda _e: self._toggle())
        self._anim_val = 1.0 if self._selected() else 0.0
        self._redraw()

    def _selected(self):
        try:
            val = self._variable.get()
        except Exception:
            return False
        if self._value is not None and not isinstance(self._variable, tk.BooleanVar):
            return str(val) == str(self._value)
        return bool(val)

    def _toggle(self):
        if not self._enabled:
            return
        try:
            if isinstance(self._variable, tk.BooleanVar):
                self._variable.set(not bool(self._variable.get()))
            else:
                self._variable.set(self._value)
        except Exception:
            pass

    def _on_click(self, _e=None):
        self._toggle()

    def _on_enter(self, _e=None):
        self._hover = True
        self._redraw()

    def _on_leave(self, _e=None):
        self._hover = False
        self._redraw()

    def _on_var_change(self, *_args):
        try:
            if not self.winfo_exists():
                return
            target = 1.0 if self._selected() else 0.0
            self._animate_to(target)
        except Exception:
            pass

    def _animate_to(self, target):
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
        if target == self._anim_val:
            return
        self._anim_from = float(self._anim_val or 0.0)
        self._anim_to = float(target)
        self._anim_start = time.time()
        self._anim_step()

    def _anim_step(self):
        t = (time.time() - self._anim_start) / 0.14
        if t >= 1.0:
            self._anim_val = self._anim_to
            self._anim_job = None
        else:
            eased = 1.0 - (1.0 - t) ** 3
            self._anim_val = self._anim_from + (self._anim_to - self._anim_from) * eased
            self._anim_job = self.after(16, self._anim_step)
        self._redraw()

    def _indicator_colors(self):
        val = max(0.0, min(1.0, float(self._anim_val or 0.0)))
        if not self._enabled:
            return '#fafafa', '#e4e4e7', val
        fill = _mix_color(CARD, INK, val)
        if val > 0.05:
            outline = INK
        elif self._hover:
            outline = '#a1a1aa'
        else:
            outline = '#d4d4d8'
        return fill, outline, val

    def _redraw(self):
        try:
            self.delete('all')
            cy = 13
            fill, outline, val = self._indicator_colors()
            self._draw_indicator(cy, fill, outline, val)
            fg = INK if self._enabled else SUBTLE
            self.create_text(26, cy, text=self._text, anchor='w', fill=fg,
                             font=self._font)
        except Exception:
            pass

    def _draw_indicator(self, cy, fill, outline, val):
        raise NotImplementedError

    def configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = dict(cnf, **kw)
            cnf = None
        if 'state' in kw:
            self._enabled = str(kw.pop('state')) != 'disabled'
            try:
                super().configure(cursor='hand2' if self._enabled else 'arrow')
            except Exception:
                pass
            self._redraw()
        if 'text' in kw:
            self._text = str(kw.pop('text') or '')
            try:
                self._width = 20 + 8 + tkfont.Font(font=self._font).measure(self._text) + 2
                super().configure(width=self._width)
            except Exception:
                pass
            self._redraw()
        if cnf is not None and not kw:
            return super().configure(cnf)
        if kw:
            return super().configure(**kw)
        if cnf is None:
            return None
        return super().configure()

    config = configure


class ToggleCheck(_ToggleBase):
    def _draw_indicator(self, cy, fill, outline, val):
        _round_rect(self, 2, cy - 8, 18, cy + 8, 5, fill=fill, outline=outline, width=1)
        if val > 0.55:
            self.create_line(6, cy + 0.5, 9, cy + 3.5, 14, cy - 3,
                             fill='#ffffff', width=2, capstyle='round', joinstyle='round')


class ToggleRadio(_ToggleBase):
    def _draw_indicator(self, cy, fill, outline, val):
        self.create_oval(2, cy - 8, 18, cy + 8, fill=fill, outline=outline, width=1)
        if val > 0.55:
            self.create_oval(8, cy - 2.5, 12, cy + 2.5, fill='#ffffff', outline='')


class RoundedProgress(tk.Canvas):
    def __init__(self, parent, height=8):
        self._parent_bg = _parent_bg(parent)
        super().__init__(parent, height=height, width=10, bg=self._parent_bg,
                         highlightthickness=0, bd=0)
        self._h = int(height)
        self._max = 1.0
        self._value = 0.0
        self._shown = 0.0
        self._target = 0.0
        self._job = None
        self.bind('<Configure>', lambda _e: self._redraw())

    def _animate(self):
        if self._job is not None:
            try:
                self.after_cancel(self._job)
            except Exception:
                pass
            self._job = None
        self._step()

    def _step(self):
        diff = self._target - self._shown
        if abs(diff) < 0.002:
            self._shown = self._target
            self._job = None
            self._redraw()
            return
        self._shown += diff * 0.28
        self._redraw()
        self._job = self.after(16, self._step)

    def _redraw(self):
        try:
            self.delete('all')
            w = self.winfo_width()
            if w <= 1:
                return
            h = self._h
            _round_rect(self, 0, 0, w, h, h / 2.0, fill='#e4e4e7', outline='')
            if self._shown > 0.001:
                fw = max(float(h), w * max(0.0, min(1.0, self._shown)))
                _round_rect(self, 0, 0, min(w, fw), h, h / 2.0, fill=INK, outline='')
        except Exception:
            pass

    def configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = dict(cnf, **kw)
            cnf = None
        handled = False
        if 'maximum' in kw:
            try:
                self._max = max(1e-9, float(kw.pop('maximum')))
            except Exception:
                self._max = 1.0
            handled = True
        if 'value' in kw:
            try:
                self._value = float(kw.pop('value'))
            except Exception:
                self._value = 0.0
            handled = True
        if 'mode' in kw:
            kw.pop('mode')
        if handled:
            self._target = max(0.0, min(1.0, self._value / self._max))
            self._animate()
        if cnf is not None and not kw:
            return super().configure(cnf)
        if kw:
            return super().configure(**kw)
        if handled:
            return None
        return super().configure()

    config = configure


class RoundedPanel(tk.Canvas):
    def __init__(self, parent, padx=1, pady=1, radius=12, fill=CARD,
                 border=LINE, height=240):
        self._parent_bg = _parent_bg(parent)
        super().__init__(parent, bg=self._parent_bg, highlightthickness=0,
                         bd=0, height=height)
        self._padx = int(padx)
        self._pady = int(pady)
        self._radius = int(radius)
        self._fill = fill
        self._border = border
        self.body = tk.Frame(self, bg=fill)
        self._win = self.create_window(self._padx, self._pady, anchor='nw',
                                       window=self.body)
        self.bind('<Configure>', self._redraw)

    def _redraw(self, _event=None):
        try:
            w = self.winfo_width()
            h = self.winfo_height()
            if w <= 1 or h <= 1:
                return
            self.delete('bg')
            _round_rect(self, 0.5, 0.5, w - 0.5, h - 0.5, self._radius,
                        fill=self._fill, outline=self._border, width=1, tags='bg')
            self.tag_lower('bg')
            self.coords(self._win, self._padx, self._pady)
            self.itemconfigure(self._win, width=max(1, w - 2 * self._padx),
                               height=max(1, h - 2 * self._pady))
        except Exception:
            pass


class RoundedCard(tk.Canvas):
    def __init__(self, parent, padx=16, pady=14, radius=12, fill=CARD, border=LINE):
        self._parent_bg = _parent_bg(parent)
        super().__init__(parent, bg=self._parent_bg, highlightthickness=0,
                         bd=0, height=1)
        self._padx = int(padx)
        self._pady = int(pady)
        self._radius = int(radius)
        self._fill = fill
        self._border = border
        self.body = tk.Frame(self, bg=fill)
        self._win = self.create_window(self._padx, self._pady, anchor='nw',
                                       window=self.body)
        self.bind('<Configure>', self._on_canvas_configure)
        self.body.bind('<Configure>', self._on_body_configure)
        self.after_idle(self._sync_height)

    def _on_body_configure(self, _event=None):
        self._sync_height()

    def _on_canvas_configure(self, _event=None):
        self._redraw()

    def _sync_height(self):
        try:
            h = max(1, self.body.winfo_reqheight() + 2 * self._pady)
            if int(float(self.cget('height'))) != h:
                super().configure(height=h)
            self._redraw()
        except Exception:
            pass

    def _redraw(self, _event=None):
        try:
            w = self.winfo_width()
            h = self.winfo_height()
            if w <= 1 or h <= 1:
                return
            self.delete('bg')
            _round_rect(self, 0.5, 0.5, w - 0.5, h - 0.5, self._radius,
                        fill=self._fill, outline=self._border, width=1, tags='bg')
            self.tag_lower('bg')
            self.coords(self._win, self._padx, self._pady)
            self.itemconfigure(self._win, width=max(1, w - 2 * self._padx),
                               height=max(1, h - 2 * self._pady))
        except Exception:
            pass


class RoundedSelect(tk.Canvas):
    def __init__(self, parent, textvariable, values=(), width_chars=9, font=None,
                 height=32, radius=8):
        self._parent_bg = _parent_bg(parent)
        self._font = font or (UI_FONT, 9)
        self._var = textvariable
        self._values = [str(v) for v in values]
        self._width_chars = int(width_chars)
        self._height = int(height)
        self._radius = int(radius)
        self._enabled = True
        self._hover = False
        self._focused = False
        self._callbacks = {}
        self._border_now = LINE
        self._anim_job = None
        self._cw = 100
        super().__init__(parent, width=self._cw, height=self._height,
                         bg=self._parent_bg, highlightthickness=0, bd=0,
                         cursor='hand2', takefocus=1)
        self._relayout()
        if textvariable is not None:
            try:
                textvariable.trace_add('write', self._on_var_change)
            except Exception:
                pass
        super().bind('<Enter>', self._on_enter)
        super().bind('<Leave>', self._on_leave)
        super().bind('<Button-1>', self._on_click)
        super().bind('<Return>', self._open_menu)
        super().bind('<space>', self._open_menu)
        super().bind('<FocusIn>', self._on_focus_in)
        super().bind('<FocusOut>', self._on_focus_out)

    def bind(self, sequence=None, func=None, add=None):
        if sequence == '<<ComboboxSelected>>':
            if func is not None:
                self._callbacks.setdefault(sequence, []).append(func)
            return ''
        return super().bind(sequence, func, add)

    def _relayout(self):
        try:
            fnt = tkfont.Font(font=self._font)
            cur = str(self._var.get()) if self._var is not None else ''
            widths = [fnt.measure(str(v)) for v in self._values + [cur]]
            tw = max(widths) if widths else 0
            tw = max(tw, fnt.measure('0') * self._width_chars)
        except Exception:
            tw = self._width_chars * 9
        self._cw = max(86, tw + 46)
        try:
            super().configure(width=self._cw, height=self._height)
        except Exception:
            pass
        self._redraw()

    def _target_border(self):
        if self._focused:
            return INK
        if self._hover:
            return '#c9c9cc'
        return LINE

    def _animate_border(self):
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
        self._border_from = self._border_now
        self._border_to = self._target_border()
        self._border_start = time.time()
        self._border_step()

    def _border_step(self):
        t = (time.time() - self._border_start) / 0.14
        if t >= 1.0:
            self._border_now = self._border_to
            self._anim_job = None
        else:
            eased = 1.0 - (1.0 - t) ** 3
            self._border_now = _mix_color(self._border_from, self._border_to, eased)
            self._anim_job = self.after(16, self._border_step)
        self._redraw()

    def _redraw(self):
        try:
            self.delete('all')
            w, h = self._cw, self._height
            fill = CARD if self._enabled else '#fafafa'
            _round_rect(self, 0.5, 0.5, w - 0.5, h - 0.5, self._radius,
                        fill=fill, outline=self._border_now, width=1)
            text = str(self._var.get()) if self._var is not None else ''
            self.create_text(12, h / 2.0, text=text, anchor='w',
                             fill=INK if self._enabled else SUBTLE,
                             font=self._font)
            ch = MUTED if self._enabled else '#d4d4d8'
            cy = h / 2.0
            self.create_line(w - 21, cy - 3, w - 15, cy + 3, w - 9, cy - 3,
                             fill=ch, width=1.6, capstyle='round', joinstyle='round')
        except Exception:
            pass

    def _on_var_change(self, *_args):
        self._redraw()

    def _on_enter(self, _e=None):
        self._hover = True
        if self._enabled:
            self._animate_border()

    def _on_leave(self, _e=None):
        self._hover = False
        self._animate_border()

    def _on_focus_in(self, _e=None):
        self._focused = True
        self._animate_border()

    def _on_focus_out(self, _e=None):
        self._focused = False
        self._animate_border()

    def _on_click(self, _e=None):
        self._open_menu()

    def _open_menu(self, _event=None):
        if not self._enabled:
            return 'break'
        try:
            self.focus_set()
            menu = tk.Menu(self, tearoff=0, bg=CARD, fg=INK,
                           activebackground='#f4f4f5', activeforeground=INK,
                           bd=0, relief='flat', font=self._font)
            for value in self._values:
                menu.add_radiobutton(label=value, variable=self._var,
                                     value=value,
                                     command=lambda v=value: self._picked(v))
            self._popup = menu
            menu.tk_popup(self.winfo_rootx(), self.winfo_rooty() + self._height + 2)
        except Exception:
            pass
        return 'break'

    def _picked(self, value):
        try:
            if self._var is not None:
                self._var.set(str(value))
        except Exception:
            pass
        self._redraw()
        event = type('Event', (), {'widget': self, 'x': 0, 'y': 0})()
        for fn in self._callbacks.get('<<ComboboxSelected>>', []):
            try:
                fn(event)
            except Exception:
                pass

    def get(self):
        return self._var.get() if self._var is not None else ''

    def set(self, value):
        if self._var is not None:
            self._var.set(str(value))

    def configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = dict(cnf, **kw)
            cnf = None
        changed = False
        if 'values' in kw:
            self._values = [str(v) for v in (kw.pop('values') or [])]
            changed = True
        if 'state' in kw:
            self._enabled = str(kw.pop('state')) != 'disabled'
            try:
                super().configure(cursor='hand2' if self._enabled else 'arrow')
            except Exception:
                pass
            changed = True
        if changed:
            self._relayout()
        if cnf is not None and not kw:
            return super().configure(cnf)
        if kw:
            return super().configure(**kw)
        if cnf is None:
            return None
        return super().configure()

    config = configure


class RoundedNumber(tk.Canvas):
    def __init__(self, parent, textvariable, from_=0, to=100, width_chars=5,
                 font=None, height=32, radius=8):
        self._parent_bg = _parent_bg(parent)
        self._font = font or (UI_FONT, 9)
        self._var = textvariable
        self._min = from_
        self._max = to
        self._height = int(height)
        self._radius = int(radius)
        self._enabled = True
        self._hover = False
        self._focused = False
        self._border_now = LINE
        self._anim_job = None
        try:
            w = max(72, tkfont.Font(font=self._font).measure('0') * int(width_chars) + 48)
        except Exception:
            w = int(width_chars) * 9 + 48
        self._cw = int(w)
        super().__init__(parent, width=self._cw, height=self._height,
                         bg=self._parent_bg, highlightthickness=0, bd=0,
                         cursor='xterm', takefocus=0)
        self.entry = tk.Entry(self, textvariable=textvariable, bd=0, relief='flat',
                              highlightthickness=0, bg=CARD, fg=INK,
                              insertbackground=INK, font=self._font,
                              selectbackground=INK, selectforeground='#ffffff',
                              disabledbackground='#fafafa', disabledforeground=SUBTLE)
        self._cwin = self.create_window(10, self._height // 2, window=self.entry,
                                        anchor='w', width=self._cw - 10 - 24)
        self.entry.bind('<FocusIn>', self._on_focus_in, add='+')
        self.entry.bind('<FocusOut>', self._on_focus_out, add='+')
        super().bind('<Enter>', self._on_enter)
        super().bind('<Leave>', self._on_leave)
        super().bind('<Button-1>', self._on_click)
        super().bind('<Motion>', self._on_motion)
        super().bind('<Button-4>', lambda _e: self._bump(1))
        super().bind('<Button-5>', lambda _e: self._bump(-1))
        self._redraw()

    def _target_border(self):
        if self._focused:
            return INK
        if self._hover:
            return '#c9c9cc'
        return LINE

    def _animate_border(self):
        if self._anim_job is not None:
            try:
                self.after_cancel(self._anim_job)
            except Exception:
                pass
            self._anim_job = None
        self._border_from = self._border_now
        self._border_to = self._target_border()
        self._border_start = time.time()
        self._border_step()

    def _border_step(self):
        t = (time.time() - self._border_start) / 0.14
        if t >= 1.0:
            self._border_now = self._border_to
            self._anim_job = None
        else:
            eased = 1.0 - (1.0 - t) ** 3
            self._border_now = _mix_color(self._border_from, self._border_to, eased)
            self._anim_job = self.after(16, self._border_step)
        self._redraw()

    def _redraw(self):
        try:
            self.delete('shape')
            w, h = self._cw, self._height
            fill = CARD if self._enabled else '#fafafa'
            _round_rect(self, 0.5, 0.5, w - 0.5, h - 0.5, self._radius,
                        fill=fill, outline=self._border_now, width=1, tags='shape')
            x0 = w - 24
            self.create_line(x0, 6, x0, h - 6, fill='#ececee', width=1, tags='shape')
            ch = MUTED if self._enabled else '#d4d4d8'
            mid = h / 2.0
            self.create_line(w - 19, mid - 2, w - 13, mid - 8, w - 7, mid - 2,
                             fill=ch, width=1.6, capstyle='round', joinstyle='round',
                             tags='shape')
            self.create_line(w - 19, mid + 2, w - 13, mid + 8, w - 7, mid + 2,
                             fill=ch, width=1.6, capstyle='round', joinstyle='round',
                             tags='shape')
            self.tag_lower('shape')
        except Exception:
            pass

    def _on_motion(self, event):
        try:
            super().configure(cursor='hand2' if (self._enabled and event.x >= self._cw - 26) else 'xterm')
        except Exception:
            pass

    def _on_enter(self, _e=None):
        self._hover = True
        if self._enabled:
            self._animate_border()

    def _on_leave(self, _e=None):
        self._hover = False
        self._animate_border()

    def _on_focus_in(self, _e=None):
        self._focused = True
        self._animate_border()

    def _on_focus_out(self, _e=None):
        self._focused = False
        self._animate_border()

    def _on_click(self, event):
        if event.x >= self._cw - 26:
            self._bump(1 if event.y < self._height / 2.0 else -1)
        else:
            self.entry.focus_set()

    def _bump(self, delta):
        if not self._enabled:
            return
        try:
            cur = int(float(str(self._var.get()).strip() or 0))
        except Exception:
            cur = self._min
        try:
            val = max(self._min, min(self._max, int(cur) + int(delta)))
            self._var.set(str(val))
        except Exception:
            pass

    def configure(self, cnf=None, **kw):
        if isinstance(cnf, dict):
            kw = dict(cnf, **kw)
            cnf = None
        changed = False
        if 'state' in kw:
            self._enabled = str(kw.pop('state')) != 'disabled'
            try:
                self.entry.configure(state='normal' if self._enabled else 'disabled')
                super().configure(cursor='xterm' if self._enabled else 'arrow')
            except Exception:
                pass
            changed = True
        if changed:
            self._redraw()
        if cnf is not None and not kw:
            return super().configure(cnf)
        if kw:
            return super().configure(**kw)
        if cnf is None:
            return None
        return super().configure()

    config = configure


class ConverterApp:
    def __init__(self, root):
        self.root = root
        self.settings = load_settings()
        self._running = False
        self._stop = threading.Event()
        self._last_out_dir = ''

        root.title('图片格式转换')
        root.geometry('920x720')
        root.minsize(860, 640)
        root.configure(bg=BG)
        root.protocol('WM_DELETE_WINDOW', self.on_close)

        style = ttk.Style()
        default_font = tkfont.nametofont('TkDefaultFont')
        default_font.configure(family=UI_FONT, size=9)
        self._setup_styles(style)

        self._build()
        enable_file_drop(self.root, self._on_drop_files)

    def _setup_styles(self, style):
        try:
            style.theme_use('clam')
        except tk.TclError:
            pass
        style.configure('.', font=(UI_FONT, 9), background=BG, foreground=INK)
        style.configure('TCombobox', fieldbackground=CARD, background=CARD,
                        foreground=INK, arrowcolor=MUTED, bordercolor=LINE,
                        lightcolor=CARD, darkcolor=CARD, padding=(10, 6),
                        relief='flat', arrowsize=12)
        style.map('TCombobox',
                  fieldbackground=[('readonly', CARD), ('disabled', '#f4f4f5')],
                  foreground=[('readonly', INK), ('disabled', SUBTLE)],
                  selectbackground=[('readonly', CARD)],
                  selectforeground=[('readonly', INK)],
                  bordercolor=[('focus', INK), ('hover', '#c9c9cc')],
                  lightcolor=[('focus', INK)], darkcolor=[('focus', INK)],
                  background=[('active', '#f4f4f5')],
                  arrowcolor=[('disabled', SUBTLE), ('active', INK)])
        style.configure('TSpinbox', fieldbackground=CARD, background=CARD,
                        foreground=INK, arrowcolor=MUTED, bordercolor=LINE,
                        lightcolor=CARD, darkcolor=CARD, padding=(8, 5),
                        arrowsize=10, insertcolor=INK)
        style.map('TSpinbox',
                  fieldbackground=[('disabled', '#f4f4f5')],
                  foreground=[('disabled', SUBTLE)],
                  bordercolor=[('focus', INK)],
                  lightcolor=[('focus', INK)], darkcolor=[('focus', INK)],
                  arrowcolor=[('disabled', '#d4d4d8'), ('active', INK)],
                  background=[('active', '#f4f4f5')])
        style.configure('Treeview', background=CARD, fieldbackground=CARD,
                        foreground=INK, rowheight=34, borderwidth=0,
                        relief='flat', font=(UI_FONT, 10), padding=(8, 4))
        style.map('Treeview', background=[('selected', SELECT)],
                  foreground=[('selected', INK)])
        style.configure('Treeview.Heading', background=CARD, foreground=MUTED,
                        relief='flat', borderwidth=0, padding=(8, 8),
                        font=(UI_FONT, 9, 'bold'))
        style.map('Treeview.Heading', background=[('active', '#fafafa')],
                  foreground=[('active', INK)])
        style.configure('Vertical.TScrollbar', background='#d4d4d8',
                        troughcolor=CARD, bordercolor=CARD, darkcolor='#d4d4d8',
                        lightcolor='#d4d4d8', arrowcolor=CARD, arrowsize=0,
                        relief='flat', borderwidth=0)
        style.map('Vertical.TScrollbar',
                  background=[('active', '#a1a1aa'), ('pressed', '#71717a')])

    def _build(self):
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill='x', padx=18, pady=(16, 10))
        RoundedButton(top, '添加图片…', self.add_files, kind='secondary').pack(side='left')
        RoundedButton(top, '添加文件夹…', self.add_folder, kind='secondary').pack(
            side='left', padx=(8, 0))
        RoundedButton(top, '移除选中', self.remove_selected, kind='ghost').pack(
            side='left', padx=(8, 0))
        RoundedButton(top, '清空列表', self.clear_list, kind='ghost').pack(
            side='left', padx=(2, 0))
        self.count_var = tk.StringVar(value='0 张图片')
        self.count_chip = PillLabel(top, '0 张图片')
        self.count_chip.pack(side='right')
        try:
            self.count_var.trace_add('write', self._on_count_change)
        except Exception:
            pass

        wrap = RoundedPanel(self.root, padx=1, pady=1, radius=12, height=280)
        wrap.pack(fill='both', expand=True, padx=18)
        holder = wrap.body
        columns = ('name', 'fmt', 'size', 'bytes', 'status')
        self.tree = ttk.Treeview(holder, columns=columns, show='headings',
                                 selectmode='extended')
        for column, text, width, anchor, stretch in (
                ('name', '文件', 380, 'w', True), ('fmt', '格式', 80, 'w', False),
                ('size', '尺寸', 120, 'w', False), ('bytes', '大小', 100, 'w', False),
                ('status', '状态', 230, 'w', False)):
            self.tree.heading(column, text=text, anchor=anchor)
            self.tree.column(column, width=width, minwidth=60, anchor=anchor,
                             stretch=stretch)
        self.tree.tag_configure('pending', foreground='#52525b')
        self.tree.tag_configure('run', foreground=INK)
        self.tree.tag_configure('done', foreground='#15803d')
        self.tree.tag_configure('fail', foreground='#b91c1c')
        self.tree.tag_configure('skip', foreground=SUBTLE)
        self.tree.tag_configure('hover', background='#fafafa')
        self.tree.pack(side='left', fill='both', expand=True)
        scroll = ttk.Scrollbar(holder, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self._row_tag = {}
        self._hover_row = None
        self.tree.bind('<Delete>', lambda _e: self.remove_selected())
        self.tree.bind('<BackSpace>', lambda _e: self.remove_selected())
        self.tree.bind('<Button-3>', self._tree_menu)
        self.tree.bind('<Motion>', self._on_tree_motion)
        self.tree.bind('<Leave>', self._on_tree_leave)
        self._menu = tk.Menu(self.root, tearoff=0, bg=CARD, fg=INK,
                             activebackground='#f4f4f5', activeforeground=INK,
                             bd=0, relief='flat', font=(UI_FONT, 9))
        self._menu.add_command(label='移除选中', command=self.remove_selected)
        self._menu.add_command(label='清空列表', command=self.clear_list)

        self.empty_canvas = tk.Canvas(holder, bg=CARD, highlightthickness=0, bd=0,
                                      cursor='arrow')
        self.empty_canvas.bind('<Configure>', self._draw_empty_state)
        self._refresh_empty_state()

        opts_card = RoundedCard(self.root, padx=16, pady=14, radius=12)
        opts_card.pack(fill='x', padx=18, pady=(12, 0))
        opts = opts_card.body
        small = (UI_FONT, 9)
        hint_font = (UI_FONT, 9)
        hint_fg = SUBTLE

        row1 = tk.Frame(opts, bg=CARD)
        row1.pack(fill='x')
        tk.Label(row1, text='输出格式', bg=CARD, fg=MUTED, font=small).pack(side='left')
        self.format_var = tk.StringVar(value=self.settings.get('format', 'PNG'))
        self.format_box = RoundedSelect(
            row1, self.format_var,
            values=[name for name, _ext in FORMATS], width_chars=9, font=small)
        self.format_box.pack(side='left', padx=(8, 0))
        self.format_box.bind('<<ComboboxSelected>>', lambda _e: self._sync_quality())
        tk.Label(row1, text='质量', bg=CARD, fg=MUTED, font=small).pack(
            side='left', padx=(20, 0))
        self.quality_var = tk.StringVar(value=str(self.settings.get('quality', 90)))
        self.quality_spin = RoundedNumber(
            row1, self.quality_var, from_=1, to=100, width_chars=5, font=small)
        self.quality_spin.pack(side='left', padx=(8, 0))
        tk.Label(row1, text='仅 JPG / WEBP 有效', bg=CARD, fg=hint_fg,
                 font=hint_font).pack(side='left', padx=(8, 0))

        row2 = tk.Frame(opts, bg=CARD)
        row2.pack(fill='x', pady=(10, 0))
        tk.Label(row2, text='最长边不超过', bg=CARD, fg=MUTED,
                 font=small).pack(side='left')
        self.edge_var = tk.StringVar(value=str(self.settings.get('max_edge', 0)))
        RoundedNumber(row2, self.edge_var, from_=0, to=20000, width_chars=6,
                      font=small).pack(side='left', padx=(8, 4))
        tk.Label(row2, text='像素（0 = 不缩放，只缩小不放大）', bg=CARD,
                 fg=hint_fg, font=hint_font).pack(side='left')
        self.merge_var = tk.BooleanVar(
            value=bool(self.settings.get('pdf_merge', True)))
        self.merge_check = ToggleCheck(row2, '多张图片合并成一个 PDF',
                                       self.merge_var)
        self.merge_check.pack(side='left', padx=(24, 0))

        row3 = tk.Frame(opts, bg=CARD)
        row3.pack(fill='x', pady=(10, 0))
        self.out_mode = tk.StringVar(value=self.settings.get('out_mode', 'same'))
        tk.Label(row3, text='输出位置', bg=CARD, fg=MUTED, font=small).pack(side='left')
        ToggleRadio(row3, '原文件夹', self.out_mode, 'same').pack(side='left', padx=(8, 0))
        ToggleRadio(row3, '指定文件夹', self.out_mode, 'custom').pack(side='left', padx=(12, 0))
        self.out_var = tk.StringVar(value=self.settings.get('out_dir', ''))
        RoundedEntry(row3, textvariable=self.out_var, width_chars=30,
                     font=small, height=32).pack(side='left', padx=(8, 8))
        RoundedButton(row3, '选择…', self.pick_out_dir, kind='secondary',
                      height=32, padx=12).pack(side='left')

        row4 = tk.Frame(opts, bg=CARD)
        row4.pack(fill='x', pady=(10, 0))
        tk.Label(row4, text='输出文件名', bg=CARD, fg=MUTED,
                 font=small).pack(side='left')
        self.out_name_var = tk.StringVar(value=str(self.settings.get('out_name', '')))
        RoundedEntry(row4, textvariable=self.out_name_var, width_chars=20,
                     font=small, height=32).pack(side='left', padx=(8, 10))
        tk.Label(row4, text='可选；留空沿用原名；单个用此名，多个自动加 _1、_2…（合并 PDF 用此名）',
                 bg=CARD, fg=hint_fg, font=hint_font).pack(side='left')

        foot = tk.Frame(self.root, bg=BG)
        foot.pack(fill='x', padx=18, pady=(12, 14))
        self.start_btn = RoundedButton(foot, '开始转换', self.start, kind='primary',
                                       height=36, padx=18, font=(UI_FONT, 10, 'bold'))
        self.start_btn.pack(side='left')
        self.stop_btn = RoundedButton(foot, '停止', self.stop, kind='secondary',
                                      height=36, padx=14, state='disabled')
        self.stop_btn.pack(side='left', padx=(8, 0))
        RoundedButton(foot, '打开输出目录', self.open_out_dir, kind='ghost',
                      height=36, padx=12).pack(side='left', padx=(6, 0))
        self.progress = RoundedProgress(foot, height=10)
        self.progress.pack(side='left', fill='x', expand=True, padx=(14, 12), pady=13)
        self.status_var = tk.StringVar(value='把图片或文件夹拖进窗口，选好格式后点「开始转换」。')
        tk.Label(foot, textvariable=self.status_var, bg=BG, fg=MUTED,
                 font=small).pack(side='right')

        self._sync_quality()

    def _on_count_change(self, *_args):
        try:
            self.count_chip.set_text(self.count_var.get())
        except Exception:
            pass

    def _draw_empty_state(self, _event=None):
        c = getattr(self, 'empty_canvas', None)
        if c is None:
            return
        try:
            w = c.winfo_width()
            h = c.winfo_height()
            if w < 60 or h < 60:
                return
            c.delete('all')
            margin = 24
            pts = _rounded_points(margin, margin, w - margin, h - margin, 14)
            c.create_line(*(pts + pts[:2]), fill='#e4e4e7', width=1, dash=(5, 5),
                          capstyle='round', joinstyle='round')
            cx = w / 2.0
            cy = h / 2.0 - 6
            _round_rect(c, cx - 34, cy - 54, cx + 34, cy - 8, 8,
                        fill='#fafafa', outline='#d4d4d8', width=1)
            c.create_oval(cx + 15, cy - 45, cx + 24, cy - 36, outline='#d4d4d8', width=1)
            c.create_line(cx - 26, cy - 12, cx - 10, cy - 31, cx + 2, cy - 19,
                          cx + 14, cy - 31, cx + 28, cy - 14, fill='#d4d4d8',
                          width=2, joinstyle='round', capstyle='round')
            c.create_text(cx, cy + 20, text='把图片或文件夹拖到这里',
                          fill='#3f3f46', font=(UI_FONT, 12, 'bold'))
            c.create_text(cx, cy + 44,
                          text='或点「添加图片…」「添加文件夹…」 · 支持 PNG / JPG / WEBP / BMP / TIFF / GIF / ICO / PDF',
                          fill=SUBTLE, font=(UI_FONT, 9))
        except Exception:
            pass

    def _refresh_empty_state(self):
        try:
            if self.tree.get_children():
                self.empty_canvas.place_forget()
            else:
                self.empty_canvas.place(relx=0, rely=0, relwidth=1, relheight=1)
                self.empty_canvas.lift()
                self.empty_canvas.after_idle(self._draw_empty_state)
        except Exception:
            pass

    @staticmethod
    def _status_tag(status):
        text = str(status or '')
        if text.startswith('完成'):
            return 'done'
        if text.startswith('失败'):
            return 'fail'
        if text.startswith('跳过'):
            return 'skip'
        if text.startswith('待合并') or text.startswith('进行'):
            return 'run'
        return 'pending'

    def _apply_row_tags(self, iid):
        try:
            if not self.tree.exists(iid):
                return
            base = self._row_tag.get(iid, 'pending')
            tags = (base, 'hover') if iid == self._hover_row else (base,)
            current = tuple(self.tree.item(iid, 'tags') or ())
            if current != tags:
                self.tree.item(iid, tags=tags)
        except Exception:
            pass

    def _on_tree_motion(self, event):
        try:
            row = self.tree.identify_row(event.y)
        except Exception:
            row = ''
        if row == (self._hover_row or ''):
            return
        old = self._hover_row
        self._hover_row = row or None
        if old:
            self._apply_row_tags(old)
        if row:
            self._apply_row_tags(row)

    def _on_tree_leave(self, _event=None):
        old = self._hover_row
        self._hover_row = None
        if old:
            self._apply_row_tags(old)

    def _sync_quality(self):
        state = 'normal' if self.format_var.get() in ('JPEG', 'WEBP') else 'disabled'
        try:
            self.quality_spin.configure(state=state)
        except Exception:
            pass
        try:
            self.merge_check.configure(
                state='normal' if self.format_var.get() == 'PDF' else 'disabled')
        except Exception:
            pass

    def _add_path(self, path):
        path = os.path.abspath(path)
        if self.tree.exists(path):
            return False
        if path.lower().endswith(PDF_EXTS):
            pages = pdf_page_count(path)
            size_text = '%d 页' % pages if pages else 'PDF'
        else:
            try:
                with Image.open(path) as image:
                    size_text = '%d × %d' % image.size
            except Exception:
                size_text = '?'
        try:
            bytes_text = human_size(os.path.getsize(path))
        except OSError:
            bytes_text = '?'
        ext = os.path.splitext(path)[1].lower()
        self.tree.insert('', 'end', iid=path, values=(
            os.path.basename(path), ext.lstrip('.').upper(), size_text,
            bytes_text, '等待'), tags=('pending',))
        self._row_tag[path] = 'pending'
        self.count_var.set('%d 张图片' % len(self.tree.get_children()))
        self._refresh_empty_state()
        return True

    def add_files(self):
        picked = filedialog.askopenfilenames(
            parent=self.root, title='选择图片',
            filetypes=[('图片 / PDF', '*.png *.jpg *.jpeg *.webp *.bmp *.tif '
                                      '*.tiff *.gif *.ico *.pdf'),
                       ('所有文件', '*.*')])
        for path in picked:
            self._add_path(path)

    def add_folder(self):
        folder = filedialog.askdirectory(parent=self.root, title='选择图片文件夹')
        if not folder:
            return
        count = 0
        for root_dir, _dirs, files in os.walk(folder):
            for name in sorted(files):
                if name.lower().endswith(INPUT_EXTS):
                    self._add_path(os.path.join(root_dir, name))
                    count += 1
        self.status_var.set('从文件夹加入 %d 张图片。' % count)

    def _on_drop_files(self, paths):
        """资源管理器拖入文件/文件夹时调用。"""
        before = len(self.tree.get_children())
        ignored = 0
        for raw in paths:
            raw = raw.strip().strip('"')
            if not raw:
                ignored += 1
                continue
            path = os.path.abspath(raw)
            if os.path.isdir(path):
                for root_dir, _dirs, files in os.walk(path):
                    for name in sorted(files):
                        if name.lower().endswith(INPUT_EXTS):
                            self._add_path(os.path.join(root_dir, name))
            elif path.lower().endswith(INPUT_EXTS) and os.path.isfile(path):
                self._add_path(path)
            else:
                ignored += 1
        added = len(self.tree.get_children()) - before
        if added and ignored:
            self.status_var.set('已拖入添加 %d 张图片，忽略 %d 个不支持的文件。'
                                % (added, ignored))
        elif added:
            self.status_var.set('已拖入添加 %d 张图片。' % added)
        elif ignored:
            self.status_var.set('拖入的内容里没有可转换的图片（忽略 %d 项）。'
                                % ignored)
        else:
            self.status_var.set('拖入的图片已经在列表里了。')

    def _tree_menu(self, event):
        row = self.tree.identify_row(event.y)
        if row:
            if row not in self.tree.selection():
                self.tree.selection_set(row)
            self._menu.tk_popup(event.x_root, event.y_root)
        else:
            self._menu.tk_popup(event.x_root, event.y_root)

    def remove_selected(self):
        selected = self.tree.selection()
        if not selected:
            self.status_var.set('先点选要移除的条目（按 Ctrl / Shift 可多选），再按 Delete 或点「移除选中」。')
            return
        for iid in selected:
            self._row_tag.pop(iid, None)
            if iid == self._hover_row:
                self._hover_row = None
            self.tree.delete(iid)
        self.count_var.set('%d 张图片' % len(self.tree.get_children()))
        self.status_var.set('已从列表移除 %d 项（只移除列表，不会删除磁盘上的原文件）。' % len(selected))
        self._refresh_empty_state()

    def clear_list(self):
        count = len(self.tree.get_children())
        self.tree.delete(*self.tree.get_children())
        self._row_tag.clear()
        self._hover_row = None
        self.count_var.set('0 张图片')
        if count:
            self.status_var.set('已清空列表（共 %d 项，不会删除磁盘上的原文件）。' % count)
        self._refresh_empty_state()

    def pick_out_dir(self):
        folder = filedialog.askdirectory(parent=self.root, title='选择输出文件夹')
        if folder:
            self.out_var.set(folder)
            self.out_mode.set('custom')

    def open_out_dir(self):
        folder = self._last_out_dir or self.out_var.get().strip()
        if not folder or not os.path.isdir(folder):
            folder = os.path.dirname(os.path.abspath(
                self.tree.get_children()[0])) if self.tree.get_children() else ''
        if folder and os.path.isdir(folder):
            os.startfile(folder)
        else:
            messagebox.showinfo('图片格式转换', '还没有可打开的输出文件夹。')

    def _config(self):
        fmt = self.format_var.get()
        try:
            quality = max(1, min(100, int(self.quality_var.get() or 90)))
        except ValueError:
            quality = 90
        try:
            max_edge = max(0, int(self.edge_var.get() or 0))
        except ValueError:
            max_edge = 0
        mode = self.out_mode.get()
        out_dir = self.out_var.get().strip()
        if mode == 'custom' and not out_dir:
            raise ValueError('请先选择输出文件夹。')
        raw_name = self.out_name_var.get().strip()
        out_name = sanitize_out_name(raw_name, dict(FORMATS).get(fmt, ''))
        if raw_name and not out_name:
            raise ValueError('输出文件名无效，请换一个名称。')
        return {'format': fmt, 'quality': quality, 'max_edge': max_edge,
                'mode': mode, 'out_dir': out_dir, 'out_name': out_name}

    def start(self):
        if self._running:
            return
        items = list(self.tree.get_children())
        if not items:
            messagebox.showinfo('图片格式转换', '列表里还没有图片。')
            return
        try:
            cfg = self._config()
        except ValueError as exc:
            messagebox.showinfo('图片格式转换', str(exc))
            return
        fmt = cfg['format']
        ext = dict(FORMATS)[fmt]
        for iid in items:
            try:
                values = list(self.tree.item(iid, 'values'))
                values[4] = '等待'
                self.tree.item(iid, values=values)
            except Exception:
                pass
            self._row_tag[iid] = 'pending'
            self._apply_row_tags(iid)
        self._running = True
        self._stop.clear()
        self.start_btn.configure(state='disabled')
        self.stop_btn.configure(state='normal')
        self.progress.configure(maximum=len(items), value=0)
        self.status_var.set('开始转换…')
        threading.Thread(target=self._work, args=(items, cfg, fmt, ext),
                         daemon=True).start()

    def _work(self, items, cfg, fmt, ext):
        done = skipped = failed = 0
        out_dirs = set()
        total = len(items)
        processed = 0
        if fmt == 'PDF':
            image_items = [iid for iid in items if not self._is_pdf(iid)]
            for iid in items:
                if self._is_pdf(iid):
                    skipped += 1
                    processed += 1
                    self._row(iid, '跳过（无需 PDF→PDF）', processed, total, done)
            if image_items:
                if self.merge_var.get():
                    folder = self._out_folder(cfg, image_items[0])
                    images = []
                    ok_items = []
                    for idx, iid in enumerate(image_items, 1):
                        if self._stop.is_set():
                            break
                        try:
                            with Image.open(iid) as opened:
                                image = _prepare_image(
                                    ImageOps.exif_transpose(opened), 'PDF',
                                    cfg['max_edge'])
                            images.append(image.convert('RGB'))
                            ok_items.append(iid)
                            self._row(iid, '待合并…', idx, len(image_items), done)
                        except Exception as exc:
                            failed += 1
                            self._row(iid, '失败：%s' % str(exc)[:40],
                                      idx, len(image_items), done)
                    if images and not self._stop.is_set():
                        try:
                            os.makedirs(folder, exist_ok=True)
                            if cfg.get('out_name'):
                                stem = cfg['out_name']
                            else:
                                stem = '合并_%s' % os.path.splitext(
                                    os.path.basename(image_items[0]))[0]
                            dst = unique_path(folder, stem, '.pdf')
                            if len(images) == 1:
                                images[0].save(dst, 'PDF', resolution=150)
                            else:
                                images[0].save(dst, 'PDF', resolution=150,
                                               save_all=True,
                                               append_images=images[1:])
                            done = len(ok_items)
                            out_dirs.add(folder)
                            for iid in ok_items:
                                self._row(
                                    iid, '已合并 → %s' % os.path.basename(dst),
                                    len(image_items), len(image_items), done)
                        except Exception as exc:
                            failed += len(ok_items)
                            self.root.after(
                                0, lambda m=str(exc)[:60]: self.status_var.set(
                                    '合并失败：%s' % m))
                else:
                    for idx, iid in enumerate(image_items, 1):
                        if self._stop.is_set():
                            break
                        folder = self._out_folder(cfg, iid)
                        try:
                            os.makedirs(folder, exist_ok=True)
                            with Image.open(iid) as opened:
                                image = _prepare_image(
                                    ImageOps.exif_transpose(opened), 'PDF',
                                    cfg['max_edge'])
                            custom = cfg.get('out_name') or ''
                            if custom:
                                stem = ('%s_%d' % (custom, idx)
                                        if len(image_items) > 1 else custom)
                            else:
                                stem = os.path.splitext(os.path.basename(iid))[0]
                            dst = unique_path(folder, stem, '.pdf')
                            image.convert('RGB').save(dst, 'PDF', resolution=150)
                            done += 1
                            out_dirs.add(folder)
                            self._row(iid, '完成 → %s' % os.path.basename(dst),
                                      idx, len(image_items), done)
                        except Exception as exc:
                            failed += 1
                            self._row(iid, '失败：%s' % str(exc)[:40],
                                      idx, len(image_items), done)
            if out_dirs:
                self._last_out_dir = sorted(out_dirs)[0]
            self.root.after(0, lambda: self._finished(done, skipped, failed))
            return

        for item_index, iid in enumerate(items, 1):
            if self._stop.is_set():
                break
            processed += 1
            if not os.path.exists(iid):
                failed += 1
                self._row(iid, '失败：文件不存在', processed, total, done)
                continue
            if self._is_pdf(iid):
                try:
                    custom = cfg.get('out_name') or ''
                    if custom:
                        base = ('%s_%d' % (custom, item_index)
                                if len(items) > 1 else custom)
                    else:
                        base = ''
                    saved, pages = self._pdf_to_images(
                        iid, cfg, fmt, ext, out_name=base)
                    done += saved
                    out_dirs.add(self._out_folder(cfg, iid))
                    self._row(iid, '完成（%d 页 → %d 张）' % (pages, saved),
                              processed, total, done)
                except Exception as exc:
                    failed += 1
                    self._row(iid, '失败：%s' % str(exc)[:40],
                              processed, total, done)
                continue
            src_ext = os.path.splitext(iid)[1].lower()
            if EXT_TO_FORMAT.get(src_ext) == fmt:
                skipped += 1
                self._row(iid, '跳过（已是 %s）' % fmt.upper(),
                          processed, total, done)
                continue
            folder = self._out_folder(cfg, iid)
            try:
                os.makedirs(folder, exist_ok=True)
                custom = cfg.get('out_name') or ''
                if custom:
                    stem = ('%s_%d' % (custom, item_index)
                            if len(items) > 1 else custom)
                else:
                    stem = os.path.splitext(os.path.basename(iid))[0]
                dst = unique_path(folder, stem, '.' + ext)
                convert_image(iid, dst, fmt, cfg['quality'], cfg['max_edge'])
            except Exception as exc:
                failed += 1
                self._row(iid, '失败：%s' % str(exc)[:40], processed, total, done)
                continue
            done += 1
            out_dirs.add(folder)
            self._row(iid, '完成 → %s' % os.path.basename(dst),
                      processed, total, done)
        if out_dirs:
            self._last_out_dir = sorted(out_dirs)[0]
        self.root.after(0, lambda: self._finished(done, skipped, failed))

    @staticmethod
    def _is_pdf(path):
        return path.lower().endswith(PDF_EXTS)

    def _out_folder(self, cfg, src):
        if cfg['mode'] == 'custom':
            return cfg['out_dir']
        return os.path.dirname(os.path.abspath(src))

    def _pdf_to_images(self, src, cfg, fmt, ext, out_name=''):
        import pymupdf
        folder = self._out_folder(cfg, src)
        os.makedirs(folder, exist_ok=True)
        stem = out_name or os.path.splitext(os.path.basename(src))[0]
        doc = pymupdf.open(src)
        saved = 0
        try:
            total_pages = doc.page_count
            for pno in range(total_pages):
                if self._stop.is_set():
                    break
                pix = doc.load_page(pno).get_pixmap(dpi=150)
                image = Image.frombytes(
                    'RGB', (pix.width, pix.height), pix.samples)
                image = _prepare_image(image, fmt, cfg['max_edge'])
                dst = unique_path(folder, '%s_p%d' % (stem, pno + 1), '.' + ext)
                save_image(image, dst, fmt, cfg['quality'])
                saved += 1
                try:
                    self.root.after(
                        0, lambda i=pno, n=total_pages: self.status_var.set(
                            'PDF 第 %d/%d 页…' % (i + 1, n)))
                except Exception:
                    pass
        finally:
            doc.close()
        return saved, total_pages

    def _row(self, iid, status, index, total, done):
        def apply():
            try:
                if self.tree.exists(iid):
                    values = list(self.tree.item(iid, 'values'))
                    values[4] = status
                    self.tree.item(iid, values=values)
                    self._row_tag[iid] = self._status_tag(status)
                    self._apply_row_tags(iid)
                self.progress.configure(value=index)
                self.status_var.set('进行中 %d/%d · 成功 %d 张'
                                    % (index, total, done))
            except Exception:
                pass
        try:
            self.root.after(0, apply)
        except Exception:
            pass

    def _finished(self, done, skipped, failed):
        self._running = False
        try:
            self.start_btn.configure(state='normal')
            self.stop_btn.configure(state='disabled')
        except Exception:
            pass
        self.status_var.set('完成：成功 %d 张，跳过 %d 张，失败 %d 张。'
                            % (done, skipped, failed))
        self._save()

    def _save(self):
        data = dict(self.settings)
        data.update({
            'format': self.format_var.get(),
            'quality': self.quality_var.get(),
            'max_edge': self.edge_var.get(),
            'out_mode': self.out_mode.get(),
            'out_dir': self.out_var.get().strip(),
            'out_name': self.out_name_var.get().strip(),
            'pdf_merge': bool(self.merge_var.get()),
        })
        self.settings = data
        save_settings(data)

    def stop(self):
        self._stop.set()
        self.status_var.set('已请求停止，当前图片转完就停。')

    def on_close(self):
        self._stop.set()
        self._save()
        self.root.destroy()


def main():
    root = tk.Tk()
    try:
        dpi = root.winfo_fpixels('1i')
        root.tk.call('tk', 'scaling', dpi / 72.0)
    except tk.TclError:
        pass
    ConverterApp(root)
    try:
        root.lift()
        root.focus_force()
    except tk.TclError:
        pass
    try:
        root.attributes('-alpha', 0.0)
        state = {'i': 0}

        def fade_in():
            try:
                state['i'] += 1
                alpha = min(1.0, state['i'] / 10.0)
                root.attributes('-alpha', alpha)
                if alpha < 1.0:
                    root.after(16, fade_in)
                else:
                    refresh_file_drop(root)
            except tk.TclError:
                refresh_file_drop(root)

        root.after(20, fade_in)
    except tk.TclError:
        pass
    root.mainloop()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
