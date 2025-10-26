"""
rate_tracker/ui/app.py

Robust lazy-tab bootstrap that ensures:
- If a tab instance exposes .frame, it is packed into the scrollable inner container so content is visible.
- Exceptions during tab creation are shown to the user (messagebox) and logged; a visible placeholder is shown instead of a blank tab.
- A "Retry" button is provided on error placeholders to attempt re-creation.
- Import/export run in background threads; status bar updated.
- Keeps existing themes/workflow.

Save this file as rate_tracker/ui/app.py and restart the app (run.py) from a console.
"""
import logging
import tkinter as tk
from ttkthemes import ThemedTk
from tkinter import ttk, filedialog, messagebox
from concurrent.futures import ThreadPoolExecutor
import traceback

from rate_tracker.logging_setup import setup_logging
from rate_tracker.ui.utils import make_scrollable_tab

# Import tab classes
from rate_tracker.ui.tabs.rate_entry import RateEntryTab
from rate_tracker.ui.tabs.history import HistoryTab
from rate_tracker.ui.tabs.inventory import InventoryTab
from rate_tracker.ui.tabs.analysis import AnalysisTab
from rate_tracker.ui.tabs.product_management import ProductManagementTab
from rate_tracker.ui.tabs.tally import TallyTab

logger = logging.getLogger(__name__)

AVAILABLE_THEMES = ["arc", "plastik", "radiance", "breeze", "adapta", "equilux", "scidmint", "yaru"]

def setup_styles(root):
    style = ttk.Style(root)
    try:
        style.theme_use('clam')
    except Exception:
        try:
            style.theme_use(root.get_theme())
        except Exception:
            pass
    style.configure("TFrame", background="#F5F7FA")
    style.configure("TLabel", background="#F5F7FA", font=('Segoe UI', 10))
    style.configure("TButton", font=('Segoe UI', 10))
    style.configure("Accent.TButton", background="#2563EB", foreground='white', font=('Segoe UI', 10, 'bold'))
    style.configure("Treeview", rowheight=26, font=('Segoe UI', 10))
    style.configure("Treeview.Heading", font=('Segoe UI', 10, 'bold'), background='#E6EEF8')
    style.configure('Status.TLabel', background='#EDEFF3', padding=6)

