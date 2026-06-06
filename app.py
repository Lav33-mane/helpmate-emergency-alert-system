from dotenv import load_dotenv
import os
load_dotenv
from google.oauth2 import id_token
from google.auth.transport import requests as grequests
from flask import Flask, request, jsonify, render_template, session, redirect
from flask_cors import CORS
import mysql.connector
from werkzeug.security import check_password_hash
from datetime import datetime, timedelta

app = Flask(__name__)
CORS(app)

app.secret_key = "lav_emergency_project_secret_2026"
app.permanent_session_lifetime = timedelta(days=7)

# ---------------- DATABASE CONNECTING CODE ----------------
def get_database_connection():
    return mysql.connector.connect(
        host=os.getenv("DB_host"),
        user=os.getenv("DB_user"),
        password=os.getenv("DB_password"),
        database=os.getenv("DB_Name")
    )

# ---------------- USER LOGOUT  ----------------
@app.route("/user-logout")
def user_logout():
    session.pop("user_id", None)
    session.pop("user_email", None)
    session.pop("role", None)
    return redirect("/")

# ---------------- HOME ----------------
@app.route("/")
def register_page():
    return render_template("helpmate.html",
    data_client_id=os.getenv("data_client_id"))



# ---------------- USER ALERT PAGE REDIRECT ----------------
@app.route("/alert")
def alert_page():
    if "user_id" not in session:
        return redirect("/")
    print("SESSION DATA:", session)
    return render_template("alertpage.html")


# ---------------- ADMIN RECEIVER PAGE REDIRECT ----------------
@app.route("/receiver")
def receiver_page():
    if "admin_logged_in" not in session:
        return redirect("/admin")
    return render_template("reciever.html")

# ---------------- GOOGLE OAUTH LOGIN ----------------
@app.route("/google-login", methods=["POST"])
def google_login():
    try:
        data = request.json
        token = data.get("credential")
        phone = data.get("phone")

        if not token:
            return jsonify({"status": "error"})

        idinfo = id_token.verify_oauth2_token(
            token,
            grequests.Request(),
            "324672906649-f9n2v9hgruqqbsltshvi46350fg762fb.apps.googleusercontent.com",
            clock_skew_in_seconds=15
        )

        email = idinfo["email"]
        name = idinfo["name"]
        google_id = idinfo["sub"]

        db = get_database_connection()
        cursor = db.cursor()

        role = "user"

        cursor.execute("""
            SELECT User_ID FROM user 
            WHERE Google_ID=%s OR Email_ID=%s
        """, (google_id, email))

        user = cursor.fetchone()

        if not user:
            cursor.execute("""
                INSERT INTO user 
                (Name, Phone_Number, Email_ID, Password, Role, Google_ID)
                VALUES (%s,%s,%s,%s,%s,%s)
            """, (name, phone, email, "google_auth", role, google_id))
            db.commit()

            cursor.execute("SELECT User_ID FROM user WHERE Google_ID=%s", (google_id,))
            user = cursor.fetchone()
        else:
            cursor.execute("""
                UPDATE user 
                SET Google_ID=%s, Phone_Number=%s
                WHERE Email_ID=%s
            """, (google_id, phone, email))
            db.commit()

        session.permanent = True
        session["user_id"] = user[0]
        session["user_email"] = email
        session["role"] = role

        # Save login history
        ip_address = request.remote_addr
        device_info = request.headers.get("User-Agent")

        cursor.execute("""
            INSERT INTO login_history (User_ID, IP_Address, Device_Info)
            VALUES (%s,%s,%s)
        """, (user[0], ip_address, device_info))

        db.commit()
        cursor.close()
        db.close()

        return jsonify({"status": role})

    except Exception as e:
        print("GOOGLE LOGIN ERROR:", e)
        return jsonify({"status": "error"})

# ---------------- SEND ALERT TO RECEIVER ----------------
@app.route("/send-alert", methods=["POST"])
def send_alert():
    if "user_id" not in session:
        return jsonify({"status": "unauthorized"})

    try:
        data = request.json
        emergency_type = data.get("emergency_type")
        alert_type = data.get("type")
        address = data.get("address")
        coordinates = data.get("coordinates")
        description = data.get("description")
        priority = data.get("priority")

        db = get_database_connection()
        cursor = db.cursor()

        cursor.execute("""
INSERT INTO emergencyalerts
(Alert_Type, Emergency_Type, Address, Coordinates, Description, Status, User_ID, IP_Address, Priority)
VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
""",(
alert_type,
emergency_type,
address,
coordinates,
description,
"pending",
session["user_id"],
request.remote_addr,
priority
))
        db.commit()
        cursor.close()
        db.close()
        print("Alert Created At:", datetime.now())

        return jsonify({"status": "success"})

    except Exception as e:
        print("ALERT ERROR:", e)
        return jsonify({"status": "error"})

