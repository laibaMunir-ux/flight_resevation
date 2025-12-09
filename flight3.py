import tkinter as tk
from tkinter import messagebox
from datetime import datetime
import pyodbc

# ---------------------------
# CONFIG - edit these if needed
# ---------------------------
DRIVER = "ODBC Driver 17 for SQL Server"
SERVER = "DESKTOP-7LAPG1D\SQLEXPRESS"
DATABASE = "FlightDB"
DATE_FORMAT = "%Y-%m-%d"

# simple color palette for the GUI
APP_BG = "#E8EFF7"
PANEL_BG = "#FFFFFF"
HEADER_BG = "#0F4C81"
PRIMARY_BTN = "#0F4C81"
SECONDARY_BTN = "#C70000"
TEXT_COLOR = "#102A43"
INPUT_BG = "#F9FBFD"


# ---------------------------
# DATABASE HELPERS
# ---------------------------
def connection_string(include_db=True):
    parts = [f"DRIVER={{{DRIVER}}}", f"SERVER={SERVER}", "Trusted_Connection=yes"]
    if include_db:
        parts.append(f"DATABASE={DATABASE}")
    return ";".join(parts)


def get_connection(include_db=True):
    # autocommit=True as requested
    return pyodbc.connect(connection_string(include_db), autocommit=True)


def ensure_database():
    try:
        conn = get_connection(include_db=False)
        cur = conn.cursor()
        cur.execute(f"IF DB_ID('{DATABASE}') IS NULL CREATE DATABASE {DATABASE}")
        cur.close()
        conn.close()
    except Exception as e:
        # if can't create DB, raise - caller will show error
        raise


def ensure_tables():
    conn = get_connection()
    cur = conn.cursor()

    # passengers
    cur.execute(
        """
        IF OBJECT_ID('dbo.passengers') IS NULL
        CREATE TABLE dbo.passengers (
            passenger_id INT IDENTITY(1,1) PRIMARY KEY,
            name NVARCHAR(200),
            email NVARCHAR(200),
            passport_number NVARCHAR(100) UNIQUE,
            phone NVARCHAR(50),
            travel_class NVARCHAR(50)
        )
        """
    )

    # flights
    cur.execute(
        """
        IF OBJECT_ID('dbo.flights') IS NULL
        CREATE TABLE dbo.flights (
            flight_id INT IDENTITY(1,1) PRIMARY KEY,
            flight_number NVARCHAR(100) UNIQUE,
            departure NVARCHAR(100),
            destination NVARCHAR(100),
            date NVARCHAR(20),
            time NVARCHAR(10),
            total_seats INT,
            available_seats INT
        )
        """
    )

    # reservations
    cur.execute(
        """
        IF OBJECT_ID('dbo.reservations') IS NULL
        CREATE TABLE dbo.reservations (
            reservation_id INT IDENTITY(1,1) PRIMARY KEY,
            passenger_id INT,
            flight_id INT,
            seat_number NVARCHAR(50),
            booking_date NVARCHAR(20),
            reservation_status NVARCHAR(50)
        )
        """
    )

    # payments
    cur.execute(
        """
        IF OBJECT_ID('dbo.payments') IS NULL
        CREATE TABLE dbo.payments (
            payment_id INT IDENTITY(1,1) PRIMARY KEY,
            reservation_id INT,
            amount DECIMAL(18,2),
            method NVARCHAR(50),
            status NVARCHAR(50),
            payment_date NVARCHAR(20)
        )
        """
    )

    # tickets
    cur.execute(
        """
        IF OBJECT_ID('dbo.tickets') IS NULL
        CREATE TABLE dbo.tickets (
            ticket_id INT IDENTITY(1,1) PRIMARY KEY,
            reservation_id INT,
            issue_date NVARCHAR(20),
            ticket_number NVARCHAR(100) UNIQUE
        )
        """
    )

    cur.close()
    conn.close()


# ---------------------------
# CRUD FUNCTIONS (Passenger)
# ---------------------------
def add_passenger(name, email, passport, phone, travel_class):
    if not (name and email and passport and phone and travel_class):
        raise ValueError("All passenger fields are required")
    try:
        con = get_connection()
        cur = con.cursor()
        # duplicate passport check
        cur.execute("SELECT COUNT(*) FROM dbo.passengers WHERE passport_number=?", (passport,))
        if cur.fetchone()[0] > 0:
            raise ValueError("Passenger with this passport already exists")
        cur.execute(
            "INSERT INTO dbo.passengers (name, email, passport_number, phone, travel_class) VALUES (?, ?, ?, ?, ?)",
            (name, email, passport, phone, travel_class),
        )
        cur.close()
        con.close()
    except Exception:
        raise


def update_passenger(pid, name, email, passport, phone, travel_class):
    if not (pid and name and email and passport and phone and travel_class):
        raise ValueError("All passenger fields are required")
    if not str(pid).isdigit():
        raise ValueError("Passenger ID must be numeric")
    con = get_connection()
    cur = con.cursor()
    # check existence
    cur.execute("SELECT COUNT(*) FROM dbo.passengers WHERE passenger_id=?", (pid,))
    if cur.fetchone()[0] == 0:
        cur.close()
        con.close()
        raise ValueError("Passenger ID does not exist")
    # duplicate passport (other than this ID)
    cur.execute("SELECT COUNT(*) FROM dbo.passengers WHERE passport_number=? AND passenger_id<>?", (passport, pid))
    if cur.fetchone()[0] > 0:
        cur.close()
        con.close()
        raise ValueError("Another passenger with this passport exists")
    cur.execute(
        "UPDATE dbo.passengers SET name=?, email=?, passport_number=?, phone=?, travel_class=? WHERE passenger_id=?",
        (name, email, passport, phone, travel_class, pid),
    )
    cur.close()
    con.close()


