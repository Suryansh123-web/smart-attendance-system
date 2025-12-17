from flask import Flask, render_template, request, redirect, jsonify, session
import mysql.connector
import datetime
import qrcode
import os
import base64
import io
import pickle
import numpy as np
from deepface import DeepFace
from PIL import Image
from ultralytics import YOLO
from numpy.linalg import norm

app = Flask(__name__)
app.secret_key = os.urandom(24)

DB_HOST = "localhost"
DB_USER = "root"
DB_PASSWORD = ""
DB_NAME = "smart_attendance"
DB_PORT = 3306

try:
    yolo_model = YOLO("yolov8n.pt")
    print("✅ YOLOv8 Loaded (Anti-Spoof Enabled)")
except Exception as e:
    print("⚠️ YOLO NOT Loaded:", e)
    yolo_model = None


def init_db():
    server_conn = mysql.connector.connect(host=DB_HOST, user=DB_USER, password=DB_PASSWORD)
    sc = server_conn.cursor()
    sc.execute(f"CREATE DATABASE IF NOT EXISTS {DB_NAME}") 
    server_conn.close()

    conn = mysql.connector.connect(host=DB_HOST, user=DB_USER, password=DB_PASSWORD,
                                   database=DB_NAME, port=DB_PORT)
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(100),
            roll_no VARCHAR(50) UNIQUE,
            email VARCHAR(255),
            qr_path VARCHAR(255),
            face_encoding LONGBLOB
        )
    """)

    c.execute("""
        CREATE TABLE IF NOT EXISTS attendance2 (
            id INT AUTO_INCREMENT PRIMARY KEY,
            student_id INT,
            date DATE,
            time TIME,
            status VARCHAR(20),
            method VARCHAR(20),
            FOREIGN KEY (student_id) REFERENCES students(id)
        )
    """)

    conn.commit()
    return conn


db = init_db()
cursor = db.cursor()

QR_FOLDER = os.path.join("static", "qrcodes")
os.makedirs(QR_FOLDER, exist_ok=True)

@app.route('/admin_login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        if request.form['username'] == "hehe" and request.form['password'] == "2063":
            session['admin_logged_in'] = True
            return redirect('/')
        return render_template('admin_login.html', error="Invalid credentials")
    return render_template('admin_login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/admin_login')



@app.route('/')
def home():
    if not session.get('admin_logged_in'):
        return redirect('/admin_login')
    cursor.execute("SELECT id, name, roll_no, qr_path FROM students")
    students = cursor.fetchall()
    return render_template('index.html', students=students)



@app.route('/register', methods=['GET', 'POST'])
def register():
    if not session.get('admin_logged_in'):
        return redirect('/admin_login')

    if request.method == 'POST':
        name = request.form.get('name')
        roll = request.form.get('roll')
        email = request.form.get('email', '')

        # --- QR Code create ---
        qr_filename = f"{roll}.png"
        qr_path = os.path.join(QR_FOLDER, qr_filename)
        qr_url_path = f"/{QR_FOLDER}/{qr_filename}"
        qrcode.make(roll).save(qr_path)

        # --- SAVE FACE PHOTO + ENCODING ---
        face_data_url = request.form.get('face_image')
        face_encoding_blob = None
        face_image_path = None  # store real image

        if face_data_url:
            try:
                header, encoded = face_data_url.split(",", 1)
                decoded = base64.b64decode(encoded)

                # SAVE REAL PHOTO to static folder
                face_folder = os.path.join("static", "student_faces")
                os.makedirs(face_folder, exist_ok=True)
                face_image_path = f"{face_folder}/{roll}.jpg"
                with open(face_image_path, "wb") as f:
                    f.write(decoded)

                # FACE ENCODING (SFace)
                img = np.array(Image.open(io.BytesIO(decoded)).convert("RGB"))
                result = DeepFace.represent(img, model_name="SFace", enforce_detection=False)
                face_encoding_blob = pickle.dumps(result[0]["embedding"])

                print("🧠 EMBEDDING STORED | 📷 IMAGE SAVED:", face_image_path)

            except Exception as e:
                print("❌ Error while saving face:", e)

        # --- SAVE INTO DATABASE ---
        cursor.execute("""
            INSERT INTO students (name, roll_no, email, qr_path, face_encoding, face_image_path)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (name, roll, email, qr_url_path, face_encoding_blob, face_image_path))
        db.commit()

        return redirect('/')

    return render_template('register.html')



@app.route('/scan_qr')     
def scan_qr_page():
    if not session.get('admin_logged_in'):
        return redirect('/admin_login')
    return render_template('scan_qr.html')  



