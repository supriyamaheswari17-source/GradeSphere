
from flask import Flask, render_template, request, session, redirect, url_for,send_file,flash
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from werkzeug.security import generate_password_hash, check_password_hash
import mysql.connector
import os
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "gradesphere-local-secret-key")

def get_db_connection():
    print("TiDB username received:", repr(os.getenv("DB_USER")))
    return mysql.connector.connect(
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", 4000)),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
        ssl_verify_cert=True,
        ssl_verify_identity=True
    )
    
@app.route("/")
def home():
    return render_template("index.html")


@app.route("/student-login", methods=["GET", "POST"])
def student_login():
    if request.method == "POST":
        register_no = request.form["register_no"]
        password = request.form["password"]

        try:
            connection = get_db_connection()
            cursor = connection.cursor()

            cursor.execute(
                """SELECT id, register_no, name, department, year, password
                FROM students WHERE register_no = %s""",
                (register_no,)
            )

            student = cursor.fetchone()

            cursor.close()
            connection.close()

            if student and check_password_hash(student[5], password):
                session["student_id"] = student[0]
                return redirect(url_for("student_dashboard"))

            return "Invalid register number or password."

        except Exception:
            return "Login could not be completed. Please try again."

    return render_template("student_login.html")

@app.route("/student-register", methods=["GET", "POST"])
def student_register():
    if request.method == "POST":
        register_no = request.form["register_no"]
        name = request.form["name"]
        password = generate_password_hash(request.form["password"])
        department = request.form["department"]
        year = request.form["year"]

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor()

            cursor.execute(
                """INSERT INTO students
                (register_no, name, password, department, year)
                VALUES (%s, %s, %s, %s, %s)""",
                (register_no, name, password, department, year)
            )

            student_id = cursor.lastrowid
            connection.commit()

            session["student_id"] = student_id

            return redirect(url_for("student_dashboard"))

        except mysql.connector.IntegrityError:
            return "This register number is already registered."

        except Exception as e:
            if connection:
                connection.rollback()
            print("REGISTRATION ERROR:", repr(e))
            return "Registration failed. Please try again."

        finally:
            if cursor:
                cursor.close()
            if connection:
                connection.close()

    return render_template("student_register.html")


@app.route("/student-dashboard")
def student_dashboard():
    if "student_id" not in session:
        return redirect(url_for("student_login"))

    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute(
        """SELECT register_no, name, department, year
        FROM students WHERE id = %s""",
        (session["student_id"],)
    )

    student = cursor.fetchone()

    if not student:
        cursor.close()
        connection.close()
        session.clear()
        return redirect(url_for("student_login"))

    cursor.execute(
        """SELECT subject, marks, max_marks, semester
        FROM results WHERE student_id = %s
        ORDER BY semester, subject""",
        (session["student_id"],)
    )

    results = cursor.fetchall()

    semesters = {}

    for result in results:
        semester = result[3]

        if semester not in semesters:
            semesters[semester] = []

        semesters[semester].append(result)

    cursor.close()
    connection.close()

    return render_template(
        "dashboard.html",
        student=student,
        results=results,
        semesters=semesters
    )
