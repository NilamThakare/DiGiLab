
from flask import Flask, render_template, request, redirect, session, jsonify, send_file
import psycopg2
import io
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor
from reportlab.pdfgen import canvas
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
import razorpay
import os
from dotenv import load_dotenv

load_dotenv(dotenv_path=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))


app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")

# ---------------- ADMIN CREDENTIALS ----------------
#
ADMIN_MOBILE = os.getenv("ADMIN_MOBILE")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")

# ---------------- RAZORPAY ----------------

RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET")
razorpay_client = razorpay.Client(auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET))

# ---------------- SUBSCRIPTION PLANS ----------------
# {months: price_in_rupees}
PLANS = {
    1: 149,
    3: 399,
    6: 849,
    9: 1299,
    12: 1699
}

# Whatsapp msg
from twilio.rest import Client

def send_whatsapp(number, message):

    account_sid = os.getenv("TWILIO_ACCOUNT_SID")
    auth_token = os.getenv("TWILIO_AUTH_TOKEN")

    client = Client(account_sid, auth_token)

    client.messages.create(
        from_='whatsapp:+14155238886',
        body=message,
        to=f'whatsapp:+91{number}'
    )


# ---------------- DATABASE ----------------

def get_db():
    db_password = os.getenv("DB_PASSWORD")
    if db_password is None:
        raise RuntimeError(
            "DB_PASSWORD is not set — your .env file wasn't found or wasn't loaded. "
            "Make sure a .env file with DB_HOST/DB_NAME/DB_USER/DB_PASSWORD sits in the "
            "same folder as app.py."
        )

    return psycopg2.connect(
        host=os.getenv("DB_HOST"),
        database=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=db_password
    )


# ---------------- SUBSCRIPTION HELPERS ----------------

def get_owner_plan_status(cur, owner_id):
    """Returns (plan_expiry_date, is_active, days_left) for an owner."""
    cur.execute("SELECT plan_expiry_date FROM owners WHERE owner_id=%s", (owner_id,))
    row = cur.fetchone()
    expiry = row[0] if row else None

    today = datetime.now().date()

    if not expiry:
        return None, False, None

    is_active = expiry >= today
    days_left = (expiry - today).days
    return expiry, is_active, days_left


def add_notification(cur, recipient_type, message, owner_id=None):
    cur.execute(
        "INSERT INTO notifications (recipient_type, owner_id, message) VALUES (%s, %s, %s)",
        (recipient_type, owner_id, message)
    )


def maybe_add_expiry_warning(cur, owner_id, owner_name, library_name, expiry, days_left):
    """Adds a 'plan expiring soon' notification once per day, only when
    within 4 days of expiry (inclusive) and not already expired."""
    if days_left is None or days_left < 0 or days_left > 4:
        return

    today_str = datetime.now().date().isoformat()

    cur.execute("""
        SELECT 1 FROM notifications
        WHERE recipient_type='owner' AND owner_id=%s
          AND message LIKE %s
          AND created_at::date = %s
        LIMIT 1
    """, (owner_id, "%expiring soon%", today_str))

    if cur.fetchone():
        return  

    message = (
        f"Dear {owner_name}, your recharge for {library_name} is expiring soon. "
        f"{days_left} day(s) remaining. Please recharge immediately."
    )
    add_notification(cur, "owner", message, owner_id)


# ---------------- LOGIN PAGE ----------------

@app.route("/")
def home():
    return render_template("login.html")


# ---------------- LOGIN ----------------

@app.route("/login", methods=["POST"])
def login():

    mobile = request.form["mobile"]
    password = request.form["password"]

    conn = get_db()
    cur = conn.cursor()

    # ADMIN LOGIN
    if mobile == ADMIN_MOBILE and password == ADMIN_PASSWORD:
        session["admin"] = True
        return redirect("/admin")

    # OWNER LOGIN
    cur.execute(
        "SELECT owner_id, name, library_name FROM owners WHERE mobile=%s AND password=%s",
        (mobile, password)
    )

    owner = cur.fetchone()
    cur.close()
    conn.close()

    if owner:
        session["owner_id"] = owner[0]
        session["owner_name"] = owner[1]
        session["library_name"] = owner[2]
        return redirect("/owner")

    return "Invalid Login"


