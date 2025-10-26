# rate_tracker/ui/tabs/product_management.py
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import logging
import pandas as pd

logger = logging.getLogger(__name__)

class ProductManagementTab:
    def __init__(self, parent, datastore):
        self.datastore = datastore
        self.frame = ttk.Frame(parent)
        self.build_ui(self.frame)
        self.refresh()

    def build_ui(self, parent):
        control = ttk.Frame(parent)
        control.pack(fill='x', padx=8, pady=8)
        ttk.Button(control, text="Refresh", command=self.refresh).pack(side='right')

        main = ttk.Frame(parent)
        main.pack(fill='both', expand=True, padx=8, pady=6)
        main.columnconfigure(0, weight=1); main.columnconfigure(1, weight=1)

        # Left: product list + form
        prod_frame = ttk.LabelFrame(main, text="Product (SKU) Management", padding=8)
        prod_frame.grid(row=0, column=0, sticky='nsew', padx=(0,6), pady=0)
        prod_frame.columnconfigure(1, weight=1)

        form = ttk.Frame(prod_frame)
        form.pack(fill='x', padx=4, pady=4)
        ttk.Label(form, text="SKU:").grid(row=0, column=0, sticky='w')
        self.sku_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.sku_var).grid(row=0, column=1, sticky='ew')
        ttk.Label(form, text="Category:").grid(row=1, column=0, sticky='w')
        self.cat_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.cat_var).grid(row=1, column=1, sticky='ew')
        ttk.Label(form, text="Company:").grid(row=2, column=0, sticky='w')
        self.comp_var = tk.StringVar()
        ttk.Entry(form, textvariable=self.comp_var).grid(row=2, column=1, sticky='ew')

        btnfrm = ttk.Frame(prod_frame)
        btnfrm.pack(fill='x', pady=4)
        ttk.Button(btnfrm, text="Add Product", style="Accent.TButton", command=self.add_product).pack(side='left', padx=4)
        ttk.Button(btnfrm, text="Edit Selected", command=self.edit_selected).pack(side='left', padx=4)
        ttk.Button(btnfrm, text="Delete Selected", command=self.delete_selected).pack(side='left', padx=4)

        tree_frame = ttk.Frame(prod_frame)
        tree_frame.pack(fill='both', expand=True, padx=4, pady=(6,4))
        cols = ("SKU","Category","Company")
        self.prod_tree = ttk.Treeview(tree_frame, columns=cols, show='headings')
        vsb = ttk.Scrollbar(tree_frame, orient='vertical', command=self.prod_tree.yview)
        self.prod_tree.configure(yscrollcommand=vsb.set)
        self.prod_tree.pack(side='left', fill='both', expand=True)
        vsb.pack(side='left', fill='y')
        for c in cols:
            self.prod_tree.heading(c, text=c)
            self.prod_tree.column(c, width=180)
        self.prod_tree.bind("<<TreeviewSelect>>", self.load_selected_to_form)

        # Right: Category and Company list management
        lists_frame = ttk.Frame(main)
        lists_frame.grid(row=0, column=1, sticky='nsew', padx=(6,0))
        lists_frame.rowconfigure(0, weight=1); lists_frame.rowconfigure(1, weight=1)

        # Categories
        cat_frame = ttk.LabelFrame(lists_frame, text="Categories", padding=6)
        cat_frame.grid(row=0, column=0, sticky='nsew', pady=(0,6))
        cat_frame.columnconfigure(0, weight=1)
        self.cat_tree = ttk.Treeview(cat_frame, columns=("Category",), show='tree', height=6)
        self.cat_tree.pack(fill='both', expand=True)
        cat_btns = ttk.Frame(cat_frame)
        cat_btns.pack(fill='x', pady=4)
        ttk.Button(cat_btns, text="Add", command=lambda: self.add_list_item('Category')).pack(side='left', padx=3)
        ttk.Button(cat_btns, text="Edit", command=lambda: self.edit_list_item('Category')).pack(side='left', padx=3)
        ttk.Button(cat_btns, text="Delete", command=lambda: self.delete_list_item('Category')).pack(side='left', padx=3)

        # Companies
        comp_frame = ttk.LabelFrame(lists_frame, text="Companies", padding=6)
        comp_frame.grid(row=1, column=0, sticky='nsew', pady=(6,0))
        comp_frame.columnconfigure(0, weight=1)
        self.comp_tree = ttk.Treeview(comp_frame, columns=("Company",), show='tree', height=6)
        self.comp_tree.pack(fill='both', expand=True)
        comp_btns = ttk.Frame(comp_frame)
        comp_btns.pack(fill='x', pady=4)
        ttk.Button(comp_btns, text="Add", command=lambda: self.add_list_item('Company')).pack(side='left', padx=3)
        ttk.Button(comp_btns, text="Edit", command=lambda: self.edit_list_item('Company')).pack(side='left', padx=3)
        ttk.Button(comp_btns, text="Delete", command=lambda: self.delete_list_item('Company')).pack(side='left', padx=3)

    def refresh(self):
        # products
        try:
            df = self.datastore.load_products() if hasattr(self.datastore, "load_products") else pd.DataFrame(columns=["SKU","Category","Company"])
        except Exception:
            df = pd.DataFrame(columns=["SKU","Category","Company"])
        for item in self.prod_tree.get_children():
            self.prod_tree.delete(item)
        for _, r in df.iterrows():
            self.prod_tree.insert("", "end", values=(r.get("SKU",""), r.get("Category",""), r.get("Company","")))

        # categories
        try:
            cats = self.datastore.load_list("categories", "Category") if hasattr(self.datastore, "load_list") else []
        except Exception:
            cats = []
        for item in self.cat_tree.get_children():
            self.cat_tree.delete(item)
        for c in cats:
            self.cat_tree.insert("", "end", text=c, values=(c,))

        # companies
        try:
            comps = self.datastore.load_list("companies", "Company") if hasattr(self.datastore, "load_list") else []
        except Exception:
            comps = []
        for item in self.comp_tree.get_children():
            self.comp_tree.delete(item)
        for c in comps:
            self.comp_tree.insert("", "end", text=c, values=(c,))

    def add_product(self):
        sku = self.sku_var.get().strip()
        cat = self.cat_var.get().strip()
        comp = self.comp_var.get().strip()
        if not sku:
            messagebox.showerror("Validation", "SKU required.")
            return
        try:
            df = self.datastore.load_products()
            if sku in df['SKU'].values:
                messagebox.showwarning("Duplicate", f"SKU {sku} exists.")
                return
            new = pd.DataFrame([{"SKU": sku, "Category": cat, "Company": comp}])
            df = pd.concat([df, new], ignore_index=True).drop_duplicates(subset=['SKU'], keep='last')
            if hasattr(self.datastore, "save_products_df"):
                self.datastore.save_products_df(df)
            messagebox.showinfo("Saved", f"Product {sku} added.")
            self.sku_var.set(""); self.cat_var.set(""); self.comp_var.set("")
            self.refresh()
        except Exception as e:
            logger.exception("Failed to add product: %s", e)
            messagebox.showerror("Error", f"Could not add product: {e}")

    def load_selected_to_form(self, event=None):
        sel = self.prod_tree.focus()
        if not sel:
            return
        vals = self.prod_tree.item(sel, "values")
        if not vals:
            return
        self.sku_var.set(vals[0]); self.cat_var.set(vals[1]); self.comp_var.set(vals[2])

    def edit_selected(self):
        sel = self.prod_tree.focus()
        if not sel:
            messagebox.showwarning("Select", "Select product to edit.")
            return
        vals = self.prod_tree.item(sel, "values")
        old_sku = vals[0]
        new_sku = simpledialog.askstring("Edit SKU", "Enter new SKU:", initialvalue=old_sku, parent=self.frame)
        if not new_sku:
            return
        new_cat = self.cat_var.get().strip()
        new_comp = self.comp_var.get().strip()
        try:
            if hasattr(self.datastore, "edit_product"):
                self.datastore.edit_product(old_sku, new_sku.strip(), new_cat or None, new_comp or None)
            else:
                cur = self.datastore.conn.cursor()
                cur.execute("UPDATE products SET SKU=?, Category=?, Company=? WHERE SKU=?", (new_sku.strip(), new_cat or None, new_comp or None, old_sku))
                self.datastore.conn.commit()
            messagebox.showinfo("Updated", f"Product {old_sku} updated -> {new_sku}")
            self.sku_var.set(""); self.cat_var.set(""); self.comp_var.set("")
            self.refresh()
        except Exception as e:
            logger.exception("Failed to edit product: %s", e)
            messagebox.showerror("Error", f"Could not edit product: {e}")

    def delete_selected(self):
        sel = self.prod_tree.focus()
        if not sel:
            messagebox.showwarning("Select", "Select product to delete.")
            return
        vals = self.prod_tree.item(sel, "values")
        sku = vals[0]
        if not messagebox.askyesno("Confirm", f"Delete product {sku}?"):
            return
        try:
            if hasattr(self.datastore, "delete_product"):
                self.datastore.delete_product(sku)
            else:
                cur = self.datastore.conn.cursor()
                cur.execute("DELETE FROM products WHERE SKU=?", (sku,))
                self.datastore.conn.commit()
            messagebox.showinfo("Deleted", f"Product {sku} deleted.")
            self.refresh()
        except Exception as e:
            logger.exception("Failed to delete product: %s", e)
            messagebox.showerror("Error", f"Could not delete product: {e}")

    # Category / Company list management
    def add_list_item(self, col_name):
        if col_name not in ('Category','Company'):
            return
        new_item = simpledialog.askstring(f"Add {col_name}", f"Enter new {col_name}:", parent=self.frame)
        if not new_item:
            return
        try:
            current = self.datastore.load_list("categories" if col_name=='Category' else "companies", col_name)
            if new_item in current:
                messagebox.showwarning("Duplicate", f"'{new_item}' already exists.")
                return
            current.append(new_item); current.sort()
            self.datastore.save_list("categories" if col_name=='Category' else "companies", col_name, current)
            messagebox.showinfo("Saved", f"'{new_item}' added to {col_name} list.")
            self.refresh()
        except Exception as e:
            logger.exception("Failed to add list item: %s", e)
            messagebox.showerror("Error", f"Could not add {col_name}: {e}")

    def edit_list_item(self, col_name):
        tree = self.cat_tree if col_name=='Category' else self.comp_tree
        sel = tree.focus()
        if not sel:
            messagebox.showwarning("Select", f"Select a {col_name} to edit.")
            return
        old = tree.item(sel, "text")
        new_item = simpledialog.askstring(f"Edit {col_name}", f"Edit {col_name}:", initialvalue=old, parent=self.frame)
        if not new_item or new_item.strip() == old:
            return
        try:
            self.datastore.edit_list_item("categories" if col_name=='Category' else "companies", col_name, old, new_item.strip())
            messagebox.showinfo("Updated", f"'{old}' updated to '{new_item}'")
            self.refresh()
        except Exception as e:
            logger.exception("Failed to edit list item: %s", e)
            messagebox.showerror("Error", f"Could not edit {col_name}: {e}")

    def delete_list_item(self, col_name):
        tree = self.cat_tree if col_name=='Category' else self.comp_tree
        sel = tree.focus()
        if not sel:
            messagebox.showwarning("Select", f"Select a {col_name} to delete.")
            return
        item = tree.item(sel, "text")
        if not messagebox.askyesno("Confirm", f"Delete '{item}' from {col_name}? This will fail if linked to products."):
            return
        try:
            self.datastore.delete_list_item("categories" if col_name=='Category' else "companies", col_name, item)
            messagebox.showinfo("Deleted", f"'{item}' deleted from {col_name}.")
            self.refresh()
        except Exception as e:
            logger.exception("Failed to delete list item: %s", e)
            messagebox.showerror("Error", f"Could not delete {col_name}: {e}")