# 🚀 DiGiLab

DiGiLab is a Flask-based web application designed to help library owners manage seats, student registrations, and subscription renewals efficiently. It provides separate dashboards for administrators and library owners, along with automated reminders for upcoming subscription expiries.

## ✨ Features

- 🔐 Secure Login & Registration
- 👨‍💼 Admin Dashboard
- 🏢 Library Owner Dashboard
- 👥 Owner Management
- 📅 Subscription Expiry Tracking
- 🔔 Automated Reminder System
- 🗄️ PostgreySQL Database Integration
- 🎨 Responsive User Interface
- ⚡ Built with Flask and Python

---

## 🛠️ Tech Stack

- **Backend:** Python, Flask
- **Frontend:** HTML, CSS, JavaScript
- **Database:** PostgreySQL
- **Automation:** Python Scheduler
- **Version Control:** Git & GitHub

---

## 📂 Project Structure

```
DiGiLab/
│── app.py
│── config.py
│── check_expiry_scheduler.py
│── .env
│── .gitignore
│
├── automations/
│   └── reminder_engine.py
│
├── database/
│   └── schema.sql
│
├── templates/
│   ├── login.html
│   ├── register.html
│   ├── admin_dashboard.html
│   ├── owner_dashboard.html
│   └── owner_details.html
│
└── static/
```

---

## ⚙️ Installation

### 1. Clone the repository

```bash
git clone https://github.com/NilamThakare/DiGiLab.git
```

### 2. Navigate to the project

```bash
cd DiGiLab
```

### 3. Create a virtual environment

```bash
python -m venv .venv
```

### 4. Activate the virtual environment

Windows

```bash
.venv\Scripts\activate
```

Linux / macOS

```bash
source .venv/bin/activate
```

### 5. Install dependencies

```bash
pip install -r requirements.txt
```

### 6. Create a `.env` file

```env
DB_HOST=localhost
DB_USER=your_username
DB_PASSWORD=your_password
DB_NAME=your_database
SECRET_KEY=your_secret_key
```

### 7. Import the database

Import the `database/schema.sql` file into MySQL.

### 8. Run the application

```bash
python app.py
```

## 🔮 Future Improvements

- Email Notifications
- SMS Alerts
- Payment Gateway Integration
- QR Code Based Attendance
- Analytics Dashboard
- Role-Based Permissions
- Dark Mode

---



---

## 👩‍💻 Author

**Nilam Thakare**

- GitHub:https://github.com/NilamThakare
- LinkedIn: https://linkedin.com/in/nilam-t

---