# ---------------- EXPIRY CHECK (STUDENT SEATS) ----------------

@app.route("/check_expiry")
def check_expiry():
    conn = get_db()
    cur = conn.cursor()

    today = datetime.now().date()
    warning_day = today + timedelta(days=3)  # Check for due dates 3 days away

    cur.execute("""
        SELECT students.name,
               students.whatsapp,
               seat_allocation.due_date,
               owners.mobile,
               owners.name,
               seat_allocation.seat_number
        FROM seat_allocation
        JOIN students
        ON seat_allocation.student_id = students.student_id
        JOIN owners
        ON seat_allocation.owner_id = owners.owner_id
        WHERE seat_allocation.due_date = %s
    """, (warning_day,))

    rows = cur.fetchall()

    for r in rows:
        student_name = r[0]
        student_whatsapp = r[1]
        due_date = r[2]
        owner_mobile = r[3]
        owner_name = r[4]
        seat_number = r[5]

        student_msg = f"""
Hello {student_name},
Your library seat {seat_number} will expire on {due_date}.
Please renew your seat before the expiry date.
"""
        send_whatsapp(student_whatsapp, student_msg)

        owner_msg = f"""
Hello {owner_name},
Student {student_name}'s seat {seat_number} will expire on {due_date}.
Please remind the student to renew their seat.
"""
        send_whatsapp(owner_mobile, owner_msg)

    return "Expiry check completed. WhatsApp messages sent."


# ---------------- ADMIN DASHBOARD ----------------

@app.route("/admin")
def admin_dashboard():

    if "admin" not in session:
        return redirect("/")

    conn = get_db()
    cur = conn.cursor()

    # ---------------- OWNERS ----------------
    cur.execute("""
        SELECT owner_id, library_name, name, mobile,
               seat_capacity, wallet_balance,
               join_date, owner_due_date, plan_expiry_date
        FROM owners
    """)

    rows = cur.fetchall()

    owners = []
    for r in rows:
        owners.append({
            "id": r[0],
            "library_name": r[1],
            "name": r[2],
            "mobile": r[3],
            "seat_capacity": r[4],
            "wallet": r[5],
            "join_date": r[6],
            "owner_due_date": r[7],
            "plan_expiry_date": r[8]
        })

    # ---------------- COLLECTION DATA (informational only) ----------------
    cur.execute("""
        SELECT o.name, o.library_name,
               COUNT(sa.student_id) as total_students
        FROM owners o
        LEFT JOIN seat_allocation sa
        ON o.owner_id = sa.owner_id
        GROUP BY o.owner_id
    """)

    collection_rows = cur.fetchall()

    collection_data = []
    for row in collection_rows:
        collection_data.append({
            "name": row[0],
            "library": row[1],
            "students": row[2]
        })

    # ---------------- ADMIN NOTIFICATIONS ----------------
    cur.execute("""
        SELECT message, created_at
        FROM notifications
        WHERE recipient_type='admin'
        ORDER BY created_at DESC
    """)
    notifications = [{"message": n[0], "created_at": n[1]} for n in cur.fetchall()]

    cur.close()
    conn.close()

    return render_template(
        "admin_dashboard.html",
        owners=owners,
        collection_data=collection_data,
        notifications=notifications
    )


# ---------------- SELF-REGISTRATION (OWNER) ----------------

@app.route("/register", methods=["GET"])
def register_page():
    return render_template("register.html")


