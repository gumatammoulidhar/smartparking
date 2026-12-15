# ParkSmart 🚗

### Smart Parking Reservation System

ParkSmart is a web-based parking reservation application designed to help users find parking locations and book parking slots conveniently.

## 🌟 Features

- 🏠 Premium homepage
- 👤 User registration and login
- 🅿️ Parking reservation system
- 📋 View personal bookings
- 🗺️ Parking map page
- 📩 Contact Us form with email functionality
- 🔐 Session-based authentication
- 🗄️ SQLite database integration
- 📱 Responsive web interface

## 🛠️ Technologies Used

- **Backend:** Python, Flask
- **Frontend:** HTML, CSS, JavaScript
- **Database:** SQLite
- **Version Control:** Git and GitHub

## 📂 Project Structure

```text
smartparking/
├── app.py
├── script.js
├── static/
│   └── style.css
├── templates/
│   ├── index.html
│   ├── login.html
│   ├── register.html
│   ├── bookings.html
│   ├── contact.html
│   ├── parking_map.html
│   ├── admin_login.html
│   └── admin_dashboard.html
└── requirements.txt
```

## ⚙️ Installation

### 1. Clone the repository

```bash
git clone https://github.com/gumatammoulidhar/smartparking.git
cd smartparking
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

### 3. Activate the environment on Windows

```powershell
.venv\Scripts\Activate.ps1
```

### 4. Install dependencies

```bash
pip install -r requirements.txt
```

### 5. Run the application

```bash
python app.py
```

Open your browser and visit:

http://127.0.0.1:5000

## 🔒 Security Notes

- Never commit passwords, API keys, or email credentials.
- Store sensitive configuration in environment variables.
- Use secure session settings before deploying publicly.
- Use persistent database storage for production bookings.

## 🚀 Deployment

ParkSmart can be deployed using a Python-compatible hosting platform such as Render.

## 🎯 Project Goal

To make parking reservation more convenient by providing a simple online platform for discovering parking options and managing bookings.

---

**Developed as a student project using Python and Flask.**