@app.route("/admin-login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        try:
            connection = get_db_connection()
            cursor = connection.cursor()

            cursor.execute(
                "SELECT id, password FROM admins WHERE username = %s",
                (username,)
            )

            admin = cursor.fetchone()

            cursor.close()
            connection.close()

            if admin and check_password_hash(admin[1], password):
                session["admin_id"] = admin[0]
                return redirect(url_for("admin_dashboard"))

            return "Invalid admin username or password."

        except Exception as e:
            print("ADMIN LOGIN ERROR:", repr(e))
            return "Admin login could not be completed."

    return render_template("admin_login.html")

@app.route("/admin-dashboard")
def admin_dashboard():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    return render_template("admin_dashboard.html")


@app.route("/add-result", methods=["GET", "POST"])
def add_result():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    if request.method == "POST":
        register_no = request.form["register_no"]
        subject = request.form["subject"]
        marks = int(request.form["marks"])
        semester = int(request.form["semester"])

        if marks < 0 or marks > 100 or semester < 1 or semester > 8:
            return "Invalid marks or semester."

        connection = None
        cursor = None

        try:
            connection = get_db_connection()
            cursor = connection.cursor()

            cursor.execute(
                "SELECT id FROM students WHERE register_no = %s",
                (register_no,)
            )
            student = cursor.fetchone()

            if not student:
                return "Student register number not found."

            cursor.execute(
                """INSERT INTO results
                (student_id, subject, marks, max_marks, semester)
                VALUES (%s, %s, 100, 100, %s)""",
                (student[0], subject, semester)
            )

            connection.commit()

            flash("Student result added successfully!", "success")
            return redirect(url_for("admin_dashboard"))

        except Exception as e:
            if connection:
                connection.rollback()
            print("ADD RESULT ERROR:", repr(e))
            return "Unable to save result. Please check the database."

        finally:
            if cursor:
                cursor.close()
            if connection:
                connection.close()

    return render_template("add_result.html")


@app.route("/edit-result", methods=["GET", "POST"])
def edit_result():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    if request.method == "POST":
        result_id = request.form["result_id"]
        marks = int(request.form["marks"])

        if marks < 0 or marks > 100:
            return "Invalid marks."

        connection = get_db_connection()
        cursor = connection.cursor()

        try:
            cursor.execute(
                "UPDATE results SET marks = %s WHERE id = %s",
                (marks, result_id)
            )

            connection.commit()

            if cursor.rowcount == 0:
                flash("Result ID not found!", "error")
            else:
                flash("Student result updated successfully!", "success")

        except Exception as e:
            connection.rollback()
            print("EDIT RESULT ERROR:", repr(e))
            flash("Unable to update result.", "error")

        finally:
            cursor.close()
            connection.close()

        return redirect(url_for("admin_dashboard"))

    return render_template("edit_result.html")

@app.route("/delete-result/<int:result_id>", methods=["POST"])
def delete_result(result_id):

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        cursor.execute(
            "DELETE FROM results WHERE id = %s",
            (result_id,)
        )

        connection.commit()

        if cursor.rowcount == 0:
            flash("Result ID not found!", "error")
        else:
            flash("Student result deleted successfully!", "success")

        return redirect(url_for("admin_dashboard"))

    except Exception as e:
        connection.rollback()
        print("DELETE RESULT ERROR:", repr(e))
        flash("Unable to delete result.", "error")
        return redirect(url_for("admin_dashboard"))

    finally:
        cursor.close()
        connection.close()

@app.route("/delete-result", methods=["GET"])
def delete_result_page():
    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    return render_template("delete_result.html")

@app.route("/view-results")
def view_results():

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    search = request.args.get("search", "").strip()

    connection = get_db_connection()
    cursor = connection.cursor()

    query = """
        SELECT results.id,
               students.register_no,
               students.name,
               results.subject,
               results.marks,
               results.semester
        FROM results
        JOIN students
        ON results.student_id = students.id
    """

    if search:
        query += " WHERE students.register_no LIKE %s"
        cursor.execute(query + " ORDER BY students.register_no, results.semester",
                       ("%" + search + "%",))
    else:
        cursor.execute(query + " ORDER BY students.register_no, results.semester")

    results = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "view_results.html",
        results=results,
        search=search
    )    
@app.route("/admin-logout")
def admin_logout():
    session.pop("admin_id", None)
    return redirect(url_for("admin_login"))