@app.route("/register", methods=["POST"])
def register():

    library_name = request.form["library_name"]
    name = request.form["name"]
    mobile = request.form["mobile"]
    seat_capacity = request.form["seat_capacity"]
    password = request.form["password"]
    confirm_password = request.form["confirm_password"]

    if len(mobile) != 10 or not mobile.isdigit():
        return "Invalid mobile number. Please go back and enter a 10-digit mobile number."

    if password != confirm_password:
        return "Passwords do not match. Please go back and try again."

    try:
        seat_capacity = int(seat_capacity)
    except ValueError:
        return "Invalid seat capacity."

    conn = get_db()
    cur = conn.cursor()

    # Prevent duplicate registration with the same mobile number
    cur.execute("SELECT owner_id FROM owners WHERE mobile=%s", (mobile,))
    if cur.fetchone():
        cur.close()
        conn.close()
        return "An account with this mobile number already exists. Please log in instead."

    join_date_obj = datetime.now().date()
    owner_due_date = join_date_obj + relativedelta(days=30)

    cur.execute(
        """
        INSERT INTO owners 
        (library_name, name, mobile, password, seat_capacity, wallet_balance, join_date, owner_due_date, plan_expiry_date)
        VALUES (%s, %s, %s, %s, %s, 0, %s, %s, NULL)
        RETURNING owner_id
        """,
        (library_name, name, mobile, password, seat_capacity, join_date_obj, owner_due_date)
    )

    owner_id = cur.fetchone()[0]

    for i in range(1, seat_capacity + 1):
        cur.execute(
            "INSERT INTO seats (owner_id, seat_number, status) VALUES (%s, %s, 'available')",
            (owner_id, i)
        )

    conn.commit()
    cur.close()
    conn.close()

    welcome_msg = f"""
📄 *Study Center Account Created*

🏫 Library: {library_name}
👤 Owner: {name}
📞 Mobile: {mobile}
💺 Seat Capacity: {seat_capacity}

📅 Join Date: {join_date_obj}

⚠️ Please recharge a plan after logging in to start using the dashboard.

✅ Account Created Successfully

Thank you for partnering with us!
- SparkLab
"""

    try:
        send_whatsapp(mobile, welcome_msg)
    except Exception as e:
        print("WhatsApp Error:", e)

    # Auto-login the newly registered owner
    session["owner_id"] = owner_id
    session["owner_name"] = name
    session["library_name"] = library_name

    return redirect("/owner")


# ---------------- OWNER DASHBOARD ----------------

@app.route("/owner")
def owner_dashboard():
    if "owner_id" not in session:
        return redirect("/")

    owner_id = session["owner_id"]
    owner_name = session["owner_name"]
    library_name = session["library_name"]

    # One-time popup data from a just-completed admission (if any)
    admission_success = session.pop("admission_success", None)

    conn = get_db()
    cur = conn.cursor()

    page = int(request.args.get("page", 1))
    per_page = 50
    offset = (page - 1) * per_page

    # SUBSCRIPTION STATUS
    plan_expiry, is_active, days_left = get_owner_plan_status(cur, owner_id)

    # Auto-generate the "expiring soon" notification if within the window
    if is_active:
        maybe_add_expiry_warning(cur, owner_id, owner_name, library_name, plan_expiry, days_left)
        conn.commit()

    # SEATS
    cur.execute("""
        SELECT seat_number, status
        FROM seats
        WHERE owner_id=%s
        ORDER BY seat_number
        LIMIT %s OFFSET %s
    """, (owner_id, per_page, offset))

    seat_rows = cur.fetchall()
    start_seat = offset + 1
    rotational_start = start_seat
    rotational_end = start_seat + 9

    rotational_seats = []
    reserved_seats = []

    for s in seat_rows:
        seat_number = s[0]
        status = s[1]

        seat_data = {
            "number": seat_number,
            "status": status,
            "name": "",
            "contact": "",
            "due_date": ""
        }

        if status != "available":
            cur.execute("""
                SELECT students.name, students.contact, seat_allocation.due_date
                FROM seat_allocation
                JOIN students
                ON seat_allocation.student_id = students.student_id
                WHERE seat_allocation.seat_number=%s AND seat_allocation.owner_id=%s
            """, (seat_number, owner_id))
            stu = cur.fetchone()

            if stu:
                student_name, student_contact, due_date = stu
                today = datetime.now().date()
                days_left_seat = (due_date - today).days

                if days_left_seat <= 3:
                    seat_data["status"] = "warning"

                seat_data["name"] = student_name
                seat_data["contact"] = student_contact
                seat_data["due_date"] = str(due_date)

        if rotational_start <= seat_number <= rotational_end:
            rotational_seats.append(seat_data)
        else:
            reserved_seats.append(seat_data)

    rotational_seats = sorted(rotational_seats, key=lambda x: x["number"])
    reserved_seats = sorted(reserved_seats, key=lambda x: x["number"])

    # STUDENTS LIST
    cur.execute("""
    SELECT students.student_id, students.name, seat_allocation.seat_number, students.contact
    FROM seat_allocation
    JOIN students
    ON seat_allocation.student_id = students.student_id
    WHERE seat_allocation.owner_id=%s
    """, (owner_id,))

    students = [{
        "id": s[0],
        "name": s[1],
        "seat": s[2],
        "phone": s[3]
    } for s in cur.fetchall()]

    # OWNER NOTIFICATIONS
    cur.execute("""
        SELECT message, created_at
        FROM notifications
        WHERE recipient_type='owner' AND owner_id=%s
        ORDER BY created_at DESC
    """, (owner_id,))
    notifications = [{"message": n[0], "created_at": n[1]} for n in cur.fetchall()]

    cur.close()
    conn.close()

    return render_template(
        "owner_dashboard.html",
        rotational_seats=rotational_seats,
        reserved_seats=reserved_seats,
        students=students,
        owner_name=owner_name,
        library_name=library_name,
        plan_expiry=plan_expiry,
        is_active=is_active,
        days_left=days_left,
        plans=PLANS,
        notifications=notifications,
        admission_success=admission_success,
        page=page
    )


