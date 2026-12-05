
# 🏡 HomePulse – AI-Powered Smart Energy Management System

HomePulse is a smart household energy management web application designed to help users monitor electricity consumption, estimate electricity bills, understand energy usage, and reduce unnecessary electricity expenses.

It combines data analytics, machine learning concepts, and smart energy management features in one platform.

## 🚀 Key Features

- User registration and secure login
- Household appliance management
- Electricity consumption calculator
- AI-based electricity bill prediction
- Energy analytics dashboard
- Smart energy-saving recommendations
- Electricity budget planner
- Energy usage alerts
- Energy-saving challenges
- Simulated smart meter and IoT device management
- AI-powered energy assistant
- Appliance energy comparison
- Downloadable energy reports
- Admin dashboard

## 🛠️ Technologies Used

### Frontend
- HTML5
- CSS3
- JavaScript
- Chart.js

### Backend
- Python
- Flask
- SQLite

### Data Science and AI
- NumPy
- Pandas
- Scikit-learn
- Random Forest Regression
- Plotly

### Security
- Flask-WTF
- CSRF Protection
- Flask-Limiter
- Password Hashing
- Secure Session Configuration

### Reports
- ReportLab
- CSV Export

## 📁 Project Structure

```text
homepulse/
│
├── app.py
├── config.py
├── database.py
├── energy.py
├── requirements.txt
├── README.md
│
├── templates/
│   ├── base.html
│   ├── home.html
│   ├── login.html
│   ├── register.html
│   ├── dashboard.html
│   ├── appliances.html
│   ├── calculator.html
│   ├── analytics.html
│   ├── predictions.html
│   ├── savings.html
│   ├── budget.html
│   ├── alerts.html
│   ├── challenges.html
│   ├── devices.html
│   ├── assistant.html
│   ├── comparison.html
│   ├── reports.html
│   └── admin.html
│
└── static/
    ├── css/
    │   └── style.css
    │
    └── js/
        └── charts.js
```

## ⚙️ Installation

### 1. Clone the repository

```bash
git clone https://github.com/shaikhussainpeer/homepulse.git
```

### 2. Open the project directory

```bash
cd homepulse
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Set a strong secret key and configure the admin email before deployment.

### 5. Run the application

```bash
python app.py
```

Open your browser and visit:

```text
http://127.0.0.1:5000
```

## ⚡ Electricity Calculation

HomePulse calculates estimated monthly energy consumption using:

```text
Monthly Units =
(Wattage × Daily Usage Hours × 30 × Quantity) / 1000
```

Estimated electricity bill:

```text
Bill = Monthly Units × Electricity Rate
```

The default rate of ₹8 per unit is illustrative and can be adjusted.

## 🤖 AI Prediction

HomePulse uses a Random Forest Regression model to demonstrate electricity bill prediction based on energy consumption.

Predictions are estimates and should not be treated as actual electricity-board bills.

## 🔐 Security

- Password hashing
- CSRF protection
- Rate limiting
- Secure session settings
- SQLite foreign-key constraints
- Environment-based configuration

## 📊 Project Objective

The main objective of HomePulse is to encourage responsible electricity usage by providing useful information, consumption analysis, estimated bills, and energy-saving suggestions.

## ⚠️ Project Limitations

- Smart meter and IoT features are simulated unless connected to real hardware.
- Electricity bill calculations use an illustrative rate.
- AI predictions are demonstrations based on sample training data.
- Energy recommendations are generated using application rules.

## 👨‍💻 Developer

**Shaik Hussain Peer**

B.Tech Student

GitHub: https://github.com/shaikhussainpeer

## 📄 License

This project is developed for educational and academic purposes.