@app.route('/mark_qr', methods=['POST'])
def mark_qr():
    roll_no = request.get_json().get('roll_no')
    cursor.execute("SELECT id FROM students WHERE roll_no=%s", (roll_no,))
    row = cursor.fetchone()

    if not row:
        return jsonify({"ok": False, "message": "❌ Student Not Found"})
    return jsonify({"ok": True, "message": "QR OK — capturing face...", "roll": roll_no})



def compute_yolo_movement(frames_np):
    if yolo_model is None:
        return 999  

    centers = []
    for img in frames_np:
        try:
            results = yolo_model(img, verbose=False)[0]
            best_box, best_area = None, 0
            for box, cls in zip(results.boxes.xyxy, results.boxes.cls):
                if int(cls) == 0:  
                    x1, y1, x2, y2 = box.tolist()
                    area = (x2 - x1) * (y2 - y1)
                    if area > best_area:
                        best_area = area
                        best_box = (x1, y1, x2, y2)
            if best_box:
                x1, y1, x2, y2 = best_box
                centers.append(((x1 + x2) / 2, (y1 + y2) / 2))
            else:
                centers.append(None)
        except:
            centers.append(None)

    valid = [c for c in centers if c]
    if len(valid) < 2:
        return 0

    x0, y0 = valid[0]
    x1, y1 = valid[-1]
    return ((x1 - x0)**2 + (y1 - y0)**2)**0.5



@app.route('/verify_and_mark', methods=['POST'])
def verify_and_mark():
    data = request.get_json()
    roll_no = data.get('roll_no')
    frames = data.get('frames', [])

    if not roll_no or len(frames) < 3:
        return jsonify({"ok": False, "message": "Not enough frames!"})

    cursor.execute("SELECT id, face_encoding FROM students WHERE roll_no=%s", (roll_no,))
    row = cursor.fetchone()
    if not row:
        return jsonify({"ok": False, "message": "Student not found!"})

    student_id, stored_blob = row
    stored_embedding = pickle.loads(stored_blob)

    cosine_scores, frames_np = [], []
    for frame in frames[:5]:
        try:
            header, encoded = frame.split(",", 1)
            decoded = base64.b64decode(encoded)
            img = np.array(Image.open(io.BytesIO(decoded)).convert("RGB"))
            frames_np.append(img)

            result = DeepFace.represent(img, model_name="SFace", enforce_detection=False)
            if result[0].get('face_confidence', 0) < 0.70:
                continue

            live_emb = np.array(result[0]["embedding"])
            cos_sim = np.dot(live_emb, stored_embedding) / (norm(live_emb) * norm(stored_embedding))
            cosine_scores.append(cos_sim)

        except:
            continue

    if not cosine_scores:
        return jsonify({"ok": False, "message": "No valid face detected!"})

    avg_sim = sum(cosine_scores) / len(cosine_scores)
    print("🧠 AVG FACE SIM:", avg_sim)

    if avg_sim < 0.65:
        return jsonify({"ok": False, "message": "❌ FACE NOT MATCHED"})

    movement = compute_yolo_movement(frames_np)
    print("🕵 YOLO movement:", movement)

    if movement < 15:
        return jsonify({"ok": False, "message": "🛑 Move your face — NO PHOTOS!"})

    # 24hr COOL DOWN
    now = datetime.datetime.now()
    cursor.execute("""
        SELECT date, time FROM attendance2 
        WHERE student_id=%s ORDER BY date DESC, time DESC LIMIT 1
    """, (student_id,))
    last = cursor.fetchone()

    if last:
        last_dt = datetime.datetime.combine(last[0], last[1])
        if (now - last_dt).total_seconds() < 86400:
            return jsonify({"ok": False, "message": "⚠️ Already marked today!"})

    cursor.execute("""
        INSERT INTO attendance2 (student_id, date, time, status, method)
        VALUES (%s, %s, %s, 'Present', 'SFace+YOLO')
    """, (student_id, now.date(), now.time()))
    db.commit()

    return jsonify({"ok": True, "message": "🎯 LIVE FACE VERIFIED — Attendance Marked!"})

@app.route('/view_attendance')
def view_attendance():
    cursor.execute("""
        SELECT s.roll_no, s.name, a.date, a.time, a.status
        FROM attendance2 a
        JOIN students s ON a.student_id = s.id
        ORDER BY a.date DESC, a.time DESC
    """)
    data = cursor.fetchall()
    return render_template('view_attendance.html', records=data)


if __name__ == "__main__":
    app.run(debug=True)
