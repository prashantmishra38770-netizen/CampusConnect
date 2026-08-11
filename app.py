import os
import sqlite3
from dotenv import load_dotenv
from pathlib import Path

from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify

load_dotenv()

app = Flask(__name__)
app.secret_key = "campusconnect-project-key"

DB = Path(__file__).with_name("campusconnect.db")
UPLOAD_FOLDER = Path(__file__).with_name("uploads")
UPLOAD_FOLDER.mkdir(exist_ok=True)

ALLOWED_FILES = {"pdf", "doc", "docx", "ppt", "pptx", "txt", "png", "jpg", "jpeg"}


def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db()

    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        branch TEXT DEFAULT 'CSE',
        semester TEXT DEFAULT '3rd Semester'
    );

    CREATE TABLE IF NOT EXISTS assignments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        title TEXT NOT NULL,
        subject TEXT NOT NULL,
        due_date TEXT,
        status TEXT DEFAULT 'Pending'
    );

    CREATE TABLE IF NOT EXISTS attendance (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        subject TEXT NOT NULL,
        attended INTEGER DEFAULT 0,
        total INTEGER DEFAULT 0
    );

    CREATE TABLE IF NOT EXISTS timetable (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        day TEXT,
        time TEXT,
        subject TEXT,
        room TEXT
    );

    CREATE TABLE IF NOT EXISTS notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        title TEXT,
        subject TEXT,
        filename TEXT
    );

    CREATE TABLE IF NOT EXISTS planner (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        task TEXT,
        status TEXT DEFAULT 'Pending'
    );

    CREATE TABLE IF NOT EXISTS notices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT,
        body TEXT,
        tag TEXT
    );
    """)

    count = conn.execute(
        "SELECT COUNT(*) FROM notices"
    ).fetchone()[0]

    if count == 0:
        conn.executemany(
            "INSERT INTO notices(title, body, tag) VALUES (?, ?, ?)",
            [
                (
                    "Internal Assessment",
                    "Prepare unit-wise notes and previous year questions.",
                    "Study"
                ),
                (
                    "Project Submission",
                    "Keep your project report and presentation ready.",
                    "Project"
                ),
                (
                    "Placement Preparation",
                    "Practice DSA, aptitude and core CS subjects.",
                    "Career"
                )
            ]
        )

    conn.commit()
    conn.close()


def logged_in():
    return "user_id" in session


def get_user():
    if not logged_in():
        return None

    conn = db()

    user = conn.execute(
        "SELECT * FROM users WHERE id=?",
        (session["user_id"],)
    ).fetchone()

    conn.close()

    return user


@app.context_processor
def global_data():
    return {
        "current_user": get_user()
    }


# ---------------- LOGIN ----------------

@app.route("/")
def index():
    if logged_in():
        return redirect(url_for("dashboard"))

    return render_template("login.html")


@app.post("/register")
def register():

    name = request.form["name"].strip()
    email = request.form["email"].strip()
    password = request.form["password"]

    conn = db()

    try:

        cursor = conn.execute(
            """
            INSERT INTO users(name,email,password)
            VALUES(?,?,?)
            """,
            (name, email, password)
        )

        conn.commit()

        session["user_id"] = cursor.lastrowid

    except sqlite3.IntegrityError:

        flash("Email already registered.")

        conn.close()

        return redirect(url_for("index"))

    conn.close()

    return redirect(url_for("dashboard"))


@app.post("/login")
def login():

    email = request.form["email"]
    password = request.form["password"]

    conn = db()

    user = conn.execute(
        """
        SELECT * FROM users
        WHERE email=? AND password=?
        """,
        (email, password)
    ).fetchone()

    conn.close()

    if not user:

        flash("Invalid email or password.")

        return redirect(url_for("index"))

    session["user_id"] = user["id"]

    return redirect(url_for("dashboard"))


@app.get("/logout")
def logout():

    session.clear()

    return redirect(url_for("index"))


# ---------------- DASHBOARD ----------------

@app.route("/dashboard")
def dashboard():

    if not logged_in():
        return redirect(url_for("index"))

    conn = db()

    assignments = conn.execute(
        """
        SELECT * FROM assignments
        WHERE user_id=?
        ORDER BY due_date
        """,
        (session["user_id"],)
    ).fetchall()

    attendance = conn.execute(
        """
        SELECT * FROM attendance
        WHERE user_id=?
        """,
        (session["user_id"],)
    ).fetchall()

    notices = conn.execute(
        "SELECT * FROM notices ORDER BY id DESC"
    ).fetchall()

    conn.close()

    if attendance:

        percentages = []

        for row in attendance:

            if row["total"] > 0:
                percentages.append(
                    row["attended"] / row["total"] * 100
                )

        attendance_average = round(
            sum(percentages) / len(percentages), 1
        ) if percentages else 0

    else:
        attendance_average = 0

    return render_template(
        "dashboard.html",
        assignments=assignments,
        attendance=attendance,
        attendance_avg=attendance_average,
        notices=notices
    )


# ---------------- ASSIGNMENTS ----------------

@app.post("/assignment/add")
def add_assignment():

    conn = db()

    conn.execute(
        """
        INSERT INTO assignments
        (user_id,title,subject,due_date)
        VALUES(?,?,?,?)
        """,
        (
            session["user_id"],
            request.form["title"],
            request.form["subject"],
            request.form["due_date"]
        )
    )

    conn.commit()
    conn.close()

    return redirect(url_for("dashboard"))


@app.post("/assignment/<int:item_id>/toggle")
def toggle_assignment(item_id):

    conn = db()

    row = conn.execute(
        """
        SELECT status FROM assignments
        WHERE id=? AND user_id=?
        """,
        (item_id, session["user_id"])
    ).fetchone()

    if row:

        new_status = (
            "Completed"
            if row["status"] == "Pending"
            else "Pending"
        )

        conn.execute(
            "UPDATE assignments SET status=? WHERE id=?",
            (new_status, item_id)
        )

        conn.commit()

    conn.close()

    return redirect(url_for("dashboard"))


# ---------------- ATTENDANCE ----------------

@app.route("/attendance", methods=["GET", "POST"])
def attendance():

    if request.method == "POST":

        conn = db()

        conn.execute(
            """
            INSERT INTO attendance
            (user_id,subject,attended,total)
            VALUES(?,?,?,?)
            """,
            (
                session["user_id"],
                request.form["subject"],
                request.form["attended"],
                request.form["total"]
            )
        )

        conn.commit()
        conn.close()

        return redirect(url_for("attendance"))

    conn = db()

    rows = conn.execute(
        """
        SELECT * FROM attendance
        WHERE user_id=?
        """,
        (session["user_id"],)
    ).fetchall()

    conn.close()

    return render_template(
        "attendance.html",
        rows=rows
    )


# ---------------- TIMETABLE ----------------

@app.route("/timetable", methods=["GET", "POST"])
def timetable():

    if request.method == "POST":

        conn = db()

        conn.execute(
            """
            INSERT INTO timetable
            (user_id,day,time,subject,room)
            VALUES(?,?,?,?,?)
            """,
            (
                session["user_id"],
                request.form["day"],
                request.form["time"],
                request.form["subject"],
                request.form["room"]
            )
        )

        conn.commit()
        conn.close()

        return redirect(url_for("timetable"))

    conn = db()

    rows = conn.execute(
        """
        SELECT * FROM timetable
        WHERE user_id=?
        ORDER BY id DESC
        """,
        (session["user_id"],)
    ).fetchall()

    conn.close()

    return render_template(
        "timetable.html",
        rows=rows
    )


# ---------------- RESOURCES ----------------

@app.route("/resources")
def resources():

    conn = db()

    notes = conn.execute(
        """
        SELECT * FROM notes
        WHERE user_id=?
        ORDER BY id DESC
        """,
        (session["user_id"],)
    ).fetchall()

    conn.close()

    return render_template(
        "resources.html",
        notes=notes
    )


@app.post("/notes/upload")
def upload_notes():

    file = request.files.get("file")

    if not file or file.filename == "":
        flash("Please select a file.")
        return redirect(url_for("resources"))

    extension = file.filename.rsplit(
        ".", 1
    )[-1].lower()

    if extension not in ALLOWED_FILES:
        flash("File type is not supported.")
        return redirect(url_for("resources"))

    filename = secure_filename(file.filename)

    file.save(
        UPLOAD_FOLDER / filename
    )

    conn = db()

    conn.execute(
        """
        INSERT INTO notes
        (user_id,title,subject,filename)
        VALUES(?,?,?,?)
        """,
        (
            session["user_id"],
            request.form["title"],
            request.form["subject"],
            filename
        )
    )

    conn.commit()
    conn.close()

    return redirect(url_for("resources"))


@app.get("/uploads/<filename>")
def download_file(filename):

    from flask import send_from_directory

    return send_from_directory(
        UPLOAD_FOLDER,
        filename,
        as_attachment=True
    )


# ---------------- STUDY PLANNER ----------------

@app.route("/planner", methods=["GET", "POST"])
def planner():

    if request.method == "POST":

        conn = db()

        conn.execute(
            """
            INSERT INTO planner(user_id,task)
            VALUES(?,?)
            """,
            (
                session["user_id"],
                request.form["task"]
            )
        )

        conn.commit()
        conn.close()

    conn = db()

    tasks = conn.execute(
        """
        SELECT * FROM planner
        WHERE user_id=?
        ORDER BY id DESC
        """,
        (session["user_id"],)
    ).fetchall()

    conn.close()

    return render_template(
        "planner.html",
        tasks=tasks
    )


# ---------------- TOOLS ----------------

@app.route("/tools")
def tools():

    return render_template("tools.html")


# ---------------- PLACEMENTS ----------------

@app.route("/placements")
def placements():

    return render_template(
        "placements.html"
    )


# ---------------- NOTICES ----------------

@app.route("/notices")
def notices():

    conn = db()

    rows = conn.execute(
        "SELECT * FROM notices ORDER BY id DESC"
    ).fetchall()

    conn.close()

    return render_template(
        "notices.html",
        notices=rows
    )


# ---------------- PROFILE ----------------

@app.route("/profile")
def profile():

    return render_template(
        "profile.html",
        user=get_user()
    )


# ---------------- AI ASSISTANT ----------------

@app.post("/ai")
def ai():

    data = request.get_json()

    question = data.get(
        "prompt",
        ""
    ).strip()

    if not question:

        return jsonify({
            "answer": "Please ask a question."
        })

    api_key = os.environ.get(
        "GEMINI_API_KEY"
    )

    if not api_key:

        return jsonify({
            "answer":
            "AI Assistant is ready, but Gemini API key is not configured yet."
        })

    try:

        from google import genai

        client = genai.Client(
            api_key=api_key
        )

        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=(
                "You are CampusConnect AI Study Assistant. "
                "Explain concepts clearly for a B.Tech CSE student.\n\n"
                "Student question:\n"
                + question
            )
        )

        return jsonify({
            "answer": response.text
        })

    except Exception:

        return jsonify({
            "answer":
            "AI request failed. Check your API key and internet connection."
        })


if __name__ == "__main__":

    init_db()

    app.run(
        debug=True
    )

