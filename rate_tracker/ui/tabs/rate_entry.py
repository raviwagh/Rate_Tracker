# rate_tracker/ui/tabs/rate_entry.py
import tkinter as tk
from tkinter import ttk, messagebox
import logging
import pandas as pd
import uuid
from datetime import datetime

from rate_tracker.config import CURRENCY_SYMBOL, RATE_COLUMN_NAME, DATE_FORMAT

logger = logging.getLogger(__name__)

class RateEntryTab:
    def __init__(self, parent, datastore):
        self.datastore = datastore
        self.frame = ttk.Frame(parent)
        self.build_ui(self.frame)
        self.refresh()

    def build_ui(self, parent):
        form_frame = ttk.LabelFrame(parent, text="Enter New Rate Record", padding="10")
        form_frame.pack(fill='x', padx=12, pady=8)
        form_frame.columnconfigure(1, weight=1)

        # Category -> Company -> SKU cascade
        ttk.Label(form_frame, text="Category:").grid(row=0, column=0, sticky="w", padx=5, pady=6)
        self.category_var = tk.StringVar()
        self.category_combo = ttk.Combobox(form_frame, textvariable=self.category_var, state="readonly")
        self.category_combo.grid(row=0, column=1, sticky="ew", padx=5, pady=6)
        self.category_combo.bind("<<ComboboxSelected>>", lambda e: self.on_category_change())

        ttk.Label(form_frame, text="Company/Brand:").grid(row=1, column=0, sticky="w", padx=5, pady=6)
        self.company_var = tk.StringVar()
        self.company_combo = ttk.Combobox(form_frame, textvariable=self.company_var, state="readonly")
        self.company_combo.grid(row=1, column=1, sticky="ew", padx=5, pady=6)
        self.company_combo.bind("<<ComboboxSelected>>", lambda e: self.on_company_change())

        ttk.Label(form_frame, text="Product/SKU:").grid(row=2, column=0, sticky="w", padx=5, pady=6)
        self.sku_var = tk.StringVar()
        self.sku_combo = ttk.Combobox(form_frame, textvariable=self.sku_var, state="normal")  # editable
        self.sku_combo.grid(row=2, column=1, sticky="ew", padx=5, pady=6)
        # Bind selection, Return and focus out
        self.sku_combo.bind("<<ComboboxSelected>>", lambda e: self.on_sku_select())
        self.sku_combo.bind("<Return>", lambda e: self.on_sku_select())
        self.sku_combo.bind("<FocusOut>", lambda e: self.on_sku_select())

        ttk.Label(form_frame, text=f"{RATE_COLUMN_NAME} ({CURRENCY_SYMBOL}):").grid(row=3, column=0, sticky="w", padx=5, pady=6)
        self.rate_var = tk.StringVar()
        ttk.Entry(form_frame, textvariable=self.rate_var).grid(row=3, column=1, sticky="ew", padx=5, pady=6)

        ttk.Label(form_frame, text="Comment:").grid(row=4, column=0, sticky="w", padx=5, pady=6)
        self.comment_var = tk.StringVar()
        ttk.Entry(form_frame, textvariable=self.comment_var).grid(row=4, column=1, sticky="ew", padx=5, pady=6)

        # Helpful product information panel (last rate / last comment)
        info_frame = ttk.LabelFrame(parent, text="Product Info", padding="8")
        info_frame.pack(fill='x', padx=12, pady=(0,8))
        info_frame.columnconfigure(1, weight=1)
        ttk.Label(info_frame, text="Last Known Rate:").grid(row=0, column=0, sticky="w", padx=4, pady=4)
        self.last_rate_var = tk.StringVar(value="N/A")
        ttk.Label(info_frame, textvariable=self.last_rate_var, font=('Arial', 10, 'bold')).grid(row=0, column=1, sticky="w", padx=4, pady=4)
        ttk.Label(info_frame, text="Last Comment:").grid(row=1, column=0, sticky="w", padx=4, pady=4)
        self.last_comment_var = tk.StringVar(value="")
        ttk.Label(info_frame, textvariable=self.last_comment_var, wraplength=700).grid(row=1, column=1, sticky="w", padx=4, pady=4)

        btn_frame = ttk.Frame(parent)
        btn_frame.pack(fill='x', padx=12, pady=(0,12))
        ttk.Button(btn_frame, text=f"Save {RATE_COLUMN_NAME}", command=self.save_rate_entry, style="Accent.TButton").pack(side='left', padx=6)
        ttk.Button(btn_frame, text="Refresh Lists", command=self.refresh).pack(side='right', padx=6)

    def refresh(self):
        # load cached lists from datastore
        try:
            cats = self.datastore.load_list("categories", "Category") if hasattr(self.datastore, "load_list") else []
        except Exception:
            cats = []
        try:
            comps = self.datastore.load_list("companies", "Company") if hasattr(self.datastore, "load_list") else []
        except Exception:
            comps = []
        try:
            prod_df = self.datastore.load_products() if hasattr(self.datastore, "load_products") else pd.DataFrame(columns=['SKU','Category','Company'])
        except Exception:
            prod_df = pd.DataFrame(columns=['SKU','Category','Company'])

        self._prod_df = prod_df  # cache for lookups
        self.category_combo['values'] = ["--- Select Category ---"] + cats
        self.company_combo['values'] = ["--- Select Company ---"] + comps
        # SKUs: show all SKUs
        skus = sorted(prod_df['SKU'].dropna().unique().tolist())
        self.sku_combo['values'] = skus

    def on_category_change(self):
        cat = self.category_var.get()
        if not cat or cat.startswith("---"):
            # show all companies
            comps = self.datastore.load_list("companies", "Company") if hasattr(self.datastore, "load_list") else []
        else:
            comps = sorted(self._prod_df[self._prod_df['Category'] == cat]['Company'].dropna().unique().tolist())
        self.company_combo['values'] = ["--- Select Company ---"] + comps
        self.company_var.set("--- Select Company ---")
        self.sku_combo.set("")

    def on_company_change(self):
        cat = self.category_var.get()
        comp = self.company_var.get()
        if cat and not cat.startswith("---") and comp and not comp.startswith("---"):
            skus = sorted(self._prod_df[
                (self._prod_df['Category'] == cat) &
                (self._prod_df['Company'] == comp)
            ]['SKU'].dropna().unique().tolist())
            self.sku_combo['values'] = skus
        else:
            skus = sorted(self._prod_df['SKU'].dropna().unique().tolist())
            self.sku_combo['values'] = skus
        self.sku_combo.set("")

    def on_sku_select(self):
        sku = self.sku_var.get().strip()
        if not sku:
            return
        # Auto-fill category/company if mapping exists
        try:
            row = self._prod_df[self._prod_df['SKU'] == sku]
            if not row.empty:
                cat = row['Category'].iloc[0]
                comp = row['Company'].iloc[0]
                if pd.notna(cat) and cat:
                    self.category_var.set(cat)
                if pd.notna(comp) and comp:
                    self.company_var.set(comp)
                # ensure combos updated
                self.on_category_change()
                # populate last rate/comment from history
                hist = self.datastore.load_history() if hasattr(self.datastore, "load_history") else pd.DataFrame()
                if not hist.empty:
                    last = hist[hist['SKU'] == sku].sort_values(by='Record_Date', ascending=False)
                    if not last.empty:
                        val = last.iloc[0][RATE_COLUMN_NAME]
                        comment = last.iloc[0].get("Comment", "") if "Comment" in last.columns else ""
                        try:
                            self.last_rate_var.set(f"{CURRENCY_SYMBOL}{float(val):.2f}")
                        except Exception:
                            self.last_rate_var.set(str(val))
                        self.last_comment_var.set(str(comment))
                    else:
                        self.last_rate_var.set("N/A"); self.last_comment_var.set("")
        except Exception as e:
            logger.exception("on_sku_select error: %s", e)

    def save_rate_entry(self):
        category = self.category_var.get().strip()
        company = self.company_var.get().strip()
        sku = self.sku_var.get().strip()
        rate_val = self.rate_var.get().strip()
        comment = self.comment_var.get().strip()

        if category in ["", "--- Select Category ---"] or company in ["", "--- Select Company ---"] or sku == "" or not rate_val:
            messagebox.showerror("Validation Error", "Category, Company, SKU and Rate are mandatory.")
            return

        rate_val_clean = rate_val.replace(CURRENCY_SYMBOL, '').replace(',', '').strip()
        try:
            rate = float(rate_val_clean)
        except ValueError:
            messagebox.showerror("Input Error", "Rate must be a valid number.")
            return

        # Update product mapping: add or update
        try:
            prod_df = self._prod_df.copy()
            if sku in prod_df['SKU'].values:
                # update mapping if changed
                prod_df.loc[prod_df['SKU'] == sku, 'Category'] = category
                prod_df.loc[prod_df['SKU'] == sku, 'Company'] = company
            else:
                prod_df = pd.concat([prod_df, pd.DataFrame([{'SKU': sku, 'Category': category, 'Company': company}])], ignore_index=True)
            if hasattr(self.datastore, "save_products_df"):
                self.datastore.save_products_df(prod_df)
            self._prod_df = prod_df
        except Exception:
            logger.exception("Failed to update product mapping")

        # Insert history record
        new_record = pd.DataFrame([{
            'Record_ID': str(uuid.uuid4()),
            'Record_Date': pd.Timestamp(datetime.now()).strftime(DATE_FORMAT),
            'Category': category,
            'Company': company,
            'SKU': sku,
            RATE_COLUMN_NAME: rate,
            'Comment': comment
        }])
        try:
            if hasattr(self.datastore, "append_history_records"):
                self.datastore.append_history_records(new_record)
            else:
                df = self.datastore.load_history()
                df = pd.concat([df, new_record], ignore_index=True)
                if hasattr(self.datastore, "save_history_df"):
                    self.datastore.save_history_df(df)
            messagebox.showinfo("Saved", f"{CURRENCY_SYMBOL}{rate:.2f} for {sku} saved.")
            # refresh so last rate remembered and UI cascades update
            self.refresh()
            self.on_sku_select()
            self.rate_var.set("")
            self.comment_var.set("")
        except Exception as e:
            logger.exception("Error saving rate entry: %s", e)
            messagebox.showerror("Save Error", f"Could not save rate: {e}")