from fastapi import FastAPI, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from typing import List
import mysql.connector
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import os, shutil, csv, io
from datetime import date
# FastAPI setup & CORS
app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
os.makedirs("uploads", exist_ok=True)
app.mount("/static",  StaticFiles(directory="static"),  name="static")
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")
# Email configuration
EMAIL_HOST     = "smtp.gmail.com"
EMAIL_PORT     = 587
EMAIL_USER     = "n220962@rguktn.ac.in"
EMAIL_PASSWORD = "VETAPALEM"
def send_email(to: str, subject: str, body: str):
    try:
        msg = MIMEMultipart()
        msg["From"]    = EMAIL_USER
        msg["To"]      = to
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "html"))
        server = smtplib.SMTP(EMAIL_HOST, EMAIL_PORT)
        server.starttls()
        server.login(EMAIL_USER, EMAIL_PASSWORD)
        server.sendmail(EMAIL_USER, to, msg.as_string())
        server.quit()
    except Exception as e:
        print(f"Email error: {e}")
# Page routes
@app.get("/")
def home():           return FileResponse("templates/login.html")
@app.get("/login")
def login_page():     return FileResponse("templates/login.html")
@app.get("/register")
def register_page():  return FileResponse("templates/register.html")
@app.get("/reset")
def reset_page():     return FileResponse("templates/reset.html")
@app.get("/student")
def student_page():   return FileResponse("student.html")
@app.get("/teacher")
def teacher_page():   return FileResponse("teacher.html")
# Database connection
def db():
    return mysql.connector.connect(
        host="localhost", user="root",
        password="1234",
        database="leaveapp"
    )
# Pydantic models
class User(BaseModel):
    id_number: str; name: str; email: str; password: str; role: str; parent_email: str = ""
class Login(BaseModel):
    id_number: str; password: str
class Reset(BaseModel):
    id_number: str; new_password: str
class Status(BaseModel):
    status: str; remark: str = ""
class BulkStatus(BaseModel):
    leave_ids: List[int]
    status: str
    remark: str = ""
class AttendanceRecord(BaseModel):
    student_id: str
    date: str
    status: str
    note: str = ""
class NotificationRead(BaseModel):
    leave_id: int
    student_id: str
# Register new user
@app.post("/register")
def register(u: User):
    con = db(); cur = con.cursor()
    cur.execute("SELECT id_number FROM users WHERE id_number=%s", (u.id_number,))
    if cur.fetchone(): con.close(); return {"error": "ID already exists"}
    cur.execute("INSERT INTO users VALUES (%s,%s,%s,%s,%s,%s)",
                (u.id_number, u.name, u.email, u.password, u.role, u.parent_email))
    if u.role == "Student":
        cur.execute("INSERT IGNORE INTO leave_balance (student_id) VALUES (%s)", (u.id_number,))
    con.commit(); con.close()
    return {"role": u.role, "name": u.name, "id_number": u.id_number}
# Login
@app.post("/login")
def login(u: Login):
    con = db(); cur = con.cursor()
    cur.execute("SELECT * FROM users WHERE id_number=%s AND password=%s", (u.id_number, u.password))
    row = cur.fetchone(); con.close()
    if not row: return {"error": "Invalid ID or password"}
    return {"id_number": row[0], "name": row[1], "role": row[4]}
# Reset password
@app.post("/reset-password")
def reset(u: Reset):
    con = db(); cur = con.cursor()
    cur.execute("SELECT id_number FROM users WHERE id_number=%s", (u.id_number,))
    if not cur.fetchone(): con.close(); return {"error": "ID not found"}
    cur.execute("UPDATE users SET password=%s WHERE id_number=%s", (u.new_password, u.id_number))
    con.commit(); con.close()
    return {"message": "Password reset successful"}
