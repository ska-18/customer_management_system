# admin   pswd:admin123
#staff    pswd:staff123





"""
Customer Management System (Customers, Products, Billing, Dashboard)
Tkinter + MySQL (pymysql) + ReportLab (PDF) + smtplib (Email)

Prereqs:
    pip install pymysql reportlab

DB:
    Creates tables if not present:
        Customers(customer_id TEXT PK, name TEXT, age INT, email TEXT, phone TEXT)
        Products(product_id TEXT PK, name TEXT, price REAL)

Email:
    Fill SMTP SETTINGS below.
"""
from reportlab.lib.utils import ImageReader
import io
import calendar
import os
import datetime
import tempfile
import ssl
import smtplib
from email.message import EmailMessage

import pymysql
import tkinter as tk
from tkinter import ttk
import tkinter.messagebox as mbox

# -------- Optional PDF generation --------s
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib.pyplot as plt
import bcrypt
from tkinter.simpledialog import askstring
import ttkbootstrap as tb


# =========================
# CONFIG
# =========================
DB_CONFIG = dict(
    host="localhost",
    user="root",
    password="12345678",
    database="cms_new",
    autocommit=True,
)

# SMTP SETTINGS — fill these in to enable email
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 465  # SSL
SENDER_EMAIL = "testdummymail10@gmail.com"        # e.g. "youremail@gmail.com"
SENDER_PASSWORD = "adas rnjw cjjq tnnm"     # app-password or real password (app-password recommended)

# Folder to save generated bills (will be created if missing)
BILLS_DIR = os.path.join(os.path.expanduser("~"), "BMS_Bills")


# =========================
# DB CONNECTION + SETUP
# =========================
def get_con():
    return pymysql.connect(**DB_CONFIG)


def generate_customer_id():
    with get_con() as con:
        cur = con.cursor()
        cur.execute("SELECT customer_id FROM Customers ORDER BY customer_id DESC LIMIT 1")
        last = cur.fetchone()
        if last:
            num = int(last[0].replace("CUST", "")) + 1
        else:
            num = 1
        return f"CUST{num:03d}"

def generate_product_id():
    with get_con() as con:
        cur = con.cursor()
        cur.execute("SELECT product_id FROM Products ORDER BY product_id DESC LIMIT 1")
        last = cur.fetchone()
        if last:
            num = int(last[0].replace("PROD", "")) + 1
        else:
            num = 1
        return f"PROD{num:03d}"


