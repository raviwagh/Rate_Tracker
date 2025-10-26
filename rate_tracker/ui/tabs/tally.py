# rate_tracker/ui/tabs/tally.py
# Updated: show clearer label for system total as 'Physical Store' and add sortable columns.

import tkinter as tk
from tkinter import ttk, messagebox
import logging
import pandas as pd

logger = logging.getLogger(__name__)

class TallyTab:
    def __init__(self, parent, datastore):
        self.datastore = datastore
        self.frame = ttk.Frame(parent)
        self.sort_state = {'col': None, 'reverse': False}
        self.build_ui(self.frame)
        self.refresh()

    def build_ui(self, parent):
        frm = ttk.LabelFrame(parent, text="Manual Stock Tally", padding="8")
        frm.pack(fill='x', padx=8, pady=8)
        frm.columnconfigure(1, weight=1)

        ttk.Label(frm, text="SKU:").grid(row=0, column=0, sticky="w", padx=5, pady=4)
        self.sku_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.sku_var).grid(row=0, column=1, sticky='ew', padx=5, pady=4)

        ttk.Label(frm, text="Available Stock (Tally):").grid(row=1, column=0, sticky="w", padx=5, pady=4)
        self.stock_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.stock_var).grid(row=1, column=1, sticky='ew', padx=5, pady=4)

        ttk.Label(frm, text="Note (optional):").grid(row=2, column=0, sticky="w", padx=5, pady=4)
        self.note_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.note_var).grid(row=2, column=1, sticky='ew', padx=5, pady=4)

        info_frame = ttk.Frame(frm)
        info_frame.grid(row=0, column=2, rowspan=3, sticky='nsew', padx=(12,5))
        ttk.Label(info_frame, text="System Total (Physical Store):").grid(row=0, column=0, sticky='w')
        self.tally_system_total_var = tk.StringVar(value="0.00")
        ttk.Label(info_frame, textvariable=self.tally_system_total_var, font=('Arial', 10, 'bold')).grid(row=0, column=1, sticky='w', padx=(6,0))
        ttk.Label(info_frame, text="Difference (Tally - Physical):").grid(row=1, column=0, sticky='w', pady=(6,0))
        self.tally_difference_var = tk.StringVar(value="0.00")
        ttk.Label(info_frame, textvariable=self.tally_difference_var, font=('Arial', 10, 'bold')).grid(row=1, column=1, sticky='w', padx=(6,0), pady=(6,0))

        ttk.Button(frm, text="Save/Update Tally", command=self.save_tally, style="Accent.TButton").grid(row=3, column=0, columnspan=2, pady=8)

        # Tally tree with sortable headers
        tree_frame = ttk.Frame(parent)
        tree_frame.pack(fill='both', expand=True, padx=8, pady=8)
        cols = ("SKU","Available_Stock","App_Total_Qty","Difference","Note")
        self.tree = ttk.Treeview(tree_frame, columns=cols, show='headings')
        vsb = ttk.Scrollbar(tree_frame, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side='left', fill='both', expand=True)
        vsb.pack(side='left', fill='y')
        for c in cols:
            self.tree.heading(c, text=c, command=lambda _c=c: self.sort_by_column(_c))
            self.tree.column(c, width=140, anchor='e' if c in ("Available_Stock","App_Total_Qty","Difference") else 'w')
        btns = ttk.Frame(parent)
        btns.pack(fill='x', padx=8, pady=(0,8))
        ttk.Button(btns, text="Delete Selected", command=self.delete_selected).pack(side='left', padx=4)
        self.tree.bind("<<TreeviewSelect>>", self.load_selected)

    def refresh(self):
        try:
            tally_df = self.datastore.load_tally_stock()
        except Exception:
            tally_df = pd.DataFrame()
        try:
            batch_df = self.datastore.load_batches()
        except Exception:
            batch_df = pd.DataFrame()

        # compute app totals per SKU
        app_totals = {}
        if batch_df is not None and not batch_df.empty:
            app_totals = batch_df.groupby("SKU")["Quantity"].sum().to_dict()

        # build display df
        rows = []
        if tally_df is None or tally_df.empty:
            display_df = pd.DataFrame(columns=["SKU","Available_Stock","App_Total_Qty","Difference","Note"])
        else:
            display_df = tally_df.copy()
            display_df["App_Total_Qty"] = display_df["SKU"].map(app_totals).fillna(0.0)
            display_df["Difference"] = display_df["Available_Stock"] - display_df["App_Total_Qty"]
            # apply sort state if present
            if self.sort_state['col'] and self.sort_state['col'] in display_df.columns:
                display_df = display_df.sort_values(by=self.sort_state['col'], ascending=not self.sort_state['reverse'])
        # populate
        for it in self.tree.get_children():
            self.tree.delete(it)
        for _, r in display_df.iterrows():
            self.tree.insert("", "end", values=(r.get("SKU",""), f"{float(r.get('Available_Stock',0.0)):.2f}", f"{float(r.get('App_Total_Qty',0.0)):.2f}", f"{r.get('Difference',0.0):+.2f}", r.get("Note","")))

    def save_tally(self):
        sku = self.sku_var.get().strip()
        stock = self.stock_var.get().strip()
        note = self.note_var.get().strip()
        if not sku or stock == "":
            messagebox.showerror("Validation", "SKU and Available Stock are required.")
            return
        try:
            stock_v = float(stock)
        except ValueError:
            messagebox.showerror("Input", "Stock must be a number.")
            return
        new = pd.DataFrame([{"SKU": sku, "Available_Stock": stock_v, "Note": note}])
        try:
            existing = self.datastore.load_tally_stock() if hasattr(self.datastore, "load_tally_stock") else pd.DataFrame()
            if existing is None or existing.empty:
                save_df = new
            else:
                save_df = pd.concat([existing[existing['SKU'] != sku], new], ignore_index=True)
            if hasattr(self.datastore, "save_tally_stock_df"):
                self.datastore.save_tally_stock_df(save_df)
            else:
                cur = self.datastore.conn.cursor()
                cur.execute("DELETE FROM tally_stock WHERE SKU = ?", (sku,))
                cur.execute("INSERT INTO tally_stock (SKU, Available_Stock, Note) VALUES (?, ?, ?)", (sku, stock_v, note))
                self.datastore.conn.commit()
            messagebox.showinfo("Saved", f"Tally for {sku} saved.")
            self.sku_var.set(""); self.stock_var.set(""); self.note_var.set("")
            self.refresh()
        except Exception as e:
            logger.exception("Failed to save tally: %s", e)
            messagebox.showerror("Error", f"Could not save tally: {e}")

    def load_selected(self, event=None):
        sel = self.tree.focus()
        if not sel:
            return
        vals = self.tree.item(sel, "values")
        if not vals:
            return
        self.sku_var.set(vals[0]); self.stock_var.set(vals[1]); self.note_var.set(vals[4])

    def delete_selected(self):
        sel = self.tree.focus()
        if not sel:
            messagebox.showwarning("Select", "Select a tally to delete.")
            return
        vals = self.tree.item(sel, "values")
        sku = vals[0]
        if not messagebox.askyesno("Confirm", f"Delete tally for {sku}?"):
            return
        try:
            df = self.datastore.load_tally_stock() if hasattr(self.datastore, "load_tally_stock") else pd.DataFrame()
            if not df.empty:
                df = df[df['SKU'] != sku]
            if hasattr(self.datastore, "save_tally_stock_df"):
                self.datastore.save_tally_stock_df(df)
            else:
                cur = self.datastore.conn.cursor()
                cur.execute("DELETE FROM tally_stock WHERE SKU = ?", (sku,))
                self.datastore.conn.commit()
            messagebox.showinfo("Deleted", f"Tally for {sku} deleted.")
            self.refresh()
        except Exception as e:
            logger.exception("Failed to delete tally: %s", e)
            messagebox.showerror("Error", f"Could not delete tally: {e}")

    def sort_by_column(self, col):
        # toggle sort
        if self.sort_state['col'] == col:
            self.sort_state['reverse'] = not self.sort_state['reverse']
        else:
            self.sort_state['col'] = col
            self.sort_state['reverse'] = False
        self.refresh()