def delete_passenger(pid):
    if not str(pid).isdigit():
        raise ValueError("Passenger ID must be numeric")
    con = get_connection()
    cur = con.cursor()
    # delete related reservations/payments/tickets for cleanliness
    cur.execute("DELETE FROM dbo.payments WHERE reservation_id IN (SELECT reservation_id FROM dbo.reservations WHERE passenger_id=?)", (pid,))
    cur.execute("DELETE FROM dbo.tickets WHERE reservation_id IN (SELECT reservation_id FROM dbo.reservations WHERE passenger_id=?)", (pid,))
    # when deleting reservations, also increment seats
    cur.execute("SELECT flight_id FROM dbo.reservations WHERE passenger_id=?", (pid,))
    rows = cur.fetchall()
    for r in rows:
        if r and r[0] is not None:
            cur.execute("UPDATE dbo.flights SET available_seats = available_seats + 1 WHERE flight_id=?", (r[0],))
    cur.execute("DELETE FROM dbo.reservations WHERE passenger_id=?", (pid,))
    cur.execute("DELETE FROM dbo.passengers WHERE passenger_id=?", (pid,))
    cur.close()
    con.close()


def get_passengers():
    con = get_connection()
    cur = con.cursor()
    cur.execute("SELECT passenger_id, name, passport_number, phone, travel_class FROM dbo.passengers ORDER BY passenger_id")
    rows = cur.fetchall()
    cur.close()
    con.close()
    return rows


# ---------------------------
# CRUD FUNCTIONS (Flight)
# ---------------------------
def add_flight(flight_number, departure, destination, date, time, seats):
    if not (flight_number and departure and destination and date and time and seats):
        raise ValueError("All flight fields are required")
    if not str(seats).isdigit():
        raise ValueError("Seats must be numeric")
    seats_val = int(seats)
    if seats_val <= 0:
        raise ValueError("Seats must be > 0")
    con = get_connection()
    cur = con.cursor()
    # duplicate flight number check
    cur.execute("SELECT COUNT(*) FROM dbo.flights WHERE flight_number=?", (flight_number,))
    if cur.fetchone()[0] > 0:
        cur.close()
        con.close()
        raise ValueError("Flight with this number already exists")
    cur.execute(
        "INSERT INTO dbo.flights (flight_number, departure, destination, date, time, total_seats, available_seats) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (flight_number, departure, destination, date, time, seats_val, seats_val),
    )
    cur.close()
    con.close()


def update_flight(fid, flight_number, departure, destination, date, time, seats):
    if not (fid and flight_number and departure and destination and date and time and seats):
        raise ValueError("All flight fields are required")
    if not str(fid).isdigit():
        raise ValueError("Flight ID must be numeric")
    if not str(seats).isdigit():
        raise ValueError("Seats must be numeric")
    seats_val = int(seats)
    if seats_val <= 0:
        raise ValueError("Seats must be > 0")
    con = get_connection()
    cur = con.cursor()
    cur.execute("SELECT COUNT(*) FROM dbo.flights WHERE flight_id=?", (fid,))
    if cur.fetchone()[0] == 0:
        cur.close()
        con.close()
        raise ValueError("Flight ID does not exist")
    # update total seats and adjust available if needed (simple approach: set available = seats - booked)
    cur.execute("SELECT COUNT(*) FROM dbo.reservations WHERE flight_id=? AND reservation_status='Confirmed'", (fid,))
    booked = cur.fetchone()[0]
    if seats_val < booked:
        cur.close()
        con.close()
        raise ValueError("Total seats cannot be less than already booked seats")
    available = seats_val - booked
    cur.execute(
        "UPDATE dbo.flights SET flight_number=?, departure=?, destination=?, date=?, time=?, total_seats=?, available_seats=? WHERE flight_id=?",
        (flight_number, departure, destination, date, time, seats_val, available, fid),
    )
    cur.close()
    con.close()


def delete_flight(fid):
    if not str(fid).isdigit():
        raise ValueError("Flight ID must be numeric")
    con = get_connection()
    cur = con.cursor()
    # when deleting: delete reservations -> increment nothing since flight removed
    cur.execute("DELETE FROM dbo.payments WHERE reservation_id IN (SELECT reservation_id FROM dbo.reservations WHERE flight_id=?)", (fid,))
    cur.execute("DELETE FROM dbo.tickets WHERE reservation_id IN (SELECT reservation_id FROM dbo.reservations WHERE flight_id=?)", (fid,))
    cur.execute("DELETE FROM dbo.reservations WHERE flight_id=?", (fid,))
    cur.execute("DELETE FROM dbo.flights WHERE flight_id=?", (fid,))
    cur.close()
    con.close()


def get_flights(search=None):
    con = get_connection()
    cur = con.cursor()
    if search:
        like = f"%{search}%"
        cur.execute("SELECT flight_id, flight_number, departure, destination, date, time, total_seats, available_seats FROM dbo.flights WHERE flight_number LIKE ? OR departure LIKE ? OR destination LIKE ? ORDER BY flight_id", (like, like, like))
    else:
        cur.execute("SELECT flight_id, flight_number, departure, destination, date, time, total_seats, available_seats FROM dbo.flights ORDER BY flight_id")
    rows = cur.fetchall()
    cur.close()
    con.close()
    return rows