# ---------------- SUBSCRIPTION RECHARGE (RAZORPAY) ----------------

@app.route("/create_recharge_order", methods=["POST"])
def create_recharge_order():
    if "owner_id" not in session:
        return jsonify({"error": "Not logged in"}), 401

    try:
        months = int(request.form["months"])
    except (KeyError, ValueError):
        return jsonify({"error": "Invalid plan"}), 400

    if months not in PLANS:
        return jsonify({"error": "Invalid plan"}), 400

    amount = PLANS[months]

    order = razorpay_client.order.create({
        "amount": amount * 100,  # paise
        "currency": "INR",
        "payment_capture": 1
    })

    return jsonify({
        "order_id": order["id"],
        "amount": amount,
        "months": months,
        "key_id": RAZORPAY_KEY_ID
    })


@app.route("/verify_recharge_payment", methods=["POST"])
def verify_recharge_payment():
    if "owner_id" not in session:
        return redirect("/")

    params = {
        "razorpay_order_id": request.form["razorpay_order_id"],
        "razorpay_payment_id": request.form["razorpay_payment_id"],
        "razorpay_signature": request.form["razorpay_signature"]
    }

    try:
        razorpay_client.utility.verify_payment_signature(params)
    except razorpay.errors.SignatureVerificationError:
        return "Payment verification failed. If money was deducted, contact support with your payment id: " + params["razorpay_payment_id"]

    months = int(request.form["months"])
    amount = int(request.form["amount"])

    if months not in PLANS or PLANS[months] != amount:
        return "Plan/amount mismatch. Contact support with your payment id: " + params["razorpay_payment_id"]

    owner_id = session["owner_id"]
    owner_name = session["owner_name"]
    library_name = session["library_name"]

    conn = get_db()
    cur = conn.cursor()

    cur.execute("SELECT plan_expiry_date FROM owners WHERE owner_id=%s", (owner_id,))
    current_expiry = cur.fetchone()[0]

    today = datetime.now().date()
    base_date = current_expiry if (current_expiry and current_expiry > today) else today
    new_expiry = base_date + relativedelta(months=months)

    cur.execute(
        "UPDATE owners SET plan_expiry_date=%s WHERE owner_id=%s",
        (new_expiry, owner_id)
    )

    # Notify admin
    add_notification(
        cur, "admin",
        f"{owner_name} ({library_name}) recharged ₹{amount} for a {months} month plan. Valid until {new_expiry}.",
        owner_id
    )

    # Confirmation notification for the owner too
    add_notification(
        cur, "owner",
        f"Recharge successful. Your {months} month plan is active until {new_expiry}.",
        owner_id
    )

    conn.commit()
    cur.close()
    conn.close()

    return redirect("/owner")


# ---------------- NOTIFICATIONS ----------------

@app.route("/clear_notifications", methods=["POST"])
def clear_notifications():
    recipient_type = request.form.get("recipient_type")

    conn = get_db()
    cur = conn.cursor()

    if recipient_type == "admin":
        if "admin" not in session:
            return jsonify({"error": "Not logged in"}), 401
        cur.execute("DELETE FROM notifications WHERE recipient_type='admin'")

    elif recipient_type == "owner":
        if "owner_id" not in session:
            return jsonify({"error": "Not logged in"}), 401
        cur.execute(
            "DELETE FROM notifications WHERE recipient_type='owner' AND owner_id=%s",
            (session["owner_id"],)
        )
    else:
        return jsonify({"error": "Invalid recipient_type"}), 400

    conn.commit()
    cur.close()
    conn.close()

    return jsonify({"success": True})


