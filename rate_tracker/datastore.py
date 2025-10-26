"""
rate_tracker/datastore.py

Updated:
- Ensure PRAGMA journal_mode=WAL is set outside of an active transaction (commit first).
- import_from_excel now checks for openpyxl and raises a clear ImportError if it's missing.
- Minor logging/message improvements for those errors.

Keep the rest of the DataStore API as before.
"""
from pathlib import Path
import os
import sqlite3
import uuid
import logging
import shutil

import pandas as pd
import numpy as np

from datetime import datetime
from typing import Optional, List, Dict

from rate_tracker.config import DB_FILE, RATE_COLUMN_NAME, DATE_FORMAT

logger = logging.getLogger(__name__)

# Ensure parent folder exists
Path(DB_FILE).parent.mkdir(parents=True, exist_ok=True)


class DataStore:
    def __init__(self, db_path: str = DB_FILE):
        self.db_path = db_path
        # connect
        self.conn = sqlite3.connect(self.db_path, detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES)
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self.conn.row_factory = sqlite3.Row
        self.ensure_schema()

    def ensure_schema(self):
        cur = self.conn.cursor()
        # Create primary tables (unchanged)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS history (
                Record_ID TEXT PRIMARY KEY,
                Record_Date TEXT,
                Category TEXT,
                Company TEXT,
                SKU TEXT,
                Rate REAL,
                Comment TEXT
            );
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS products (
                SKU TEXT PRIMARY KEY,
                Category TEXT,
                Company TEXT
            );
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS categories (
                Category TEXT PRIMARY KEY
            );
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS companies (
                Company TEXT PRIMARY KEY
            );
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS batches (
                Batch_ID TEXT,
                SKU TEXT,
                Quantity REAL,
                EXP_DATE TEXT,
                Note TEXT,
                Nill_As_Per_Store INTEGER DEFAULT 0,
                Excess_Sale_In_Tally INTEGER DEFAULT 0,
                PRIMARY KEY (Batch_ID, SKU)
            );
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS tally_stock (
                SKU TEXT PRIMARY KEY,
                Available_Stock REAL,
                Note TEXT
            );
        """)

        # meta
        try:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );
            """)
            cur.execute("INSERT OR IGNORE INTO meta (key, value) VALUES ('schema_version', '1');")
        except Exception:
            logger.exception("Could not create/initialize meta table.")

        # Set WAL mode, but ensure we are not inside a transaction.
        # Some SQLite builds disallow switching journal mode within a transaction.
        try:
            try:
                # commit any pending transaction so PRAGMA runs outside transaction
                self.conn.commit()
            except Exception:
                # ignore commit errors but try to continue PRAGMA
                logger.debug("commit before PRAGMA may have failed, continuing to attempt PRAGMA")

            # Try to set WAL mode
            cur.execute("PRAGMA journal_mode=WAL;")
            # no need to fetch; if it errors it's handled below
        except sqlite3.OperationalError as oe:
            # Common case: "cannot change into wal mode from within a transaction"
            logger.error("Could not set WAL mode; continuing.")
            logger.debug("PRAGMA journal_mode error: %s", oe)
        except Exception:
            logger.exception("Unexpected error when setting WAL mode; continuing.")

        # indexes
        try:
            cur.execute("CREATE INDEX IF NOT EXISTS idx_history_sku ON history (SKU);")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_history_date ON history (Record_Date);")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_batches_sku ON batches (SKU);")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_tally_sku ON tally_stock (SKU);")
        except Exception:
            logger.exception("Could not create some indexes; continuing.")

        # Ensure tally_stock has Note column (safely attempt)
        try:
            cur.execute("PRAGMA table_info(tally_stock);")
            cols = [r["name"] for r in cur.fetchall()]
            if "Note" not in cols:
                cur.execute("ALTER TABLE tally_stock ADD COLUMN Note TEXT;")
        except Exception:
            # ignore; existing create above ensures table correct in fresh DB
            logger.exception("Attempt to add 'Note' column to tally_stock failed or not needed.")

        self.conn.commit()

    # --- DataFrame helper ---
    def df_from_query(self, query: str, params: Optional[tuple] = None, parse_dates: Optional[List[str]] = None) -> pd.DataFrame:
        if params is None:
            params = ()
        try:
            df = pd.read_sql_query(query, self.conn, params=params)
            if parse_dates:
                for col in parse_dates:
                    if col in df.columns:
                        df[col] = pd.to_datetime(df[col], errors="coerce")
            return df
        except Exception:
            logger.exception("df_from_query failed for query: %s", query)
            return pd.DataFrame()

    def table_to_df(self, table_name: str, parse_dates: Optional[List[str]] = None) -> pd.DataFrame:
        q = f"SELECT * FROM {table_name}"
        return self.df_from_query(q, parse_dates=parse_dates)

    # --- History ---
    def load_history(self) -> pd.DataFrame:
        df = self.table_to_df("history", parse_dates=["Record_Date"])
        # Ensure columns exist
        required = ["Record_ID", "Record_Date", "Category", "Company", "SKU", RATE_COLUMN_NAME, "Comment"]
        for c in required:
            if c not in df.columns:
                df[c] = np.nan
        # convert types
        df["Record_Date"] = pd.to_datetime(df["Record_Date"], errors="coerce")
        df[RATE_COLUMN_NAME] = pd.to_numeric(df[RATE_COLUMN_NAME], errors="coerce")
        return df[required]

    def save_history_df(self, df: pd.DataFrame) -> None:
        df = df.copy()
        if "Record_ID" not in df.columns:
            df["Record_ID"] = [str(uuid.uuid4()) for _ in range(len(df))]
        missing_ids = df["Record_ID"].isna() | (df["Record_ID"].astype(str).str.strip() == "")
        if missing_ids.any():
            df.loc[missing_ids, "Record_ID"] = [str(uuid.uuid4()) for _ in range(missing_ids.sum())]
        if "Record_Date" in df.columns:
            df["Record_Date"] = pd.to_datetime(df["Record_Date"], errors="coerce").dt.strftime(DATE_FORMAT)
        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")
            cur.execute("DELETE FROM history;")
            rows = df[["Record_ID", "Record_Date", "Category", "Company", "SKU", RATE_COLUMN_NAME, "Comment"]].to_numpy().tolist()
            cur.executemany("""
                INSERT INTO history (Record_ID, Record_Date, Category, Company, SKU, Rate, Comment)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, rows)
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            logger.exception("Failed to save history dataframe.")
            raise

    def append_history_records(self, df_new: pd.DataFrame) -> int:
        if df_new is None or df_new.empty:
            return 0
        df = df_new.copy()
        if "Record_ID" not in df.columns:
            df["Record_ID"] = [str(uuid.uuid4()) for _ in range(len(df))]
        if "Record_Date" in df.columns:
            df["Record_Date"] = pd.to_datetime(df["Record_Date"], errors="coerce").dt.strftime(DATE_FORMAT)
        else:
            df["Record_Date"] = pd.Timestamp(datetime.now()).strftime(DATE_FORMAT)
        # dedupe against existing
        existing = self.df_from_query("SELECT Record_ID FROM history")
        existing_ids = set(existing["Record_ID"].astype(str).tolist()) if not existing.empty else set()
        to_insert = df[~df["Record_ID"].astype(str).isin(existing_ids)]
        rows = to_insert[["Record_ID", "Record_Date", "Category", "Company", "SKU", RATE_COLUMN_NAME, "Comment"]].to_numpy().tolist()
        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")
            cur.executemany("""
                INSERT OR REPLACE INTO history (Record_ID, Record_Date, Category, Company, SKU, Rate, Comment)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, rows)
            self.conn.commit()
            return len(rows)
        except Exception:
            self.conn.rollback()
            logger.exception("Failed to append history records.")
            raise

    # --- Products ---
    def load_products(self) -> pd.DataFrame:
        return self.table_to_df("products")

    def save_products_df(self, df: pd.DataFrame) -> None:
        df = df.copy()
        if "SKU" not in df.columns:
            raise ValueError("Products DataFrame must contain 'SKU' column.")
        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")
            cur.execute("DELETE FROM products;")
            rows = df[["SKU", "Category", "Company"]].to_numpy().tolist()
            cur.executemany("""
                INSERT INTO products (SKU, Category, Company)
                VALUES (?, ?, ?)
            """, rows)
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            logger.exception("Failed to save products dataframe.")
            raise

    def edit_product(self, old_sku: str, new_sku: str, new_category: Optional[str], new_company: Optional[str]) -> None:
        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")
            if old_sku != new_sku:
                cur.execute("SELECT 1 FROM products WHERE SKU = ?;", (new_sku,))
                if cur.fetchone():
                    raise ValueError(f"Cannot rename SKU '{old_sku}' to '{new_sku}': target exists.")
                cur.execute("DELETE FROM products WHERE SKU = ?;", (old_sku,))
                cur.execute("INSERT INTO products (SKU, Category, Company) VALUES (?, ?, ?);", (new_sku, new_category or None, new_company or None))
                cur.execute("UPDATE history SET SKU = ? WHERE SKU = ?;", (new_sku, old_sku))
                cur.execute("UPDATE batches SET SKU = ? WHERE SKU = ?;", (new_sku, old_sku))
                cur.execute("UPDATE tally_stock SET SKU = ? WHERE SKU = ?;", (new_sku, old_sku))
            else:
                cur.execute("UPDATE products SET Category = ?, Company = ? WHERE SKU = ?;", (new_category or None, new_company or None, old_sku))
                cur.execute("UPDATE history SET Category = ? WHERE SKU = ?;", (new_category or None, old_sku))
                cur.execute("UPDATE history SET Company = ? WHERE SKU = ?;", (new_company or None, old_sku))
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            logger.exception("Failed to edit product %s -> %s", old_sku, new_sku)
            raise

    def delete_product(self, sku: str) -> None:
        cur = self.conn.cursor()
        try:
            cur.execute("SELECT COUNT(1) as c FROM history WHERE SKU = ?;", (sku,))
            if cur.fetchone()["c"] > 0:
                raise ValueError(f"Cannot delete product '{sku}'. It has associated rate history.")
            cur.execute("SELECT COUNT(1) as c FROM batches WHERE SKU = ?;", (sku,))
            if cur.fetchone()["c"] > 0:
                raise ValueError(f"Cannot delete product '{sku}'. It has associated batch inventory.")
            cur.execute("BEGIN;")
            cur.execute("DELETE FROM products WHERE SKU = ?;", (sku,))
            cur.execute("DELETE FROM tally_stock WHERE SKU = ?;", (sku,))
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            logger.exception("Failed to delete product %s", sku)
            raise

    # --- Lists (categories / companies) ---
    def load_list(self, table_name: str, col_name: str) -> List[str]:
        df = self.df_from_query(f"SELECT {col_name} FROM {table_name}")
        if df is None or df.empty:
            return []
        return sorted([str(x).strip() for x in df[col_name].dropna().unique().tolist()])

    def save_list(self, table_name: str, col_name: str, items: List[str]) -> None:
        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")
            cur.execute(f"DELETE FROM {table_name};")
            rows = [(item,) for item in items]
            if rows:
                cur.executemany(f"INSERT INTO {table_name} ({col_name}) VALUES (?);", rows)
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            logger.exception("Failed to save list to table %s", table_name)
            raise

    def delete_list_item(self, table_name: str, col_name: str, item_to_delete: str) -> None:
        cur = self.conn.cursor()
        try:
            cur.execute(f"SELECT COUNT(1) FROM products WHERE {col_name} = ?;", (item_to_delete,))
            if cur.fetchone()[0] > 0:
                raise ValueError(f"Cannot delete '{item_to_delete}'. It is linked to products.")
            cur.execute("BEGIN;")
            cur.execute(f"DELETE FROM {table_name} WHERE {col_name} = ?;", (item_to_delete,))
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            logger.exception("Failed to delete list item %s from %s", item_to_delete, table_name)
            raise

    def edit_list_item(self, table_name: str, col_name: str, old_item: str, new_item: str) -> None:
        if old_item == new_item:
            return
        cur = self.conn.cursor()
        try:
            cur.execute(f"SELECT COUNT(1) FROM {table_name} WHERE {col_name} = ?;", (new_item,))
            if cur.fetchone()[0] > 0:
                raise ValueError(f"'{new_item}' already exists in the list.")
            cur.execute("BEGIN;")
            cur.execute(f"DELETE FROM {table_name} WHERE {col_name} = ?", (old_item,))
            cur.execute(f"INSERT INTO {table_name} ({col_name}) VALUES (?)", (new_item,))
            cur.execute(f"UPDATE products SET {col_name} = ? WHERE {col_name} = ?;", (new_item, old_item))
            cur.execute(f"UPDATE history SET {col_name} = ? WHERE {col_name} = ?;", (new_item, old_item))
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            logger.exception("Failed to edit list item %s -> %s in %s", old_item, new_item, table_name)
            raise

    # --- Batches ---
    def load_batches(self) -> pd.DataFrame:
        return self.table_to_df("batches", parse_dates=["EXP_DATE"])

    def save_batches_df(self, df: pd.DataFrame) -> None:
        df = df.copy()
        if "EXP_DATE" in df.columns:
            df["EXP_DATE"] = pd.to_datetime(df["EXP_DATE"], errors="coerce").dt.strftime(DATE_FORMAT)
        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")
            cur.execute("DELETE FROM batches;")
            rows = df[["Batch_ID", "SKU", "Quantity", "EXP_DATE", "Note", "Nill_As_Per_Store", "Excess_Sale_In_Tally"]].to_numpy().tolist()
            cur.executemany("""
                INSERT INTO batches (Batch_ID, SKU, Quantity, EXP_DATE, Note, Nill_As_Per_Store, Excess_Sale_In_Tally)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, rows)
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            logger.exception("Failed to save batches dataframe.")
            raise

    def append_batches_unique(self, df_new: pd.DataFrame) -> int:
        if df_new is None or df_new.empty:
            return 0
        df = df_new.copy()
        if "EXP_DATE" in df.columns:
            df["EXP_DATE"] = pd.to_datetime(df["EXP_DATE"], errors="coerce").dt.strftime(DATE_FORMAT)
        existing = self.df_from_query("SELECT Batch_ID, SKU FROM batches")
        existing_keys = set(existing.apply(lambda r: f"{r['Batch_ID']}__{r['SKU']}", axis=1).tolist()) if not existing.empty else set()
        df["Batch_Key"] = df["Batch_ID"].astype(str) + "__" + df["SKU"].astype(str)
        to_insert = df[~df["Batch_Key"].isin(existing_keys)]
        # ensure columns for Note and flags exist
        for col in ["Note", "Nill_As_Per_Store", "Excess_Sale_In_Tally"]:
            if col not in to_insert.columns:
                to_insert[col] = np.nan if col == "Note" else 0
        rows = to_insert[["Batch_ID", "SKU", "Quantity", "EXP_DATE", "Note", "Nill_As_Per_Store", "Excess_Sale_In_Tally"]].to_numpy().tolist()
        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")
            cur.executemany("""
                INSERT OR REPLACE INTO batches (Batch_ID, SKU, Quantity, EXP_DATE, Note, Nill_As_Per_Store, Excess_Sale_In_Tally)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, rows)
            self.conn.commit()
            return len(rows)
        except Exception:
            self.conn.rollback()
            logger.exception("Failed to append unique batches.")
            raise

    def update_batch(self, old_batch_id: str, old_sku: str, new_batch_id: str, new_sku: str, new_quantity: float, new_exp_date: Optional[str], note: Optional[str] = None, nil_flag: int = 0, excess_flag: int = 0) -> None:
        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")
            new_exp_str = pd.to_datetime(new_exp_date, errors="coerce").strftime(DATE_FORMAT) if new_exp_date is not None else None
            if (new_batch_id == old_batch_id) and (new_sku == old_sku):
                cur.execute("""
                    UPDATE batches SET Quantity = ?, EXP_DATE = ?, Note = ?, Nill_As_Per_Store = ?, Excess_Sale_In_Tally = ?
                    WHERE Batch_ID = ? AND SKU = ?;
                """, (new_quantity, new_exp_str, note, int(bool(nil_flag)), int(bool(excess_flag)), old_batch_id, old_sku))
            else:
                cur.execute("SELECT 1 FROM batches WHERE Batch_ID = ? AND SKU = ?;", (new_batch_id, new_sku))
                if cur.fetchone():
                    raise ValueError(f"Batch with ID '{new_batch_id}' for SKU '{new_sku}' already exists.")
                cur.execute("DELETE FROM batches WHERE Batch_ID = ? AND SKU = ?;", (old_batch_id, old_sku))
                cur.execute("""
                    INSERT INTO batches (Batch_ID, SKU, Quantity, EXP_DATE, Note, Nill_As_Per_Store, Excess_Sale_In_Tally)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (new_batch_id, new_sku, new_quantity, new_exp_str, note, int(bool(nil_flag)), int(bool(excess_flag))))
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            logger.exception("Failed to update batch %s/%s -> %s/%s", old_batch_id, old_sku, new_batch_id, new_sku)
            raise

    def update_batch_flags(self, batch_id: str, sku: str, nil_flag: Optional[int] = None, excess_flag: Optional[int] = None) -> None:
        # toggle flags or set explicit values
        cur = self.conn.cursor()
        try:
            cur.execute("SELECT Nill_As_Per_Store, Excess_Sale_In_Tally FROM batches WHERE Batch_ID = ? AND SKU = ?", (batch_id, sku))
            row = cur.fetchone()
            if not row:
                raise ValueError("Batch not found for setting flags.")
            n = int(row["Nill_As_Per_Store"]) if row["Nill_As_Per_Store"] is not None else 0
            e = int(row["Excess_Sale_In_Tally"]) if row["Excess_Sale_In_Tally"] is not None else 0
            if nil_flag is None:
                nil_flag = 0 if n else 1
            if excess_flag is None:
                excess_flag = 0 if e else 1
            cur.execute("BEGIN;")
            cur.execute("UPDATE batches SET Nill_As_Per_Store = ?, Excess_Sale_In_Tally = ? WHERE Batch_ID = ? AND SKU = ?",
                        (int(bool(nil_flag)), int(bool(excess_flag)), batch_id, sku))
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            logger.exception("Failed to update flags for batch %s / %s", batch_id, sku)
            raise

    # --- Tally Stock ---
    def load_tally_stock(self) -> pd.DataFrame:
        return self.table_to_df("tally_stock")

    def save_tally_stock_df(self, df: pd.DataFrame) -> None:
        df = df.copy()
        if "SKU" not in df.columns:
            raise ValueError("Tally Stock DataFrame must contain 'SKU' column.")
        if "Note" not in df.columns:
            df["Note"] = ""
        cur = self.conn.cursor()
        try:
            cur.execute("BEGIN;")
            cur.execute("DELETE FROM tally_stock;")
            rows = df[["SKU", "Available_Stock", "Note"]].to_numpy().tolist()
            cur.executemany("""
                INSERT INTO tally_stock (SKU, Available_Stock, Note)
                VALUES (?, ?, ?)
            """, rows)
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            logger.exception("Failed to save tally stock dataframe.")
            raise

    # --- CSV -> DB migration (optional) ---
    def migrate_from_csvs_if_needed(self, csv_files_map: dict) -> None:
        cur = self.conn.cursor()
        any_rows = False
        for tbl in ["history", "products", "categories", "companies", "batches"]:
            try:
                cur.execute(f"SELECT COUNT(1) as c FROM {tbl};")
                c = cur.fetchone()["c"]
                if c > 0:
                    any_rows = True
                    break
            except Exception:
                # table might not exist, skip
                pass
        if any_rows:
            return
        try:
            # History
            if os.path.exists(csv_files_map.get("history", "")):
                df_hist = pd.read_csv(csv_files_map["history"])
                required = ["SKU", RATE_COLUMN_NAME, "Record_Date"]
                if all(c in df_hist.columns for c in required):
                    if "Record_ID" not in df_hist.columns:
                        df_hist["Record_ID"] = [str(uuid.uuid4()) for _ in range(len(df_hist))]
                    if "Comment" not in df_hist.columns:
                        df_hist["Comment"] = np.nan
                    df_hist["Record_Date"] = pd.to_datetime(df_hist["Record_Date"], errors="coerce").dt.strftime(DATE_FORMAT)
                    cols = ["Record_ID", "Record_Date", "Category", "Company", "SKU", RATE_COLUMN_NAME, "Comment"]
                    for c in cols:
                        if c not in df_hist.columns:
                            df_hist[c] = np.nan
                    self.save_history_df(df_hist[cols])
            # Products
            if os.path.exists(csv_files_map.get("products", "")):
                df_prod = pd.read_csv(csv_files_map["products"])
                if "SKU" in df_prod.columns:
                    for c in ["Category", "Company"]:
                        if c not in df_prod.columns:
                            df_prod[c] = np.nan
                    self.save_products_df(df_prod[["SKU", "Category", "Company"]])
            # Categories
            if os.path.exists(csv_files_map.get("categories", "")):
                df_cat = pd.read_csv(csv_files_map["categories"])
                if "Category" in df_cat.columns:
                    cats = sorted([str(x).strip() for x in df_cat["Category"].dropna().unique().tolist()])
                    self.save_list("categories", "Category", cats)
            # Companies
            if os.path.exists(csv_files_map.get("companies", "")):
                df_comp = pd.read_csv(csv_files_map["companies"])
                if "Company" in df_comp.columns:
                    comps = sorted([str(x).strip() for x in df_comp["Company"].dropna().unique().tolist()])
                    self.save_list("companies", "Company", comps)
            # Batches
            if os.path.exists(csv_files_map.get("batches", "")):
                df_batch = pd.read_csv(csv_files_map["batches"])
                required2 = ["Batch_ID", "SKU", "Quantity"]
                if all(c in df_batch.columns for c in required2):
                    if "EXP_DATE" not in df_batch.columns:
                        df_batch["EXP_DATE"] = np.nan
                    self.save_batches_df(df_batch[["Batch_ID", "SKU", "Quantity", "EXP_DATE"]])
        except Exception:
            logger.exception("Error migrating CSVs to DB during startup.")

    # --- Import from Excel ---
    def import_from_excel(self, file_path: str) -> Dict[str, int]:
        """
        Import sheets from an Excel file into the database. Recognized sheets:
         - Rate_History (expects SKU, Rate_in_INR or Rate, Record_Date)
         - Batch_Inventory (Batch_ID, SKU, Quantity, optional EXP_DATE)
         - Tally_Stock (SKU, Available_Stock, optional Note)
         - Product_List (SKU, Category, Company)
         - Category_List (Category)
         - Company_List (Company)

        Returns a dict with counts: {'history_added': int, 'batches_added': int, 'tally_rows': int, 'products_added': int}
        """
        summary = {'history_added': 0, 'batches_added': 0, 'tally_rows': 0, 'products_added': 0, 'categories_saved': 0, 'companies_saved': 0}

        # Verify openpyxl is available for .xlsx reading
        try:
            import openpyxl  # noqa: F401
        except Exception:
            msg = "Missing optional dependency 'openpyxl'. Please install it with: pip install openpyxl"
            logger.error("Could not open Excel file: %s", msg)
            raise ImportError(msg)

        try:
            xls = pd.ExcelFile(file_path)
        except Exception as e:
            logger.exception("Could not open Excel file: %s", e)
            raise

        # 1. Rate_History
        if 'Rate_History' in xls.sheet_names:
            try:
                df_hist = xls.parse('Rate_History')
                # accept both Rate_in_INR or RATE_COLUMN_NAME ('Rate')
                if 'Rate_in_INR' in df_hist.columns:
                    df_hist = df_hist.rename(columns={'Rate_in_INR': RATE_COLUMN_NAME})
                required = ['SKU', RATE_COLUMN_NAME, 'Record_Date']
                if all(c in df_hist.columns for c in required):
                    if 'Record_ID' not in df_hist.columns:
                        df_hist['Record_ID'] = [str(uuid.uuid4()) for _ in range(len(df_hist))]
                    if 'Comment' not in df_hist.columns:
                        df_hist['Comment'] = np.nan
                    df_hist['Record_Date'] = pd.to_datetime(df_hist['Record_Date'], errors='coerce').dt.strftime(DATE_FORMAT)
                    cols = ['Record_ID', 'Record_Date', 'Category', 'Company', 'SKU', RATE_COLUMN_NAME, 'Comment']
                    for c in cols:
                        if c not in df_hist.columns:
                            df_hist[c] = np.nan
                    added = self.append_history_records(df_hist[cols])
                    summary['history_added'] = added
                else:
                    logger.info("Rate_History sheet missing required columns; skipping")
            except Exception:
                logger.exception("Failed to import Rate_History sheet.")

        # 2. Batch_Inventory
        if 'Batch_Inventory' in xls.sheet_names:
            try:
                df_batch = xls.parse('Batch_Inventory')
                required = ['Batch_ID', 'SKU', 'Quantity']
                if all(c in df_batch.columns for c in required):
                    if 'EXP_DATE' not in df_batch.columns:
                        df_batch['EXP_DATE'] = np.nan
                    if 'Note' not in df_batch.columns:
                        df_batch['Note'] = ''
                    if 'Nill_As_Per_Store' not in df_batch.columns:
                        df_batch['Nill_As_Per_Store'] = 0
                    if 'Excess_Sale_In_Tally' not in df_batch.columns:
                        df_batch['Excess_Sale_In_Tally'] = 0
                    added_batches = self.append_batches_unique(df_batch[['Batch_ID', 'SKU', 'Quantity', 'EXP_DATE', 'Note', 'Nill_As_Per_Store', 'Excess_Sale_In_Tally']])
                    summary['batches_added'] = added_batches
                else:
                    logger.info("Batch_Inventory sheet missing required columns; skipping")
            except Exception:
                logger.exception("Failed to import Batch_Inventory sheet.")

        # 3. Tally_Stock
        if 'Tally_Stock' in xls.sheet_names:
            try:
                df_tally = xls.parse('Tally_Stock')
                required = ['SKU', 'Available_Stock']
                if all(c in df_tally.columns for c in required):
                    if 'Note' not in df_tally.columns:
                        df_tally['Note'] = ''
                    # Overwrite entire tally table with provided sheet
                    self.save_tally_stock_df(df_tally[['SKU', 'Available_Stock', 'Note']])
                    summary['tally_rows'] = len(df_tally)
                else:
                    logger.info("Tally_Stock sheet missing required columns; skipping")
            except Exception:
                logger.exception("Failed to import Tally_Stock sheet.")

        # 4. Product_List
        if 'Product_List' in xls.sheet_names:
            try:
                df_prod = xls.parse('Product_List')
                required = ['SKU', 'Category', 'Company']
                if all(c in df_prod.columns for c in required):
                    current_prod = self.load_products()
                    merged_prod = pd.concat([current_prod[~current_prod['SKU'].isin(df_prod['SKU'])], df_prod[['SKU', 'Category', 'Company']]])
                    merged_prod = merged_prod.drop_duplicates(subset=['SKU'], keep='last').reset_index(drop=True)
                    self.save_products_df(merged_prod)
                    summary['products_added'] = len(df_prod)
                else:
                    logger.info("Product_List sheet missing required columns; skipping")
            except Exception:
                logger.exception("Failed to import Product_List sheet.")

        # 5. Category_List
        if 'Category_List' in xls.sheet_names:
            try:
                df_cat = xls.parse('Category_List')
                if 'Category' in df_cat.columns:
                    cats = sorted([str(x).strip() for x in df_cat['Category'].dropna().unique().tolist()])
                    self.save_list('categories', 'Category', cats)
                    summary['categories_saved'] = len(cats)
            except Exception:
                logger.exception("Failed to import Category_List sheet.")

        # 6. Company_List
        if 'Company_List' in xls.sheet_names:
            try:
                df_comp = xls.parse('Company_List')
                if 'Company' in df_comp.columns:
                    comps = sorted([str(x).strip() for x in df_comp['Company'].dropna().unique().tolist()])
                    self.save_list('companies', 'Company', comps)
                    summary['companies_saved'] = len(comps)
            except Exception:
                logger.exception("Failed to import Company_List sheet.")

        return summary

    # --- Export to folder (Excel + CSV + DB backup) ---
    def export_to_folder(self, export_folder: str) -> Dict[str, str]:
        export_folder = os.path.abspath(export_folder)
        Path(export_folder).mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        db_backup = os.path.join(export_folder, f"agri_data_backup_{timestamp}.db")
        excel_file = os.path.join(export_folder, f"agri_data_export_{timestamp}.xlsx")
        csv_files = {}

        # To get a consistent DB copy on Windows, close and reopen connection around copy.
        try:
            try:
                # close connection temporarily
                self.conn.commit()
                self.conn.close()
            except Exception:
                pass

            shutil.copy(self.db_path, db_backup)
        except Exception:
            logger.exception("Failed to backup DB file.")
            raise
        finally:
            # reopen connection
            self.conn = sqlite3.connect(self.db_path, detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES)
            self.conn.execute("PRAGMA foreign_keys = ON;")
            self.conn.row_factory = sqlite3.Row

        # Export to Excel
        try:
            with pd.ExcelWriter(excel_file, engine='xlsxwriter') as writer:
                # Rate_History
                df_hist = self.load_history()
                if not df_hist.empty:
                    df_hist_export = df_hist.copy()
                    df_hist_export['Record_Date'] = df_hist_export['Record_Date'].dt.strftime(DATE_FORMAT)
                    df_hist_export = df_hist_export.rename(columns={RATE_COLUMN_NAME: 'Rate_in_INR'})
                    df_hist_export.to_excel(writer, sheet_name='Rate_History', index=False)
                else:
                    pd.DataFrame().to_excel(writer, sheet_name='Rate_History', index=False)

                # Product_List
                df_prod = self.load_products()
                df_prod.to_excel(writer, sheet_name='Product_List', index=False)

                # Batch_Inventory
                df_batch = self.load_batches()
                if not df_batch.empty and 'EXP_DATE' in df_batch.columns:
                    df_batch_export = df_batch.copy()
                    df_batch_export['EXP_DATE'] = df_batch_export['EXP_DATE'].dt.strftime(DATE_FORMAT)
                    df_batch_export.to_excel(writer, sheet_name='Batch_Inventory', index=False)
                else:
                    df_batch.to_excel(writer, sheet_name='Batch_Inventory', index=False)

                # Tally_Stock
                df_tally = self.load_tally_stock()
                df_tally.to_excel(writer, sheet_name='Tally_Stock', index=False)

                # Categories & Companies
                cats = self.load_list('categories', 'Category')
                comps = self.load_list('companies', 'Company')
                pd.DataFrame({'Category': cats}).to_excel(writer, sheet_name='Category_List', index=False)
                pd.DataFrame({'Company': comps}).to_excel(writer, sheet_name='Company_List', index=False)
        except Exception:
            logger.exception("Failed to export to Excel.")
            raise

        # Export CSVs
        try:
            hist_csv = os.path.join(export_folder, f"rate_history_{timestamp}.csv")
            prod_csv = os.path.join(export_folder, f"product_list_{timestamp}.csv")
            batch_csv = os.path.join(export_folder, f"batch_inventory_{timestamp}.csv")
            tally_csv = os.path.join(export_folder, f"tally_stock_{timestamp}.csv")
            cats_csv = os.path.join(export_folder, f"category_list_{timestamp}.csv")
            comps_csv = os.path.join(export_folder, f"company_list_{timestamp}.csv")

            self.load_history().to_csv(hist_csv, index=False)
            self.load_products().to_csv(prod_csv, index=False)
            self.load_batches().to_csv(batch_csv, index=False)
            self.load_tally_stock().to_csv(tally_csv, index=False)
            pd.DataFrame({'Category': self.load_list('categories', 'Category')}).to_csv(cats_csv, index=False)
            pd.DataFrame({'Company': self.load_list('companies', 'Company')}).to_csv(comps_csv, index=False)

            csv_files = {
                'history_csv': hist_csv,
                'product_csv': prod_csv,
                'batch_csv': batch_csv,
                'tally_csv': tally_csv,
                'categories_csv': cats_csv,
                'companies_csv': comps_csv,
                'excel_file': excel_file,
                'db_backup': db_backup
            }
        except Exception:
            logger.exception("Failed to write CSV exports.")
            raise

        return csv_files

    def close(self):
        try:
            self.conn.close()
        except Exception:
            pass