class RateTrackerApp:
    def __init__(self, root: tk.Tk, datastore):
        self.root = root
        self.datastore = datastore

        root.title("Agri-Shop Rate & Expiry Tracker")
        root.geometry("1280x760")
        root.minsize(1000, 640)

        setup_styles(root)
        self.executor = ThreadPoolExecutor(max_workers=1)
        self._refresh_after_id = None

        self.create_menubar()
        self.create_toolbar()
        self.create_notebook()
        self.create_statusbar()

        self.set_status(f"DB: {getattr(self.datastore, 'db_path', 'unknown')}", timeout=5000)

    # --- Menus and toolbar ---
    def create_menubar(self):
        menubar = tk.Menu(self.root)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Import from Excel...", command=self.handle_import)
        file_menu.add_command(label="Export data & backup...", command=self.handle_export)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.root.quit)
        menubar.add_cascade(label="File", menu=file_menu)

        view_menu = tk.Menu(menubar, tearoff=0)
        theme_menu = tk.Menu(view_menu, tearoff=0)
        for t in AVAILABLE_THEMES:
            theme_menu.add_command(label=t, command=lambda theme=t: self.set_theme(theme))
        view_menu.add_cascade(label="Theme", menu=theme_menu)
        menubar.add_cascade(label="View", menu=view_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="README / Shortcuts", command=self.show_readme)
        menubar.add_cascade(label="Help", menu=help_menu)

        self.root.config(menu=menubar)

    def create_toolbar(self):
        toolbar = ttk.Frame(self.root)
        toolbar.pack(side='top', fill='x', padx=6, pady=(6, 0))

        btn_import = ttk.Button(toolbar, text="📥 Import", style='Toolbar.TButton', command=self.handle_import)
        btn_export = ttk.Button(toolbar, text="📤 Export", style='Toolbar.TButton', command=self.handle_export)
        btn_refresh = ttk.Button(toolbar, text="🔄 Refresh", style='Toolbar.TButton', command=lambda: self.refresh_all(debounce=True))
        btn_help = ttk.Button(toolbar, text="❓ Help", style='Toolbar.TButton', command=self.show_readme)

        btn_import.pack(side='left', padx=(2, 4))
        btn_export.pack(side='left', padx=4)
        btn_refresh.pack(side='left', padx=4)
        ttk.Separator(toolbar, orient='vertical').pack(side='left', fill='y', padx=8)
        btn_help.pack(side='left', padx=4)

        spacer = ttk.Label(toolbar, text="")
        spacer.pack(side='left', expand=True)
        ttk.Label(toolbar, text="Theme:").pack(side='left', padx=(0,4))
        self.theme_var = tk.StringVar(value=self.root.get_theme() if hasattr(self.root, 'get_theme') else 'arc')
        theme_combo = ttk.Combobox(toolbar, textvariable=self.theme_var, values=AVAILABLE_THEMES, state='readonly', width=12)
        theme_combo.pack(side='left', padx=(0,8))
        theme_combo.bind("<<ComboboxSelected>>", lambda e: self.set_theme(self.theme_var.get()))

    # --- Notebook + lazy creation with robust packing ---
    def create_notebook(self):
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill='both', expand=True, padx=8, pady=8)

        self._tabs_meta = [
            ("Rate Entry", RateEntryTab),
            ("Rate History", HistoryTab),
            ("Batch Inventory", InventoryTab),
            ("Data Analysis", AnalysisTab),
            ("Product & List Management", ProductManagementTab),
            ("Tally Stock", TallyTab),
        ]

        self._tabs = []
        for label, tab_cls in self._tabs_meta:
            container, canvas, inner = make_scrollable_tab(self.notebook)
            # Ensure inner has a background so placeholders are visible
            inner.configure(style="TFrame")
            self.notebook.add(container, text=label)
            self._tabs.append({
                "label": label,
                "class": tab_cls,
                "container": container,
                "canvas": canvas,
                "inner": inner,
                "instance": None,
                "created": False
            })

        self.notebook.bind("<<NotebookTabChanged>>", lambda e: self._on_tab_selected())
        # create first tab eagerly
        self._create_tab(0)

    def _create_tab(self, index):
        info = self._tabs[index]
        if info["created"]:
            return info["instance"]
        tab_cls = info["class"]
        inner = info["inner"]
        label = info["label"]

        # Clear inner placeholder children before creating
        for c in inner.winfo_children():
            c.destroy()

        try:
            # instantiate the tab with inner as parent
            inst = tab_cls(inner, self.datastore)
        except Exception as exc:
            tb = traceback.format_exc()
            logger.exception("Exception creating tab '%s': %s", label, exc)
            # show error label + retry button in the inner frame
            for c in inner.winfo_children():
                c.destroy()
            msg = f"Error loading tab '{label}'.\n\n{str(exc)}"
            lbl = ttk.Label(inner, text=msg, foreground="red", wraplength=900, justify='left')
            lbl.pack(fill='both', expand=True, padx=12, pady=12)
            def _retry():
                # clear and attempt to recreate
                for c in inner.winfo_children():
                    c.destroy()
                info["created"] = False
                info["instance"] = None
                self._create_tab(index)
            retry_btn = ttk.Button(inner, text="Retry", command=_retry)
            retry_btn.pack(pady=(0,12))
            # show traceback to the user to aid debugging
            messagebox.showerror(f"Error loading '{label}'", f"An error occurred while loading the tab '{label}'.\n\n{tb}\n\nSee logs for details.")
            info["instance"] = None
            info["created"] = True
            return None

        # If inst exposes a .frame attribute, pack it into the inner container so it becomes visible
        try:
            if hasattr(inst, "frame"):
                # Ensure the frame is not already managed by another geometry manager
                try:
                    inst.frame.pack_forget()
                except Exception:
                    pass
                inst.frame.pack(fill='both', expand=True)
            else:
                # if tab built directly on the parent, ensure at least one child exists in inner
                if not inner.winfo_children():
                    # place a placeholder (rare)
                    placeholder = ttk.Label(inner, text=f"Tab '{label}' created but did not add widgets to parent.", foreground="orange")
                    placeholder.pack(fill='both', expand=True, padx=12, pady=12)
        except Exception:
            logger.exception("Failed to pack frame for tab '%s'", label)

        info["instance"] = inst
        info["created"] = True

        # If inner remained empty after creation, add a conspicuous hint
        if not inner.winfo_children():
            placeholder = ttk.Label(inner, text=f"Tab '{label}' loaded but no widgets were created. Check logs.", foreground="orange", wraplength=900, justify='left')
            placeholder.pack(fill='both', expand=True, padx=12, pady=12)

        # schedule a refresh if tab defines it
        if hasattr(inst, "refresh"):
            try:
                inner.after(50, lambda: inst.refresh())
            except Exception:
                logger.exception("Error calling refresh() for tab '%s'", label)

        logger.info("Created tab: %s", label)
        return inst

    def _on_tab_selected(self):
        idx = self.notebook.index(self.notebook.select())
        try:
            inst = self._create_tab(idx)
            if hasattr(inst, "refresh"):
                self.refresh_tab(idx, debounce=True)
        except Exception:
            logger.exception("Error when selecting tab index %s", idx)

    # --- Statusbar ---
    def create_statusbar(self):
        status = ttk.Frame(self.root, relief='sunken')
        status.pack(side='bottom', fill='x')
        self.status_label = ttk.Label(status, text="Ready", style='Status.TLabel')
        self.status_label.pack(side='left', fill='x', expand=True, padx=4, pady=2)
        self.db_label = ttk.Label(status, text=f"DB: {getattr(self.datastore, 'db_path', 'unknown')}", style='Status.TLabel')
        self.db_label.pack(side='right', padx=6)

    def set_status(self, text: str, timeout: int = 5000):
        try:
            self.status_label.config(text=text)
            if timeout and timeout > 0:
                self.root.after(timeout, lambda: self.status_label.config(text=""))
        except Exception:
            logger.exception("Failed to set status message.")

    def set_theme(self, theme_name: str):
        try:
            if hasattr(self.root, 'set_theme'):
                self.root.set_theme(theme_name)
            else:
                ttk.Style(self.root).theme_use(theme_name)
            self.theme_var.set(theme_name)
            self.set_status(f"Theme: {theme_name}", timeout=3000)
        except Exception as e:
            logger.exception("Could not set theme '%s': %s", theme_name, e)
            messagebox.showerror("Theme Error", f"Could not switch theme: {e}")

    def show_readme(self):
        text = (
            "Agri-Shop Rate & Expiry Tracker\n\n"
            "If a tab fails to load you'll see an error message and a Retry button.\n"
            "Run the app from a console to capture tracebacks for me to fix any remaining issues."
        )
        messagebox.showinfo("README", text)

    # --- Import/Export (background) ---
    def handle_import(self):
        f = filedialog.askopenfilename(title="Import Excel", filetypes=[("Excel files","*.xlsx"), ("All files","*.*")])
        if not f:
            return
        if not hasattr(self.datastore, "import_from_excel"):
            messagebox.showinfo("Import", "Import not available in this datastore.")
            return

        def _import(path):
            try:
                summary = self.datastore.import_from_excel(path)
                return ("ok", summary)
            except Exception as e:
                logger.exception("Import failed: %s", e)
                return ("error", str(e) + "\n" + traceback.format_exc())

        self.set_status("Importing... (background)", timeout=0)
        future = self.executor.submit(_import, f)
        def _on_done(fut):
            status, payload = fut.result()
            def _ui():
                if status == "ok":
                    s = payload
                    lines = []
                    if s.get('history_added') is not None:
                        lines.append(f"History added: {s.get('history_added')}")
                    if s.get('batches_added') is not None:
                        lines.append(f"Batches added: {s.get('batches_added')}")
                    if s.get('tally_rows') is not None:
                        lines.append(f"Tally rows: {s.get('tally_rows')}")
                    if s.get('products_added') is not None:
                        lines.append(f"Products added: {s.get('products_added')}")
                    if s.get('categories_saved'):
                        lines.append(f"Categories saved: {s.get('categories_saved')}")
                    if s.get('companies_saved'):
                        lines.append(f"Companies saved: {s.get('companies_saved')}")
                    self.refresh_all_now()
                    self.set_status("Import finished", timeout=5000)
                    messagebox.showinfo("Import Complete", "\n".join(lines) if lines else "Import completed.")
                else:
                    self.set_status("Import failed", timeout=8000)
                    messagebox.showerror("Import Failed", payload)
            self.root.after(50, _ui)
        future.add_done_callback(lambda fut: _on_done(fut))

    def handle_export(self):
        folder = filedialog.askdirectory(title="Select folder to save exported files")
        if not folder:
            return
        if not hasattr(self.datastore, "export_to_folder"):
            messagebox.showinfo("Export", "Export not available in this datastore.")
            return

        def _export(path):
            try:
                exported = self.datastore.export_to_folder(path)
                return ("ok", exported)
            except Exception as e:
                logger.exception("Export failed: %s", e)
                return ("error", str(e) + "\n" + traceback.format_exc())

        self.set_status("Exporting... (background)", timeout=0)
        future = self.executor.submit(_export, folder)
        def _on_done(fut):
            status, payload = fut.result()
            def _ui():
                if status == "ok":
                    exported = payload
                    lines = []
                    if exported.get('excel_file'):
                        lines.append(f"Excel: {exported.get('excel_file')}")
                    if exported.get('db_backup'):
                        lines.append(f"DB backup: {exported.get('db_backup')}")
                    for k, v in exported.items():
                        if k.endswith('_csv') and v:
                            lines.append(f"{k}: {v}")
                    self.set_status("Export finished", timeout=5000)
                    messagebox.showinfo("Export Complete", "\n".join(lines))
                else:
                    self.set_status("Export failed", timeout=8000)
                    messagebox.showerror("Export Failed", payload)
            self.root.after(50, _ui)
        future.add_done_callback(lambda fut: _on_done(fut))

    # --- Refresh helpers ---
    def refresh_tab(self, index, debounce=False):
        def _do():
            try:
                inst = self._create_tab(index)
                if hasattr(inst, "refresh"):
                    inst.refresh()
            except Exception:
                logger.exception("refresh_tab failed for index %s", index)
        if debounce:
            if self._refresh_after_id:
                self.root.after_cancel(self._refresh_after_id)
            self._refresh_after_id = self.root.after(250, _do)
        else:
            _do()

    def refresh_all_now(self):
        for idx in range(len(self._tabs)):
            try:
                inst = self._create_tab(idx)
                if hasattr(inst, "refresh"):
                    inst.refresh()
            except Exception:
                logger.exception("refresh_all_now failed on tab %s", idx)

    def refresh_all(self, debounce=True):
        if debounce:
            if self._refresh_after_id:
                self.root.after_cancel(self._refresh_after_id)
            self._refresh_after_id = self.root.after(250, lambda: self.refresh_all_now())
        else:
            self.refresh_all_now()

    def run(self):
        self.root.mainloop()

def start_ui(datastore):
    setup_logging()
    try:
        root = ThemedTk(theme="arc")
    except Exception:
        root = ThemedTk()
    app = RateTrackerApp(root, datastore)
    root.protocol("WM_DELETE_WINDOW", lambda: (getattr(datastore, "close", lambda: None)(), root.destroy()))
    app.run()