# ---------------- ADD STUDENT ----------------


@app.route("/add_student", methods=["POST"])
def add_student():
    if "owner_id" not in session:
        return redirect("/")

    owner_id = session["owner_id"]
    owner_name = session["owner_name"]
    library_name = session["library_name"]

    conn = get_db()
    cur = conn.cursor()

    # Gate: owner must have an active plan to add students
    _, is_active, _ = get_owner_plan_status(cur, owner_id)
    if not is_active:
        cur.close()
        conn.close()
        return "<script>alert('Recharge first! Your plan is not active.');window.location='/owner'</script>"

    seat = request.form["seat_number"]
    name = request.form["student_name"]
    contact = request.form["contact"]
    whatsapp = contact
    join_date = request.form["join_date"]
    fees = request.form["fees"]
    address = request.form["address"]

    if len(contact) != 10 or not contact.isdigit():
        cur.close()
        conn.close()
        return "Invalid contact number"

    # Insert student
    cur.execute(
        "INSERT INTO students (name, contact, whatsapp, address) VALUES (%s,%s,%s,%s) RETURNING student_id",
        (name, contact, whatsapp, address)
    )
    student_id = cur.fetchone()[0]

    join_date = datetime.strptime(join_date, "%Y-%m-%d")
    due_date = join_date + timedelta(days=30)

    # Seat allocation
    cur.execute("""
        INSERT INTO seat_allocation
        (student_id, seat_number, owner_id, join_date, due_date, fees)
        VALUES (%s,%s,%s,%s,%s,%s)
    """, (student_id, seat, owner_id, join_date, due_date, fees))

    # Update seat
    cur.execute(
        "UPDATE seats SET status='active' WHERE seat_number=%s AND owner_id=%s",
        (seat, owner_id)
    )

    # Save receipt for the owner
    cur.execute("""
        INSERT INTO receipts 
        (student_id, owner_id, seat_number, amount, join_date, due_date)
        VALUES (%s,%s,%s,%s,%s,%s)
    """, (student_id, owner_id, seat, fees, join_date, due_date))

    conn.commit()
    cur.close()
    conn.close()

    pdf_url = f"{request.host_url.rstrip('/')}/receipt_pdf/{student_id}"

    receipt_msg = f"""Seat Booking Receipt

Library: {library_name}
Student: {name}
Contact: {contact}
Seat No: {seat}

Join Date: {join_date.date()}
Due Date: {due_date.date()}

Fees Paid: Rs.{fees}

Admission Successful

Download your PDF receipt here: {pdf_url}

Thank you!
- {owner_name}"""

    import urllib.parse
    wa_link = f"https://wa.me/91{whatsapp}?text={urllib.parse.quote(receipt_msg)}"

    session["admission_success"] = {
        "wa_link": wa_link,
        "student_name": name,
        "pdf_url": pdf_url
    }

    return redirect("/owner")


#Get receipt
@app.route("/get_receipt/<int:student_id>")
def get_receipt(student_id):
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
    SELECT s.name,
           s.contact,
           sa.seat_number,
           sa.fees,
           sa.join_date,
           sa.due_date,
           sa.student_id
    FROM students s
    JOIN seat_allocation sa 
        ON s.student_id = sa.student_id
    WHERE s.student_id = %s
