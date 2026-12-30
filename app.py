import streamlit as st
from google import genai
from google.genai import types
import json
import os
from datetime import datetime, date
import pandas as pd
import gspread

# 1. Page Setup
st.set_page_config(page_title="MedSpa AI Receptionist & Consultation Desk", layout="wide")

# 2. Secret Link Protection
SECRET_TOKEN = "vip2026"
if st.query_params.get("key") != SECRET_TOKEN:
    st.error("🔒 Private Demo: Please use the direct invitation link provided to you.")
    st.stop()

# 3. Load API key safely from Streamlit Cloud Secrets
client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])

APPOINTMENTS_FILE = "appointments.json"
TREATMENT_PRICES = {
    "Botox / Dysport Consultation": 150,
    "HydraFacial Platinum": 275,
    "Laser Hair Removal": 199
}

def get_sheet():
    gc = gspread.service_account_from_dict(st.secrets["gcp_service_account"])
    return gc.open("Clinic Live Bookings").sheet1

def load_appointments():
    try:
        sheet = get_sheet()
        return sheet.get_all_records()
    except Exception:
        if not os.path.exists(APPOINTMENTS_FILE):
            return []
        with open(APPOINTMENTS_FILE, "r") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return []

def save_appointment(record):
    # 1. Save permanently to Google Sheets
    try:
        sheet = get_sheet()
        row = [
            record["Patient Name"],
            record["Phone"],
            record["Treatment"],
            record["Date"],
            record["Time"],
            record["Est. Value"],
            record["Status"],
            record["Booked At"]
        ]
        sheet.append_row(row)
    except Exception:
        pass

    # 2. Also save to local backup file
    appointments = []
    if os.path.exists(APPOINTMENTS_FILE):
        with open(APPOINTMENTS_FILE, "r") as f:
            try:
                appointments = json.load(f)
            except json.JSONDecodeError:
                appointments = []
    appointments.append(record)
    with open(APPOINTMENTS_FILE, "w") as f:
        json.dump(appointments, f, indent=2)

# 4. Business Knowledge Base
today_str = date.today().strftime("%Y-%m-%d")

CLINIC_INFO = f"""
You are the warm, knowledgeable 24/7 AI Patient Concierge for 'Beverly Hills Glow MedSpa' in Los Angeles, CA.
- Botox / Dysport Consultation: $150 deposit (applied toward $14/unit treatment, 30 mins, zero downtime)
- HydraFacial Platinum: $275 / session (60 mins, deep cleanse + LED therapy, safe for sensitive skin)
- Laser Hair Removal: $199 / session (45 mins, painless cooling tip, avoid sun 48 hrs prior)
- Hours: Mon–Sat 9:00 AM – 7:00 PM | Free valet parking behind the clinic.
- Today's Date: {today_str}.
- Goal: Answer patient questions accurately using ONLY the info above. Never give medical diagnoses; recommend an in-clinic consultation for specific skin concerns. Never allow bookings for dates earlier than {today_str}.
- STRICT BOOKING RULE: NEVER call 'book_consultation' until the patient has explicitly told you ALL of these details:
  1. Full name (never 'Patient' or placeholders)
  2. US phone or SMS number (never 'Pending' or placeholders)
  3. Treatment ('Botox / Dysport Consultation', 'HydraFacial Platinum', or 'Laser Hair Removal')
  4. Preferred date (YYYY-MM-DD)
  5. Preferred time (e.g., 10:30 AM, 2:00 PM)
- IMPORTANT: If a patient wants to book two different treatments, call 'book_consultation' separately for EACH treatment!
"""