def init_db():
    con = get_con()
    cur = con.cursor()
    # Users table
    cur.execute("""
    CREATE TABLE IF NOT EXISTS Users (
        user_id INT AUTO_INCREMENT PRIMARY KEY,
        username VARCHAR(50) UNIQUE,
        password_hash VARCHAR(255),
        role ENUM('admin','staff') DEFAULT 'staff'
        );
        """)


    # Customers table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS Customers (
            customer_id VARCHAR(50)  PRIMARY KEY,
            name VARCHAR(100),
            age INTEGER,
            email VARCHAR(100),
            phone VARCHAR(20)
        );
    """)



    # Products table
    cur.execute("""
        CREATE TABLE IF NOT EXISTS Products (
            product_id VARCHAR(50) PRIMARY KEY,
            name VARCHAR(100),
            purchase_price DECIMAL(10,2),
            selling_price DECIMAL(10,2),
            stock INT,
            initial_stock INT
        );
    """)



    # Bills (header)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS Bills (
            bill_id VARCHAR(50) PRIMARY KEY,
            customer_id VARCHAR(50),
            bill_date DATETIME,
            total DECIMAL(10,2),
            FOREIGN KEY(customer_id) REFERENCES Customers(customer_id)
        );
    """)

    # Bill Items (details)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS BillItems (
            id INT AUTO_INCREMENT PRIMARY KEY,
            bill_id VARCHAR(50),
            product_id VARCHAR(50),
            quantity INT,
            price DECIMAL(10,2),
            line_total DECIMAL(10,2),
            FOREIGN KEY(bill_id) REFERENCES Bills(bill_id),
            FOREIGN KEY(product_id) REFERENCES Products(product_id)
        );
    """)

    con.commit()
    con.close()



# Ensure bills dir exists
os.makedirs(BILLS_DIR, exist_ok=True)
init_db()


class ScrollableFrame(ttk.Frame):
    def __init__(self, container, *args, **kwargs):
        super().__init__(container, *args, **kwargs)

        canvas = tk.Canvas(self, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        self.scrollable_frame = ttk.Frame(canvas)

        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Enable mouse wheel scrolling
        self.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-1*(e.delta/120)), "units"))


# =========================
# DATA ACCESS LAYERS
# =========================
class UserDAL:
    @staticmethod
    def add_user(username, password, role="staff"):
        pw_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        with get_con() as con:
            with con.cursor() as cur:
                cur.execute("INSERT INTO Users (username, password_hash, role) VALUES (%s, %s, %s)",
                            (username, pw_hash, role))

    @staticmethod
    def validate(username, password):
        with get_con() as con:
            with con.cursor() as cur:
                cur.execute("SELECT password_hash, role FROM Users WHERE username=%s", (username,))
                row = cur.fetchone()
                if not row:
                    return None
                pw_hash, role = row
                if bcrypt.checkpw(password.encode(), pw_hash.encode()):
                    return role
                return None
def create_user(username, password, role="staff"):
    """Utility to add a new user (staff/admin) into Users table."""
    try:
        UserDAL.add_user(username, password, role)
        print(f"✅ User '{username}' added as {role}.")
    except Exception as e:
        print(f"❌ Could not create user: {e}")


class CustomerDAL:
    @staticmethod
    def add(customer_id, name, age, email, phone):
        with get_con() as con:
            with con.cursor() as cur:
                cur.execute(
                    "INSERT INTO Customers (customer_id, name, age, email, phone) VALUES (%s,%s,%s,%s,%s)",
                    (customer_id, name, age, email, phone),
                )

    @staticmethod
    def update(customer_id, name, age, email, phone):
        with get_con() as con:
            with con.cursor() as cur:
                cur.execute(
                    "UPDATE Customers SET name=%s, age=%s, email=%s, phone=%s WHERE customer_id=%s",
                    (name, age, email, phone, customer_id),
                )

    @staticmethod
    def delete(customer_id):
        with get_con() as con:
            with con.cursor() as cur:
                cur.execute("DELETE FROM Customers WHERE customer_id=%s", (customer_id,))

    @staticmethod
    def get(customer_id):
        with get_con() as con:
            with con.cursor() as cur:
                cur.execute("SELECT customer_id, name, age, email, phone FROM Customers WHERE customer_id=%s", (customer_id,))
                return cur.fetchone()

    @staticmethod
    def all():
        with get_con() as con:
            with con.cursor() as cur:
                cur.execute("SELECT customer_id, name, age, email, phone FROM Customers ORDER BY customer_id")
                return cur.fetchall()

    @staticmethod
    def count():
        with get_con() as con:
            with con.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM Customers")
                return cur.fetchone()[0]


class ProductDAL:
    @staticmethod
    def add(product_id, name, purchase_price, selling_price, stock, initial_stock):
        with get_con() as con:
            with con.cursor() as cur:
                cur.execute(
                    "INSERT INTO Products (product_id, name, purchase_price, selling_price, stock, initial_stock) VALUES (%s,%s,%s,%s,%s,%s)",
                    (product_id, name, purchase_price, selling_price, stock, initial_stock)
                )


    @staticmethod
    def update(product_id, name, purchase_price, selling_price, stock):
        with get_con() as con:
            with con.cursor() as cur:
                cur.execute(
                    "UPDATE Products SET name=%s, purchase_price=%s, selling_price=%s, stock=%s WHERE product_id=%s",
                    (name, purchase_price, selling_price, stock, product_id)
                )

    @staticmethod
    def delete(product_id):
        with get_con() as con:
            with con.cursor() as cur:
                cur.execute("DELETE FROM Products WHERE product_id=%s", (product_id,))

    @staticmethod
    def get(product_id):
        with get_con() as con:
            with con.cursor() as cur:
                cur.execute("SELECT product_id, name, purchase_price, selling_price, stock FROM Products WHERE product_id=%s", (product_id,))
                return cur.fetchone()


    @staticmethod
    def all():
        with get_con() as con:
            with con.cursor() as cur:
                cur.execute("SELECT product_id, name, purchase_price, selling_price, stock, initial_stock FROM Products ORDER BY product_id")
                return cur.fetchall()


    @staticmethod
    def count():
        with get_con() as con:
            with con.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM Products")
                return cur.fetchone()[0]




# =========================
# UTILS
# =========================
def error(msg):
    mbox.showerror("Error", msg)

def info(msg):
    mbox.showinfo("Info", msg)

def warn(msg):
    mbox.showwarning("Warning", msg)

def safe_int(value, default=0):
    try:
        return int(value)
    except:
        return default

def safe_float(value, default=0.0):
    try:
        return float(value)
    except:
        return default


# =========================
# MAIN APP (Tk)
# =========================
class LoginWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Login - Customer Management System")
        self.geometry("1900x1080")
        self.resizable(True, True)
        self.configure(bg="#dbe2ef")

        # ====== Title Banner ======
        header = tk.Label(
            self,
            text="Welcome to the Customer Management System",
            font=("Segoe UI", 22, "bold"),
            bg="#3f72af",
            fg="white",
            pady=20
        )
        header.pack(fill="x")

        # ====== Main Frame (Login Card) ======
        frame = tk.Frame(self, bg="white", bd=4, relief="groove")
        frame.place(relx=0.5, rely=0.55, anchor="center", width=600, height=420)

        tk.Label(
            frame, text="Please Login to Continue", 
            font=("Segoe UI", 16, "bold"), bg="white", fg="#3f72af"
        ).pack(pady=(15, 20))

        # ===== Username =====
        tk.Label(frame, text="Username:", font=("Segoe UI", 13), bg="white").pack(pady=(5, 2))
        self.username = tk.Entry(frame, font=("Segoe UI", 13), width=40, bd=2, relief="solid")
        self.username.pack(pady=(0, 10))

        # ===== Password =====
        tk.Label(frame, text="Password:", font=("Segoe UI", 13), bg="white").pack(pady=(5, 2))
        pw_frame = tk.Frame(frame, bg="white")
        pw_frame.pack(pady=(0, 10))
        self.password = tk.Entry(pw_frame, show="*", font=("Segoe UI", 13), width=35, bd=2, relief="solid")
        self.password.pack(side="left", padx=(0, 10))

        # Show Password toggle
        self.show_pw=False
        self.eye_btn = tk.Button(
            pw_frame,
            text="👁",
            bg="white",
            font=("Segoe UI", 11),
            bd=0,
            cursor="hand2",
            command=self.toggle_password
        )
        self.eye_btn.pack(side="left", pady=6) 
        
        # ===== Message Label =====
        self.msg = tk.Label(frame, text="", fg="red", bg="white", font=("Segoe UI", 11))
        self.msg.pack(pady=(5, 0))

        # ===== Login Button =====
        login_btn = tk.Button(
            frame,
            text="🔐 LOGIN",
            command=self.do_login,
            bg="#3f72af",
            fg="white",
            font=("Segoe UI", 14, "bold"),
            width=20,
            height=2,
            cursor="hand2",
            relief="flat"
        )
        login_btn.pack(pady=(20, 10))

        # ===== Default Admin Setup =====
        with get_con() as con:
            with con.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM Users")
                if cur.fetchone()[0] == 0:
                    UserDAL.add_user("admin", "admin123", role="admin")
                    self.msg.config(text="Default admin created: admin / admin123", fg="blue")

    # ===== Function: Show / Hide Password =====
    def toggle_password(self):
        self.show_pw=not self.show_pw
        if self.show_pw:
            self.password.config(show="")
        else:
            self.password.config(show="*")

    # ===== Function: Validate Login =====
    def do_login(self):
        uname = self.username.get().strip()
        pw = self.password.get().strip()
        role = UserDAL.validate(uname, pw)

        if role:
            self.withdraw()  # Hide login window safely
            self.after(300, self.open_app, uname, role)  # Wait 300ms to ensure clean transition
        else:
            self.msg.config(text="Invalid username or password!", fg="red")

    def open_app(self, uname, role):
        self.destroy()  # Fully close login window now
        app = App(current_user=uname, role=role)
        app.mainloop()




class App(tk.Tk):
    def __init__(self, current_user, role):
        super().__init__()
        self.current_user = current_user
        self.role = role
        self.title(f"Customer Management System - Logged in as {self.current_user} ({self.role})")
    

        
        self.geometry("1900x1080")
        self.configure(bg="#f4f6f9")

        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except:
            pass

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(expand=True, fill="both")
        style = ttk.Style()
        style.configure("TNotebook.Tab", font=("Segoe UI", 16), padding=[30, 8])
        # Tabs
        self.customer_tab = tk.Frame(self.notebook, bg="white")
        self.product_tab = tk.Frame(self.notebook, bg="white")
        self.billing_tab = tk.Frame(self.notebook, bg="white")
        self.dashboard_tab = tk.Frame(self.notebook, bg="white")
        self.user_tab = tk.Frame(self.notebook, bg="white")
        
        self.notebook.add(self.customer_tab, text="👤 Customers")
        self.notebook.add(self.product_tab, text="📦 Products")
        self.notebook.add(self.billing_tab, text="🧾 Billing")
        self.notebook.add(self.dashboard_tab, text="📊 Dashboard")
        
        # Build each tab
        self.build_customer_tab()
        self.build_product_tab()
        self.build_billing_tab()
        self.build_dashboard_tab()
        
        # Refresh dashboard initially and on tab change
        self.notebook.bind("<<NotebookTabChanged>>", lambda e: self.refresh_dashboard())


        # Only show User Management tab if admin
        if self.role == "admin":
            self.notebook.add(self.user_tab, text="👥 Users")
            self.build_user_tab()

    def build_header(self, parent, title="Customer Management System"):
        """Adds a top header bar with live clock on all tabs."""
        if not hasattr(self, "date_labels"):
            self.date_labels = []  # store all time labels

        header_frame = tk.Frame(parent, bg="#002B5B", height=60)
        header_frame.pack(fill="x", side="top")

        tk.Label(
            header_frame,
            text=title,
            bg="#002B5B",
            fg="white",
            font=("Segoe UI", 20, "bold")
        ).pack(side="left", padx=20, pady=10)

        date_label = tk.Label(
            header_frame,
            text="",
            bg="#002B5B",
            fg="white",
            font=("Segoe UI", 11)
        )
        date_label.pack(side="left", padx=40)

        # store label reference
        self.date_labels.append(date_label)

        logout_btn = tk.Button(
            header_frame,
            text="Logout",
            bg="#FFD700",
            fg="black",
            font=("Segoe UI", 11, "bold"),
            width=10,
            cursor="hand2",
            command=self.logout
        )
        logout_btn.pack(side="right", padx=20, pady=10)

        # start updating clock if not already running
        if len(self.date_labels) == 1:
            self.update_clock()


    def update_clock(self):
        """Updates all header clocks every 60 seconds."""
        
        # ---- SAFETY: stop if window is already closed ----
        if not self.winfo_exists():
            return
    
        now = datetime.datetime.now().strftime("%d-%m-%Y  %I:%M %p")
        text = f"Welcome, {self.current_user} ({self.role})   |   {now}"
    
        for lbl in getattr(self, "date_labels", []):
            try:
                lbl.config(text=text)
            except:
                pass  # label destroyed, ignore
    
        # ---- Schedule next update safely ----
        try:
            self.clock_job = self.after(1000, self.update_clock)
        except:
            pass




    # ---------------- CUSTOMER TAB ----------------

    
    # ... rest of your customer UI ...

    
    def build_customer_tab(self):
        self.build_header(self.customer_tab, title="Customer Management System - Customers")

        card = tk.Frame(self.customer_tab, bg="white", bd=2, relief="groove")
        card.pack(pady=20, padx=20, fill="x")

        f = ("Segoe UI", 12)
        # Vars
        self.c_id = tk.StringVar(value=generate_customer_id())
        self.c_name = tk.StringVar()
        self.c_age = tk.StringVar()
        self.c_email = tk.StringVar()
        self.c_phone = tk.StringVar()

        # Form
        row = 0
        tk.Label(card, text="Customer ID", bg="white", font=f).grid(row=row, column=0, padx=10, pady=8, sticky="w")
        tb.Entry(card, textvariable=self.c_id, width=28,font=f).grid(row=row, column=1, padx=10, pady=10, sticky="w")
        row += 1
        tk.Label(card, text="Name", bg="white", font=f).grid(row=row, column=0, padx=10, pady=8, sticky="w")
        tk.Entry(card, textvariable=self.c_name, font=f, width=28).grid(row=row, column=1, padx=10, pady=8)
        row += 1
        tk.Label(card, text="Age", bg="white", font=f).grid(row=row, column=0, padx=10, pady=8, sticky="w")
        tk.Entry(card, textvariable=self.c_age, font=f, width=28).grid(row=row, column=1, padx=10, pady=8)
        row += 1
        tk.Label(card, text="Email", bg="white", font=f).grid(row=row, column=0, padx=10, pady=8, sticky="w")
        tk.Entry(card, textvariable=self.c_email, font=f, width=28).grid(row=row, column=1, padx=10, pady=8)
        row += 1
        tk.Label(card, text="Phone", bg="white", font=f).grid(row=row, column=0, padx=10, pady=8, sticky="w")
        tk.Entry(card, textvariable=self.c_phone, font=f, width=28).grid(row=row, column=1, padx=10, pady=8)

        # Buttons
        btns = tk.Frame(card, bg="white")
        btns.grid(row=0, column=2, rowspan=5, padx=20, pady=5, sticky="ns")
        tk.Button(btns, text="Add Customer", width=18, bg="#0078D7", fg="white", font=f,
                  command=self.customer_add).pack(pady=6)
        tk.Button(btns, text="Modify Customer", width=18, bg="#28a745", fg="white", font=f,
                  command=self.customer_update).pack(pady=6)
        tk.Button(btns, text="Delete Customer", width=18, bg="#dc3545", fg="white", font=f,
                  command=self.customer_delete).pack(pady=6)
        tk.Button(btns, text="Search Customer", width=18, bg="#ffc107", fg="black", font=f,
                  command=self.customer_search).pack(pady=6)
        tk.Button(btns, text="Show All Customers", width=18, bg="#17a2b8", fg="white", font=f,
                  command=self.show_all_customers).pack(pady=6)


    def customer_add(self):
        cid = generate_customer_id()
        name = self.c_name.get().strip()
        if not cid:
            return warn("Customer ID is required.")
        name = self.c_name.get().strip()
        age = safe_int(self.c_age.get().strip(), None)
        email = self.c_email.get().strip()
        phone = self.c_phone.get().strip()
        
        if not phone.isdigit() or len(phone) != 10:
            mbox.showerror("Invalid Phone", "Phone number must contain exactly 10 digits.")
            return
        if email and '@' not in email:
            mbox.showerror("Invalid Email", "Email must contain '@' symbol or be left blank.")
            return
        if age is None:
            return warn("Age must be an integer.")
        try:
            CustomerDAL.add(cid, name, age, email, phone)
            info("Customer added.")
            # Generate new ID for the next entry
            self.c_id.set(generate_customer_id())
            
            self.c_name.set("")
            self.c_age.set("")
            self.c_email.set("")
            self.c_phone.set("")
        except Exception as e:
            error(f"Could not add customer.\n{e}")
        # 🔹 Clear input fields after successful insertion


    def customer_update(self):
        cid = self.c_id.get().strip()
        if not cid:
            return warn("Enter Customer ID to modify.")
        name = self.c_name.get().strip()
        age = safe_int(self.c_age.get().strip(), None)
        email = self.c_email.get().strip()
        phone = self.c_phone.get().strip()
        if not phone.isdigit() or len(phone) != 10:
            mbox.showerror("Invalid Phone", "Phone number must contain exactly 10 digits.")
            return
        if age is None:
            return warn("Age must be an integer.")
        try:
            CustomerDAL.update(cid, name, age, email, phone)
            info("Customer updated.")
        except Exception as e:
            error(f"Could not update customer.\n{e}")

    def customer_delete(self):
        cid = self.c_id.get().strip()
        if not cid:
            return warn("Enter Customer ID to delete.")
        if mbox.askyesno("Confirm", f"Delete customer '{cid}'?"):
            try:
                CustomerDAL.delete(cid)
                info("Customer deleted.")
            except Exception as e:
                error(f"Could not delete customer.\n{e}")

    def customer_search(self):
        cid = self.c_id.get().strip()
        if not cid:
            return warn("Enter Customer ID to search.")
        try:
            row = CustomerDAL.get(cid)
            if not row:
                warn("Customer not found.")
            else:
                self.c_id.set(row[0]); self.c_name.set(row[1]); self.c_age.set(str(row[2] or "")); \
                self.c_email.set(row[3] or ""); self.c_phone.set(row[4] or "")
        except Exception as e:
            error(f"Search failed.\n{e}")

    # ---------------- PRODUCT TAB ----------------
    def build_product_tab(self):
        self.build_header(self.product_tab, title="Customer Management System - Products")
        card = tk.Frame(self.product_tab, bg="white", bd=2, relief="groove")
        card.pack(pady=20, padx=20, fill="x")

        f = ("Segoe UI", 12)
        self.p_id = tk.StringVar(value=generate_product_id())
        self.p_name = tk.StringVar()
        self.p_purchase_price = tk.StringVar()
        self.p_selling_price = tk.StringVar()
        self.p_stock = tk.StringVar()

        row = 0
        tk.Label(card, text="Product ID", bg="white", font=f).grid(row=row, column=0, padx=10, pady=8, sticky="w")
        tk.Entry(card, textvariable=self.p_id, font=f, width=28).grid(row=row, column=1, padx=10, pady=8)
        row += 1
        tk.Label(card, text="Product Name", bg="white", font=f).grid(row=row, column=0, padx=10, pady=8, sticky="w")
        tk.Entry(card, textvariable=self.p_name, font=f, width=28).grid(row=row, column=1, padx=10, pady=8)
        row += 1
        tk.Label(card, text="Purchase Price", bg="white", font=f).grid(row=row, column=0, padx=10, pady=8, sticky="w")
        tk.Entry(card, textvariable=self.p_purchase_price, font=f, width=28).grid(row=row, column=1, padx=10, pady=8)
        row += 1
        tk.Label(card, text="Selling Price", bg="white", font=f).grid(row=row, column=0, padx=10, pady=8, sticky="w")
        tk.Entry(card, textvariable=self.p_selling_price, font=f, width=28).grid(row=row, column=1, padx=10, pady=8)
        row += 1
        tk.Label(card, text="Stock Quantity", bg="white", font=f).grid(row=row, column=0, padx=10, pady=8, sticky="w")
        tk.Entry(card, textvariable=self.p_stock, font=f, width=28).grid(row=row, column=1, padx=10, pady=8)

        btns = tk.Frame(card, bg="white")
        btns.grid(row=0, column=2, rowspan=5, padx=20, pady=5, sticky="ns")
        tk.Button(btns, text="Add Product", width=18, bg="#0078D7", fg="white", font=f,
                  command=self.product_add).pack(pady=6)
        tk.Button(btns, text="Modify Product", width=18, bg="#28a745", fg="white", font=f,
                  command=self.product_update).pack(pady=6)
        tk.Button(btns, text="Delete Product", width=18, bg="#dc3545", fg="white", font=f,
                  command=self.product_delete).pack(pady=6)
        tk.Button(btns, text="Search Product", width=18, bg="#ffc107", fg="black", font=f,
                  command=self.product_search).pack(pady=6)
        tk.Button(btns, text="Show All Products", width=18, bg="#17a2b8", fg="white", font=f,
                  command=self.show_all_products).pack(pady=6)

        # ===== Low Stock Table Section =====
        low_frame = tk.Frame(self.product_tab, bg="white", bd=2, relief="groove")
        low_frame.pack(pady=20, padx=20, fill="both", expand=True)

        tk.Label(low_frame, text="⚠️ Low Stock Products (Below 25%)",
                 font=("Segoe UI", 14, "bold"), bg="white", fg="#d9534f").pack(anchor="w", padx=15, pady=10)

        cols = ("Product ID", "Name", "Purchase Price", "Selling Price", "Stock")
        self.low_stock_tree = ttk.Treeview(low_frame, columns=cols, show="headings", height=8)
        for c in cols:
            self.low_stock_tree.heading(c, text=c)
            self.low_stock_tree.column(c, width=150, anchor="center")
        self.low_stock_tree.pack(side="left", fill="both", expand=True, padx=(10,0), pady=10)

        sb = ttk.Scrollbar(low_frame, orient="vertical", command=self.low_stock_tree.yview)
        self.low_stock_tree.configure(yscroll=sb.set)
        sb.pack(side="left", fill="y", pady=10)

        # Refresh button

        # Load low stock data initially
        self.load_low_stock_products()




    def load_low_stock_products(self):
        """Fetch and display products with stock ≤ 25"""
        for i in self.low_stock_tree.get_children():
            self.low_stock_tree.delete(i)
        try:
            with get_con() as con:
                cur = con.cursor()
                cur.execute("""
                            SELECT product_id, name, purchase_price, selling_price, stock
                            FROM Products
                            WHERE stock <= (initial_stock * 0.25)
                            ORDER BY stock ASC
                            """)

                rows = cur.fetchall()
                if not rows:
                    self.low_stock_tree.insert("", "end", values=("No low stock products", "-", "-", "-", "-"))
                else:
                    for r in rows:
                        self.low_stock_tree.insert("", "end", values=r)
        except Exception as e:
            error(f"Failed to load low stock products.\n{e}")



    def product_add(self):
        pid = generate_product_id()
        name = self.p_name.get().strip()
        purchase_price = safe_float(self.p_purchase_price.get().strip(), None)
        selling_price = safe_float(self.p_selling_price.get().strip(), None)
        stock = safe_int(self.p_stock.get().strip(), None)
        initial_stock = stock


        if not name:
            return warn("Product name is required.")
        if purchase_price is None or selling_price is None or stock is None:
            return warn("Please enter valid numeric values.")
        if stock < 0:
            return warn("Stock cannot be negative.")

        try:
            ProductDAL.add(pid, name, purchase_price, selling_price, stock, initial_stock)
            info("Product added successfully.")
            self.load_low_stock_products()
            self.p_id.set(generate_product_id())
            self.p_name.set("")
            self.p_purchase_price.set("")
            self.p_selling_price.set("")
            self.p_stock.set("")
        except Exception as e:
            error(f"Could not add product.\n{e}")


    def product_update(self):
        pid = self.p_id.get().strip()
        if not pid:
            return warn("Enter Product ID to modify.")
        name = self.p_name.get().strip()
        purchase_price = safe_float(self.p_purchase_price.get().strip(), None)
        selling_price = safe_float(self.p_selling_price.get().strip(), None)
        stock = safe_int(self.p_stock.get().strip(), None)

        if purchase_price is None or selling_price is None or stock is None:
            return warn("Please enter valid numeric values.")
        if stock < 0:
            return warn("Stock cannot be negative.")

        try:
            ProductDAL.update(pid, name, purchase_price, selling_price, stock)
            info("Product updated successfully.")
            self.load_low_stock_products()


        except Exception as e:
            error(f"Could not update product.\n{e}")


    def product_delete(self):
        pid = self.p_id.get().strip()
        if not pid:
            return warn("Enter Product ID to delete.")
        if mbox.askyesno("Confirm", f"Delete product '{pid}'?"):
            try:
                ProductDAL.delete(pid)
                info("Product deleted.")
            except Exception as e:
                error(f"Could not delete product.\n{e}")

    def product_search(self):
        pid = self.p_id.get().strip()
        if not pid:
            return warn("Enter Product ID to search.")
        try:
            row = ProductDAL.get(pid)
            if not row:
                warn("Product not found.")
            else:
                self.p_id.set(row[0]); self.p_name.set(row[1]); self.p_price.set(str(row[2] if row[2] is not None else ""))
        except Exception as e:
            error(f"Search failed.\n{e}")

    # ---------------- BILLING TAB ----------------
    def build_billing_tab(self):
        outer = tk.Frame(self.billing_tab, bg="white")
        outer.pack(fill="both", expand=True, padx=20, pady=20)

        f = ("Segoe UI", 12)

        # Top: Customer info
        top = tk.Frame(outer, bg="white", bd=2, relief="groove")
        top.pack(fill="x", pady=8)
        self.bill_customer_id = tk.StringVar()
        self.bill_customer_name = tk.StringVar()
        self.bill_customer_email = tk.StringVar()

        tk.Label(top, text="Customer ID", bg="white", font=f).grid(row=0, column=0, padx=10, pady=8, sticky="w")
        tk.Entry(top, textvariable=self.bill_customer_id, font=f, width=20).grid(row=0, column=1, padx=10, pady=8)
        tk.Button(top, text="Fetch Customer", font=f, bg="#ffc107", command=self.fetch_bill_customer).grid(row=0, column=2, padx=10, pady=8)

        tk.Label(top, text="Name", bg="white", font=f).grid(row=1, column=0, padx=10, pady=8, sticky="w")
        tk.Entry(top, textvariable=self.bill_customer_name, font=f, width=30, state="readonly").grid(row=1, column=1, padx=10, pady=8, sticky="w")

        tk.Label(top, text="Email", bg="white", font=f).grid(row=1, column=2, padx=10, pady=8, sticky="w")
        tk.Entry(top, textvariable=self.bill_customer_email, font=f, width=30, state="readonly").grid(row=1, column=3, padx=10, pady=8, sticky="w")

        # Middle: Product add
        mid = tk.Frame(outer, bg="white", bd=2, relief="groove")
        mid.pack(fill="x", pady=8)
        self.bill_product_id = tk.StringVar()
        self.bill_product_name = tk.StringVar()
        self.bill_product_price = tk.StringVar()
        self.bill_product_qty = tk.StringVar(value="1")

        tk.Label(mid, text="Product ID", bg="white", font=f).grid(row=0, column=0, padx=10, pady=8, sticky="w")
        tk.Entry(mid, textvariable=self.bill_product_id, font=f, width=18).grid(row=0, column=1, padx=10, pady=8)
        tk.Button(mid, text="Fetch Product", font=f, bg="#ffc107", command=self.fetch_bill_product).grid(row=0, column=2, padx=10, pady=8)

        tk.Label(mid, text="Name", bg="white", font=f).grid(row=1, column=0, padx=10, pady=8, sticky="w")
        tk.Entry(mid, textvariable=self.bill_product_name, font=f, width=28, state="readonly").grid(row=1, column=1, padx=10, pady=8, sticky="w")

        tk.Label(mid, text="Price", bg="white", font=f).grid(row=1, column=2, padx=10, pady=8, sticky="w")
        tk.Entry(mid, textvariable=self.bill_product_price, font=f, width=18, state="readonly").grid(row=1, column=3, padx=10, pady=8, sticky="w")

        tk.Label(mid, text="Quantity", bg="white", font=f).grid(row=1, column=4, padx=10, pady=8, sticky="w")
        tk.Entry(mid, textvariable=self.bill_product_qty, font=f, width=8).grid(row=1, column=5, padx=10, pady=8, sticky="w")

        tk.Button(mid, text="Add Product to Bill", font=f, bg="#28a745", fg="white", command=self.add_product_to_bill).grid(row=0, column=4, padx=10, pady=8)
        tk.Button(mid, text="Delete Selected", font=f, bg="#dc3545", fg="white", command=self.delete_selected_bill_item).grid(row=0, column=5, padx=10, pady=8)

        # Bottom: Bill items table + actions
        bottom = tk.Frame(outer, bg="white", bd=2, relief="groove")
        bottom.pack(fill="both", expand=True, pady=8)

        cols = ("product_id", "name", "price", "qty", "line_total")
        self.bill_tree = ttk.Treeview(bottom, columns=cols, show="headings", height=12)
        for c in cols:
            self.bill_tree.heading(c, text=c.replace("_", " ").title())
            self.bill_tree.column(c, width=120, anchor="center")
        self.bill_tree.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=10)

        sb = ttk.Scrollbar(bottom, orient="vertical", command=self.bill_tree.yview)
        self.bill_tree.configure(yscroll=sb.set)
        sb.pack(side="left", fill="y")

        right = tk.Frame(bottom, bg="white")
        right.pack(side="left", fill="y", padx=15)

        self.bill_total_var = tk.StringVar(value="0.00")
        tk.Label(right, text="Total:", bg="white", font=("Segoe UI", 14, "bold")).pack(pady=(30,5))
        tk.Label(right, textvariable=self.bill_total_var, bg="white", font=("Segoe UI", 16)).pack(pady=(0,30))

        tk.Button(right, text="Generate Bill (PDF + Email)", font=f, bg="#0078D7", fg="white", width=26,
                  command=self.generate_bill).pack(pady=8)
        tk.Button(right, text="Clear Current Bill", font=f, bg="#6c757d", fg="white", width=26,
                  command=self.clear_bill).pack(pady=8)

        # In-memory bill data
        self.current_bill = {
            "customer_id": "",
            "products": []  # list of dict: {product_id, name, price, quantity}
        }

    def fetch_bill_customer(self):
        cid = self.bill_customer_id.get().strip()
        if not cid:
            return warn("Enter a Customer ID.")
        try:
            row = CustomerDAL.get(cid)
            if not row:
                return warn("Customer not found.")
            self.bill_customer_name.set(row[1] or "")
            self.bill_customer_email.set(row[3] or "")
            self.current_bill["customer_id"] = cid
        except Exception as e:
            error(f"Failed to fetch customer.\n{e}")


    def fetch_bill_product(self):
        pid = self.bill_product_id.get().strip()
        if not pid:
            return warn("Enter a Product ID.")
        try:
            row = ProductDAL.get(pid)
            if not row:
                return warn("Product not found.")

            # row = (product_id, name, purchase_price, selling_price, stock)
            self.bill_product_name.set(row[1] or "")
            self.bill_product_price.set(str(row[3] if row[3] is not None else "0"))

            # Optional: check stock before adding
            if row[4] is not None and row[4] <= 0:
                warn(f"⚠️ '{row[1]}' is out of stock!")
        except Exception as e:
            error(f"Failed to fetch product.\n{e}")


    def add_product_to_bill(self):
        pid = self.bill_product_id.get().strip()
        name = self.bill_product_name.get().strip()
        price = safe_float(self.bill_product_price.get().strip(), None)
        qty = safe_int(self.bill_product_qty.get().strip(), None)
        if not pid or not name:
            return warn("Fetch a product first.")
        if price is None or qty is None or qty <= 0:
            return warn("Invalid price/quantity.")

        # Add to in-memory bill
        self.current_bill["products"].append({
            "product_id": pid, "name": name, "price": price, "quantity": qty
        })
        # Add to table
        line_total = price * qty
        self.bill_tree.insert("", "end", values=(pid, name, f"{price:.2f}", qty, f"{line_total:.2f}"))
        self.update_bill_total()

        # reset inputs for next item
        self.bill_product_id.set(""); self.bill_product_name.set(""); self.bill_product_price.set(""); self.bill_product_qty.set("1")

    def delete_selected_bill_item(self):
        sel = self.bill_tree.selection()
        if not sel:
            return warn("Select a row to delete.")
        # Remove from tree & in-memory (match by product_id+line_total first occurrence)
        for iid in sel:
            vals = self.bill_tree.item(iid, "values")
            pid, _, price, qty, _ = vals
            price = safe_float(price, 0.0)
            qty = safe_int(qty, 0)
            # remove first matching item
            for i, it in enumerate(self.current_bill["products"]):
                if it["product_id"] == pid and abs(it["price"]-price) < 1e-9 and it["quantity"] == qty:
                    self.current_bill["products"].pop(i)
                    break
            self.bill_tree.delete(iid)
        self.update_bill_total()

    def update_bill_total(self):
        total = 0.0
        for it in self.current_bill["products"]:
            total += (it["price"] * it["quantity"])
        self.bill_total_var.set(f"{total:.2f}")

    def clear_bill(self):
        self.current_bill = {"customer_id": "", "products": []}
        for iid in self.bill_tree.get_children():
            self.bill_tree.delete(iid)
        self.bill_customer_id.set(""); self.bill_customer_name.set(""); self.bill_customer_email.set("")
        self.bill_total_var.set("0.00")

    def generate_bill(self):
        if not self.current_bill["products"]:
            return warn("No products in the bill.")
        cust_id = self.bill_customer_id.get().strip()
        if not cust_id:
            return warn("Fetch a customer first.")
        cust_name = self.bill_customer_name.get().strip()
        cust_email = self.bill_customer_email.get().strip()

        now = datetime.datetime.now()
        bill_no = f"BILL-{now.strftime('%Y%m%d-%H%M%S')}"
        pdf_path = os.path.join(BILLS_DIR, f"{bill_no}.pdf")

        # Create PDF
        try:
            self._create_bill_pdf(pdf_path, bill_no, cust_id, cust_name, cust_email, self.current_bill["products"])
        except Exception as e:
            return error(f"Failed to create PDF.\n{e}")

        # Try sending email (optional)
        email_sent = False
        if SENDER_EMAIL and SENDER_PASSWORD and cust_email:
            try:
                self._send_email_with_attachment(
                    to_email=cust_email,
                    subject=f"Your Bill {bill_no}",
                    body=f"Hello {cust_name or cust_id},\n\nPlease find attached your bill ({bill_no}).\n\nThanks!",
                    filepath=pdf_path,
                )
                email_sent = True
            except Exception as e:
                warn(f"Bill saved to PDF, but email could not be sent.\n{e}")

        msg = f"Bill generated:\n{pdf_path}"
        if email_sent:
            msg += "\n\nEmail sent to: " + cust_email
        else:
            msg += "\n\n(Email not sent. Configure SMTP SETTINGS in code to enable emailing.)"
        info(msg)

    def _create_bill_pdf(self, path, bill_no, cust_id, cust_name, cust_email, items):
        c = canvas.Canvas(path, pagesize=A4)
        width, height = A4
        x_margin, y_margin = 40, 40
        y = height - y_margin

        # Header
        c.setFont("Helvetica-Bold", 16)
        c.drawString(x_margin, y, "INVOICE")
        c.setFont("Helvetica", 10)
        c.drawString(x_margin, y-18, f"Bill No: {bill_no}")
        c.drawString(x_margin, y-32, f"Date: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        y -= 60

        # Customer
        c.setFont("Helvetica-Bold", 12)
        c.drawString(x_margin, y, "Bill To:")
        c.setFont("Helvetica", 10)
        c.drawString(x_margin, y-16, f"Customer ID: {cust_id}")
        c.drawString(x_margin, y-30, f"Name: {cust_name or '-'}")
        c.drawString(x_margin, y-44, f"Email: {cust_email or '-'}")
        y -= 80

        # Table header
        c.setFont("Helvetica-Bold", 11)
        c.drawString(x_margin, y, "Product ID")
        c.drawString(x_margin+140, y, "Name")
        c.drawString(x_margin+350, y, "Price")
        c.drawString(x_margin+420, y, "Qty")
        c.drawString(x_margin+470, y, "Line Total")
        y -= 14
        c.line(x_margin, y, width - x_margin, y)
        y -= 10
        c.setFont("Helvetica", 10)

        total = 0.0
        for it in items:
            line_total = it["price"] * it["quantity"]
            total += line_total
            c.drawString(x_margin, y, str(it["product_id"]))
            c.drawString(x_margin+140, y, str(it["name"]))
            c.drawRightString(x_margin+400, y, f"{it['price']:.2f}")
            c.drawRightString(x_margin+450, y, str(it["quantity"]))
            c.drawRightString(width - x_margin, y, f"{line_total:.2f}")
            y -= 16
            if y < 80:
                c.showPage()
                y = height - y_margin

        c.line(x_margin, y, width - x_margin, y)
        y -= 24
        c.setFont("Helvetica-Bold", 12)
        c.drawRightString(width - x_margin, y, f"Total: {total:.2f}")

        c.setFont("Helvetica", 9)
        c.drawString(x_margin, 40, "Generated by Customer Management System")
        c.save()

        # --- Save bill to database ---
        try:
            with get_con() as con:
                cur = con.cursor()

            # Insert into Bills
                cur.execute(
                    "INSERT INTO Bills (bill_id, customer_id, bill_date, total) VALUES (%s,%s,NOW(),%s)",
                    (bill_no, cust_id, float(self.bill_total_var.get()))
                    )

                # Insert each Bill Item
                for it in self.current_bill["products"]:
                    line_total = it["price"] * it["quantity"]
                    cur.execute(
                        "INSERT INTO BillItems (bill_id, product_id, quantity, price, line_total) VALUES (%s,%s,%s,%s,%s)",
                        (bill_no, it["product_id"], it["quantity"], it["price"], line_total)
                        )
                    # Decrease stock in Products
                    cur.execute(
                        "UPDATE Products SET stock = GREATEST(stock - %s, 0) WHERE product_id = %s",
                        (it["quantity"], it["product_id"])
                    )
                    self.load_low_stock_products()

 
                con.commit()  # commit once at the end

        except Exception as e:
            warn(f"Bill saved to PDF, but could not save in DB.\n{e}")



    def _send_email_with_attachment(self, to_email, subject, body, filepath):
        msg = EmailMessage()

        # --- Headers ---
        msg["From"] = f"Customer Management System <{SENDER_EMAIL}>"
        msg["To"] = to_email
        msg["Reply-To"] = SENDER_EMAIL
        msg["Subject"] = subject
        msg["X-Priority"] = "3"
        msg["X-Mailer"] = "Python smtplib"

        # --- Plain text fallback (for old mail clients) ---
        msg.set_content(body)

        # --- HTML version ---
        msg.add_alternative(f"""
        <html>
          <body style="font-family: Arial, sans-serif; color:#333;">
            <h2 style="color:#0078D7;">Customer Management System</h2>
            <p>Dear Customer,</p>
            <p>
              Thank you for your purchase.<br>
              Please find attached your bill <b>{subject}</b>.
            </p>
            <p style="margin-top:20px;">
              Regards,<br>
              <b>Customer Management System</b>
            </p>
            <hr>
            <small style="color:#777;">This is an automated email. Please do not reply directly.</small>
          </body>
        </html>
        """, subtype="html")

        # --- Attachment ---
        with open(filepath, "rb") as f:
            data = f.read()
        filename = os.path.basename(filepath)
        msg.add_attachment(
            data, maintype="application", subtype="pdf", filename=filename
        )

        # --- Send ---
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(SMTP_SERVER, SMTP_PORT, context=context) as server:
            server.login(SENDER_EMAIL, SENDER_PASSWORD)
            server.send_message(msg)
    
    def build_dashboard_tab(self):
        if self.role == "staff":
            self.notebook.tab(self.dashboard_tab, state="hidden")  # hide dashboard
    
        # ===============================
        #  SCROLLABLE DASHBOARD WRAPPER
        # ===============================
        scroll = ScrollableFrame(self.dashboard_tab)
        scroll.pack(fill="both", expand=True, padx=1, pady=1)
    
        # The main container becomes scrollable
        wrap = scroll.scrollable_frame
        wrap.grid_columnconfigure((0,1,2,3), weight=1)
        # ===============================
        #  KPI CARDS
        # ===============================
        self.card_total_customers = self._metric_card(wrap, "👥 Total Customers", "0")
        self.card_total_products  = self._metric_card(wrap, "📦 Total Products", "0")
        self.card_total_bills     = self._metric_card(wrap, "🧾 Total Bills", "0")
        self.card_total_sales     = self._metric_card(wrap, "💰 Total Sales", "0.00")
        self.card_avg_bill        = self._metric_card(wrap, "📈 Avg Bill Value", "0.00")
        self.card_peak_day        = self._metric_card(wrap, "📅 Peak Sales Day", "-")
        self.card_total_profit    = self._metric_card(wrap, "💵 Total Profit", "0.00")
        self.card_profit_margin   = self._metric_card(wrap, "📊 Profit Margin", "0%")
        self.card_top_profit_prod = self._metric_card(wrap, "🏆 Most Profitable Product", "-")
    
        # KPI Grid Layout
        self.card_total_customers.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        self.card_total_products.grid(row=0, column=1, padx=10, pady=10, sticky="nsew")
        self.card_total_bills.grid(row=0, column=2, padx=10, pady=10, sticky="nsew")
        self.card_total_sales.grid(row=0, column=3, padx=10, pady=10, sticky="nsew")
    
        self.card_avg_bill.grid(row=1, column=0, padx=10, pady=10, sticky="nsew")
        self.card_peak_day.grid(row=1, column=1, padx=10, pady=10, sticky="nsew")
        self.card_total_profit.grid(row=1, column=2, padx=10, pady=10, sticky="nsew")
        self.card_profit_margin.grid(row=1, column=3, padx=10, pady=10, sticky="nsew")
    
        self.card_top_profit_prod.grid(row=2, column=0, padx=10, pady=10, sticky="nsew")
    
        # ===============================
        #  CHART SECTION
        # ===============================
        charts = tb.Frame(wrap, bootstyle="light")
        charts.grid(row=3, column=0, columnspan=4, sticky="nsew", pady=(20,0))
    
        # Individual chart frames
        self.sales_trend_frame = tb.Frame(charts, bootstyle="light")
        self.top_products_frame = tb.Frame(charts, bootstyle="light")
        self.top_customers_frame = tb.Frame(charts, bootstyle="light")
        self.recent_bills_frame = tb.Frame(charts, bootstyle="light")
        self.profit_trend_frame = tb.Frame(charts, bootstyle="light")
        self.top_profit_products_frame = tb.Frame(charts, bootstyle="light")
    
        # Chart Grid Layout
        self.sales_trend_frame.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        self.top_products_frame.grid(row=0, column=1, sticky="nsew", padx=10, pady=10)
        self.top_customers_frame.grid(row=1, column=0, sticky="nsew", padx=10, pady=10)
        self.recent_bills_frame.grid(row=1, column=1, sticky="nsew", padx=10, pady=10)
        self.profit_trend_frame.grid(row=2, column=0, sticky="nsew", padx=10, pady=10)
        self.top_profit_products_frame.grid(row=2, column=1, sticky="nsew", padx=10, pady=10)
    
        charts.grid_columnconfigure((0,1), weight=1)
        charts.grid_rowconfigure((0,1,2), weight=1)
    
        # ===============================
        #  REPORT BUTTON
        # ===============================
        btn_frame = tb.Frame(wrap)
        btn_frame.grid(row=4, column=0, columnspan=4, pady=20)
        tb.Button(btn_frame, text="📧 Generate Monthly Report", bootstyle="success",
                  command=self.send_monthly_report).pack()


    def _metric_card(self, parent, title, value):
        card = tb.Labelframe(parent, text=title, bootstyle="primary")
        label = tb.Label(card, text=value, font=("Segoe UI", 16, "bold"))
        label.pack(padx=20, pady=20)
        card.value_label = label
        return card

    def refresh_dashboard(self):
        try:
            with get_con() as con:
                cur = con.cursor()

                # KPI Data
                cur.execute("SELECT COUNT(*) FROM Customers")
                self.card_total_customers.value_label.config(text=str(cur.fetchone()[0]))

                cur.execute("SELECT COUNT(*) FROM Products")
                self.card_total_products.value_label.config(text=str(cur.fetchone()[0]))

                cur.execute("SELECT COUNT(*) FROM Bills")
                total_bills = cur.fetchone()[0]
                self.card_total_bills.value_label.config(text=str(total_bills))
                
                


                cur.execute("SELECT COALESCE(SUM(total),0) FROM Bills")
                total_sales = cur.fetchone()[0] or 0
                self.card_total_sales.value_label.config(text=f"{total_sales:.2f}")
                


                # --- TOTAL PROFIT ---
                cur.execute("""
                    SELECT COALESCE(SUM((bi.price - p.purchase_price) * bi.quantity),0)
                    FROM BillItems bi
                    JOIN Products p ON bi.product_id = p.product_id
                """)
                total_profit = cur.fetchone()[0] or 0
                self.card_total_profit.value_label.config(text=f"{total_profit:.2f}")
                
                # --- PROFIT MARGIN ----
                profit_margin = (total_profit / total_sales * 100) if total_sales > 0 else 0
                self.card_profit_margin.value_label.config(text=f"{profit_margin:.1f}%")
                
                # --- MOST PROFITABLE PRODUCT ---
                cur.execute("""
                    SELECT p.name, SUM((bi.price - p.purchase_price) * bi.quantity) AS profit
                    FROM BillItems bi
                    JOIN Products p ON p.product_id = bi.product_id
                    GROUP BY bi.product_id
                    ORDER BY profit DESC
                    LIMIT 1
                """)
                row = cur.fetchone()
                self.card_top_profit_prod.value_label.config(text=row[0] if row else "-")


                avg_bill = (total_sales / max(1, total_bills))
                self.card_avg_bill.value_label.config(text=f"{avg_bill:.2f}")

                cur.execute("SELECT DAYNAME(bill_date), SUM(total) FROM Bills GROUP BY DAYNAME(bill_date) ORDER BY SUM(total) DESC LIMIT 1")
                row = cur.fetchone()
                self.card_peak_day.value_label.config(text=row[0] if row else "-")

                # Charts & Tables
                self.draw_sales_trend(cur)
                self.draw_top_products(cur)
                self.draw_top_customers(cur)
                self.draw_recent_bills(cur)
                self.draw_profit_trend(cur)
                self.draw_top_profit_products(cur)



        except Exception as e:
            print("Dashboard refresh error:", e)



    def draw_sales_trend(self, cur):
        for w in self.sales_trend_frame.winfo_children():
            w.destroy()
        cur.execute("""
            SELECT MONTH(bill_date), YEAR(bill_date), SUM(total)
            FROM Bills
            GROUP BY YEAR(bill_date), MONTH(bill_date)
            ORDER BY YEAR(bill_date), MONTH(bill_date)
            LIMIT 12
        """)
        rows = cur.fetchall()

        if not rows:  # ✅ handle empty data
            lbl = tk.Label(self.sales_trend_frame, text="No sales data available", font=("Arial", 12))
            lbl.pack(expand=True)
            return

        months = [f"{calendar.month_abbr[r[0]]} {r[1]}" for r in rows]
        values = [r[2] for r in rows]

        fig, ax = plt.subplots(figsize=(7,3), dpi=100)
        ax.plot(months, values, marker="o", color="blue", linewidth=2)
        ax.set_title("Monthly Sales Trend", fontsize=12)
        ax.set_ylabel("Revenue", fontsize=10)
        ax.tick_params(axis="x", labelrotation=30, labelsize=9)
        ax.tick_params(axis="y", labelsize=9)
        fig.tight_layout()

        canvas = FigureCanvasTkAgg(fig, self.sales_trend_frame)
        canvas.get_tk_widget().pack(fill="both", expand=True, padx=10, pady=0)
        canvas.draw()
        plt.close(fig)

    def draw_profit_trend(self, cur):
        for w in self.profit_trend_frame.winfo_children():
            w.destroy()
    
        cur.execute("""
            SELECT MONTH(b.bill_date), YEAR(b.bill_date),
            SUM((bi.price - p.purchase_price) * bi.quantity) as profit
            FROM BillItems bi
            JOIN Bills b ON bi.bill_id=b.bill_id
            JOIN Products p ON p.product_id=bi.product_id
            GROUP BY YEAR(b.bill_date), MONTH(b.bill_date)
            ORDER BY YEAR(b.bill_date), MONTH(b.bill_date)
            LIMIT 12
        """)
    
        rows = cur.fetchall()
    
        if not rows:
            tk.Label(self.profit_trend_frame, text="No profit data", font=("Arial", 12)).pack()
            return
    
        months = [f"{calendar.month_abbr[r[0]]} {r[1]}" for r in rows]
        profits = [r[2] for r in rows]
    
        fig, ax = plt.subplots(figsize=(7,3), dpi=100)
        ax.plot(months, profits, marker="o", linewidth=2)
        ax.set_title("Monthly Profit Trend")
        ax.set_ylabel("Profit")
        ax.tick_params(axis="x", labelrotation=30)
        fig.tight_layout()
    
        canvas = FigureCanvasTkAgg(fig, self.profit_trend_frame)
        canvas.get_tk_widget().pack(fill="both", expand=True)
        plt.close(fig)

    def draw_top_profit_products(self, cur):
        for w in self.top_profit_products_frame.winfo_children():
            w.destroy()
    
        cur.execute("""
            SELECT p.name, SUM((bi.price - p.purchase_price) * bi.quantity) AS profit
            FROM BillItems bi
            JOIN Products p ON p.product_id=bi.product_id
            GROUP BY bi.product_id
            ORDER BY profit DESC
            LIMIT 5
        """)
        rows = cur.fetchall()
    
        if not rows:
            tk.Label(self.top_profit_products_frame, text="No profitable data", font=("Arial", 12)).pack()
            return
    
        labels = [r[0] for r in rows]
        profits = [r[1] for r in rows]
    
        fig, ax = plt.subplots(figsize=(7,3), dpi=100)
        ax.bar(labels, profits)
        ax.set_title("Top 5 Profitable Products")
        ax.tick_params(axis="x", labelrotation=15)
        fig.tight_layout()
    
        canvas = FigureCanvasTkAgg(fig, self.top_profit_products_frame)
        canvas.get_tk_widget().pack(fill="both", expand=True)
        plt.close(fig)



    def draw_top_products(self, cur):
        for w in self.top_products_frame.winfo_children():
            w.destroy()
        cur.execute("""
            SELECT p.name, SUM(bi.quantity*bi.price) as revenue
            FROM BillItems bi
            JOIN Products p ON p.product_id=bi.product_id
            GROUP BY bi.product_id
            ORDER BY revenue DESC
            LIMIT 5
        """)
        rows = cur.fetchall()

        if not rows:  # ✅ handle empty data
            lbl = tk.Label(self.top_products_frame, text="No product sales data available", font=("Arial", 12))
            lbl.pack(expand=True)
            return

        labels = [r[0] for r in rows]
        values = [r[1] for r in rows]

        fig, ax = plt.subplots(figsize=(7,3), dpi=100)
        ax.bar(labels, values, color="green")
        ax.set_title("Top 5 Products", fontsize=12)
        ax.set_ylabel("Revenue", fontsize=10)
        ax.tick_params(axis="x", labelrotation=0, labelsize=9)
        ax.tick_params(axis="y", labelsize=9)
        fig.tight_layout()

        canvas = FigureCanvasTkAgg(fig, self.top_products_frame)
        canvas.get_tk_widget().pack(fill="both", expand=True, padx=10, pady=0)
        canvas.draw()
        plt.close(fig)


    def draw_top_customers(self, cur):
        for w in self.top_customers_frame.winfo_children():
            w.destroy()
        cur.execute("""
            SELECT c.name, SUM(b.total) as spent
            FROM Bills b
            JOIN Customers c ON c.customer_id=b.customer_id
            GROUP BY b.customer_id
            ORDER BY spent DESC
            LIMIT 5
        """)
        rows = cur.fetchall()

        if not rows:  # ✅ handle empty data
            lbl = tk.Label(self.top_customers_frame, text="No customer data available", font=("Arial", 12))
            lbl.pack(expand=True)
            return

        labels = [r[0] for r in rows]
        values = [r[1] for r in rows]

        fig, ax = plt.subplots(figsize=(7,3), dpi=90)
        ax.barh(labels, values, color="orange")
        ax.set_title("Top Customers", fontsize=12)
        ax.set_xlabel("Revenue", fontsize=10)
        ax.tick_params(axis="x", labelsize=9)
        ax.tick_params(axis="y", labelsize=9)
        fig.tight_layout()

        canvas = FigureCanvasTkAgg(fig, self.top_customers_frame)
        canvas.get_tk_widget().pack(fill="both", expand=True, padx=10, pady=0)
        canvas.draw()
        plt.close(fig)


    def draw_recent_bills(self, cur):
        for w in self.recent_bills_frame.winfo_children():
            w.destroy()
        cols = ("Bill ID", "Customer", "Date", "Total")
        tree = ttk.Treeview(self.recent_bills_frame, columns=cols, show="headings", height=6)
        for c in cols:
            tree.heading(c, text=c)
        tree.pack(fill="both", expand=True)

        cur.execute("""
            SELECT b.bill_id, c.name, b.bill_date, b.total
            FROM Bills b
            JOIN Customers c ON b.customer_id=c.customer_id
            ORDER BY b.bill_date DESC
            LIMIT 5
        """)
        rows = cur.fetchall()

        if not rows:  # ✅ handle empty data
            tree.insert("", "end", values=("No bills", "-", "-", "-"))
            return

        for r in rows:
            tree.insert("", "end", values=(r[0], r[1], str(r[2]), f"{r[3]:.2f}"))

    def check_page_space(self, c, y, min_space=250):
        """Utility to check if there's enough space left on the page."""
        if y < min_space:
            c.showPage()
            width, height = A4
            x_margin, y_margin = 40, 40
            y = height - y_margin
            return y


    def send_monthly_report(self):
        try:
            reports_folder = "Reports"
            os.makedirs(reports_folder, exist_ok=True)
    
            filename = os.path.join(
                reports_folder,
                f"monthly_report_{datetime.datetime.now().strftime('%Y_%m_%d_%H%M%S')}.pdf"
            )
    
            c = canvas.Canvas(filename, pagesize=A4)
            width, height = A4
            x_margin, y_margin = 40, 40
            y = height - y_margin
    
            # ===== Header =====
            c.setFont("Helvetica-Bold", 20)
            c.drawCentredString(width/2, y, "Monthly Sales & Profit Report")
            y -= 30
            c.setFont("Helvetica", 12)
            c.drawCentredString(width/2, y, f"Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            y -= 40
    
            with get_con() as con:
                cur = con.cursor()
    
                # --- Daily Sales for Line Chart ---
                cur.execute("""
                    SELECT DAY(bill_date) AS day, SUM(total) AS total_sales
                    FROM Bills
                    WHERE MONTH(bill_date)=MONTH(CURDATE()) 
                    AND YEAR(bill_date)=YEAR(CURDATE())
                    GROUP BY DAY(bill_date)
                    ORDER BY DAY(bill_date)
                """)
                daily_data = cur.fetchall()
                days = [r[0] for r in daily_data]
                totals = [float(r[1]) for r in daily_data]
    
                # --- Daily Profit data ---
                cur.execute("""
                    SELECT DAY(b.bill_date),
                           SUM((bi.price - p.purchase_price) * bi.quantity) AS profit
                    FROM BillItems bi
                    JOIN Bills b ON bi.bill_id=b.bill_id
                    JOIN Products p ON p.product_id=bi.product_id
                    WHERE MONTH(b.bill_date)=MONTH(CURDATE())
                    AND YEAR(b.bill_date)=YEAR(CURDATE())
                    GROUP BY DAY(b.bill_date)
                    ORDER BY DAY(b.bill_date)
                """)
                profit_rows = cur.fetchall()
                profit_days = [r[0] for r in profit_rows]
                profit_totals = [float(r[1]) for r in profit_rows]
    
                # --- KPIs ---
                cur.execute("""
                    SELECT COUNT(*), COALESCE(SUM(total),0), AVG(total)
                    FROM Bills
                    WHERE MONTH(bill_date)=MONTH(CURDATE()) 
                    AND YEAR(bill_date)=YEAR(CURDATE())
                """)
                total_bills, total_sales, avg_bill = cur.fetchone()
    
                cur.execute("""
                    SELECT DAYNAME(bill_date), SUM(total)
                    FROM Bills
                    WHERE MONTH(bill_date)=MONTH(CURDATE()) 
                    AND YEAR(bill_date)=YEAR(CURDATE())
                    GROUP BY DAYNAME(bill_date)
                    ORDER BY SUM(total) DESC LIMIT 1
                """)
                peak = cur.fetchone()
                peak_day = peak[0] if peak else "-"
    
                # --- Top Products ---
                cur.execute("""
                    SELECT p.name, SUM(bi.quantity*bi.price) as revenue
                    FROM BillItems bi
                    JOIN Products p ON p.product_id=bi.product_id
                    GROUP BY bi.product_id
                    ORDER BY revenue DESC LIMIT 5
                """)
                product_data = cur.fetchall()
                products = [r[0] for r in product_data]
                revenues = [float(r[1]) for r in product_data]
    
                # --- Top Customers ---
                cur.execute("""
                    SELECT c.name, SUM(b.total) as spent
                    FROM Bills b
                    JOIN Customers c ON c.customer_id=b.customer_id
                    GROUP BY b.customer_id
                    ORDER BY spent DESC LIMIT 5
                """)
                customer_data = cur.fetchall()
                customers = [r[0] for r in customer_data]
                spending = [float(r[1]) for r in customer_data]
    
                # --- Top Profitable Products ---
                cur.execute("""
                    SELECT p.name,
                           SUM((bi.price - p.purchase_price) * bi.quantity) AS profit
                    FROM BillItems bi
                    JOIN Products p ON p.product_id=bi.product_id
                    GROUP BY bi.product_id
                    ORDER BY profit DESC
                    LIMIT 5
                """)
                profit_products = cur.fetchall()
                profit_prod_names = [r[0] for r in profit_products]
                profit_prod_values = [float(r[1]) for r in profit_products]
    
            # ====== Visualization Section ======
    
            # --- Line Chart: Daily Sales Trend ---
            if days and totals:
                if y < 300:
                    c.showPage()
                    y = height - y_margin
    
                plt.figure(figsize=(6,3))
                plt.plot(days, totals, marker='o', color="#ff9800")
                plt.title("Daily Sales Trend (Current Month)", fontsize=12)
                plt.xlabel("Day of Month")
                plt.ylabel("Sales (₹)")
                plt.grid(True, linestyle='--', alpha=0.6)
                plt.tight_layout()
    
                buf = io.BytesIO()
                plt.savefig(buf, format="png")
                buf.seek(0)
                c.drawImage(ImageReader(buf), 50, y-260, width=500, height=200)
                plt.close()
                buf.close()
                y -= 270
    
            # --- Line Chart: Profit Trend ---
            if profit_days and profit_totals:
    
                if y < 300:
                    c.showPage()
                    y = height - y_margin
    
                plt.figure(figsize=(6,3))
                plt.plot(profit_days, profit_totals, marker='o', color="green")
                plt.title("Daily Profit Trend (Current Month)", fontsize=12)
                plt.xlabel("Day of Month")
                plt.ylabel("Profit (₹)")
                plt.grid(True, linestyle='--', alpha=0.6)
                plt.tight_layout()
    
                buf = io.BytesIO()
                plt.savefig(buf, format="png")
                buf.seek(0)
                c.drawImage(ImageReader(buf), 50, y-260, width=500, height=200)
                plt.close()
                buf.close()
                y -= 270
    
            # --- Monthly Summary Text ---
            c.setFont("Helvetica-Bold", 14)
            c.drawString(x_margin, y, "📊 Monthly Summary")
            y -= 20
    
            c.setFont("Helvetica", 12)
            c.drawString(x_margin, y, f"Total Bills: {total_bills}")
            y -= 16
    
            c.drawString(x_margin, y, f"Total Sales: {total_sales:.2f}")
            y -= 16
    
            c.drawString(x_margin, y, f"Average Bill Value: {avg_bill:.2f}")
            y -= 16
    
            c.drawString(x_margin, y, f"Peak Sales Day: {peak_day}")
            y -= 30
    
            # --- Bar Chart: Top Products by Revenue ---
            if products and revenues:
                if y < 300:
                    c.showPage()
                    y = height - y_margin
    
                plt.figure(figsize=(5,3))
                plt.bar(products, revenues, color="#3f72af")
                plt.title("Top 5 Products by Revenue", fontsize=12)
                plt.xlabel("Product")
                plt.ylabel("Revenue (₹)")
                plt.tight_layout()
    
                buf = io.BytesIO()
                plt.savefig(buf, format="png")
                buf.seek(0)
                c.drawImage(ImageReader(buf), 20, y-260, width=520, height=200)
                plt.close()
                buf.close()
                y -= 270
    
            # --- Bar Chart: Top Profitable Products ---
            if profit_prod_names and profit_prod_values:
                if y < 300:
                    c.showPage()
                    y = height - y_margin
    
                plt.figure(figsize=(5,3))
                plt.bar(profit_prod_names, profit_prod_values, color="purple")
                plt.title("Top 5 Profitable Products", fontsize=12)
                plt.tight_layout()
    
                buf = io.BytesIO()
                plt.savefig(buf, format="png")
                buf.seek(0)
                c.drawImage(ImageReader(buf), 20, y-260, width=520, height=200)
                plt.close()
                buf.close()
                y -= 270
    
            # --- Pie Chart: Top Customers by Spending ---
            if customers and spending:
                if y < 350:
                    c.showPage()
                    y = height - y_margin
    
                plt.figure(figsize=(4,3.5))
                plt.pie(spending, labels=customers, autopct="%1.1f%%", startangle=140)
                plt.title("Top 5 Customers by Spending", fontsize=12)
                plt.tight_layout()
    
                buf = io.BytesIO()
                plt.savefig(buf, format="png")
                buf.seek(0)
                c.drawImage(ImageReader(buf), 60, y-320, width=480, height=320)
    
                plt.close()
                buf.close()
                y -= 340
    
            # ===== Footer =====
            c.setFont("Helvetica", 10)
            c.drawCentredString(width/2, 40, f"Generated on {datetime.datetime.now().strftime('%d %b %Y, %I:%M %p')}")
            c.setFont("Helvetica-Oblique", 9)
            c.drawCentredString(width/2, 25, "This is an auto-generated visual report from CMS")
    
            c.save()
            info(f"✅ Monthly Report Generated Successfully!\nSaved as: {filename}")
    
        except Exception as e:
            error(f"❌ Could not generate report.\n{e}")


            
    # ---------------- USER TAB ----------------
    def build_user_tab(self):
        self.build_header(self.user_tab, title="Customer Management System - Users")
        card = tk.Frame(self.user_tab, bg="white", bd=2, relief="groove")
        card.pack(pady=20, padx=20, fill="x")

        f = ("Segoe UI", 12)

        self.u_name = tk.StringVar()
        self.u_pass = tk.StringVar()
        self.u_role = tk.StringVar(value="staff")

        tk.Label(card, text="Username", bg="white", font=f).grid(row=0, column=0, padx=10, pady=8, sticky="w")
        tk.Entry(card, textvariable=self.u_name, font=f, width=28).grid(row=0, column=1, padx=10, pady=8)

        tk.Label(card, text="Password", bg="white", font=f).grid(row=1, column=0, padx=10, pady=8, sticky="w")
        tk.Entry(card, textvariable=self.u_pass, show="*", font=f, width=28).grid(row=1, column=1, padx=10, pady=8)

        tk.Label(card, text="Role", bg="white", font=f).grid(row=2, column=0, padx=10, pady=8, sticky="w")
        ttk.Combobox(card, textvariable=self.u_role, values=["admin", "staff"], font=f, width=25).grid(row=2, column=1, padx=10, pady=8)

        btns = tk.Frame(card, bg="white")
        btns.grid(row=0, column=2, rowspan=3, padx=20, pady=5, sticky="ns")

        tk.Button(btns, text="Add User", width=18, bg="#0078D7", fg="white", font=f,
                  command=self.user_add).pack(pady=6)
        tk.Button(btns, text="Delete User", width=18, bg="#dc3545", fg="white", font=f,
                  command=self.user_delete).pack(pady=6)
        tk.Button(btns, text="Show All Users", width=18, bg="#17a2b8", fg="white", font=f,
                  command=self.show_all_users).pack(pady=6)
        # Admin-only Reset Button
        if self.role == "admin":
            tb.Separator(self.user_tab, bootstyle="secondary").pack(fill="x", pady=10)
            tb.Button(
                self.user_tab,
                text="🧹 Reset Entire Database",
                bootstyle="danger",
                width=25,
                command=self.reset_database
            ).pack(pady=15)



    def user_add(self):
        uname = self.u_name.get().strip()
        pw = self.u_pass.get().strip()
        role = self.u_role.get().strip()

        if not uname or not pw:
            return warn("Username and password required.")

        try:
            UserDAL.add_user(uname, pw, role)
            info(f"User '{uname}' added as {role}.")
        except Exception as e:
            error(f"Could not add user.\n{e}")

    def user_delete(self):
        uname = self.u_name.get().strip()
        if not uname:
            return warn("Enter Username to delete.")
        if mbox.askyesno("Confirm", f"Delete user '{uname}'?"):
            try:
                with get_con() as con:
                    cur = con.cursor()
                    cur.execute("DELETE FROM Users WHERE username=%s", (uname,))
                info(f"User '{uname}' deleted.")
            except Exception as e:
                error(f"Could not delete user.\n{e}")

    def show_all_users(self):
        data = []
        headers = ["User ID", "Username", "Role"]
        try:
            with get_con() as con:
                cur = con.cursor()
                cur.execute("SELECT user_id, username, role FROM Users ORDER BY user_id")
                data = cur.fetchall()
        except Exception as e:
            return error(f"Failed to load users.\n{e}")
        self._show_table("All Users", headers, data)



    # ---------------- POP-UP TABLE VIEWS ----------------
    def show_all_customers(self):
        data = []
        headers = ["Customer ID", "Name", "Age", "Email", "Phone"]
        try:
            data = CustomerDAL.all()
        except Exception as e:
            return error(f"Failed to load customers.\n{e}")
        self._show_table("All Customers", headers, data)

    def show_all_products(self):
        data = []
        headers = ["Product ID", "Name", "Purchase Price", "Selling Price", "Stock", "Initial Stock"]
        try:
            data = ProductDAL.all()
        except Exception as e:
            return error(f"Failed to load products.\n{e}")
        self._show_table("All Products", headers, data)


    def _show_table(self, title, headers, rows):
        top = tk.Toplevel(self)
        top.title(title)
        top.geometry("800x500")

        tree = ttk.Treeview(top, columns=headers, show="headings")
        for h in headers:
            tree.heading(h, text=h)
            tree.column(h, width=150, anchor="center")
        tree.pack(side="left", fill="both", expand=True, padx=(10,0), pady=10)

        sb = ttk.Scrollbar(top, orient="vertical", command=tree.yview)
        tree.configure(yscroll=sb.set)
        sb.pack(side="left", fill="y", pady=10)

        for r in rows:
            tree.insert("", "end", values=r)

    # -------------- window close --------------
    def on_close(self):
        self.destroy()
        
    def reset_database(self):
        if self.role != "admin":
            return warn("Only admin can reset the database.")

        confirm = mbox.askyesno(
            "Confirm Reset",
            "⚠️ This will permanently delete all records from the database.\nAre you sure you want to continue?"
        )
        if not confirm:
            return

        try:
            with get_con() as con:
                cur = con.cursor()

                # Disable foreign key checks to allow truncation in any order
                cur.execute("SET FOREIGN_KEY_CHECKS = 0")

                # List of tables to clear
                tables = ["Customers", "Products", "Bills", "Users","BillItems"]

                for table in tables:
                    cur.execute(f"TRUNCATE TABLE {table}")

                # Re-enable foreign key checks
                cur.execute("SET FOREIGN_KEY_CHECKS = 1")

            info("✅ All data has been successfully deleted from the database!")

        except Exception as e:
            error(f"Database reset failed.\n\n{e}")
    def logout(self):
        confirm = mbox.askyesno("Logout", "Are you sure you want to logout?")
        if confirm:
            self.destroy()
            LoginWindow().mainloop()



if __name__ == "__main__":
    login = LoginWindow()
    login.mainloop()
