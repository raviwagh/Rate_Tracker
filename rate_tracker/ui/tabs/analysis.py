# rate_tracker/ui/tabs/analysis.py
import tkinter as tk
from tkinter import ttk
import logging
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from rate_tracker.config import RATE_COLUMN_NAME, DATE_FORMAT, EXPIRY_ALERT_DAYS, EXPIRY_IMMINENT_DAYS, CURRENCY_SYMBOL

logger = logging.getLogger(__name__)

class AnalysisTab:
    def __init__(self, parent, datastore):
        self.datastore = datastore
        self.frame = ttk.Frame(parent)
        self.build_ui(self.frame)
        self.refresh()

    def build_ui(self, parent):
        summary = ttk.LabelFrame(parent, text="Summary", padding="8")
        summary.pack(fill='x', padx=8, pady=8)
        self.sku_count_var = tk.StringVar()
        self.entry_count_var = tk.StringVar()
        self.avg_rate_var = tk.StringVar()
        self.newest_entry_var = tk.StringVar()

        ttk.Label(summary, text="Unique SKUs:").grid(row=0, column=0, sticky="w", padx=6, pady=4)
        ttk.Label(summary, textvariable=self.sku_count_var).grid(row=1, column=0, sticky="w", padx=6, pady=4)
        ttk.Label(summary, text="Total Entries:").grid(row=0, column=1, sticky="w", padx=6, pady=4)
        ttk.Label(summary, textvariable=self.entry_count_var).grid(row=1, column=1, sticky="w", padx=6, pady=4)
        ttk.Label(summary, text=f"Average {RATE_COLUMN_NAME}:").grid(row=0, column=2, sticky="w", padx=6, pady=4)
        ttk.Label(summary, textvariable=self.avg_rate_var).grid(row=1, column=2, sticky="w", padx=6, pady=4)
        ttk.Label(summary, text="Newest Entry:").grid(row=0, column=3, sticky="w", padx=6, pady=4)
        ttk.Label(summary, textvariable=self.newest_entry_var).grid(row=1, column=3, sticky="w", padx=6, pady=4)

        # Rate changes tree
        rc_frame = ttk.LabelFrame(parent, text="Recent Rate Changes (30 days)", padding="8")
        rc_frame.pack(fill='both', expand=True, padx=8, pady=6)
        cols = ("SKU","Current","Previous","Change","Date")
        self.change_tree = ttk.Treeview(rc_frame, columns=cols, show='headings', height=6)
        vsb = ttk.Scrollbar(rc_frame, orient='vertical', command=self.change_tree.yview)
        self.change_tree.configure(yscrollcommand=vsb.set)
        self.change_tree.pack(side='left', fill='both', expand=True)
        vsb.pack(side='left', fill='y')
        for c in cols:
            self.change_tree.heading(c, text=c)
            self.change_tree.column(c, width=120, anchor='e')

        # Expiry alerts tree
        exp_frame = ttk.LabelFrame(parent, text=f"Expiry Alerts (<= {EXPIRY_ALERT_DAYS} days)", padding="8")
        exp_frame.pack(fill='both', expand=True, padx=8, pady=6)
        cols2 = ("SKU","Batch_ID","Quantity","EXP_DATE","Days_left")
        self.exp_tree = ttk.Treeview(exp_frame, columns=cols2, show='headings', height=6)
        vsb2 = ttk.Scrollbar(exp_frame, orient='vertical', command=self.exp_tree.yview)
        self.exp_tree.configure(yscrollcommand=vsb2.set)
        self.exp_tree.pack(side='left', fill='both', expand=True)
        vsb2.pack(side='left', fill='y')
        for c in cols2:
            self.exp_tree.heading(c, text=c)
            self.exp_tree.column(c, width=120, anchor='e')

        ttk.Button(parent, text="Refresh", command=self.refresh).pack(pady=(6,8))

    def refresh(self):
        try:
            prod_df = self.datastore.load_products() if hasattr(self.datastore, "load_products") else pd.DataFrame()
        except Exception:
            prod_df = pd.DataFrame()
        try:
            hist_df = self.datastore.load_history() if hasattr(self.datastore, "load_history") else pd.DataFrame()
        except Exception:
            hist_df = pd.DataFrame()
        try:
            batch_df = self.datastore.load_batches() if hasattr(self.datastore, "load_batches") else pd.DataFrame()
        except Exception:
            batch_df = pd.DataFrame()

        # summary values
        self.sku_count_var.set(str(len(prod_df['SKU'].dropna().unique())) if not prod_df.empty else "0")
        self.entry_count_var.set(str(len(hist_df)) if not hist_df.empty else "0")
        if not hist_df.empty:
            avg = hist_df[RATE_COLUMN_NAME].mean()
            self.avg_rate_var.set(f"{CURRENCY_SYMBOL}{avg:.2f}" if pd.notna(avg) else "N/A")
            newest = hist_df['Record_Date'].max()
            self.newest_entry_var.set(newest.strftime(DATE_FORMAT) if hasattr(newest, 'strftime') else str(newest))
        else:
            self.avg_rate_var.set("N/A"); self.newest_entry_var.set("N/A")

        # calculate rate changes (simple approach)
        for item in self.change_tree.get_children(): self.change_tree.delete(item)
        if not hist_df.empty:
            df = hist_df.copy()
            df = df.sort_values(by=['SKU','Record_Date'], ascending=[True, False])
            df['rank'] = df.groupby('SKU')['Record_Date'].rank(method='first', ascending=False)
            cur = df[df['rank']==1].rename(columns={RATE_COLUMN_NAME:"Current"})
            prev = df[df['rank']==2].rename(columns={RATE_COLUMN_NAME:"Previous"})
            merged = pd.merge(cur, prev[['SKU','Previous']], on='SKU', how='left')
            cutoff = pd.Timestamp(datetime.now()) - timedelta(days=30)
            merged = merged[merged['Record_Date'] >= cutoff]
            for _, row in merged.iterrows():
                curv = row['Current']
                prevv = row.get('Previous', np.nan)
                change_disp = "N/A" if pd.isna(prevv) else f"{curv - prevv:+.2f} ({((curv-prevv)/prevv):+.1%})"
                date_str = row['Record_Date'].strftime(DATE_FORMAT) if hasattr(row['Record_Date'],'strftime') else str(row['Record_Date'])
                self.change_tree.insert("", "end", values=(row['SKU'], f"{CURRENCY_SYMBOL}{curv:.2f}", (f"{CURRENCY_SYMBOL}{prevv:.2f}" if not pd.isna(prevv) else "N/A"), change_disp, date_str))

        # expiry alerts
        for item in self.exp_tree.get_children(): self.exp_tree.delete(item)
        if not batch_df.empty:
            df = batch_df.copy()
            df['EXP_DATE_DT'] = pd.to_datetime(df['EXP_DATE'], errors='coerce')
            today = pd.Timestamp(datetime.now()).normalize()
            df['Days_left'] = (df['EXP_DATE_DT'] - today).dt.days
            alert_df = df[(df['Days_left'] <= EXPIRY_ALERT_DAYS) & (~df['Days_left'].isna())]
            alert_df = alert_df.sort_values(by='Days_left')
            for _, row in alert_df.iterrows():
                self.exp_tree.insert("", "end", values=(row.get('SKU',''), row.get('Batch_ID',''), f"{row.get('Quantity','')}", row.get('EXP_DATE',''), int(row.get('Days_left'))))