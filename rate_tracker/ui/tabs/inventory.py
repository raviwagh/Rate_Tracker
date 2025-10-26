import tkinter as tk
from tkinter import ttk, messagebox
import logging
import pandas as pd
from tkcalendar import DateEntry

logger = logging.getLogger(__name__)

class InventoryTab:
    def __init__(self, parent, datastore):
        self.datastore = datastore
        self.frame = ttk.Frame(parent)
        self.sort_state = {'col': None, 'reverse': False}
        self.build_ui(self.frame)
        self.refresh()

    def build_ui(self, parent):
        frm = ttk.LabelFrame(parent, text="Add / Edit Batch Inventory", padding="8")
        frm.pack(fill='x', padx=8, pady=8)
        frm.columnconfigure(1, weight=1)

        ttk.Label(frm, text="Category:").grid(row=0, column=0, sticky="w", padx=5, pady=4)
        self.cat_var = tk.StringVar()
        self.cat_combo = ttk.Combobox(frm, textvariable=self.cat_var, state="readonly")
        self.cat_combo.grid(row=0, column=1, sticky='ew', padx=5, pady=4)
        self.cat_combo.bind("<<ComboboxSelected>>", lambda e: self.on_cat_change())

        ttk.Label(frm, text="Company:").grid(row=1, column=0, sticky="w", padx=5, pady=4)
        self.comp_var = tk.StringVar()
        self.comp_combo = ttk.Combobox(frm, textvariable=self.comp_var, state="readonly")
        self.comp_combo.grid(row=1, column=1, sticky='ew', padx=5, pady=4)
        self.comp_combo.bind("<<ComboboxSelected>>", lambda e: self.on_company_change())

        ttk.Label(frm, text="SKU:").grid(row=2, column=0, sticky="w", padx=5, pady=4)
        self.sku_var = tk.StringVar()
        self.sku_combo = ttk.Combobox(frm, textvariable=self.sku_var, state="readonly")
        self.sku_combo.grid(row=2, column=1, sticky='ew', padx=5, pady=4)

        ttk.Label(frm, text="Batch ID:").grid(row=3, column=0, sticky="w", padx=5, pady=4)
        self.batch_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.batch_var).grid(row=3, column=1, sticky='ew', padx=5, pady=4)

        ttk.Label(frm, text="Quantity:").grid(row=4, column=0, sticky="w", padx=5, pady=4)
        self.qty_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.qty_var).grid(row=4, column=1, sticky='ew', padx=5, pady=4)
        ttk.Label(frm, text="(zero quantity allowed)").grid(row=4, column=2, sticky='w', padx=4)

        ttk.Label(frm, text="Expiry (optional):").grid(row=5, column=0, sticky="w", padx=5, pady=4)
        self.exp_entry = DateEntry(frm, width=12, date_pattern="dd/mm/yyyy")
        self.exp_entry.grid(row=5, column=1, sticky='w', padx=5, pady=4)

        ttk.Label(frm, text="Note:").grid(row=6, column=0, sticky="w", padx=5, pady=4)
        self.note_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.note_var).grid(row=6, column=1, sticky='ew', padx=5, pady=4)

        # Flags in the form
        self.nil_var = tk.IntVar(value=0)
        self.excess_var = tk.IntVar(value=0)
        ttk.Checkbutton(frm, text="Nil As Per Store", variable=self.nil_var).grid(row=7, column=0, sticky="w", padx=5, pady=4)
        ttk.Checkbutton(frm, text="Excess Sale Done In Tally", variable=self.excess_var).grid(row=7, column=1, sticky="w", padx=5, pady=4)

        ttk.Button(frm, text="Save Batch", command=self.save_batch, style="Accent.TButton").grid(row=8, column=0, columnspan=2, pady=8)

        # Tree view with added columns Note, Nil flag, Excess flag
        tree_frame = ttk.Frame(parent)
        tree_frame.pack(fill='both', expand=True, padx=8, pady=8)
        cols = ("Batch_ID","SKU","Quantity","EXP_DATE","Note","Nill_As_Per_Store","Excess_Sale_In_Tally")
        self.tree = ttk.Treeview(tree_frame, columns=cols, show='headings')
        vsb = ttk.Scrollbar(tree_frame, orient='vertical', command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side='left', fill='both', expand=True)
        vsb.pack(side='left', fill='y')

        # headings and sorting commands
        for c in cols:
            display = c.replace("_", " ")
            self.tree.heading(c, text=display, command=lambda _c=c: self.sort_by_column(_c))
            self.tree.column(c, width=140, anchor='center' if c in ("Nill_As_Per_Store","Excess_Sale_In_Tally") else 'w')

        # bindings: double click to edit, single-click on flag columns to toggle
        self.tree.bind("<Double-1>", lambda e: self.edit_selected())
        self.tree.bind("<Button-1>", self.on_tree_click)

        btns = ttk.Frame(parent)
        btns.pack(fill='x', padx=8, pady=(0,8))
        ttk.Button(btns, text="Edit Selected", command=self.edit_selected).pack(side='left', padx=4)
        ttk.Button(btns, text="Delete Selected", command=self.delete_selected).pack(side='left', padx=4)

    def refresh(self):
        try:
            cats = self.datastore.load_list("categories", "Category")
        except Exception:
            cats = []
        try:
            comps = self.datastore.load_list("companies", "Company")
        except Exception:
            comps = []
        try:
            self.prod_df = self.datastore.load_products()
        except Exception:
            self.prod_df = pd.DataFrame(columns=['SKU','Category','Company'])

        self.cat_combo['values'] = ["--- Select Category ---"] + cats
        self.comp_combo['values'] = ["--- Select Company ---"] + comps
        skus = sorted(self.prod_df['SKU'].dropna().unique().tolist())
        self.sku_combo['values'] = skus

        # populate batches
        try:
            df = self.datastore.load_batches()
            if df is None:
                df = pd.DataFrame(columns=["Batch_ID","SKU","Quantity","EXP_DATE","Note","Nill_As_Per_Store","Excess_Sale_In_Tally"])
        except Exception:
            df = pd.DataFrame(columns=["Batch_ID","SKU","Quantity","EXP_DATE","Note","Nill_As_Per_Store","Excess_Sale_In_Tally"])

        # apply sorting if present
        if self.sort_state['col'] and self.sort_state['col'] in df.columns:
            df = df.sort_values(by=self.sort_state['col'], ascending=not self.sort_state['reverse'], na_position='last')

        for it in self.tree.get_children():
            self.tree.delete(it)

        for idx, r in df.iterrows():
            exp = ""
            try:
                if pd.notna(r.get("EXP_DATE")):
                    exp_val = pd.to_datetime(r.get("EXP_DATE"), errors='coerce')
                    if pd.notna(exp_val):
                        exp = exp_val.strftime("%Y-%m-%d")
            except Exception:
                exp = str(r.get("EXP_DATE",""))
            nil_char = "☑" if int(r.get("Nill_As_Per_Store",0)) else "☐"
            excess_char = "☑" if int(r.get("Excess_Sale_In_Tally",0)) else "☐"
            note = r.get("Note","") or ""
            qty_str = f"{r.get('Quantity','')}"
            self.tree.insert("", "end", values=(r.get("Batch_ID",""), r.get("SKU",""), qty_str, exp, note, nil_char, excess_char))

    def on_cat_change(self):
        cat = self.cat_var.get()
        if not cat or cat.startswith("---"):
            comps = self.datastore.load_list("companies", "Company")
        else:
            comps = sorted(self.prod_df[self.prod_df['Category'] == cat]['Company'].dropna().unique().tolist())
        self.comp_combo['values'] = ["--- Select Company ---"] + comps
        self.comp_var.set("--- Select Company ---")
        self.sku_combo.set("")

    def on_company_change(self):
        cat = self.cat_var.get()
        comp = self.comp_var.get()
        if cat and not cat.startswith("---") and comp and not comp.startswith("---"):
            skus = sorted(self.prod_df[
                (self.prod_df['Category'] == cat) &
                (self.prod_df['Company'] == comp)
            ]['SKU'].dropna().unique().tolist())
            self.sku_combo['values'] = skus
        else:
            skus = sorted(self.prod_df['SKU'].dropna().unique().tolist())
            self.sku_combo['values'] = skus
        self.sku_combo.set("")

    def save_batch(self):
        batch_id = self.batch_var.get().strip()
        sku = self.sku_var.get().strip()
        qty_text = self.qty_var.get().strip()
        try:
            exp_date = self.exp_entry.get_date().strftime("%Y-%m-%d")
        except Exception:
            exp_date = None
        note = self.note_var.get().strip()
        nil_flag = int(self.nil_var.get())
        excess_flag = int(self.excess_var.get())

        if not batch_id or not sku or qty_text == "":
            messagebox.showerror("Validation Error", "Batch ID, SKU and Quantity are mandatory.")
            return
        try:
            qty = float(qty_text)
        except ValueError:
            messagebox.showerror("Input Error", "Quantity must be a number.")
            return
        # zero is allowed - no check for >0

        new = pd.DataFrame([{
            "Batch_ID": batch_id,
            "SKU": sku,
            "Quantity": qty,
            "EXP_DATE": exp_date,
            "Note": note,
            "Nill_As_Per_Store": int(nil_flag),
            "Excess_Sale_In_Tally": int(excess_flag)
        }])
        try:
            if hasattr(self.datastore, "append_batches_unique"):
                inserted = self.datastore.append_batches_unique(new)
                if inserted == 0:
                    # if exists, try updating flags/qty
                    try:
                        self.datastore.update_batch(batch_id, sku, batch_id, sku, qty, exp_date, note, nil_flag, excess_flag)
                        messagebox.showinfo("Updated", f"Batch {batch_id} updated.")
                    except Exception:
                        messagebox.showwarning("Duplicate", f"Batch {batch_id} for SKU {sku} already exists and was not added.")
                else:
                    messagebox.showinfo("Saved", f"Batch {batch_id} saved.")
            else:
                cur = self.datastore.conn.cursor()
                cur.execute("INSERT OR REPLACE INTO batches (Batch_ID, SKU, Quantity, EXP_DATE, Note, Nill_As_Per_Store, Excess_Sale_In_Tally) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            (batch_id, sku, qty, exp_date, note, nil_flag, excess_flag))
                self.datastore.conn.commit()
                messagebox.showinfo("Saved", f"Batch {batch_id} saved.")
            self.batch_var.set(""); self.sku_var.set(""); self.qty_var.set(""); self.note_var.set("")
            self.nil_var.set(0); self.excess_var.set(0)
            self.refresh()
        except Exception as e:
            logger.exception("Failed to save batch: %s", e)
            messagebox.showerror("Save Error", f"Could not save batch: {e}")

    def get_selected(self):
        sel = self.tree.focus()
        if not sel:
            return None
        vals = self.tree.item(sel, "values")
        if not vals:
            return None
        return {"Batch_ID": vals[0], "SKU": vals[1], "Quantity": vals[2], "EXP_DATE": vals[3], "Note": vals[4], "Nill_As_Per_Store": 1 if vals[5]=="☑" else 0, "Excess_Sale_In_Tally": 1 if vals[6]=="☑" else 0}

    def edit_selected(self):
        sel = self.get_selected()
        if not sel:
            messagebox.showwarning("Select", "Select a batch to edit.")
            return
        from rate_tracker.ui.dialogs import EditBatchDialog
        EditBatchDialog(self.frame.winfo_toplevel(), self.datastore, sel)
        self.refresh()

    def delete_selected(self):
        sel = self.get_selected()
        if not sel:
            messagebox.showwarning("Select", "Select a batch to delete.")
            return
        if not messagebox.askyesno("Confirm", f"Delete batch {sel.get('Batch_ID')}?"):
            return
        try:
            cur = self.datastore.conn.cursor()
            cur.execute("DELETE FROM batches WHERE Batch_ID = ? AND SKU = ?", (sel.get("Batch_ID"), sel.get("SKU")))
            self.datastore.conn.commit()
            self.refresh()
        except Exception as e:
            logger.exception("Failed to delete batch: %s", e)
            messagebox.showerror("Error", f"Could not delete batch: {e}")

    def on_tree_click(self, event):
        # Detect if user clicked on a flag column and toggle only that flag
        region = self.tree.identify("region", event.x, event.y)
        if region != "cell":
            return
        row_id = self.tree.identify_row(event.y)
        col = self.tree.identify_column(event.x)  # e.g. '#6'
        if not row_id or not col:
            return
        try:
            col_index = int(col.replace("#","")) - 1
        except Exception:
            return
        columns = self.tree["columns"]
        if col_index < 0 or col_index >= len(columns):
            return
        col_name = columns[col_index]
        # Only respond to the two flag columns
        if col_name not in ("Nill_As_Per_Store","Excess_Sale_In_Tally"):
            return

        vals = self.tree.item(row_id, "values")
        if not vals:
            return
        batch_id = vals[0]
        sku = vals[1]

        # helper to interpret displayed checkbox char -> int
        def chk_to_int(v):
            return 1 if str(v) == "☑" else 0

        # current flags as shown in tree
        try:
            current_nil = chk_to_int(vals[5])
            current_excess = chk_to_int(vals[6])
        except Exception:
            # fallback: query DB for truth
            try:
                df = self.datastore.load_batches()
                row = df[(df['Batch_ID'] == batch_id) & (df['SKU'] == sku)]
                if not row.empty:
                    current_nil = int(row.iloc[0].get('Nill_As_Per_Store', 0) or 0)
                    current_excess = int(row.iloc[0].get('Excess_Sale_In_Tally', 0) or 0)
                else:
                    current_nil = 0
                    current_excess = 0
            except Exception:
                current_nil = 0
                current_excess = 0

        # determine new values: toggle only the clicked flag
        if col_name == "Nill_As_Per_Store":
            new_nil = 0 if current_nil else 1
            new_excess = current_excess  # keep as-is
        else:  # Excess_Sale_In_Tally clicked
            new_excess = 0 if current_excess else 1
            new_nil = current_nil  # keep as-is

        try:
            # call datastore update_batch_flags with explicit values so only one flag changes
            if hasattr(self.datastore, "update_batch_flags"):
                self.datastore.update_batch_flags(batch_id, sku, nil_flag=new_nil, excess_flag=new_excess)
            else:
                # fallback: direct SQL update for the specific column only
                cur = self.datastore.conn.cursor()
                if col_name == "Nill_As_Per_Store":
                    cur.execute("UPDATE batches SET Nill_As_Per_Store = ? WHERE Batch_ID = ? AND SKU = ?", (new_nil, batch_id, sku))
                else:
                    cur.execute("UPDATE batches SET Excess_Sale_In_Tally = ? WHERE Batch_ID = ? AND SKU = ?", (new_excess, batch_id, sku))
                self.datastore.conn.commit()
            # refresh display
            self.refresh()
        except Exception as e:
            logger.exception("Could not toggle flag: %s", e)
            messagebox.showerror("Error", f"Could not toggle flag: {e}")

    def sort_by_column(self, col):
        # Toggle sort
        if self.sort_state['col'] == col:
            self.sort_state['reverse'] = not self.sort_state['reverse']
        else:
            self.sort_state['col'] = col
            self.sort_state['reverse'] = False
        self.refresh()