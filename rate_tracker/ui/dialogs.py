# rate_tracker/ui/dialogs.py
"""
Dialog classes used by the UI tabs:
- EditHistoryDialog: edit a single history/rate record (by Record_ID when available)
- EditBatchDialog: edit a batch inventory entry (includes Note and two flag checkboxes)
"""
import logging
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from tkcalendar import DateEntry
import pandas as pd
from datetime import datetime
import uuid

logger = logging.getLogger(__name__)

class EditHistoryDialog(simpledialog.Dialog):
    def __init__(self, parent, datastore, record):
        self.parent = parent
        self.datastore = datastore
        self.record = dict(record) if record is not None else {}
        super().__init__(parent, title="Edit Rate History Entry")

    def body(self, master):
        ttk.Label(master, text="Date:").grid(row=0, column=0, sticky="w", padx=6, pady=6)
        self.date_entry = DateEntry(master, width=12, date_pattern="dd/mm/yyyy")
        try:
            rd = self.record.get("Record_Date", None)
            if rd is not None and str(rd).strip() != "":
                dt = pd.to_datetime(rd, errors="coerce")
                if pd.notna(dt):
                    self.date_entry.set_date(dt.to_pydatetime())
        except Exception:
            logger.exception("Could not set date in EditHistoryDialog")
        self.date_entry.grid(row=0, column=1, sticky="ew", padx=6, pady=6)

        ttk.Label(master, text="Category:").grid(row=1, column=0, sticky="w", padx=6, pady=6)
        self.category_var = tk.StringVar(value=self.record.get("Category", "") or "")
        ttk.Entry(master, textvariable=self.category_var).grid(row=1, column=1, sticky="ew", padx=6, pady=6)

        ttk.Label(master, text="Company:").grid(row=2, column=0, sticky="w", padx=6, pady=6)
        self.company_var = tk.StringVar(value=self.record.get("Company", "") or "")
        ttk.Entry(master, textvariable=self.company_var).grid(row=2, column=1, sticky="ew", padx=6, pady=6)

        ttk.Label(master, text="SKU:").grid(row=3, column=0, sticky="w", padx=6, pady=6)
        self.sku_var = tk.StringVar(value=self.record.get("SKU", "") or "")
        ttk.Entry(master, textvariable=self.sku_var).grid(row=3, column=1, sticky="ew", padx=6, pady=6)

        ttk.Label(master, text="Rate:").grid(row=4, column=0, sticky="w", padx=6, pady=6)
        rate_val = self.record.get("Rate", self.record.get("Rate_in_INR", ""))
        self.rate_var = tk.StringVar(value=str(rate_val) if rate_val is not None else "")
        ttk.Entry(master, textvariable=self.rate_var).grid(row=4, column=1, sticky="ew", padx=6, pady=6)

        ttk.Label(master, text="Comment:").grid(row=5, column=0, sticky="w", padx=6, pady=6)
        self.comment_var = tk.StringVar(value=self.record.get("Comment", "") or "")
        ttk.Entry(master, textvariable=self.comment_var).grid(row=5, column=1, sticky="ew", padx=6, pady=6)

        return self.date_entry

    def validate(self):
        sku = self.sku_var.get().strip()
        rate_text = self.rate_var.get().strip().replace("₹", "").replace(",", "")
        if not sku:
            messagebox.showerror("Validation Error", "SKU is required.")
            return False
        try:
            float(rate_text)
        except Exception:
            messagebox.showerror("Validation Error", "Rate must be a valid number.")
            return False
        return True

    def apply(self):
        record_id = self.record.get("Record_ID", None)
        try:
            new_date = self.date_entry.get_date().strftime("%Y-%m-%d")
        except Exception:
            new_date = datetime.now().strftime("%Y-%m-%d")

        new_record = {
            "Record_ID": record_id if record_id else str(uuid.uuid4()),
            "Record_Date": new_date,
            "Category": self.category_var.get().strip(),
            "Company": self.company_var.get().strip(),
            "SKU": self.sku_var.get().strip(),
            "Rate": float(self.rate_var.get().strip().replace("₹", "").replace(",", "")),
            "Comment": self.comment_var.get().strip()
        }

        try:
            if hasattr(self.datastore, "load_history") and hasattr(self.datastore, "save_history_df"):
                df = self.datastore.load_history()
                if df is None:
                    df = pd.DataFrame(columns=["Record_ID", "Record_Date", "Category", "Company", "SKU", "Rate", "Comment"])
                if record_id:
                    df = df[df["Record_ID"] != record_id]
                else:
                    try:
                        candidates = df[
                            (df["SKU"].astype(str) == str(new_record["SKU"])) &
                            (df["Record_Date"].astype(str).str.startswith(new_record["Record_Date"][:10]))
                        ]
                        if not candidates.empty:
                            candidate_id = candidates.sort_values(by="Record_Date", ascending=False).iloc[0]["Record_ID"]
                            df = df[df["Record_ID"] != candidate_id]
                    except Exception:
                        pass
                df = pd.concat([df, pd.DataFrame([{
                    "Record_ID": new_record["Record_ID"],
                    "Record_Date": new_record["Record_Date"],
                    "Category": new_record["Category"],
                    "Company": new_record["Company"],
                    "SKU": new_record["SKU"],
                    "Rate": new_record["Rate"],
                    "Comment": new_record["Comment"]
                }])], ignore_index=True)
                self.datastore.save_history_df(df)
                messagebox.showinfo("Success", f"Record for SKU '{new_record['SKU']}' updated.")
            else:
                if record_id:
                    cur = self.datastore.conn.cursor()
                    cur.execute("""
                        UPDATE history SET Record_Date=?, Category=?, Company=?, SKU=?, Rate=?, Comment=?
                        WHERE Record_ID = ?
                    """, (new_record["Record_Date"], new_record["Category"], new_record["Company"], new_record["SKU"], new_record["Rate"], new_record["Comment"], record_id))
                    self.datastore.conn.commit()
                    messagebox.showinfo("Success", f"Record for SKU '{new_record['SKU']}' updated.")
                else:
                    cur = self.datastore.conn.cursor()
                    cur.execute("""
                        INSERT INTO history (Record_ID, Record_Date, Category, Company, SKU, Rate, Comment)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                    """, (new_record["Record_ID"], new_record["Record_Date"], new_record["Category"], new_record["Company"], new_record["SKU"], new_record["Rate"], new_record["Comment"]))
                    self.datastore.conn.commit()
                    messagebox.showinfo("Success", f"Record for SKU '{new_record['SKU']}' added.")
        except Exception as e:
            logger.exception("Error saving edited history record: %s", e)
            messagebox.showerror("Save Error", f"Could not save record: {e}")