# Leave balance for a student
@app.get("/leave-balance/{student_id}")
def get_balance(student_id: str):
    con = db(); cur = con.cursor()
    cur.execute("INSERT IGNORE INTO leave_balance (student_id) VALUES (%s)", (student_id,))
    con.commit()
    cur.execute("SELECT * FROM leave_balance WHERE student_id=%s", (student_id,))
    row = cur.fetchone(); con.close()
    if not row: return {"error": "Balance not found"}
    return {
        "sick_total":      row[1], "sick_used":      row[2], "sick_remaining":      max(0, row[1]-row[2]),
        "personal_total":  row[3], "personal_used":  row[4], "personal_remaining":  max(0, row[3]-row[4]),
        "emergency_total": row[5], "emergency_used": row[6], "emergency_remaining": max(0, row[5]-row[6]),
    }
# Apply for leave
@app.post("/apply-leave")
async def apply_leave(
    student_id:  str        = Form(...),
    leave_type:  str        = Form(...),
    from_date:   str        = Form(...),
    to_date:     str        = Form(...),
    days:        int        = Form(...),
    reason:      str        = Form(...),
    certificate: UploadFile = File(None)
):
    con = db(); cur = con.cursor()
    cur.execute("SELECT name, email, parent_email FROM users WHERE id_number=%s", (student_id,))
    row = cur.fetchone()
    if not row: con.close(); return {"error": "Student not found"}
    student_name, student_email, parent_email = row
    cur.execute("INSERT IGNORE INTO leave_balance (student_id) VALUES (%s)", (student_id,))
    con.commit()
    cur.execute("SELECT * FROM leave_balance WHERE student_id=%s", (student_id,))
    bal = cur.fetchone()
    if bal:
        if "Sick"      in leave_type and max(0, bal[1]-bal[2]) < days:
            con.close(); return {"error": f"Insufficient sick leave. Remaining: {max(0,bal[1]-bal[2])} days"}
        if "Personal"  in leave_type and max(0, bal[3]-bal[4]) < days:
            con.close(); return {"error": f"Insufficient personal leave. Remaining: {max(0,bal[3]-bal[4])} days"}
        if "Emergency" in leave_type and max(0, bal[5]-bal[6]) < days:
            con.close(); return {"error": f"Insufficient emergency leave. Remaining: {max(0,bal[5]-bal[6])} days"}
    cert_path = ""
    if certificate and certificate.filename:
        ext = os.path.splitext(certificate.filename)[1]
        cert_path = f"uploads/{student_id}_{from_date}{ext}"
        with open(cert_path, "wb") as f:
            shutil.copyfileobj(certificate.file, f)
    parent_approval = "Pending" if "Emergency" in leave_type else "N/A"
    cur.execute("""INSERT INTO leaves
        (student_id,student_name,leave_type,from_date,to_date,days,reason,certificate,parent_approval)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (student_id, student_name, leave_type, from_date, to_date, days, reason, cert_path, parent_approval))
    con.commit()
    cur.execute("SELECT email FROM users WHERE role='Teacher'")
    teacher_emails = [r[0] for r in cur.fetchall()]
    con.close()
    for t_email in teacher_emails:
        send_email(t_email, f"New Leave Request – {student_name}",
            f"""<h3>New Leave Application</h3>
            <p><b>Student:</b> {student_name} ({student_id})</p>
            <p><b>Type:</b> {leave_type} &nbsp; <b>From:</b> {from_date} &nbsp; <b>To:</b> {to_date} &nbsp; <b>Days:</b> {days}</p>
            <p><b>Reason:</b> {reason}</p>""")
    if "Emergency" in leave_type and parent_email:
        send_email(parent_email, f"Emergency Leave – {student_name}",
            f"""<h3>Emergency Leave Notification</h3>
            <p>Your ward <b>{student_name}</b> applied for emergency leave.</p>
            <p><b>From:</b> {from_date} <b>To:</b> {to_date} <b>Days:</b> {days}</p>
            <p><b>Reason:</b> {reason}</p>""")
    return {"message": "Leave applied successfully"}
# get all leave applications (teacher view)
@app.get("/leaves/all")
def all_leaves():
    con = db(); cur = con.cursor()
    cur.execute("SELECT * FROM leaves ORDER BY applied_on DESC")
    rows = cur.fetchall(); con.close()
    return [{"id":r[0],"student_id":r[1],"student_name":r[2],"leave_type":r[3],
             "from_date":str(r[4]),"to_date":str(r[5]),"days":r[6],"reason":r[7],
             "status":r[8],"remark":r[9],"certificate":r[10],"parent_approval":r[11]} for r in rows]
@app.post("/leaves/bulk-status")
def bulk_update_status(b: BulkStatus):
    con = db(); cur = con.cursor()
    updated = 0
    for leave_id in b.leave_ids:
        cur.execute("SELECT l.*, u.email FROM leaves l JOIN users u ON l.student_id=u.id_number WHERE l.id=%s", (leave_id,))
        row = cur.fetchone()
        if not row: continue
        student_id = row[1]; leave_type = row[3]
        from_date  = str(row[4]); to_date = str(row[5])
        days = row[6]; student_email = row[13]
        cur.execute("UPDATE leaves SET status=%s, remark=%s WHERE id=%s", (b.status, b.remark, leave_id))
        if b.status == "Approved":
            if "Sick"      in leave_type: cur.execute("UPDATE leave_balance SET sick_used=sick_used+%s WHERE student_id=%s", (days, student_id))
            elif "Personal" in leave_type: cur.execute("UPDATE leave_balance SET personal_used=personal_used+%s WHERE student_id=%s", (days, student_id))
            elif "Emergency" in leave_type: cur.execute("UPDATE leave_balance SET emergency_used=emergency_used+%s WHERE student_id=%s", (days, student_id))
        color = "#16a34a" if b.status == "Approved" else "#dc2626"
        send_email(student_email, f"Leave {b.status} – OLMS",
            f"""<h3 style="color:{color}">Your Leave has been {b.status}</h3>
            <p>{leave_type} &nbsp; {from_date} → {to_date} &nbsp; {days} day(s)</p>
            {"<p>Remark: " + b.remark + "</p>" if b.remark else ""}""")
        updated += 1
    con.commit(); con.close()
    return {"message": f"{updated} leave(s) {b.status}"}
# to get leaves for a specific student
@app.get("/leaves/{student_id}")
def student_leaves(student_id: str):
    con = db(); cur = con.cursor()
    cur.execute("SELECT * FROM leaves WHERE student_id=%s ORDER BY applied_on DESC", (student_id,))
    rows = cur.fetchall(); con.close()
    return [{"id":r[0],"student_id":r[1],"student_name":r[2],"leave_type":r[3],
             "from_date":str(r[4]),"to_date":str(r[5]),"days":r[6],"reason":r[7],
             "status":r[8],"remark":r[9],"certificate":r[10],"parent_approval":r[11]} for r in rows]
@app.patch("/leaves/{leave_id}/status")
def update_status(leave_id: int, s: Status):
    con = db(); cur = con.cursor()
    cur.execute("SELECT l.*, u.email FROM leaves l JOIN users u ON l.student_id=u.id_number WHERE l.id=%s", (leave_id,))
    row = cur.fetchone()
    if not row: con.close(); return {"error": "Leave not found"}
    student_id = row[1]; leave_type = row[3]
    from_date  = str(row[4]); to_date = str(row[5])
    days = row[6]; student_email = row[13]
    cur.execute("UPDATE leaves SET status=%s, remark=%s WHERE id=%s", (s.status, s.remark, leave_id))
    if s.status == "Approved":
        if "Sick"      in leave_type: cur.execute("UPDATE leave_balance SET sick_used=sick_used+%s WHERE student_id=%s", (days, student_id))
        elif "Personal" in leave_type: cur.execute("UPDATE leave_balance SET personal_used=personal_used+%s WHERE student_id=%s", (days, student_id))
        elif "Emergency" in leave_type: cur.execute("UPDATE leave_balance SET emergency_used=emergency_used+%s WHERE student_id=%s", (days, student_id))
    con.commit(); con.close()
    color = "#16a34a" if s.status == "Approved" else "#dc2626"
    send_email(student_email, f"Leave {s.status} – OLMS",
        f"""<h3 style="color:{color}">Your Leave has been {s.status}</h3>
        <p>{leave_type} &nbsp; {from_date} → {to_date} &nbsp; {days} day(s)</p>
        {"<p>Remark: " + s.remark + "</p>" if s.remark else ""}""")
    return {"message": f"Leave {s.status}"}
# to mark attendance for a student
@app.post("/attendance")
def mark_attendance(a: AttendanceRecord):
    con = db(); cur = con.cursor()
    cur.execute("""INSERT INTO attendance (student_id, att_date, status, note)
                   VALUES (%s, %s, %s, %s)
                   ON DUPLICATE KEY UPDATE status=%s, note=%s""",
                (a.student_id, a.date, a.status, a.note, a.status, a.note))
    con.commit(); con.close()
    return {"message": "Attendance recorded"}
@app.get("/attendance/all/today")
def get_today_attendance():
    today = date.today().isoformat()
    con = db(); cur = con.cursor()
    cur.execute("""SELECT u.id_number, u.name,
                   COALESCE(a.status,'Not Marked') as status,
                   COALESCE(a.note,'') as note
                   FROM users u
                   LEFT JOIN attendance a ON u.id_number=a.student_id AND a.att_date=%s
                   WHERE u.role='Student' ORDER BY u.name""", (today,))
    rows = cur.fetchall(); con.close()
    return [{"student_id":r[0],"student_name":r[1],"status":r[2],"note":r[3],"date":today} for r in rows]
# attendance summary for entire class
@app.get("/attendance/class/summary")
def class_attendance_summary():
    con = db(); cur = con.cursor()
    cur.execute("""SELECT u.id_number, u.name,
                   SUM(CASE WHEN a.status='Present' THEN 1 ELSE 0 END) as present,
                   SUM(CASE WHEN a.status='Absent'  THEN 1 ELSE 0 END) as absent,
                   SUM(CASE WHEN a.status='Late'    THEN 1 ELSE 0 END) as late,
                   COUNT(a.att_date) as total
                   FROM users u
                   LEFT JOIN attendance a ON u.id_number=a.student_id
                   WHERE u.role='Student'
                   GROUP BY u.id_number, u.name ORDER BY u.name""")
    rows = cur.fetchall(); con.close()
    result = []
    for r in rows:
        working = (r[2] or 0) + (r[3] or 0) + (r[4] or 0)
        pct = round(((r[2] or 0) / working * 100) if working > 0 else 0, 1)
        result.append({"student_id":r[0],"student_name":r[1],
                        "present":r[2] or 0,"absent":r[3] or 0,
                        "late":r[4] or 0,"total":r[5] or 0,"attendance_pct":pct})
    return result
@app.get("/attendance/summary/{student_id}")
def attendance_summary(student_id: str):
    con = db(); cur = con.cursor()
    cur.execute("SELECT status, COUNT(*) FROM attendance WHERE student_id=%s GROUP BY status", (student_id,))
    rows = cur.fetchall()
    summary = {"Present":0,"Absent":0,"Late":0,"Holiday":0}
    for r in rows:
        if r[0] in summary: summary[r[0]] = r[1]
    working = summary["Present"] + summary["Absent"] + summary["Late"]
    pct = round((summary["Present"] / working * 100) if working > 0 else 0, 1)
    con.close()
    return {**summary, "total": sum(summary.values()), "working_days": working, "attendance_pct": pct}
@app.get("/attendance/{student_id}")
def get_student_attendance(student_id: str):
    con = db(); cur = con.cursor()
    cur.execute("SELECT att_date, status, note FROM attendance WHERE student_id=%s ORDER BY att_date DESC", (student_id,))
    rows = cur.fetchall(); con.close()
    return [{"date":str(r[0]),"status":r[1],"note":r[2]} for r in rows]
# Notifications
@app.get("/notifications/{student_id}")
def get_notifications(student_id: str):
    con = db(); cur = con.cursor()
    cur.execute("""SELECT id, leave_type, from_date, to_date, days, status, remark, applied_on
                   FROM leaves WHERE student_id=%s AND status IN ('Approved','Rejected')
                   ORDER BY applied_on DESC""", (student_id,))
    rows = cur.fetchall()
    cur.execute("SELECT leave_id FROM notification_reads WHERE student_id=%s", (student_id,))
    read_ids = {r[0] for r in cur.fetchall()}
    con.close()
    return [{"id":r[0],"leave_type":r[1],"from_date":str(r[2]),"to_date":str(r[3]),
             "days":r[4],"status":r[5],"remark":r[6] or "","applied_on":str(r[7]),
             "read": r[0] in read_ids} for r in rows]
@app.post("/notifications/mark-read")
def mark_notification_read(n: NotificationRead):
    con = db(); cur = con.cursor()
    cur.execute("INSERT IGNORE INTO notification_reads (student_id, leave_id) VALUES (%s,%s)",
                (n.student_id, n.leave_id))
    con.commit(); con.close()
    return {"message": "Marked as read"}
# Export all leaves
@app.get("/export/all/leaves")
def export_all_csv():
    con = db(); cur = con.cursor()
    cur.execute("SELECT student_id,student_name,leave_type,from_date,to_date,days,reason,status,remark,applied_on FROM leaves ORDER BY applied_on DESC")
    rows = cur.fetchall(); con.close()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Student ID","Student Name","Leave Type","From","To","Days","Reason","Status","Remark","Applied On"])
    for r in rows: w.writerow([r[0],r[1],r[2],str(r[3]),str(r[4]),r[5],r[6],r[7],r[8] or "",str(r[9])])
    out.seek(0)
    return StreamingResponse(iter([out.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition":"attachment; filename=all_leaves.csv"})
@app.get("/export/attendance/all")
def export_attendance_csv():
    con = db(); cur = con.cursor()
    cur.execute("""SELECT u.id_number,u.name,a.att_date,a.status,a.note
                   FROM attendance a JOIN users u ON a.student_id=u.id_number
                   ORDER BY u.name,a.att_date""")
    rows = cur.fetchall(); con.close()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Student ID","Student Name","Date","Status","Note"])
    for r in rows: w.writerow([r[0],r[1],str(r[2]),r[3],r[4] or ""])
    out.seek(0)
    return StreamingResponse(iter([out.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition":"attachment; filename=attendance_report.csv"})
@app.get("/export/{student_id}")
def export_csv(student_id: str):
    con = db(); cur = con.cursor()
    cur.execute("SELECT leave_type,from_date,to_date,days,reason,status,remark FROM leaves WHERE student_id=%s ORDER BY applied_on DESC", (student_id,))
    rows = cur.fetchall(); con.close()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Leave Type","From","To","Days","Reason","Status","Remark"])
    for r in rows: w.writerow([r[0],str(r[1]),str(r[2]),r[3],r[4],r[5],r[6] or ""])
    out.seek(0)
    return StreamingResponse(iter([out.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition":f"attachment; filename=leave_{student_id}.csv"})
@app.post("/send-reminders")
def send_reminders():
    con = db(); cur = con.cursor()
    cur.execute("SELECT COUNT(*) FROM leaves WHERE status='Pending'")
    count = cur.fetchone()[0]
    if count == 0: con.close(); return {"message": "No pending leaves"}
    cur.execute("SELECT email FROM users WHERE role='Teacher'")
    teacher_emails = [r[0] for r in cur.fetchall()]
    con.close()
    for t_email in teacher_emails:
        send_email(t_email, f"Reminder: {count} Pending Leave(s) - OLMS",
            f"<h3>Pending Leave Reminder</h3><p>You have <b>{count}</b> pending leave(s) to review.</p>")
    return {"message": f"Reminder sent to {len(teacher_emails)} teacher(s)"}
