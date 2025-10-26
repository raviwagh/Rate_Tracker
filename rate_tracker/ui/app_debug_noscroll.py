# Minimal debug bootstrap that uses plain Notebook pages (no scrollable canvas).
# Use this to check whether the scrollable wrapper is hiding content.
import logging
import tkinter as tk
from ttkthemes import ThemedTk
from tkinter import ttk, messagebox

from rate_tracker.datastore import DataStore
from rate_tracker.ui.tabs.rate_entry import RateEntryTab
from rate_tracker.ui.tabs.history import HistoryTab
from rate_tracker.ui.tabs.inventory import InventoryTab
from rate_tracker.ui.tabs.analysis import AnalysisTab
from rate_tracker.ui.tabs.product_management import ProductManagementTab
from rate_tracker.ui.tabs.tally import TallyTab

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

def start_ui(datastore):
    root = ThemedTk(theme="arc")
    root.title("Debug No-Scroll Notebook")
    root.geometry("1200x700")

    nb = ttk.Notebook(root)
    nb.pack(fill='both', expand=True)

    # Create plain frames (no scroll)
    tabs = [
        ("Rate Entry", RateEntryTab),
        ("Rate History", HistoryTab),
        ("Batch Inventory", InventoryTab),
        ("Data Analysis", AnalysisTab),
        ("Product & List Management", ProductManagementTab),
        ("Tally Stock", TallyTab),
    ]

    for label, cls in tabs:
        page = ttk.Frame(nb)
        nb.add(page, text=label)
        try:
            inst = cls(page, datastore)
            # if the tab class exposes .frame inside, pack it (some implementations do this)
            if hasattr(inst, "frame"):
                inst.frame.pack(fill='both', expand=True)
            if hasattr(inst, "refresh"):
                inst.refresh()
            logger.info("Created debug tab: %s", label)
        except Exception as e:
            logger.exception("Failed to create debug tab %s: %s", label, e)
            ttk.Label(page, text=f"Error loading tab {label}: {e}", foreground="red", wraplength=800).pack(fill='both', expand=True, padx=10, pady=10)

    root.mainloop()

if __name__ == "__main__":
    ds = DataStore()
    try:
        start_ui(ds)
    finally:
        ds.close()