# ---------------------------
# CRUD FUNCTIONS (Reservation)
# ---------------------------
def make_reservation(passenger_id, flight_id, seat_number):
    if not (passenger_id and flight_id and seat_number):
        raise ValueError("All reservation fields are required")
    if not str(passenger_id).isdigit() or not str(flight_id).isdigit():
        raise ValueError("Passenger ID and Flight ID must be numeric")
    con = get_connection()
    cur = con.cursor()
    # existence checks
    cur.execute("SELECT COUNT(*) FROM dbo.passengers WHERE passenger_id=?", (passenger_id,))
    if cur.fetchone()[0] == 0:
        cur.close()
        con.close()
        raise ValueError("Passenger ID does not exist")
    cur.execute("SELECT COUNT(*) FROM dbo.flights WHERE flight_id=?", (flight_id,))
    if cur.fetchone()[0] == 0:
        cur.close()
        con.close()
        raise ValueError("Flight ID does not exist")
    # seat availability
    cur.execute("SELECT available_seats FROM dbo.flights WHERE flight_id=?", (flight_id,))
    seats_left = cur.fetchone()[0]
    if seats_left is None or seats_left <= 0:
        cur.close()
        con.close()
        raise ValueError("No seats available on this flight")
    # duplicate seat check
    cur.execute("SELECT COUNT(*) FROM dbo.reservations WHERE flight_id=? AND seat_number=?", (flight_id, seat_number))
    if cur.fetchone()[0] > 0:
        cur.close()
        con.close()
        raise ValueError("Seat already booked on this flight")
    # insert reservation and decrement seats
    cur.execute("INSERT INTO dbo.reservations (passenger_id, flight_id, seat_number, booking_date, reservation_status) VALUES (?, ?, ?, ?, ?)",
                (passenger_id, flight_id, seat_number, datetime.now().strftime(DATE_FORMAT), 'Confirmed'))
    cur.execute("UPDATE dbo.flights SET available_seats = available_seats - 1 WHERE flight_id=?", (flight_id,))
    cur.close()
    con.close()


def update_reservation(reservation_id, passenger_id, flight_id, seat_number):
    if not (reservation_id and passenger_id and flight_id and seat_number):
        raise ValueError("All reservation fields are required")
    if not (str(reservation_id).isdigit() and str(passenger_id).isdigit() and str(flight_id).isdigit()):
        raise ValueError("IDs must be numeric")
    con = get_connection()
    cur = con.cursor()
    cur.execute("SELECT reservation_id, flight_id, seat_number FROM dbo.reservations WHERE reservation_id=?", (reservation_id,))
    row = cur.fetchone()
    if not row:
        cur.close()
        con.close()
        raise ValueError("Reservation ID does not exist")
    old_flight = row[1]
    old_seat = row[2]
    # if flight changed, check seats and adjust available
    if int(flight_id) != int(old_flight):
        # check existence of new flight and seats
        cur.execute("SELECT available_seats FROM dbo.flights WHERE flight_id=?", (flight_id,))
        new_avail = cur.fetchone()
        if not new_avail or new_avail[0] <= 0:
            cur.close()
            con.close()
            raise ValueError("No seats available on the new flight")
        # ensure seat not already taken on new flight
        cur.execute("SELECT COUNT(*) FROM dbo.reservations WHERE flight_id=? AND seat_number=?", (flight_id, seat_number))
        if cur.fetchone()[0] > 0:
            cur.close()
            con.close()
            raise ValueError("Seat already booked on new flight")
        # move reservation: increment old flight seats, decrement new flight seats
        cur.execute("UPDATE dbo.flights SET available_seats = available_seats + 1 WHERE flight_id=?", (old_flight,))
        cur.execute("UPDATE dbo.flights SET available_seats = available_seats - 1 WHERE flight_id=?", (flight_id,))
    else:
        # same flight: if seat changed, ensure new seat not taken
        if seat_number != old_seat:
            cur.execute("SELECT COUNT(*) FROM dbo.reservations WHERE flight_id=? AND seat_number=?", (flight_id, seat_number))
            if cur.fetchone()[0] > 0:
                cur.close()
                con.close()
                raise ValueError("Seat already booked on this flight")
    # finally update reservation
    cur.execute("UPDATE dbo.reservations SET passenger_id=?, flight_id=?, seat_number=? WHERE reservation_id=?", (passenger_id, flight_id, seat_number, reservation_id))
    cur.close()
    con.close()


def cancel_reservation(reservation_id):
    if not str(reservation_id).isdigit():
        raise ValueError("Reservation ID must be numeric")
    con = get_connection()
    cur = con.cursor()
    cur.execute("SELECT flight_id FROM dbo.reservations WHERE reservation_id=?", (reservation_id,))
    row = cur.fetchone()
    if not row:
        cur.close()
        con.close()
        raise ValueError("Reservation ID does not exist")
    flight_id = row[0]
    # increment available seats
    cur.execute("UPDATE dbo.flights SET available_seats = available_seats + 1 WHERE flight_id=?", (flight_id,))
    # delete related payments/tickets
    cur.execute("DELETE FROM dbo.payments WHERE reservation_id=?", (reservation_id,))
    cur.execute("DELETE FROM dbo.tickets WHERE reservation_id=?", (reservation_id,))
    cur.execute("DELETE FROM dbo.reservations WHERE reservation_id=?", (reservation_id,))
    cur.close()
    con.close()


