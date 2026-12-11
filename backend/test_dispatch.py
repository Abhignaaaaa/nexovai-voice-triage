import asyncio
import os
import sys

# Ensure backend root is in sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.database import (
    reset_db,
    get_doctors_with_slots,
    get_all_appointments,
    check_availability,
    book_appointment_db,
    cancel_appointment_db
)
from app.tools import execute_tool_call
from app.bot import ClinicalVoiceSession

async def run_tests():
    print("=== TEST 1: Database Initialization & Seeding ===")
    reset_db()
    doctors = get_doctors_with_slots()
    assert len(doctors) == 4, f"Expected 4 doctors, got {len(doctors)}"
    for doc in doctors:
        assert len(doc["slots"]) == 8, f"Expected 8 slots (4 today + 4 tomorrow) for {doc['name']}, got {len(doc['slots'])}"
    print(f"Seeded 4 doctors with 8 slots each (Total 32 slots).")

    print("\n=== TEST 2: check_doctor_availability Tool ===")
    avail_all = await execute_tool_call("check_doctor_availability", {})
    assert avail_all["status"] == "success"
    print(f"check_doctor_availability() returned {avail_all['count']} open slots.")

    avail_cardio = await execute_tool_call("check_doctor_availability", {"specialty": "Cardiology", "date": "today"})
    print(f"Dr. Lin Cardiology open slots today: {avail_cardio['count']}")
    assert avail_cardio["count"] > 0

    print("\n=== TEST 3: book_appointment Tool ===")
    test_phone = "555-0199"
    book_res = await execute_tool_call("book_appointment", {
        "patient_phone": test_phone,
        "doctor_name": "Dr. Sarah Lin",
        "date": "today",
        "time_slot": "02:30 PM"
    })
    print(f"Booking result: {book_res['status']} -> {book_res.get('appointment_id')} ({book_res['message']})")
    assert book_res["status"] == "success"
    apt_id = book_res["appointment_id"]

    # Verify slot is marked booked in DB
    updated_doctors = get_doctors_with_slots()
    dr_lin = next(d for d in updated_doctors if "Lin" in d["name"])
    booked_slot = next(s for s in dr_lin["slots"] if s["time_slot"] == "02:30 PM" and s["date_label"] == "Today")
    assert booked_slot["is_booked"] == 1
    assert booked_slot["booked_by_phone"] == test_phone
    print("Slot 02:30 PM successfully locked to patient phone 555-0199.")

    print("\n=== TEST 4: Double-booking Prevention ===")
    dup_res = await execute_tool_call("book_appointment", {
        "patient_phone": "555-9999",
        "doctor_name": "Dr. Sarah Lin",
        "date": "today",
        "time_slot": "02:30 PM"
    })
    print(f"Duplicate booking prevention: {dup_res['status']} -> {dup_res['message']}")
    assert dup_res["status"] == "error"

    print("\n=== TEST 5: cancel_appointment Tool ===")
    cancel_res = await execute_tool_call("cancel_appointment", {"patient_phone": test_phone})
    print(f"Cancel result: {cancel_res['status']} -> {cancel_res['message']}")
    assert cancel_res["status"] == "success"

    # Verify slot is released
    updated_doctors_after_cancel = get_doctors_with_slots()
    dr_lin_after = next(d for d in updated_doctors_after_cancel if "Lin" in d["name"])
    freed_slot = next(s for s in dr_lin_after["slots"] if s["time_slot"] == "02:30 PM" and s["date_label"] == "Today")
    assert freed_slot["is_booked"] == 0
    assert freed_slot["booked_by_phone"] is None
    print("Slot 02:30 PM successfully released back to open status.")

    print("\n=== TEST 6: Conversational Session & Mandatory Read-Back Rule ===")
    session = ClinicalVoiceSession("test-session")
    
    # 6a. Caller asks for booking
    resp1 = await session.handle_user_utterance("I would like to book an appointment with Dr. Elena Rostova tomorrow at 11:00 AM. My number is 415-555-0123.")
    print("Caller: 'I would like to book an appointment with Dr. Elena Rostova tomorrow at 11:00 AM. My number is 415-555-0123.'")
    assert "confirm" in resp1.lower() or "verify" in resp1.lower()
    assert "415" in resp1 or "four" in resp1.lower() or "4 1 5" in resp1
    print("-> Mandatory Read-Back Rule successfully triggered.")

    # 6b. Caller confirms
    resp2 = await session.handle_user_utterance("Yes, that is correct.")
    print("Caller: 'Yes, that is correct.'")
    print(f"Agent: {resp2}")
    assert "confirmed" in resp2.lower() or "booked" in resp2.lower() or "scheduled" in resp2.lower()
    print("-> Appointment confirmed upon caller confirmation.")

    print("\n=== TEST 7: State Tracking Across Assistant Read-Back (Marcus Vance Scenario) ===")
    session2 = ClinicalVoiceSession("test-marcus-scenario")
    # Simulate assistant speaking the read-back with spelled out phone words
    assistant_utterance = "Our clinic operates during the day, so I'll set that for 11:00 AM today with Dr. Marcus Vance. Before I book that, let me confirm your phone number: nine one two, three four five, six seven eight zero. Is that correct?"
    session2._update_state_from_text(assistant_utterance, speaker="AGENT")
    
    assert session2.pending_booking["doctor_name"] == "Dr. Marcus Vance"
    assert session2.pending_booking["time_slot"] == "11:00 AM"
    assert session2.pending_booking["caller_phone"] == "9123456780"
    assert session2.pending_booking["date"] == "today"
    print("-> Assistant read-back correctly populated pending_booking: Dr. Marcus Vance, Today at 11:00 AM, 9123456780.")

    # User confirms in fallback mode: "Uh, yes, that's completely correct. Please go ahead and book it."
    resp_confirm = await session2._run_dispatch_logic("Uh, yes, that's completely correct. Please go ahead and book it.")
    print(f"Agent Response: {resp_confirm}")
    assert "marcus vance" in resp_confirm.lower()
    assert "11:00 am" in resp_confirm.lower()
    assert "sarah lin" not in resp_confirm.lower()
    assert "confirmed" in resp_confirm.lower()
    print("-> Successfully confirmed Dr. Marcus Vance at 11:00 AM (NEVER defaulted to Dr. Sarah Lin 02:30 PM).")

    print("\n=== TEST 8: Availability Filtering by Doctor Name ('Marcus') ===")
    session3 = ClinicalVoiceSession("test-avail-marcus")
    resp_avail = await session3._run_dispatch_logic("What does Marcus have open today?")
    print(f"Agent Response: {resp_avail}")
    assert "marcus vance" in resp_avail.lower()
    assert "sarah lin" not in resp_avail.lower()
    print("-> Successfully filtered availability strictly to Dr. Marcus Vance.")

    print("\n=== TEST 9: Automated Symptom Urgency Triage & Priority Sorting ===")
    reset_db()
    # Book a LOW urgency appointment first, then a MODERATE, then a HIGH
    low_res = await execute_tool_call("book_appointment", {
        "patient_phone": "9000000001",
        "doctor_name": "Dr. Marcus Vance",
        "date": "today",
        "time_slot": "02:30 PM",
        "urgency_level": "LOW",
        "clinical_summary": "Routine dermatology follow-up for mild skin rash.",
        "detected_language": "English"
    })
    assert low_res["status"] == "success"
    assert low_res["urgency_level"] == "LOW"

    mod_res = await execute_tool_call("book_appointment", {
        "patient_phone": "9000000002",
        "doctor_name": "Dr. James Chen",
        "date": "today",
        "time_slot": "04:00 PM",
        "urgency_level": "MODERATE",
        "clinical_summary": "Patient reports persistent cough and stomach pain; same-day evaluation advised.",
        "detected_language": "English"
    })
    assert mod_res["status"] == "success"
    assert mod_res["urgency_level"] == "MODERATE"

    high_res = await execute_tool_call("book_appointment", {
        "patient_phone": "9000000003",
        "doctor_name": "Dr. Sarah Lin",
        "date": "today",
        "time_slot": "11:00 AM",
        "urgency_level": "HIGH",
        "clinical_summary": "Patient reports chest tightness and dizziness since morning; priority evaluation advised.",
        "detected_language": "Hindi-English"
    })
    assert high_res["status"] == "success"
    assert high_res["urgency_level"] == "HIGH"
    assert high_res["detected_language"] == "Hindi-English"

    all_apts = get_all_appointments()
    assert all_apts[0]["id"] == high_res["appointment_id"], f"Expected HIGH urgency appointment at index 0, got {all_apts[0]}"
    assert all_apts[1]["id"] == mod_res["appointment_id"], "Expected most recent non-HIGH appointment second"
    print("-> Priority sorting verified: HIGH urgency at top, followed by most recent bookings.")

    print("\n=== TEST 10: Multilingual Tenglish & Hinglish Triage + Read-Back ===")
    # 10a. Tenglish HIGH fever flow (multi-turn preserving urgency across phone turn)
    te_session = ClinicalVoiceSession("test-tenglish")
    te_r1 = await te_session._run_dispatch_logic("Naku morning nunchi high fever undi, doctor appointment kavali today 09:30 AM")
    print(f"Tenglish Turn 1 Agent: {te_r1}")
    assert te_session.pending_booking["detected_language"] == "Telugu-English"
    assert te_session.pending_booking["urgency_level"] == "HIGH"
    assert "phone" in te_r1.lower() or "number" in te_r1.lower()

    te_r2 = await te_session._run_dispatch_logic("Na number 9876543210")
    print(f"Tenglish Turn 2 Agent (Read-Back): {te_r2}")
    assert "9 8 7 6 5 4 3 2 1 0" in te_r2
    assert te_session.pending_booking["urgency_level"] == "HIGH"

    te_r3 = await te_session._run_dispatch_logic("Avunu, correct")
    print(f"Tenglish Turn 3 Agent (Confirmed): {te_r3}")
    assert "apt-" in te_r3.lower() or "confirm" in te_r3.lower()
    apts_after_te = get_all_appointments()
    te_apt = next(a for a in apts_after_te if a["patient_phone"] == "9876543210")
    assert te_apt["urgency_level"] == "HIGH"
    assert te_apt["detected_language"] == "Telugu-English"
    assert "fever" in te_apt["clinical_summary"].lower()
    print("-> Tenglish multi-turn triage, read-back, and English doctor summary verified.")

    # 10b. Hinglish chest pain flow
    hi_session = ClinicalVoiceSession("test-hinglish")
    hi_r1 = await hi_session._run_dispatch_logic("Mujhe subah se chest pain ho raha hai, Dr. Sarah Lin tomorrow 09:30 AM chahiye, mera number 9123456789 hai")
    print(f"Hinglish Turn 1 Agent (Read-Back): {hi_r1}")
    assert hi_session.pending_booking["detected_language"] == "Hindi-English"
    assert hi_session.pending_booking["urgency_level"] == "HIGH"
    assert "9 1 2 3 4 5 6 7 8 9" in hi_r1

    hi_r2 = await hi_session._run_dispatch_logic("Haan, bilkul sahi hai")
    print(f"Hinglish Turn 2 Agent (Confirmed): {hi_r2}")
    apts_after_hi = get_all_appointments()
    hi_apt = next(a for a in apts_after_hi if a["patient_phone"] == "9123456789")
    assert hi_apt["urgency_level"] == "HIGH"
    assert hi_apt["detected_language"] == "Hindi-English"
    assert "chest pain" in hi_apt["clinical_summary"].lower()
    print("-> Hinglish triage, read-back, and English doctor summary verified.")

    print("\n=== TEST 11: Safe SQLite Migration for Legacy Appointments Table ===")
    import sqlite3
    from app.database import DB_PATH, init_db
    conn = sqlite3.connect(DB_PATH)
    conn.execute("DROP TABLE IF EXISTS appointments")
    conn.execute("""
        CREATE TABLE appointments (
            id TEXT PRIMARY KEY,
            patient_phone TEXT NOT NULL,
            doctor_id INTEGER NOT NULL,
            doctor_name TEXT NOT NULL,
            specialty TEXT NOT NULL,
            date TEXT NOT NULL,
            time_slot TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()
    init_db()
    migrated_apts = get_all_appointments()
    assert isinstance(migrated_apts, list)
    reset_db()
    print("-> Legacy schema migrated safely and demo seed restored.")

    print("\nALL AUTOMATED TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    asyncio.run(run_tests())

