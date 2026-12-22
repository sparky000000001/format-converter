# -*- coding: utf-8 -*-
"""ASCII-named launcher: avoid code page issues with Chinese paths."""
import datetime
import os
import runpy
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(HERE, '转换器.py')
if not os.path.isfile(TARGET):
    raise SystemExit('找不到 转换器.py：%s' % TARGET)
sys.argv[0] = TARGET
try:
    runpy.run_path(TARGET, run_name='__main__')
except SystemExit:
    raise
except BaseException:
    detail = traceback.format_exc()
    try:
        with open(os.path.join(HERE, '启动错误.log'), 'a', encoding='utf-8') as fh:
            fh.write('\n==== %s ====\n%s' % (
                datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'), detail))
    except OSError:
        pass
    try:
        import tkinter as tk
        from tkinter import messagebox
        holder = tk.Tk()
        holder.withdraw()
        messagebox.showerror('图片格式转换 启动失败', detail[-1600:])
        holder.destroy()
    except Exception:
        pass
    raise