@app.route("/download-result")
def download_result():

    # Check student login
    if "student_id" not in session:
        return redirect(url_for("student_login"))

    connection = get_db_connection()
    cursor = connection.cursor()

    try:
        # Fetch student details
        cursor.execute(
            """SELECT register_no, name, department, year
            FROM students WHERE id = %s""",
            (session["student_id"],)
        )

        student = cursor.fetchone()

        if not student:
            session.clear()
            return redirect(url_for("student_login"))

        # Fetch academic results
        cursor.execute(
            """SELECT subject, marks, max_marks, semester
            FROM results
            WHERE student_id = %s
            ORDER BY semester, subject""",
            (session["student_id"],)
        )

        results = cursor.fetchall()

    finally:
        cursor.close()
        connection.close()

    if not results:
        return "No results available to download.", 404

    # Create PDF in memory
    pdf_buffer = BytesIO()

    document = SimpleDocTemplate(
        pdf_buffer,
        pagesize=A4,
        rightMargin=40,
        leftMargin=40,
        topMargin=40,
        bottomMargin=40
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "CollegeTitle",
        parent=styles["Title"],
        fontSize=16,
        textColor=colors.HexColor("#153a70"),
        alignment=TA_CENTER
    )

    subtitle_style = ParagraphStyle(
        "Subtitle",
        parent=styles["Normal"],
        alignment=TA_CENTER,
        fontSize=11
    )

    elements = []

    elements.append(
        Paragraph(
            "PSN INSTITUTE OF HIGHER EDUCATION AND RESEARCH(PSN IHER)",
            title_style
        )
    )

    elements.append(Spacer(1, 8))

    elements.append(
        Paragraph("Student Result Report", subtitle_style)
    )

    elements.append(Spacer(1, 25))

    # Student information
    student_data = [
        ["Student Name", str(student[1])],
        ["Register Number", str(student[0])],
        ["Department", str(student[2])],
        ["Year", str(student[3])]
    ]

    student_table = Table(
        student_data,
        colWidths=[150, 300]
    )

    student_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#dce8fa")),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.black),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("PADDING", (0, 0), (-1, -1), 9),
    ]))

    elements.append(student_table)
    elements.append(Spacer(1, 25))

    # Group results by semester
    semesters = {}

    for result in results:
        semester = result[3]

        if semester not in semesters:
            semesters[semester] = []

        semesters[semester].append(result)

    overall_obtained = 0
    overall_maximum = 0

    # Generate semester-wise tables
    for semester, semester_results in semesters.items():

        elements.append(
            Paragraph(
                f"Semester {semester}",
                styles["Heading2"]
            )
        )

        table_data = [
            ["Subject", "Marks", "Maximum Marks", "Status"]
        ]

        semester_obtained = 0
        semester_maximum = 0

        for result in semester_results:

            subject = str(result[0])
            marks = float(result[1])
            maximum = float(result[2])

            semester_obtained += marks
            semester_maximum += maximum

            overall_obtained += marks
            overall_maximum += maximum

            # Illustrative pass threshold: 40
            status = "PASS" if marks >= 40 else "FAIL"

            table_data.append([
                subject,
                f"{marks:g}",
                f"{maximum:g}",
                status
            ])

        table_data.append([
            "Total",
            f"{semester_obtained:g}",
            f"{semester_maximum:g}",
            ""
        ])

        result_table = Table(
            table_data,
            colWidths=[180, 85, 100, 85]
        )

        result_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0),
             colors.HexColor("#153a70")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("BACKGROUND", (0, -1), (-1, -1),
             colors.HexColor("#dce8fa")),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("ALIGN", (1, 1), (-1, -1), "CENTER"),
            ("PADDING", (0, 0), (-1, -1), 8),
        ]))

        elements.append(result_table)
        elements.append(Spacer(1, 10))

        if semester_maximum > 0:
            percentage = (
                semester_obtained / semester_maximum
            ) * 100

            elements.append(
                Paragraph(
                    f"Semester Percentage: {percentage:.2f}%",
                    styles["Normal"]
                )
            )

        elements.append(Spacer(1, 20))

    # Overall summary
    elements.append(
        Paragraph("Overall Academic Summary", styles["Heading2"])
    )

    elements.append(
        Paragraph(
            f"Total Marks: {overall_obtained:g} / {overall_maximum:g}",
            styles["Normal"]
        )
    )

    if overall_maximum > 0:

        overall_percentage = (
            overall_obtained / overall_maximum
        ) * 100

        elements.append(
            Paragraph(
                f"Overall Percentage: {overall_percentage:.2f}%",
                styles["Normal"]
            )
        )

    elements.append(Spacer(1, 25))

    elements.append(
        Paragraph(
            "Generated by GradeSphere - Student Result Management Portal",
            subtitle_style
        )
    )

    # Build PDF
    document.build(elements)

    pdf_buffer.seek(0)

    return send_file(
        pdf_buffer,
        mimetype="application/pdf",
        as_attachment=True,
        download_name="GradeSphere_Result.pdf"
    )