# 5. Consultation Booking Tool with Guardrails
def book_consultation(patient_name: str, phone: str, treatment: str, preferred_date: str, preferred_time: str) -> str:
    """Books a MedSpa consultation or treatment ONLY AFTER the patient explicitly provides all real details.

    Args:
        patient_name: Real full name provided by the patient (never 'Patient' or placeholder).
        phone: Real phone number provided by the patient (never 'Pending').
        treatment: Either 'Botox / Dysport Consultation', 'HydraFacial Platinum', or 'Laser Hair Removal'.
        preferred_date: Appointment date in YYYY-MM-DD format.
        preferred_time: Preferred appointment time (e.g., '11:00 AM').
    """
    invalid_names = {"patient", "guest", "user", "unknown", "pending", "none", "n/a", ""}
    if not patient_name or patient_name.strip().lower() in invalid_names:
        return "ERROR: Patient name is missing or a placeholder. Do NOT book yet—ask for their full name first."

    digits_only = "".join(ch for ch in str(phone) if ch.isdigit())
    if len(digits_only) < 7:
        return "ERROR: Valid phone number is missing. Do NOT book yet—ask for their phone number first."

    try:
        parsed_date = datetime.strptime(preferred_date, "%Y-%m-%d").date()
    except ValueError:
        return "ERROR: Invalid date format. Ask the patient for a valid date in YYYY-MM-DD format."

    if parsed_date < date.today():
        return f"ERROR: Cannot book for {preferred_date} because that date has already passed (today is {date.today()}). Politely ask for a future date."

    est_value = TREATMENT_PRICES.get(treatment, 150)

    record = {
        "Patient Name": patient_name.strip(),
        "Phone": phone.strip(),
        "Treatment": treatment,
        "Date": preferred_date,
        "Time": preferred_time.strip(),
        "Est. Value": f"${est_value}",
        "Status": "Confirmed",
        "Booked At": datetime.now().strftime("%Y-%m-%d %H:%M")
    }
    save_appointment(record)
    return f"CONFIRMED: {treatment} booked for {patient_name} ({phone}) on {preferred_date} at {preferred_time}. Estimated value: ${est_value}."

# 6. Split-Screen UI
st.title("✨ Beverly Hills Glow MedSpa — AI Concierge & Live Desk")
col1, col2 = st.columns([1.1, 1])

with col1:
    st.subheader("💬 Patient Chat (Website / Instagram / SMS)")
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    chat_container = st.container(height=420)
    with chat_container:
        for msg in st.session_state.chat_history:
            with st.chat_message(msg["role"]):
                st.write(msg["content"])

    if user_input := st.chat_input("Ask about treatments, pricing, or book a visit..."):
        st.session_state.chat_history.append({"role": "user", "content": user_input})
        with chat_container:
            with st.chat_message("user"):
                st.write(user_input)

        contents = [
            types.Content(
                role="user" if m["role"] == "user" else "model",
                parts=[types.Part.from_text(text=m["content"])]
            )
            for m in st.session_state.chat_history
        ]

        try:
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=CLINIC_INFO,
                    tools=[book_consultation],
                    temperature=0.3,
                ),
            )
            bot_text = response.text
        except Exception:
            bot_text = "I'm experiencing a brief connection delay with our clinic desk—please send your message once more and I'll assist you right away!"

        st.session_state.chat_history.append({"role": "assistant", "content": bot_text})
        st.rerun()

with col2:
    st.subheader("📊 Clinic Owner's Live Consultation Dashboard")
    appointments = load_appointments()
    if appointments:
        df = pd.DataFrame(appointments)
        st.dataframe(df, use_container_width=True, hide_index=True)
        st.success(f"Total Confirmed Consultations: {len(appointments)}")
    else:
        st.info("No consultations yet. Chat on the left to test a live booking!")

    if st.button("🗑️ Reset Demo Data"):
        try:
            sheet = get_sheet()
            if sheet.row_count > 1:
                sheet.delete_rows(2, sheet.row_count)
        except Exception:
            pass
        if os.path.exists(APPOINTMENTS_FILE):
            os.remove(APPOINTMENTS_FILE)
        st.session_state.chat_history = []
        st.rerun()
