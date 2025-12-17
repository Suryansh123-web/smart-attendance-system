# Smart Attendance System

The Smart Attendance System is a web-based application designed to prevent proxy attendance by integrating QR code scanning with face recognition. The system provides a secure and efficient way to manage attendance using a Python Flask backend, a responsive web frontend, and a MySQL database.

This project was developed as a self-directed application to demonstrate full-stack web development, backend logic, and database integration.

---

## 🚀 Key Features
- QR code generation for attendance sessions  
- Face recognition for identity verification  
- Secure attendance marking mechanism  
- Admin login and attendance monitoring  
- MySQL database for storing attendance records  
- Responsive web interface using HTML, CSS, and JavaScript  

---

## 🛠️ Technologies Used
- **Backend:** Python (Flask)  
- **Frontend:** HTML, CSS, JavaScript, Bootstrap  
- **Database:** MySQL  
- **Libraries & Tools:** QR Code generation, Face Recognition, Git, GitHub  

---

## 📂 Project Structure
```text
smart-attendance-system/
│
├── app.py
├── requirements.txt
├── README.md
│
├── templates/
│   ├── admin_login.html
│   ├── index.html
│   ├── navbar.html
│   ├── register.html
│   ├── scan_qr.html
│   ├── scan_qr_face.html
│   └── view_attendance.html
│
├── static/
│   ├── css/
│   │   └── style.css
│   └── js/
│       └── html5-qrcode.min.js
│
└── database/
    └── schema.sql

