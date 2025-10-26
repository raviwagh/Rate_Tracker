# rate_tracker/ui/tabs/history.py
# Updated: hide Record_ID column, add sortable columns, UI styling improvements.

import tkinter as tk
from tkinter import ttk, messagebox
import logging
import pandas as pd
from rate_tracker.config import RATE_COLUMN_NAME, DATE_FORMAT, CURRENCY_SYMBOL

logger = logging.getLogger(__name__)

class HistoryTab:
    def __init__(self, parent, datastore):
        self.datastore = datastore
        self.frame = ttk.Frame(parent)
        self.sort_state = {'col': None, 'reverse': False}
        self.build_ui(self.frame)
        self.refresh()

    def build_ui(self, parent):
        top = ttk.Frame(parent)
        top.pack(fill='x', padx=8, pady=6)
        ttk.Label(top, text="Search SKU/Cat/Comp:").pack(side='left', padx=(0,6))
        self.search_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.search_var).pack(side='left', fill='x', expand=True)
        ttk.Button(top, text="Refresh", command=self.refresh).pack(side='left', padx=6)

        # Columns: do NOT show Record_ID to user
        cols = ("Record_Date", "Category", "Company", "SKU", RATE_COLUMN_NAME, "Comment")
        tree_frame = ttk.Frame(parent)
        tree_frame.pack(fill='both', expand=True, padx=8, pady=6)
        self.tree = ttk.Treeview(tree_frame, columns=cols, show='headings')
        vsb = ttk.Scrollbar(tree_frame, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side='left', fill='both', expand=True)
        vsb.pack(side='left', fill='y')

        for c in cols:
            self.tree.heading(c, text=c, command=lambda _c=c: self.sort_by_column(_c))
            self.tree.column(c, width=120, anchor='w')

        btns = ttk.Frame(parent)
        btns.pack(fill='x', padx=8, pady=(0,8))
        ttk.Button(btns, text="Edit Selected (Enter)", command=self.edit_selected).pack(side='left', padx=4)
        ttk.Button(btns, text="Delete Selected", command=self.delete_selected).pack(side='left', padx=4)
        self.tree.bind("<Double-1>", lambda e: self.edit_selected())

    def refresh(self):
        try:
            df = self.datastore.load_history()
            if df is None:
                df = pd.DataFrame(columns=["Record_ID","Record_Date","Category","Company","SKU",RATE_COLUMN_NAME,"Comment"])
            df[RATE_COLUMN_NAME] = pd.to_numeric(df.get(RATE_COLUMN_NAME, pd.Series([])), errors='coerce')
            search = self.search_var.get().strip().lower()
            if search:
                mask = (
                    df["Category"].astype(str).str.lower().str.contains(search, na=False) |
                    df["Company"].astype(str).str.lower().str.contains(search, na=False) |
                    df["SKU"].astype(str).str.lower().str.contains(search, na=False)
                )
                df = df[mask]
            df = df.sort_values(by='Record_Date', ascending=False)

            # apply sort state
            if self.sort_state['col'] and self.sort_state['col'] in df.columns:
                df = df.sort_values(by=self.sort_state['col'], ascending=not self.sort_state['reverse'])

            for item in self.tree.get_children():
                self.tree.delete(item)
            for _, row in df.iterrows():
                date_str = row["Record_Date"].strftime(DATE_FORMAT) if hasattr(row["Record_Date"], "strftime") else str(row["Record_Date"])
                rate = f"{CURRENCY_SYMBOL}{row[RATE_COLUMN_NAME]:.2f}" if pd.notna(row[RATE_COLUMN_NAME]) else ""
                vals = (date_str, row.get("Category",""), row.get("Company",""), row.get("SKU",""), rate, row.get("Comment",""))
                self.tree.insert("", "end", values=vals)
        except Exception as e:
            logger.exception("Failed to refresh history: %s", e)
            messagebox.showerror("Error", f"Failed to load history: {e}")

    def get_selected_row(self):
        sel = self.tree.focus()
        if not sel:
            return None
        vals = self.tree.item(sel, "values")
        if not vals:
            return None
        keys = ["Record_Date","Category","Company","SKU", RATE_COLUMN_NAME, "Comment"]
        return dict(zip(keys, vals))

    def edit_selected(self):
        row = self.get_selected_row()
        if not row:
            messagebox.showwarning("Select", "Select a row to edit.")
            return
        # Find corresponding Record_ID by matching on unique combination (SKU + Record_Date + Rate)
        try:
            hist = self.datastore.load_history()
            if hist is None or hist.empty:
                messagebox.showerror("Error", "No history available to edit.")
                return
            # attempt to match
            candidate = hist[
                (hist["SKU"].astype(str) == str(row.get("SKU"))) &
                (hist["Record_Date"].astype(str).str.startswith(str(row.get("Record_Date"))[:10]))
            ]
            # narrow by rate if present
            try:
                rate_val = float(str(row.get(RATE_COLUMN_NAME)).replace(CURRENCY_SYMBOL,"").replace(",",""))
                candidate = candidate[np.isclose(candidate[RATE_COLUMN_NAME].fillna(0), rate_val, atol=1e-6)]
            except Exception:
                pass
            if candidate.empty:
                messagebox.showerror("Not found", "Could not find the matching record to edit.")
                return
            # take the latest match
            rec = candidate.sort_values(by='Record_Date', ascending=False).iloc[0].to_dict()
            from rate_tracker.ui.dialogs import EditHistoryDialog
            EditHistoryDialog(self.frame.winfo_toplevel(), self.datastore, rec)
            self.refresh()
        except Exception as e:
            logger.exception("Failed to start edit dialog: %s", e)
            messagebox.showerror("Error", f"Could not open edit dialog: {e}")

    def delete_selected(self):
        sel = self.get_selected_row()
        if not sel:
            messagebox.showwarning("Select", "Select a row to delete.")
            return
        # identify record id similarly to edit
        try:
            hist = self.datastore.load_history()
            candidate = hist[
                (hist["SKU"].astype(str) == str(sel.get("SKU"))) &
                (hist["Record_Date"].astype(str).str.startswith(str(sel.get("Record_Date"))[:10]))
            ]
            try:
                rate_val = float(str(sel.get(RATE_COLUMN_NAME)).replace(CURRENCY_SYMBOL,"").replace(",",""))
                candidate = candidate[np.isclose(candidate[RATE_COLUMN_NAME].fillna(0), rate_val, atol=1e-6)]
            except Exception:
                pass
            if candidate.empty:
                messagebox.showerror("Not found", "Could not locate selected record to delete.")
                return
            rec = candidate.sort_values(by='Record_Date', ascending=False).iloc[0]
            record_id = rec["Record_ID"]
            if not messagebox.askyesno("Confirm Deletion", f"Delete selected record for SKU '{rec['SKU']}'?"):
                return
            cur = self.datastore.conn.cursor()
            cur.execute("DELETE FROM history WHERE Record_ID = ?", (record_id,))
            self.datastore.conn.commit()
            self.refresh()
        except Exception as e:
            logger.exception("Failed to delete: %s", e)
            messagebox.showerror("Error", f"Could not delete record: {e}")

    def sort_by_column(self, col):
        # toggle sort state and refresh
        if self.sort_state['col'] == col:
            self.sort_state['reverse'] = not self.sort_state['reverse']
        else:
            self.sort_state['col'] = col
            self.sort_state['reverse'] = False
        self.refresh()