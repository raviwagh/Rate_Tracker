"""
rate_tracker/ui/utils.py

Small UI helpers used by the application:

- make_scrollable_tab(parent): returns (container, canvas, inner) where `inner` is a frame you can
  build your tab UI inside; the container provides automatic vertical/horizontal scrollbars and
  mousewheel support. Use this instead of packing widgets directly into the notebook page when
  content can overflow.

This helper preserves keyboard/mouse behaviour and avoids binding to global events repeatedly.
"""
import tkinter as tk
from tkinter import ttk

def make_scrollable_tab(parent):
    """
    Create a scrollable area suitable for use as a Notebook page.

    Usage:
        container, canvas, inner = make_scrollable_tab(notebook_page)
        # build UI inside `inner` (a ttk.Frame)
        MyTab(inner, datastore)

    Returns:
        (container, canvas, inner)
    """
    container = ttk.Frame(parent)
    container.pack(fill='both', expand=True)

    canvas = tk.Canvas(container, highlightthickness=0)
    v_scroll = ttk.Scrollbar(container, orient='vertical', command=canvas.yview)
    h_scroll = ttk.Scrollbar(container, orient='horizontal', command=canvas.xview)
    canvas.configure(yscrollcommand=v_scroll.set, xscrollcommand=h_scroll.set)

    canvas.grid(row=0, column=0, sticky='nsew')
    v_scroll.grid(row=0, column=1, sticky='ns')
    h_scroll.grid(row=1, column=0, sticky='ew')

    container.grid_rowconfigure(0, weight=1)
    container.grid_columnconfigure(0, weight=1)

    inner = ttk.Frame(canvas)
    inner_id = canvas.create_window((0, 0), window=inner, anchor='nw')

    def _on_frame_config(event):
        canvas.configure(scrollregion=canvas.bbox("all"))
    inner.bind("<Configure>", _on_frame_config)

    def _on_canvas_config(event):
        # keep inner width in sync with canvas width (so horizontal scroll not required
        # unless inner's content exceeds width)
        canvas.itemconfig(inner_id, width=event.width)
    canvas.bind("<Configure>", _on_canvas_config)

    # mousewheel support
    def _on_mousewheel(event):
        # Windows: event.delta, Mac: use other bindings if desired
        # Scroll vertically; hold Shift for horizontal
        if (event.state & 0x0001):  # Shift pressed -> horizontal
            canvas.xview_scroll(-1 * int(event.delta / 120), "units")
        else:
            canvas.yview_scroll(-1 * int(event.delta / 120), "units")

    # bind to canvas only (safer than bind_all)
    canvas.bind("<MouseWheel>", _on_mousewheel)
    canvas.bind("<Shift-MouseWheel>", _on_mousewheel)

    return container, canvas, inner