@app.route("/statistics")
def statistics():

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute("SELECT COUNT(*) FROM students")
    total_students = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM results")
    total_results = cursor.fetchone()[0]

    cursor.execute("SELECT AVG(marks) FROM results")
    average_marks = cursor.fetchone()[0] or 0

    cursor.execute(
        "SELECT COUNT(DISTINCT student_id) FROM results"
    )
    students_with_results = cursor.fetchone()[0]

    cursor.close()
    connection.close()

    return render_template(
        "statistics.html",
        total_students=total_students,
        total_results=total_results,
        average_marks=round(float(average_marks), 2),
        students_with_results=students_with_results
    )
@app.route("/student-profile")
def student_profile():

    if "student_id" not in session:
        return redirect(url_for("student_login"))

    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute(
        """SELECT register_no, name, department, year
           FROM students
           WHERE id = %s""",
        (session["student_id"],)
    )

    student = cursor.fetchone()

    cursor.close()
    connection.close()

    if not student:
        return "Student profile not found."

    return render_template(
        "student_profile.html",
        student=student
    )
@app.route("/change-password", methods=["GET", "POST"])
def change_password():

    if "student_id" not in session:
        return redirect(url_for("student_login"))

    if request.method == "POST":
        current_password = request.form["current_password"]
        new_password = request.form["new_password"]

        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute(
            "SELECT password FROM students WHERE id = %s",
            (session["student_id"],)
        )

        student = cursor.fetchone()

        if student and check_password_hash(student[0], current_password):

            if len(new_password) < 8:
                cursor.close()
                connection.close()
                return "New password must contain at least 8 characters."

            hashed_password = generate_password_hash(new_password)

            cursor.execute(
                "UPDATE students SET password = %s WHERE id = %s",
                (hashed_password, session["student_id"])
            )

            connection.commit()
            cursor.close()
            connection.close()

            return "Password changed successfully!"

        cursor.close()
        connection.close()
        return "Current password is incorrect."

    return render_template("change_password.html")
@app.route("/admin-profile")
def admin_profile():

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT id, username FROM admins WHERE id = %s",
        (session["admin_id"],)
    )

    admin = cursor.fetchone()

    cursor.close()
    connection.close()

    if not admin:
        return "Admin profile not found."

    return render_template(
        "admin_profile.html",
        admin=admin
    )
@app.route("/admin-change-password", methods=["GET", "POST"])
def admin_change_password():

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    if request.method == "POST":
        current_password = request.form["current_password"]
        new_password = request.form["new_password"]

        if len(new_password) < 8:
            return "New password must contain at least 8 characters."

        connection = get_db_connection()
        cursor = connection.cursor()

        cursor.execute(
            "SELECT password FROM admins WHERE id = %s",
            (session["admin_id"],)
        )

        admin = cursor.fetchone()

        if admin and check_password_hash(admin[0], current_password):
            hashed_password = generate_password_hash(new_password)

            cursor.execute(
                "UPDATE admins SET password = %s WHERE id = %s",
                (hashed_password, session["admin_id"])
            )

            connection.commit()
            cursor.close()
            connection.close()

            return "Admin password changed successfully!"

        cursor.close()
        connection.close()
        return "Current password is incorrect."

    return render_template("admin_change_password.html")
@app.route("/view-students")
def view_students():

    if "admin_id" not in session:
        return redirect(url_for("admin_login"))

    connection = get_db_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT id, register_no, name, department, year
        FROM students
        ORDER BY register_no
    """)

    students = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "view_students.html",
        students=students
    )
@app.route("/student-logout")
def student_logout():

    session.pop("student_id", None)

    return redirect(url_for("home"))

@app.route("/db-test")
def db_test():
    try:
        connection = get_db_connection()
        connection.close()
        return "GradeSphere MySQL Connected Successfully!"
    except Exception as e:
        return f"Database connection failed: {e}"

if __name__ == "__main__":
    app.run(debug=True)