class EditBatchDialog(simpledialog.Dialog):
    def __init__(self, parent, datastore, batch_row):
        self.datastore = datastore
        self.batch = dict(batch_row) if batch_row is not None else {}
        super().__init__(parent, title="Edit Batch Inventory Entry")

    def body(self, master):
        ttk.Label(master, text="Original Batch ID / SKU:").grid(row=0, column=0, sticky="w", padx=6, pady=6)
        ttk.Label(master, text=f"{self.batch.get('Batch_ID','')} / {self.batch.get('SKU','')}").grid(row=0, column=1, sticky="w", padx=6, pady=6)

        ttk.Label(master, text="New Batch ID:").grid(row=1, column=0, sticky="w", padx=6, pady=6)
        self.batch_var = tk.StringVar(value=self.batch.get("Batch_ID","") or "")
        ttk.Entry(master, textvariable=self.batch_var).grid(row=1, column=1, sticky="ew", padx=6, pady=6)

        ttk.Label(master, text="New SKU:").grid(row=2, column=0, sticky="w", padx=6, pady=6)
        self.sku_var = tk.StringVar(value=self.batch.get("SKU","") or "")
        ttk.Entry(master, textvariable=self.sku_var).grid(row=2, column=1, sticky="ew", padx=6, pady=6)

        ttk.Label(master, text="Quantity:").grid(row=3, column=0, sticky="w", padx=6, pady=6)
        qty_val = self.batch.get("Quantity", "")
        self.qty_var = tk.StringVar(value=str(qty_val) if qty_val is not None else "")
        ttk.Entry(master, textvariable=self.qty_var).grid(row=3, column=1, sticky="ew", padx=6, pady=6)

        ttk.Label(master, text="Expiry Date:").grid(row=4, column=0, sticky="w", padx=6, pady=6)
        self.date_entry = DateEntry(master, width=12, date_pattern="dd/mm/yyyy")
        try:
            dt = self.batch.get("EXP_DATE", None)
            if dt is not None and str(dt).strip() != "":
                d = pd.to_datetime(dt, errors="coerce")
                if pd.notna(d):
                    self.date_entry.set_date(d.to_pydatetime())
        except Exception:
            logger.exception("Could not set batch expiry date in dialog.")
        self.date_entry.grid(row=4, column=1, sticky="ew", padx=6, pady=6)

        ttk.Label(master, text="Note:").grid(row=5, column=0, sticky="w", padx=6, pady=6)
        self.note_var = tk.StringVar(value=self.batch.get("Note","") or "")
        ttk.Entry(master, textvariable=self.note_var).grid(row=5, column=1, sticky="ew", padx=6, pady=6)

        self.nil_var = tk.IntVar(value=int(self.batch.get("Nill_As_Per_Store", 0) or 0))
        self.excess_var = tk.IntVar(value=int(self.batch.get("Excess_Sale_In_Tally", 0) or 0))
        ttk.Checkbutton(master, text="Nil As Per Store", variable=self.nil_var).grid(row=6, column=0, sticky="w", padx=6, pady=6)
        ttk.Checkbutton(master, text="Excess Sale Done In Tally", variable=self.excess_var).grid(row=6, column=1, sticky="w", padx=6, pady=6)

        return self.batch_var

    def validate(self):
        if not self.batch_var.get().strip():
            messagebox.showerror("Validation Error", "Batch ID is required.")
            return False
        if not self.sku_var.get().strip():
            messagebox.showerror("Validation Error", "SKU is required.")
            return False
        qty_text = self.qty_var.get().strip()
        if qty_text == "":
            messagebox.showerror("Validation Error", "Quantity is required (zero allowed).")
            return False
        try:
            float(qty_text)
        except Exception:
            messagebox.showerror("Validation Error", "Quantity must be a number.")
            return False
        return True

    def apply(self):
        old_batch_id = self.batch.get("Batch_ID")
        old_sku = self.batch.get("SKU")
        new_batch_id = self.batch_var.get().strip()
        new_sku = self.sku_var.get().strip()
        new_qty = float(self.qty_var.get().strip())
        note = self.note_var.get().strip()
        nil_flag = int(self.nil_var.get())
        excess_flag = int(self.excess_var.get())
        try:
            new_exp = self.date_entry.get_date().strftime("%Y-%m-%d")
        except Exception:
            new_exp = None

        try:
            if hasattr(self.datastore, "update_batch"):
                self.datastore.update_batch(old_batch_id, old_sku, new_batch_id, new_sku, new_qty, new_exp, note, nil_flag, excess_flag)
            else:
                cur = self.datastore.conn.cursor()
                cur.execute("BEGIN;")
                cur.execute("DELETE FROM batches WHERE Batch_ID = ? AND SKU = ?", (old_batch_id, old_sku))
                cur.execute("""
                    INSERT INTO batches (Batch_ID, SKU, Quantity, EXP_DATE, Note, Nill_As_Per_Store, Excess_Sale_In_Tally)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (new_batch_id, new_sku, new_qty, new_exp, note, int(nil_flag), int(excess_flag)))
                self.datastore.conn.commit()
            messagebox.showinfo("Success", f"Batch '{new_batch_id}' saved.")
        except Exception as e:
            logger.exception("Failed to update batch: %s", e)
            messagebox.showerror("Update Error", f"Could not update batch: {e}")