@app.route("/update-live-location", methods=["POST"])
def update_live_location():
    if "user_id" not in session:
        return jsonify({"status": "unauthorized"})

    try:
        data = request.get_json()
        address = data.get("address")
        coordinates = data.get("coordinates")

        if not coordinates:
            return jsonify({"status": "error"})

        db = get_database_connection()
        cursor = db.cursor()

        cursor.execute("""
            UPDATE emergencyalerts
            SET Address = %s, Coordinates = %s
            WHERE User_ID = %s
              AND Status IN ('pending', 'accepted')
        """, (address, coordinates, session["user_id"]))

        db.commit()
        updated_rows = cursor.rowcount

        cursor.close()
        db.close()

        return jsonify({
            "status": "success",
            "updated": updated_rows
        })

    except Exception as e:
        print("LIVE LOCATION UPDATE ERROR:", e)
        return jsonify({"status": "error"})

# ---------------- ADMIN LOGIN PAGE ----------------
@app.route("/admin")
def admin_page():
    return render_template("admin_login.html")

@app.route("/admin-login", methods=["POST"])
def admin_login():
    try:
        data = request.get_json()
        email = data.get("email")
        password = data.get("password")

        db = get_database_connection()
        cursor = db.cursor()

        cursor.execute(
            "SELECT Admin_ID, Name, Password, Role FROM admin1 WHERE Email_ID=%s",
            (email,)
        )

        admin = cursor.fetchone()

        if admin and check_password_hash(admin[2], password):
            session["admin_logged_in"] = True
            session["admin_name"] = admin[1]
            session["admin_role"] = admin[3]
            cursor.close()
            db.close()
            return jsonify({"status": "success"})

        cursor.close()
        db.close()
        return jsonify({"status": "error"})

    except Exception as e:
        print("ADMIN LOGIN ERROR:", e)
        return jsonify({"status": "error"})

# ---------------- ADMIN LOGOUT FUNCTION ----------------
@app.route("/admin-logout")
def admin_logout():
    session.pop("admin_logged_in", None)
    session.pop("admin_name", None)
    session.pop("admin_role", None)
    return redirect("/admin")
@app.route("/nearby-services")
def nearby_services():

    lat = float(request.args.get('lat'))
    lng = float(request.args.get('lng'))

    db = get_database_connection()
    cursor = db.cursor(dictionary=True)

    query = """
    SELECT service_id, service_name, service_type, phone_number, address, latitude, longitude,
    (
      6371 * ACOS(
        COS(RADIANS(%s)) *
        COS(RADIANS(latitude)) *
        COS(RADIANS(longitude) - RADIANS(%s)) +
        SIN(RADIANS(%s)) *
        SIN(RADIANS(latitude))
      )
    ) AS distance
    FROM emergency_services
    WHERE is_active = 1
    ORDER BY distance ASC
    LIMIT 8
    """

    cursor.execute(query, (lat, lng, lat))
    services = cursor.fetchall()

    cursor.close()
    db.close()

    return jsonify(services)
@app.route("/get-alerts")
def get_alerts():

    if "admin_logged_in" not in session:
        return jsonify([])

    role = session.get("admin_role")

    db = get_database_connection()
    cursor = db.cursor(dictionary=True)

    cursor.execute("""
        SELECT a.*, 
               u.Name AS user_name,
               u.Phone_Number AS user_phone,
               u.Email_ID AS user_email
        FROM emergencyalerts a
        JOIN user u ON a.User_ID = u.User_ID
        WHERE a.Alert_Type=%s OR a.Alert_Type='all'
        ORDER BY a.Created_At DESC
    """, (role,))

    alerts = cursor.fetchall()

    cursor.close()
    db.close()

    return jsonify(alerts)

@app.route("/get-user-alert-status")
def get_user_alert_status():

    if "user_id" not in session:
        return jsonify({})

    db = get_database_connection()
    cursor = db.cursor(dictionary=True)

    cursor.execute("""
        SELECT Alert_ID, Status
        FROM emergencyalerts
        WHERE User_ID = %s
        ORDER BY Created_At DESC
        LIMIT 1
    """, (session["user_id"],))

    alert = cursor.fetchone()

    cursor.close()
    db.close()

    return jsonify(alert if alert else {})
@app.route("/update-alert-status", methods=["POST"])
def update_alert_status():

    if "admin_logged_in" not in session:
        return jsonify({"status": "unauthorized"})

    try:
        data = request.get_json()
        alert_id = data.get("id")
        new_status = data.get("status")

        db = get_database_connection()
        cursor = db.cursor()

        cursor.execute("""
            UPDATE emergencyalerts
            SET Status = %s
            WHERE Alert_ID = %s
        """, (new_status, alert_id))

        db.commit()

        cursor.close()
        db.close()

        return jsonify({"status": "success"})

    except Exception as e:
        print("UPDATE ERROR:", e)
        return jsonify({"status": "error"})
# ---------------- MAIN ----------------
if __name__ == "__main__":
    app.run(debug=False)