def list_reservations():
    con = get_connection()
    cur = con.cursor()
    cur.execute("""
        SELECT r.reservation_id, p.name, p.passport_number, p.phone, f.flight_number, f.departure, f.destination, f.date, f.time, r.seat_number, r.reservation_status
        FROM dbo.reservations r
        LEFT JOIN dbo.passengers p ON r.passenger_id = p.passenger_id
        LEFT JOIN dbo.flights f ON r.flight_id = f.flight_id
        ORDER BY r.reservation_id
    """)
    rows = cur.fetchall()
    cur.close()
    con.close()
    return rows


# ---------------------------
# PAYMENTS & TICKETS (for final record)
# ---------------------------
def record_payment(reservation_id, amount, method):
    if not (reservation_id and amount and method):
        raise ValueError("All payment fields are required")
    if not str(reservation_id).isdigit():
        raise ValueError("Reservation ID must be numeric")
    try:
        amount_val = float(amount)
    except Exception:
        raise ValueError("Amount must be numeric")
    if amount_val <= 0:
        raise ValueError("Amount must be > 0")
    con = get_connection()
    cur = con.cursor()
    cur.execute("SELECT COUNT(*) FROM dbo.reservations WHERE reservation_id=?", (reservation_id,))
    if cur.fetchone()[0] == 0:
        cur.close()
        con.close()
        raise ValueError("Reservation ID does not exist")
    cur.execute("INSERT INTO dbo.payments (reservation_id, amount, method, status, payment_date) VALUES (?, ?, ?, ?, ?)",
                (reservation_id, amount_val, method, 'Paid', datetime.now().strftime(DATE_FORMAT)))
    cur.close()
    con.close()


def issue_ticket(reservation_id):
    if not str(reservation_id).isdigit():
        raise ValueError("Reservation ID must be numeric")
    con = get_connection()
    cur = con.cursor()
    cur.execute("SELECT COUNT(*) FROM dbo.reservations WHERE reservation_id=?", (reservation_id,))
    if cur.fetchone()[0] == 0:
        cur.close()
        con.close()
        raise ValueError("Reservation ID does not exist")
    # create unique-ish ticket number
    ticket_no = f"TKT{int(datetime.now().timestamp() % 100000)}{reservation_id}"
    cur.execute("INSERT INTO dbo.tickets (reservation_id, issue_date, ticket_number) VALUES (?, ?, ?)",
                (reservation_id, datetime.now().strftime(DATE_FORMAT), ticket_no))
    cur.close()
    con.close()
    return ticket_no


def get_final_ticket_records():
    con = get_connection()
    cur = con.cursor()
    cur.execute("""
        SELECT t.ticket_id, t.ticket_number, t.issue_date,
               r.reservation_id, r.seat_number, r.reservation_status,
               p.passenger_id, p.name, p.passport_number, p.phone, p.travel_class,
               f.flight_id, f.flight_number, f.departure, f.destination, f.date, f.time,
               (SELECT TOP 1 amount FROM dbo.payments WHERE reservation_id = r.reservation_id ORDER BY payment_id DESC) as paid_amount,
               (SELECT TOP 1 method FROM dbo.payments WHERE reservation_id = r.reservation_id ORDER BY payment_id DESC) as payment_method
        FROM dbo.tickets t
        LEFT JOIN dbo.reservations r ON t.reservation_id = r.reservation_id
        LEFT JOIN dbo.passengers p ON r.passenger_id = p.passenger_id
        LEFT JOIN dbo.flights f ON r.flight_id = f.flight_id
        ORDER BY t.ticket_id DESC
    """)
    rows = cur.fetchall()
    cur.close()
    con.close()
    return rows


