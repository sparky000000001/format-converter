# -*- coding: utf-8 -*-
"""图片格式转换：批量把图片转成 PNG / JPG / WEBP / BMP / TIFF / GIF / ICO。"""
import ctypes
import json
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

BG = '#f7f7f7'
CARD = '#ffffff'
LINE = '#dcdcdc'
MUTED = '#777777'
ACCENT = '#1a73e8'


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


class ConverterApp:
    def __init__(self, root):
        self.root = root
        self.settings = load_settings()
        self._running = False
        self._stop = threading.Event()
        self._last_out_dir = ''

        root.title('图片格式转换')
        root.geometry('900x680')
        root.configure(bg=BG)
        root.protocol('WM_DELETE_WINDOW', self.on_close)

        style = ttk.Style()
        try:
            style.theme_use('vista')
        except tk.TclError:
            pass
        default_font = tkfont.nametofont('TkDefaultFont')
        default_font.configure(family='Microsoft YaHei UI', size=9)

        self._build()
        enable_file_drop(self.root, self._on_drop_files)

    def _build(self):
        top = tk.Frame(self.root, bg=BG)
        top.pack(fill='x', padx=16, pady=(14, 6))
        ttk.Button(top, text='添加图片…', command=self.add_files).pack(side='left')
        ttk.Button(top, text='添加文件夹…', command=self.add_folder).pack(
            side='left', padx=(6, 0))
        ttk.Button(top, text='移除选中', command=self.remove_selected).pack(
            side='left', padx=(6, 0))
        ttk.Button(top, text='清空列表', command=self.clear_list).pack(
            side='left', padx=(6, 0))
        self.count_var = tk.StringVar(value='0 张图片')
        tk.Label(top, textvariable=self.count_var, bg=BG, fg=MUTED,
                 font=('Microsoft YaHei UI', 9)).pack(side='right')

        wrap = tk.Frame(self.root, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        wrap.pack(fill='both', expand=True, padx=16)
        columns = ('name', 'fmt', 'size', 'bytes', 'status')
        self.tree = ttk.Treeview(wrap, columns=columns, show='headings',
                                 selectmode='extended')
        for column, text, width, anchor in (
                ('name', '文件', 380, 'w'), ('fmt', '格式', 70, 'w'),
                ('size', '尺寸', 110, 'w'), ('bytes', '大小', 90, 'w'),
                ('status', '状态', 150, 'w')):
            self.tree.heading(column, text=text)
            self.tree.column(column, width=width, anchor=anchor)
        self.tree.pack(side='left', fill='both', expand=True)
        scroll = ttk.Scrollbar(wrap, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.tree.bind('<Delete>', lambda _e: self.remove_selected())
        self.tree.bind('<BackSpace>', lambda _e: self.remove_selected())
        self.tree.bind('<Button-3>', self._tree_menu)
        self._menu = tk.Menu(self.root, tearoff=0)
        self._menu.add_command(label='移除选中', command=self.remove_selected)
        self._menu.add_command(label='清空列表', command=self.clear_list)

        opts = tk.Frame(self.root, bg=BG)
        opts.pack(fill='x', padx=16, pady=(10, 0))

        row1 = tk.Frame(opts, bg=BG)
        row1.pack(fill='x')
        tk.Label(row1, text='输出格式', bg=BG, fg=MUTED,
                 font=('Microsoft YaHei UI', 9)).pack(side='left')
        self.format_var = tk.StringVar(value=self.settings.get('format', 'PNG'))
        self.format_box = ttk.Combobox(
            row1, textvariable=self.format_var, state='readonly', width=10,
            values=[name for name, _ext in FORMATS])
        self.format_box.pack(side='left', padx=(6, 0))
        self.format_box.bind('<<ComboboxSelected>>', lambda _e: self._sync_quality())

        tk.Label(row1, text='质量', bg=BG, fg=MUTED,
                 font=('Microsoft YaHei UI', 9)).pack(side='left', padx=(18, 0))
        self.quality_var = tk.StringVar(value=str(self.settings.get('quality', 90)))
        self.quality_spin = ttk.Spinbox(row1, from_=1, to=100, width=5,
                                        textvariable=self.quality_var)
        self.quality_spin.pack(side='left', padx=(6, 0))
        tk.Label(row1, text='（仅 JPG / WEBP 有效）', bg=BG, fg='#999999',
                 font=('Microsoft YaHei UI', 9)).pack(side='left', padx=(6, 0))

        row2 = tk.Frame(opts, bg=BG)
        row2.pack(fill='x', pady=(8, 0))
        tk.Label(row2, text='最长边不超过', bg=BG, fg=MUTED,
                 font=('Microsoft YaHei UI', 9)).pack(side='left')
        self.edge_var = tk.StringVar(value=str(self.settings.get('max_edge', 0)))
        ttk.Spinbox(row2, from_=0, to=20000, width=7,
                    textvariable=self.edge_var).pack(side='left', padx=(6, 4))
        tk.Label(row2, text='像素（0 = 不缩放，只缩小不放大）', bg=BG, fg='#999999',
                 font=('Microsoft YaHei UI', 9)).pack(side='left')
        self.merge_var = tk.BooleanVar(
            value=bool(self.settings.get('pdf_merge', True)))
        self.merge_check = tk.Checkbutton(
            row2, text='多张图片合并成一个 PDF', variable=self.merge_var,
            bg=BG, activebackground=BG, selectcolor=BG,
            font=('Microsoft YaHei UI', 9))
        self.merge_check.pack(side='left', padx=(24, 0))

        row3 = tk.Frame(opts, bg=BG)
        row3.pack(fill='x', pady=(8, 0))
        self.out_mode = tk.StringVar(value=self.settings.get('out_mode', 'same'))
        tk.Label(row3, text='输出位置', bg=BG, fg=MUTED,
                 font=('Microsoft YaHei UI', 9)).pack(side='left')
        tk.Radiobutton(row3, text='原文件夹', variable=self.out_mode, value='same',
                       bg=BG, activebackground=BG, selectcolor=BG,
                       font=('Microsoft YaHei UI', 9)).pack(side='left', padx=(6, 0))
        tk.Radiobutton(row3, text='指定文件夹', variable=self.out_mode, value='custom',
                       bg=BG, activebackground=BG, selectcolor=BG,
                       font=('Microsoft YaHei UI', 9)).pack(side='left', padx=(10, 0))
        self.out_var = tk.StringVar(value=self.settings.get('out_dir', ''))
        tk.Entry(row3, textvariable=self.out_var, width=40, bd=0,
                 highlightbackground=LINE, highlightthickness=1).pack(
            side='left', padx=(6, 6), ipady=3)
        ttk.Button(row3, text='选择…', command=self.pick_out_dir).pack(side='left')

        row4 = tk.Frame(opts, bg=BG)
        row4.pack(fill='x', pady=(8, 0))
        tk.Label(row4, text='输出文件名', bg=BG, fg=MUTED,
                 font=('Microsoft YaHei UI', 9)).pack(side='left')
        self.out_name_var = tk.StringVar(value=str(self.settings.get('out_name', '')))
        tk.Entry(row4, textvariable=self.out_name_var, width=30, bd=0,
                 highlightbackground=LINE, highlightthickness=1).pack(
            side='left', padx=(6, 8), ipady=3)
        tk.Label(row4, text='可选；留空沿用原文件名。只输出一个文件时用这个名字，多个文件自动加 _1、_2…（合并 PDF 用这个名字）',
                 bg=BG, fg='#999999', font=('Microsoft YaHei UI', 9)).pack(side='left')

        foot = tk.Frame(self.root, bg=BG)
        foot.pack(fill='x', padx=16, pady=(10, 14))
        self.start_btn = ttk.Button(foot, text='开始转换', command=self.start)
        self.start_btn.pack(side='left')
        self.stop_btn = ttk.Button(foot, text='停止', command=self.stop,
                                   state='disabled')
        self.stop_btn.pack(side='left', padx=(8, 0))
        ttk.Button(foot, text='打开输出目录',
                   command=self.open_out_dir).pack(side='left', padx=(8, 0))
        self.progress = ttk.Progressbar(foot, mode='determinate')
        self.progress.pack(side='left', fill='x', expand=True, padx=(12, 10))
        self.status_var = tk.StringVar(value='把图片或文件夹拖进窗口，选好格式后点「开始转换」。')
        tk.Label(foot, textvariable=self.status_var, bg=BG, fg=MUTED,
                 font=('Microsoft YaHei UI', 9)).pack(side='right')

        self._sync_quality()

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
            bytes_text, '等待'))
        self.count_var.set('%d 张图片' % len(self.tree.get_children()))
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
            self.tree.delete(iid)
        self.count_var.set('%d 张图片' % len(self.tree.get_children()))
        self.status_var.set('已从列表移除 %d 项（只移除列表，不会删除磁盘上的原文件）。' % len(selected))

    def clear_list(self):
        count = len(self.tree.get_children())
        self.tree.delete(*self.tree.get_children())
        self.count_var.set('0 张图片')
        if count:
            self.status_var.set('已清空列表（共 %d 项，不会删除磁盘上的原文件）。' % count)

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
    root.mainloop()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
