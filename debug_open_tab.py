import tkinter as tk
from ttkthemes import ThemedTk
import logging
from rate_tracker.datastore import DataStore

# Import the RateEntryTab class from your package
from rate_tracker.ui.tabs.rate_entry import RateEntryTab

logging.basicConfig(level=logging.DEBUG)

def main():
    ds = DataStore()  # opens your DB
    root = ThemedTk(theme="arc")
    root.title("Debug - Single Tab Test")
    root.geometry("900x600")
    # create a plain frame (not the scroll wrapper) and instantiate the tab there
    frame = tk.Frame(root)
    frame.pack(fill='both', expand=True)
    try:
        tab = RateEntryTab(frame, ds)
        # If RateEntryTab uses tab.frame as its UI, pack that too if present
        if hasattr(tab, "frame"):
            tab.frame.pack(fill='both', expand=True)
        # call refresh if present
        if hasattr(tab, "refresh"):
            tab.refresh()
        root.mainloop()
    finally:
        ds.close()

if __name__ == "__main__":
    main()