# ---------------------------
# GUI (Tabs: Passengers, Flights, Reservations, Final Tickets)
# ---------------------------
class AppGUI:
    def __init__(self, root):
        self.root = root
        root.title("Flight Reservation System")
        root.geometry("980x640")
        root.configure(bg=APP_BG)

        title = tk.Label(root, text="Flight Reservation System", bg=HEADER_BG, fg="white", font=("Segoe UI", 18, "bold"), pady=10)
        title.pack(fill=tk.X)

        top_row = tk.Frame(root, bg=APP_BG)
        top_row.pack(fill=tk.X, padx=10, pady=10)
        self._styled_button(top_row, "Passengers", self.show_passengers_tab, primary=False).pack(side=tk.LEFT, padx=5)
        self._styled_button(top_row, "Flights", self.show_flights_tab, primary=False).pack(side=tk.LEFT, padx=5)
        self._styled_button(top_row, "Reservations", self.show_reservations_tab, primary=False).pack(side=tk.LEFT, padx=5)
        self._styled_button(top_row, "Final Ticket Record", self.show_tickets_tab, primary=False).pack(side=tk.LEFT, padx=5)

        self.container = tk.Frame(root, bg=APP_BG)
        self.container.pack(fill=tk.BOTH, expand=True, padx=12, pady=10)

        self.status_var = tk.StringVar(value="Ready")
        status = tk.Label(root, textvariable=self.status_var, anchor="w", bg=APP_BG, fg=TEXT_COLOR, padx=10, pady=6)
        status.pack(fill=tk.X, side=tk.BOTTOM)

        self.current_frame = None
        self.show_passengers_tab()

    def _styled_button(self, parent, text, command, primary=True):
        bg = PRIMARY_BTN if primary else SECONDARY_BTN
        fg = "white"
        return tk.Button(parent, text=text, command=command, bg=bg, fg=fg, activebackground=bg, activeforeground=fg, relief="flat", padx=12, pady=6, cursor="hand2")

    def swap_frame(self, new_frame):
        if self.current_frame:
            self.current_frame.destroy()
        self.current_frame = new_frame
        self.current_frame.pack(fill=tk.BOTH, expand=True)

    # ---------- PASSENGERS TAB ----------
    def show_passengers_tab(self):
        frame = tk.Frame(self.container, bg=APP_BG)

        left = tk.Frame(frame, bg=PANEL_BG, bd=1, relief="ridge", padx=10, pady=10)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=10)

        right = tk.Frame(frame, bg=PANEL_BG, bd=1, relief="ridge", padx=10, pady=10)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=10, pady=10)

        # left: fields
        tk.Label(left, text="Passenger ID (for update/delete)", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=0, column=0, sticky="w")
        pid_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        pid_entry.grid(row=0, column=1, pady=3)

        tk.Label(left, text="Name", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=1, column=0, sticky="w")
        name_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        name_entry.grid(row=1, column=1, pady=3)

        tk.Label(left, text="Email", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=2, column=0, sticky="w")
        email_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        email_entry.grid(row=2, column=1, pady=3)

        tk.Label(left, text="Passport Number", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=3, column=0, sticky="w")
        passport_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        passport_entry.grid(row=3, column=1, pady=3)

        tk.Label(left, text="Phone", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=4, column=0, sticky="w")
        phone_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        phone_entry.grid(row=4, column=1, pady=3)

        tk.Label(left, text="Travel Class", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=5, column=0, sticky="w")
        class_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        class_entry.grid(row=5, column=1, pady=3)

        btn_add = self._styled_button(left, "Add", lambda: None)
        btn_update = self._styled_button(left, "Update", lambda: None)
        btn_delete = self._styled_button(left, "Delete", lambda: None)
        btn_clear = self._styled_button(left, "Clear", lambda: None)

        btn_add.grid(row=6, column=0, columnspan=2, pady=6, sticky="ew")
        btn_update.grid(row=7, column=0, columnspan=2, pady=6, sticky="ew")
        btn_delete.grid(row=8, column=0, columnspan=2, pady=6, sticky="ew")
        btn_clear.grid(row=9, column=0, columnspan=2, pady=6, sticky="ew")

        display = tk.Text(right, wrap=tk.NONE, bg=INPUT_BG, fg=TEXT_COLOR, relief="flat")
        display.pack(fill=tk.BOTH, expand=True)

        # functions
        def refresh_display():
            display.delete("1.0", tk.END)
            try:
                rows = get_passengers()
                if not rows:
                    display.insert(tk.END, "No passengers found\n")
                    return
                for r in rows:
                    display.insert(tk.END, f"ID {r[0]} | {r[1]} | Passport {r[2]} | Phone {r[3]} | Class {r[4]}\n")
            except Exception as e:
                display.insert(tk.END, f"Error fetching passengers: {e}\n")

        def clear_fields():
            pid_entry.delete(0, tk.END)
            name_entry.delete(0, tk.END)
            email_entry.delete(0, tk.END)
            passport_entry.delete(0, tk.END)
            phone_entry.delete(0, tk.END)
            class_entry.delete(0, tk.END)

        def add_action():
            try:
                add_passenger(name_entry.get().strip(), email_entry.get().strip(), passport_entry.get().strip(),
                              phone_entry.get().strip(), class_entry.get().strip())
                self.status_var.set("Passenger added")
                refresh_display()
                clear_fields()
            except Exception as e:
                messagebox.showerror("Error", str(e))

        def update_action():
            try:
                update_passenger(pid_entry.get().strip(), name_entry.get().strip(), email_entry.get().strip(),
                                 passport_entry.get().strip(), phone_entry.get().strip(), class_entry.get().strip())
                self.status_var.set("Passenger updated")
                refresh_display()
            except Exception as e:
                messagebox.showerror("Error", str(e))

        def delete_action():
            try:
                delete_passenger(pid_entry.get().strip())
                self.status_var.set("Passenger deleted")
                refresh_display()
                clear_fields()
            except Exception as e:
                messagebox.showerror("Error", str(e))

        btn_add.config(command=add_action)
        btn_update.config(command=update_action)
        btn_delete.config(command=delete_action)
        btn_clear.config(command=clear_fields)

        refresh_display()
        self.swap_frame(frame)

    # ---------- FLIGHTS TAB ----------
    def show_flights_tab(self):
        frame = tk.Frame(self.container, bg=APP_BG)

        left = tk.Frame(frame, bg=PANEL_BG, bd=1, relief="ridge", padx=10, pady=10)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=10)

        right = tk.Frame(frame, bg=PANEL_BG, bd=1, relief="ridge", padx=10, pady=10)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=10, pady=10)

        # left fields
        tk.Label(left, text="Flight ID (for update/delete)", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=0, column=0, sticky="w")
        fid_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        fid_entry.grid(row=0, column=1, pady=3)

        tk.Label(left, text="Flight Number", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=1, column=0, sticky="w")
        fnum_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        fnum_entry.grid(row=1, column=1, pady=3)

        tk.Label(left, text="Departure", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=2, column=0, sticky="w")
        dep_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        dep_entry.grid(row=2, column=1, pady=3)

        tk.Label(left, text="Destination", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=3, column=0, sticky="w")
        dest_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        dest_entry.grid(row=3, column=1, pady=3)

        tk.Label(left, text="Date (YYYY-MM-DD)", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=4, column=0, sticky="w")
        date_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        date_entry.grid(row=4, column=1, pady=3)

        tk.Label(left, text="Time (HH:MM)", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=5, column=0, sticky="w")
        time_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        time_entry.grid(row=5, column=1, pady=3)

        tk.Label(left, text="Total Seats", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=6, column=0, sticky="w")
        seats_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        seats_entry.grid(row=6, column=1, pady=3)

        # search field (flights only per your request)
        tk.Label(left, text="Search (flight/depart/dest)", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=7, column=0, sticky="w")
        search_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        search_entry.grid(row=7, column=1, pady=3)
        btn_search = self._styled_button(left, "Search", lambda: None)
        btn_search.grid(row=8, column=0, columnspan=2, pady=6, sticky="ew")

        btn_add = self._styled_button(left, "Add", lambda: None)
        btn_update = self._styled_button(left, "Update", lambda: None)
        btn_delete = self._styled_button(left, "Delete", lambda: None)
        btn_clear = self._styled_button(left, "Clear", lambda: None)

        btn_add.grid(row=9, column=0, columnspan=2, pady=4, sticky="ew")
        btn_update.grid(row=10, column=0, columnspan=2, pady=4, sticky="ew")
        btn_delete.grid(row=11, column=0, columnspan=2, pady=4, sticky="ew")
        btn_clear.grid(row=12, column=0, columnspan=2, pady=4, sticky="ew")

        display = tk.Text(right, wrap=tk.NONE, bg=INPUT_BG, fg=TEXT_COLOR, relief="flat")
        display.pack(fill=tk.BOTH, expand=True)

        # functions
        def refresh_display(search_term=None):
            display.delete("1.0", tk.END)
            try:
                rows = get_flights(search_term)
                if not rows:
                    display.insert(tk.END, "No flights found\n")
                    return
                for r in rows:
                    display.insert(tk.END, f"ID {r[0]} | {r[1]} | {r[2]} -> {r[3]} | Date {r[4]} | Time {r[5]} | Seats {r[7]}/{r[6]}\n")
            except Exception as e:
                display.insert(tk.END, f"Error fetching flights: {e}\n")

        def clear_fields():
            fid_entry.delete(0, tk.END)
            fnum_entry.delete(0, tk.END)
            dep_entry.delete(0, tk.END)
            dest_entry.delete(0, tk.END)
            date_entry.delete(0, tk.END)
            time_entry.delete(0, tk.END)
            seats_entry.delete(0, tk.END)
            search_entry.delete(0, tk.END)

        def add_action():
            try:
                add_flight(fnum_entry.get().strip(), dep_entry.get().strip(), dest_entry.get().strip(),
                           date_entry.get().strip(), time_entry.get().strip(), seats_entry.get().strip())
                self.status_var.set("Flight added")
                refresh_display()
                clear_fields()
            except Exception as e:
                messagebox.showerror("Error", str(e))

        def update_action():
            try:
                update_flight(fid_entry.get().strip(), fnum_entry.get().strip(), dep_entry.get().strip(), dest_entry.get().strip(),
                              date_entry.get().strip(), time_entry.get().strip(), seats_entry.get().strip())
                self.status_var.set("Flight updated")
                refresh_display()
            except Exception as e:
                messagebox.showerror("Error", str(e))

        def delete_action():
            try:
                delete_flight(fid_entry.get().strip())
                self.status_var.set("Flight deleted")
                refresh_display()
                clear_fields()
            except Exception as e:
                messagebox.showerror("Error", str(e))

        def search_action():
            refresh_display(search_entry.get().strip() or None)

        btn_add.config(command=add_action)
        btn_update.config(command=update_action)
        btn_delete.config(command=delete_action)
        btn_clear.config(command=clear_fields)
        btn_search.config(command=search_action)

        refresh_display()
        self.swap_frame(frame)

    # ---------- RESERVATIONS TAB ----------
    def show_reservations_tab(self):
        frame = tk.Frame(self.container, bg=APP_BG)

        passengers = get_passengers()
        passenger_labels = [f"{p[1]} (ID {p[0]})" for p in passengers]
        passenger_lookup = {f"{p[1]} (ID {p[0]})": p[0] for p in passengers}

        left = tk.Frame(frame, bg=PANEL_BG, bd=1, relief="ridge", padx=12, pady=12)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=10)

        right = tk.Frame(frame, bg=PANEL_BG, bd=1, relief="ridge", padx=12, pady=12)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=10, pady=10)

        tk.Label(left, text="Reservation ID (update/cancel)", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=0, column=0, sticky="w")
        rid_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        rid_entry.grid(row=0, column=1, pady=3, sticky="ew")

        tk.Label(left, text="Select Passenger", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=1, column=0, sticky="w", pady=(10, 0))
        passenger_var = tk.StringVar()
        if passenger_labels:
            passenger_var.set(passenger_labels[0])
        else:
            passenger_var.set("No passengers available")
        passenger_menu = tk.OptionMenu(left, passenger_var, *(passenger_labels if passenger_labels else ["No passengers available"]))
        passenger_menu.config(width=24, bg=PANEL_BG, fg=TEXT_COLOR, highlightthickness=0, relief="groove")
        passenger_menu.grid(row=1, column=1, pady=(10, 0), sticky="ew")

        tk.Label(left, text="Flight Details", bg=PANEL_BG, fg=TEXT_COLOR, font=("Segoe UI", 11, "bold")).grid(row=2, column=0, columnspan=2, pady=(12, 4), sticky="w")
        flight_title_var = tk.StringVar(value="Select a flight from the list")
        route_var = tk.StringVar(value="Route: -")
        datetime_var = tk.StringVar(value="Date & Time: -")
        seats_var = tk.StringVar(value="Available Seats: -")
        tk.Label(left, textvariable=flight_title_var, bg=PANEL_BG, fg=TEXT_COLOR).grid(row=3, column=0, columnspan=2, sticky="w")
        tk.Label(left, textvariable=route_var, bg=PANEL_BG, fg=TEXT_COLOR).grid(row=4, column=0, columnspan=2, sticky="w")
        tk.Label(left, textvariable=datetime_var, bg=PANEL_BG, fg=TEXT_COLOR).grid(row=5, column=0, columnspan=2, sticky="w")
        tk.Label(left, textvariable=seats_var, bg=PANEL_BG, fg=TEXT_COLOR).grid(row=6, column=0, columnspan=2, sticky="w")

        tk.Label(left, text="Seat Number", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=7, column=0, sticky="w", pady=(12, 0))
        seat_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        seat_entry.grid(row=7, column=1, pady=(12, 0), sticky="ew")

        btn_make = self._styled_button(left, "Book Flight", lambda: None)
        btn_update = self._styled_button(left, "Update", lambda: None)
        btn_cancel = self._styled_button(left, "Cancel", lambda: None)
        btn_clear = self._styled_button(left, "Clear", lambda: None)

        btn_make.grid(row=8, column=0, columnspan=2, pady=6, sticky="ew")
        btn_update.grid(row=9, column=0, columnspan=2, pady=6, sticky="ew")
        btn_cancel.grid(row=10, column=0, columnspan=2, pady=6, sticky="ew")
        btn_clear.grid(row=11, column=0, columnspan=2, pady=6, sticky="ew")

        tk.Label(right, text="Available Flights", bg=PANEL_BG, fg=TEXT_COLOR, font=("Segoe UI", 11, "bold")).pack(anchor="w")
        flight_section = tk.Frame(right, bg=PANEL_BG)
        flight_section.pack(fill=tk.BOTH, expand=True)
        flight_listbox = tk.Listbox(flight_section, bg=INPUT_BG, fg=TEXT_COLOR, selectbackground=HEADER_BG, height=10)
        flight_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, pady=4)
        flight_scroll = tk.Scrollbar(flight_section, command=flight_listbox.yview)
        flight_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        flight_listbox.config(yscrollcommand=flight_scroll.set)

        tk.Label(right, text="Current Reservations", bg=PANEL_BG, fg=TEXT_COLOR, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(10, 0))
        reservations_display = tk.Text(right, wrap=tk.NONE, height=10, bg=INPUT_BG, fg=TEXT_COLOR, relief="flat")
        reservations_display.pack(fill=tk.BOTH, expand=True)

        flight_rows = []
        selected_flight = {"id": None}

        def get_selected_passenger_id():
            label = passenger_var.get()
            return passenger_lookup.get(label)

        def reset_flight_details():
            selected_flight["id"] = None
            flight_title_var.set("Select a flight from the list")
            route_var.set("Route: -")
            datetime_var.set("Date & Time: -")
            seats_var.set("Available Seats: -")

        def refresh_flight_list():
            nonlocal flight_rows
            try:
                flight_rows = get_flights()
            except Exception as exc:
                messagebox.showerror("Error", f"Unable to load flights: {exc}")
                flight_rows = []
            flight_listbox.delete(0, tk.END)
            for f in flight_rows:
                line = f"{f[1]} | {f[2]} -> {f[3]} | {f[4]} {f[5]} | Seats {f[7]}"
                flight_listbox.insert(tk.END, line)
            reset_flight_details()

        def refresh_reservations_display():
            reservations_display.delete("1.0", tk.END)
            try:
                rows = list_reservations()
                if not rows:
                    reservations_display.insert(tk.END, "No reservations found\n")
                    return
                for r in rows:
                    reservations_display.insert(tk.END, f"ResID {r[0]} | {r[1]} | Flight {r[4]} | Seat {r[9]} | {r[10]}\n")
            except Exception as exc:
                reservations_display.insert(tk.END, f"Error fetching reservations: {exc}\n")

        def on_flight_select(event):
            sel = flight_listbox.curselection()
            if not sel:
                return
            idx = sel[0]
            if idx >= len(flight_rows):
                return
            f = flight_rows[idx]
            selected_flight["id"] = f[0]
            flight_title_var.set(f"Flight {f[1]}")
            route_var.set(f"Route: {f[2]} -> {f[3]}")
            datetime_var.set(f"Date & Time: {f[4]} {f[5]}")
            seats_var.set(f"Available Seats: {f[7]} of {f[6]}")

        flight_listbox.bind("<<ListboxSelect>>", on_flight_select)

        def clear_fields():
            rid_entry.delete(0, tk.END)
            seat_entry.delete(0, tk.END)
            if passenger_labels:
                passenger_var.set(passenger_labels[0])
            else:
                passenger_var.set("No passengers available")
            flight_listbox.selection_clear(0, tk.END)
            reset_flight_details()

        def make_action():
            passenger_id = get_selected_passenger_id()
            flight_id = selected_flight["id"]
            seat = seat_entry.get().strip()
            if passenger_id is None:
                messagebox.showerror("Error", "Please select a passenger")
                return
            if not flight_id:
                messagebox.showerror("Error", "Please select a flight from the list")
                return
            if not seat:
                messagebox.showerror("Error", "Seat number is required")
                return
            try:
                make_reservation(passenger_id, flight_id, seat)
                self.status_var.set("Reservation made")
                refresh_reservations_display()
                refresh_flight_list()
                clear_fields()
            except Exception as exc:
                messagebox.showerror("Error", str(exc))

        def update_action():
            reservation_id = rid_entry.get().strip()
            if not reservation_id:
                messagebox.showerror("Error", "Reservation ID is required for update")
                return
            passenger_id = get_selected_passenger_id()
            flight_id = selected_flight["id"]
            seat = seat_entry.get().strip()
            if passenger_id is None or not flight_id:
                messagebox.showerror("Error", "Select passenger and flight for update")
                return
            if not seat:
                messagebox.showerror("Error", "Seat number is required")
                return
            try:
                update_reservation(reservation_id, passenger_id, flight_id, seat)
                self.status_var.set("Reservation updated")
                refresh_reservations_display()
                refresh_flight_list()
            except Exception as exc:
                messagebox.showerror("Error", str(exc))

        def cancel_action():
            reservation_id = rid_entry.get().strip()
            if not reservation_id:
                messagebox.showerror("Error", "Reservation ID is required to cancel")
                return
            try:
                cancel_reservation(reservation_id)
                self.status_var.set("Reservation cancelled")
                refresh_reservations_display()
                refresh_flight_list()
                clear_fields()
            except Exception as exc:
                messagebox.showerror("Error", str(exc))

        btn_make.config(command=make_action)
        btn_update.config(command=update_action)
        btn_cancel.config(command=cancel_action)
        btn_clear.config(command=clear_fields)

        refresh_flight_list()
        refresh_reservations_display()
        self.swap_frame(frame)

    # ---------- FINAL TICKETS TAB ----------
    def show_tickets_tab(self):
        frame = tk.Frame(self.container, bg=APP_BG)

        left = tk.Frame(frame, bg=PANEL_BG, bd=1, relief="ridge", padx=10, pady=10)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=10, pady=10)

        right = tk.Frame(frame, bg=PANEL_BG, bd=1, relief="ridge", padx=10, pady=10)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=10, pady=10)

        # left: fields for issuing ticket or viewing by reservation
        tk.Label(left, text="Reservation ID (issue/view)", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=0, column=0, sticky="w")
        rid_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        rid_entry.grid(row=0, column=1, pady=3)

        tk.Label(left, text="Payment Amount (optional)", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=1, column=0, sticky="w")
        amount_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        amount_entry.grid(row=1, column=1, pady=3)

        tk.Label(left, text="Payment Method (optional)", bg=PANEL_BG, fg=TEXT_COLOR).grid(row=2, column=0, sticky="w")
        method_entry = tk.Entry(left, bg=INPUT_BG, fg=TEXT_COLOR, insertbackground=TEXT_COLOR)
        method_entry.grid(row=2, column=1, pady=3)

        btn_issue = self._styled_button(left, "Record Payment & Issue Ticket", lambda: None)
        btn_view_all = self._styled_button(left, "Show All Tickets", lambda: None)
        btn_clear = self._styled_button(left, "Clear", lambda: None)

        btn_issue.grid(row=3, column=0, columnspan=2, pady=6, sticky="ew")
        btn_view_all.grid(row=4, column=0, columnspan=2, pady=6, sticky="ew")
        btn_clear.grid(row=5, column=0, columnspan=2, pady=6, sticky="ew")

        display = tk.Text(right, wrap=tk.NONE, bg=INPUT_BG, fg=TEXT_COLOR, relief="flat")
        display.pack(fill=tk.BOTH, expand=True)

        # functions
        def clear_fields():
            rid_entry.delete(0, tk.END)
            amount_entry.delete(0, tk.END)
            method_entry.delete(0, tk.END)

        def show_all():
            display.delete("1.0", tk.END)
            try:
                rows = get_final_ticket_records()
                if not rows:
                    display.insert(tk.END, "No tickets found\n")
                    return
                for r in rows:
                    # map row columns according to SELECT order in get_final_ticket_records
                    (ticket_id, ticket_no, issue_date, reservation_id, seat, status,
                     pid, pname, passport, phone, pclass, fid, fnum, dep, dest, fdate, ftime,
                     paid_amount, payment_method) = r
                    display.insert(tk.END, f"Ticket No: {ticket_no}\n")
                    display.insert(tk.END, f"Passenger: {pname} (ID {pid})\nPassport: {passport} | Contact: {phone} | Class: {pclass}\n")
                    display.insert(tk.END, f"Flight: {fnum} (ID {fid}) | {dep} -> {dest} | Date: {fdate} | Time: {ftime}\n")
                    display.insert(tk.END, f"Seat: {seat} | Status: {status}\n")
                    if paid_amount is not None:
                        display.insert(tk.END, f"Payment: {paid_amount} ({payment_method})\n")
                    display.insert(tk.END, "-"*60 + "\n")
            except Exception as e:
                messagebox.showerror("Error", str(e))

        def issue_action():
            reservation_id = rid_entry.get().strip()
            amt = amount_entry.get().strip()
            method = method_entry.get().strip()
            if reservation_id == "":
                messagebox.showerror("Error", "Reservation ID is required to issue ticket")
                return
            try:
                # optionally record payment
                if amt and method:
                    record_payment(reservation_id, amt, method)
                ticket_no = issue_ticket(reservation_id)
                self.status_var.set("Ticket issued")
                # show the newly issued ticket (reload all)
                show_all()
                clear_fields()
                messagebox.showinfo("Ticket Issued", f"Ticket Number: {ticket_no}")
            except Exception as e:
                messagebox.showerror("Error", str(e))

        btn_issue.config(command=issue_action)
        btn_view_all.config(command=show_all)
        btn_clear.config(command=clear_fields)

        show_all()
        self.swap_frame(frame)


# ---------------------------
# MAIN
# ---------------------------
if __name__ == "__main__":
    try:
        ensure_database()
        ensure_tables()
    except Exception as e:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Database Error", f"Could not prepare database/tables:\n{e}")
        raise SystemExit(1)

    root = tk.Tk()
    app = AppGUI(root)
    root.mainloop()