""", (student_id,))
    data = cur.fetchone()

    return {
      "name": data[0] or "",
      "phone": data[1] or "",
      "seat": data[2] or "",
      "amount": data[3] or "0",
      "join_date": str(data[4]) if data[4] else "",
      "due_date": str(data[5]) if data[5] else "",
      "receipt_id": f"RCPT-{data[6] if data[6] else 'NA'}"
    }


#PDF receipt
@app.route("/receipt_pdf/<int:student_id>")
def receipt_pdf(student_id):
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        SELECT s.name,
               s.contact,
               sa.seat_number,
               sa.fees,
               sa.join_date,
               sa.due_date,
               sa.student_id,
               o.library_name,
               o.name
        FROM students s
        JOIN seat_allocation sa ON s.student_id = sa.student_id
        JOIN owners o ON sa.owner_id = o.owner_id
        WHERE s.student_id = %s
    """, (student_id,))
    data = cur.fetchone()
    cur.close()
    conn.close()

    if not data:
        return "Receipt not found", 404

    name, contact, seat, fees, join_date, due_date, sid, library_name, owner_name = data
    receipt_id = f"RCPT-{sid}"

    navy = HexColor("#0b1f3a")
    gold = HexColor("#e0ac3f")
    ink = HexColor("#1c2434")
    ink_light = HexColor("#5b6474")

    buffer = io.BytesIO()
    page_width, page_height = A4
    c = canvas.Canvas(buffer, pagesize=A4)

    # Header band
    c.setFillColor(navy)
    c.rect(0, page_height - 35 * mm, page_width, 35 * mm, fill=1, stroke=0)

    c.setFillColor(gold)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(20 * mm, page_height - 20 * mm, library_name)

    c.setFont("Helvetica", 10)
    c.setFillColor(HexColor("#ffffff"))
    c.drawString(20 * mm, page_height - 27 * mm, "Seat Booking Receipt")

    # Meta row
    y = page_height - 45 * mm
    c.setFillColor(ink_light)
    c.setFont("Helvetica", 10)
    c.drawString(20 * mm, y, f"Receipt No: {receipt_id}")
    c.drawRightString(page_width - 20 * mm, y, f"Date: {datetime.now().strftime('%d-%m-%Y')}")

    y -= 6 * mm
    c.setStrokeColor(HexColor("#e7eaf1"))
    c.line(20 * mm, y, page_width - 20 * mm, y)

    # Details block
    rows = [
        ("Student Name", name or ""),
        ("Contact", contact or ""),
        ("Seat No", str(seat) if seat is not None else ""),
        ("Join Date", str(join_date) if join_date else ""),
        ("Due Date", str(due_date) if due_date else ""),
        ("Fees Paid", f"Rs. {fees}" if fees is not None else ""),
    ]

    y -= 14 * mm
    for label, value in rows:
        c.setFont("Helvetica-Bold", 10.5)
        c.setFillColor(ink_light)
        c.drawString(20 * mm, y, label)

        c.setFont("Helvetica-Bold", 10.5)
        c.setFillColor(ink)
        c.drawString(75 * mm, y, str(value))
        y -= 9 * mm

    y -= 6 * mm
    c.setStrokeColor(HexColor("#e7eaf1"))
    c.line(20 * mm, y, page_width - 20 * mm, y)

    y -= 12 * mm
    c.setFont("Helvetica-Oblique", 11)
    c.setFillColor(navy)
    c.drawString(20 * mm, y, "Admission Successful. Thank you!")

    y -= 20 * mm
    c.setFont("Helvetica", 10)
    c.setFillColor(ink_light)
    c.drawRightString(page_width - 20 * mm, y, f"- {owner_name}")

    # Footer note
    c.setFont("Helvetica", 8)
    c.setFillColor(ink_light)
    c.drawString(20 * mm, 15 * mm, "Note: Fees are not refundable.")
    c.drawString(20 * mm, 10 * mm, "Generated by DiGiLab — Study Center Management System")

    c.showPage()
    c.save()
    buffer.seek(0)

    return send_file(
        buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"{receipt_id}.pdf"
    )


#expiry cleanup
@app.route("/auto_expiry_cleanup")
def auto_expiry_cleanup():

    conn = get_db()
    cur = conn.cursor()

    today = datetime.now().date()

    cur.execute("""
        SELECT student_id, seat_number, owner_id
        FROM seat_allocation
        WHERE due_date < %s
    """, (today,))

    expired = cur.fetchall()

    for row in expired:
        student_id = row[0]
        seat_number = row[1]
        owner_id = row[2]

        cur.execute("""
            DELETE FROM seat_allocation
            WHERE student_id=%s AND seat_number=%s AND owner_id=%s
        """, (student_id, seat_number, owner_id))

        cur.execute("""
            UPDATE seats
            SET status='available'
            WHERE seat_number=%s AND owner_id=%s
        """, (seat_number, owner_id))

    conn.commit()
    cur.close()
    conn.close()

    return "Expired seats cleaned"


# ---------------- LOGOUT ----------------

@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


if __name__ == "__main__":
    app.run(debug=True)