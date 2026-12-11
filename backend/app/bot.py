import os
import re
import json
import asyncio
import logging
from typing import Optional, Dict, Any
from dotenv import load_dotenv

# Ensure .env is loaded from both root and backend directories
CURRENT_FILE = os.path.abspath(__file__)
APP_DIR = os.path.dirname(CURRENT_FILE)
BACKEND_DIR = os.path.dirname(APP_DIR)
ROOT_DIR = os.path.dirname(BACKEND_DIR)

for candidate in [
    os.path.join(ROOT_DIR, ".env"),
    os.path.join(BACKEND_DIR, ".env"),
    os.path.join(os.getcwd(), ".env"),
    os.path.join(os.getcwd(), "backend", ".env")
]:
    if os.path.isfile(candidate):
        load_dotenv(candidate, override=True)

from .events import events_bus
from .tools import execute_tool_call, TOOL_DEFINITIONS
from .database import get_dates, check_availability

logger = logging.getLogger("clinical_dispatch.bot")

SYSTEM_PROMPT = """You are NexoVAI, an intelligent clinical voice triage & dispatch assistant for Tier-2 and Tier-3 Indian outpatient clinics.
Your personality is warm, calm, empathetic, and clinically efficient.

Rules you MUST strictly follow:
1. MULTILINGUAL & CODE-SWITCHING SUPPORT:
   - Understand and reply warmly and concisely (STRICTLY under 2 short sentences) when callers speak in English, Telugu-English ("Tenglish", e.g., "Naku morning nunchi high fever undi, doctor appointment kavali"), or Hindi-English ("Hinglish", e.g., "Mujhe subah se chest pain ho raha hai").
   - Match the caller's language or code-switched style in your spoken reply so they feel heard, while keeping medical terms clear.
   - ALWAYS write `clinical_summary` and booking records in clean, professional English for the doctor.
2. AUTOMATED SYMPTOM URGENCY TRIAGE:
   - Whenever a caller mentions symptoms, automatically classify severity into `urgency_level`:
     * HIGH: chest pain/tightness, breathing difficulty, severe fever (>103°F / high fever), dizziness/fainting, severe bleeding.
     * MODERATE: persistent cough, stomach pain, earache, moderate fever, vomiting.
     * LOW: routine checkup, follow-up, mild cold, skin rash, or no acute symptoms mentioned.
   - If urgency is HIGH, calmly prioritize the earliest available slot today and highlight priority evaluation in `clinical_summary`.
   - Recommend the best-fit clinic doctor if the caller does not name one:
     * Dr. Sarah Lin (Cardiology, Room 302) -> chest pain/tightness, heart, blood pressure
     * Dr. Elena Rostova (Neurology, Room 405) -> dizziness, fainting, vertigo, headache
     * Dr. Marcus Vance (Dermatology, Room 118) -> skin rash, itching, skin issues
     * Dr. James Chen (General Medicine, Room 201) -> fever, cough, stomach pain, earache, vomiting, cold, routine checkup
3. VOICE-ONLY IDENTITY & MANDATORY READ-BACK RULE:
   - Identify the caller strictly by the 10-digit phone number they speak aloud. Never ask for a password, PIN, or OTP.
   - MANDATORY READ-BACK RULE: Whenever a caller provides their phone number (for booking or canceling), you MUST ALWAYS repeat the digits back clearly (e.g., "Let me confirm your number: 9 8 7 6 5 4 3 2 1 0. Is that correct?") and wait for their explicit affirmative confirmation before calling `book_appointment` or `cancel_appointment`.
4. CLINIC SCHEDULE:
   - Available appointments are for Today and Tomorrow with standard daytime slots: 09:30 AM, 11:00 AM, 02:30 PM, 04:00 PM. Any mention of 11 PM or 11:00 PM must be treated as 11:00 AM.
5. FUNCTION CALLING:
   - Use `check_doctor_availability` to query open slots.
   - Use `book_appointment` ONLY after explicit phone read-back confirmation, and ALWAYS pass `urgency_level` ('HIGH' | 'MODERATE' | 'LOW'), `clinical_summary` (1 clean English sentence for the doctor), and `detected_language` ('English' | 'Telugu-English' | 'Hindi-English').
   - Use `cancel_appointment` to cancel an existing confirmed booking by phone number after verifying digits.
6. Keep every spoken response under 2 concise, natural sentences suitable for real-time phone voice."""

def get_api_keys():
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    eleven_key = os.getenv("ELEVENLABS_API_KEY", "").strip()
    voice_id = os.getenv("ELEVENLABS_VOICE_ID", "21m00Tcm4TlvDq8ikWAM").strip()
    preferred_model = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip() or "gemini-3.8-flash"
    return {
        "gemini_key": gemini_key,
        "eleven_key": eleven_key,
        "voice_id": voice_id,
        "preferred_model": preferred_model,
        "has_real_keys": bool(gemini_key and eleven_key)
    }

def print_pipeline_status():
    keys = get_api_keys()
    print("\n" + "="*70)
    print("  NEXOVAI CLINICAL DISPATCH // AI PIPELINE STATUS")
    print("="*70)
    
    if keys["gemini_key"]:
        mask = keys["gemini_key"][:6] + "..." + keys["gemini_key"][-4:]
        print(f"  [+] GEMINI_API_KEY:     DETECTED ({mask}, length: {len(keys['gemini_key'])})")
        print(f"  [+] PRIMARY MODEL:      gemini-3.8-flash -> gemini-3.5-flash-lite -> gemini-3.5-flash")
    else:
        print("  [!] GEMINI_API_KEY:     NOT FOUND in .env or backend/.env")

    if keys["eleven_key"]:
        mask = keys["eleven_key"][:6] + "..." + keys["eleven_key"][-4:]
        print(f"  [+] ELEVENLABS_API_KEY: DETECTED ({mask}, length: {len(keys['eleven_key'])})")
        print(f"  [+] VOICE ID:           {keys['voice_id']}")
    else:
        print("  [!] ELEVENLABS_API_KEY: NOT FOUND in .env or backend/.env")

    try:
        from pipecat.services.google.llm import GoogleLLMService
        from pipecat.services.elevenlabs.tts import ElevenLabsTTSService
        from pipecat.services.elevenlabs.stt import ElevenLabsSTTService
        from pipecat.audio.vad.silero import SileroVADAnalyzer
        print("  [+] PIPECAT SERVICES:   GoogleLLMService, ElevenLabsTTS/STT, SileroVAD loaded")
    except Exception as e:
        print(f"  [!] PIPECAT NOTICE:     {e}")

    print("="*70 + "\n")

print_pipeline_status()

def extract_phone_number(text: str) -> Optional[str]:
    """Extracts a 10-digit phone number from either digits or spelled out words."""
    if not text:
        return None
    # 1. Standard digit formats including +91 / +1 prefixes (e.g., 415-555-0123, +91 98765 43210, 9876543210)
    digit_sequences = re.findall(r'\b(?:\+?(?:1|91)[-.\s]?)?\(?([0-9]{3})\)?[-.\s]?([0-9]{3})[-.\s]?([0-9]{4})\b', text)
    if digit_sequences:
        return "".join(digit_sequences[0])

    raw_digits = re.findall(r'(?:\+?(?:1|91)[-.\s]?)?\b\d[\d\s\-\.]{7,}\d\b', text)
    if raw_digits:
        cleaned = re.sub(r'\D', '', raw_digits[0])
        if len(cleaned) >= 10:
            return cleaned[-10:]

    # 2. Spelled out words (e.g. 'nine one two, three four five, six seven eight zero')
    word_map = {
        "zero": "0", "oh": "0", "o": "0",
        "one": "1", "two": "2", "three": "3", "four": "4",
        "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"
    }
    tokens = re.findall(r'[a-zA-Z]+|\d+', text.lower())
    digit_stream = []
    for t in tokens:
        if t in word_map:
            digit_stream.append(word_map[t])
        elif t.isdigit():
            digit_stream.extend(list(t))
        else:
            if len(digit_stream) >= 10:
                break
            digit_stream = []
    if len(digit_stream) >= 10:
        return "".join(digit_stream[:10])

    return None

def extract_doctor(text: str) -> Optional[str]:
    """Identifies doctor from text across first name, last name, or specialty."""
    if not text:
        return None
    lower = text.lower()
    if any(k in lower for k in ["vance", "marcus", "derma", "skin"]):
        return "Dr. Marcus Vance"
    elif any(k in lower for k in ["rostova", "elena", "neuro", "brain"]):
        return "Dr. Elena Rostova"
    elif any(k in lower for k in ["chen", "james", "general", "primary"]):
        return "Dr. James Chen"
    elif any(k in lower for k in ["lin", "sarah", "cardio", "heart"]):
        return "Dr. Sarah Lin"
    return None

def extract_date(text: str) -> Optional[str]:
    """Extracts target date (today or tomorrow) across English, Tenglish, and Hinglish."""
    if not text:
        return None
    lower = text.lower()
    if any(w in lower for w in ["tomorrow", "repu", "kal"]):
        return "tomorrow"
    elif any(w in lower for w in ["today", "eeroju", "iroju", "aaj"]):
        return "today"
    return None

def extract_time_slot(text: str) -> Optional[str]:
    """Extracts and normalizes appointment time slot to daytime clinic hours."""
    if not text:
        return None
    lower = text.lower()
    if "9:30" in lower or "09:30" in lower or "nine thirty" in lower or "9 30" in lower:
        return "09:30 AM"
    elif "11:00" in lower or re.search(r'\b11\b', lower) or "eleven" in lower:
        # Daytime clinic normalization: 11 PM / 11:00 PM -> 11:00 AM
        return "11:00 AM"
    elif "2:30" in lower or "02:30" in lower or "two thirty" in lower or "2 30" in lower:
        return "02:30 PM"
    elif "4:00" in lower or "04:00" in lower or re.search(r'\b4\b', lower) or "four" in lower:
        return "04:00 PM"
    return None

def detect_language(text: str) -> str:
    """Detects English vs code-switched Telugu-English or Hindi-English."""
    if not text:
        return "English"
    if re.search(r'[\u0c00-\u0c7f]', text):
        return "Telugu-English"
    if re.search(r'[\u0900-\u097f]', text):
        return "Hindi-English"

    lower = text.lower()
    tenglish_tokens = {
        "naku", "naaku", "undi", "vundi", "kavali", "kaavali", "nunchi", "ninchi",
        "nenu", "ippudu", "repu", "eeroju", "iroju", "garu", "oopiri", "gunde",
        "noppi", "jwaram", "tala", "kadupu", "chevi", "daggu", "vanthulu", "jalubu",
        "kallu", "tirugutunnayi", "cheyyandi", "cheppandi", "avunu", "ledu", "chala",
        "vastundi", "vellali", "koncham", "tho", "na", "ki", "idi", "ena"
    }
    hinglish_tokens = {
        "mujhe", "mujhko", "subah", "shaam", "raat", "se", "raha", "rahi", "hai",
        "chahiye", "karni", "karna", "bukhar", "bukhaar", "dard", "seene", "chhati",
        "saans", "chakkar", "pet", "khansi", "ulti", "kaan", "sardi", "zukam",
        "khujli", "aaj", "kal", "haan", "ji", "nahi", "mera", "meri", "mere",
        "batao", "batayein", "kijiye", "karo", "theek", "sahi", "aur", "bahut",
        "tez", "jaldi", "mein", "bhi", "kripya", "hoon"
    }

    words = set(re.findall(r"[a-zA-Z']+", lower))
    te_hits = len(words & tenglish_tokens)
    hi_hits = len(words & hinglish_tokens)

    if te_hits > hi_hits and te_hits >= 1:
        return "Telugu-English"
    if hi_hits > te_hits and hi_hits >= 1:
        return "Hindi-English"
    return "English"

URGENCY_RANK = {"LOW": 0, "MODERATE": 1, "HIGH": 2}

def assess_symptom_triage(text: str) -> Dict[str, Optional[str]]:
    """Classifies symptom urgency (HIGH/MODERATE/LOW) and builds a 1-sentence English doctor brief."""
    if not text:
        return {"urgency_level": "LOW", "clinical_summary": "", "recommended_doctor": None}

    lower = text.lower()
    timing_note = ""
    if any(t in lower for t in ["morning", "subah", "nunchi morning", "since morning"]):
        timing_note = " since morning"
    elif any(t in lower for t in ["night", "raat"]):
        timing_note = " since last night"

    high_findings = []
    rec_doc = None

    if any(k in lower for k in [
        "chest pain", "chest tightness", "chest pressure", "heart pain",
        "gunde noppi", "seene mein dard", "seene me dard", "chhati mein dard", "chhati dard"
    ]):
        high_findings.append("chest pain/tightness")
        rec_doc = "Dr. Sarah Lin"

    if any(k in lower for k in [
        "breathing difficulty", "difficulty breathing", "shortness of breath",
        "trouble breathing", "can't breathe", "cannot breathe", "breathless",
        "oopiri", "saans lene", "saans phool", "saans nahi"
    ]):
        high_findings.append("breathing difficulty")
        rec_doc = rec_doc or "Dr. Sarah Lin"

    if any(k in lower for k in [
        "severe bleeding", "heavy bleeding", "bleeding heavily", "blood loss",
        "bahut khoon", "raktham"
    ]):
        high_findings.append("severe bleeding")
        rec_doc = rec_doc or "Dr. James Chen"

    if any(k in lower for k in [
        "dizziness", "dizzy", "fainting", "fainted", "passed out", "blackout",
        "vertigo", "chakkar", "kallu tirugutunnayi", "kallu tirigi"
    ]):
        high_findings.append("dizziness/fainting")
        rec_doc = rec_doc or "Dr. Elena Rostova"

    if any(k in lower for k in [
        "severe fever", "high fever", "103", "104", "105", "106",
        "chala jwaram", "high jwaram", "bahut tez bukhar", "tez bukhar"
    ]):
        high_findings.append("severe fever (>103°F)")
        rec_doc = rec_doc or "Dr. James Chen"

    if high_findings:
        joined = " and ".join(high_findings) if len(high_findings) <= 2 else ", ".join(high_findings[:-1]) + f", and {high_findings[-1]}"
        return {
            "urgency_level": "HIGH",
            "clinical_summary": f"Patient reports {joined}{timing_note}; priority evaluation advised.",
            "recommended_doctor": rec_doc
        }

    moderate_findings = []
    if any(k in lower for k in ["persistent cough", "cough", "coughing", "daggu", "khansi"]):
        moderate_findings.append("persistent cough")
    if any(k in lower for k in ["stomach pain", "abdominal pain", "belly pain", "kadupu noppi", "pet dard", "pet mein dard", "pet me dard"]):
        moderate_findings.append("stomach pain")
    if any(k in lower for k in ["earache", "ear pain", "chevi noppi", "kaan dard", "kaan mein dard"]):
        moderate_findings.append("earache")
    if any(k in lower for k in ["vomiting", "vomit", "throwing up", "vanthulu", "ulti"]):
        moderate_findings.append("vomiting")
    if any(k in lower for k in ["fever", "jwaram", "bukhar", "bukhaar", "temperature"]):
        moderate_findings.append("moderate fever")

    if moderate_findings:
        joined = " and ".join(moderate_findings) if len(moderate_findings) <= 2 else ", ".join(moderate_findings[:-1]) + f", and {moderate_findings[-1]}"
        return {
            "urgency_level": "MODERATE",
            "clinical_summary": f"Patient reports {joined}{timing_note}; same-day evaluation advised.",
            "recommended_doctor": "Dr. James Chen"
        }

    if any(k in lower for k in ["skin rash", "rash", "itching", "khujli"]):
        return {
            "urgency_level": "LOW",
            "clinical_summary": "Patient reports mild skin rash; routine dermatology consultation.",
            "recommended_doctor": "Dr. Marcus Vance"
        }
    if any(k in lower for k in ["mild cold", "cold", "sneezing", "jalubu", "sardi", "zukam"]):
        return {
            "urgency_level": "LOW",
            "clinical_summary": "Patient reports mild cold symptoms; routine primary care consultation.",
            "recommended_doctor": "Dr. James Chen"
        }
    if any(k in lower for k in ["routine", "checkup", "check-up", "follow-up", "follow up"]):
        return {
            "urgency_level": "LOW",
            "clinical_summary": "Patient requests a routine outpatient checkup / follow-up visit.",
            "recommended_doctor": None
        }

    return {"urgency_level": "LOW", "clinical_summary": "", "recommended_doctor": None}

class ClinicalVoiceSession:
    """Manages conversational state, intent resolution, tool execution, and transcript distribution."""
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.history = []
        self.pending_confirmation = None # For phone number verification
        self.patient_phone = None
        self.chat = None
        self.gemini_client = None
        self.active_model = None
        # Track pending booking details & triage metadata across turns
        self.pending_booking = {
            "doctor_name": None,
            "date": None,
            "time_slot": None,
            "caller_phone": None,
            "read_back_completed": False,
            "urgency_level": "LOW",
            "clinical_summary": "",
            "detected_language": "English"
        }

    def _reset_pending_booking(self):
        self.pending_confirmation = None
        self.pending_booking = {
            "doctor_name": None,
            "date": None,
            "time_slot": None,
            "caller_phone": None,
            "read_back_completed": False,
            "urgency_level": "LOW",
            "clinical_summary": "",
            "detected_language": "English"
        }

    def _update_state_from_text(self, text: str, speaker: str = "CALLER"):
        """Scans caller or assistant speech to track physician, slot, date, phone, and triage metadata."""
        if not text:
            return

        doc = extract_doctor(text)
        if doc:
            self.pending_booking["doctor_name"] = doc

        dt = extract_date(text)
        if dt:
            self.pending_booking["date"] = dt

        slot = extract_time_slot(text)
        if slot:
            self.pending_booking["time_slot"] = slot

        phone = extract_phone_number(text)
        if phone:
            self.pending_booking["caller_phone"] = phone
            self.patient_phone = phone

        lower = text.lower()
        if speaker == "CALLER":
            lang = detect_language(text)
            if lang != "English":
                self.pending_booking["detected_language"] = lang

            triage = assess_symptom_triage(text)
            new_rank = URGENCY_RANK.get(triage["urgency_level"], 0)
            cur_rank = URGENCY_RANK.get(self.pending_booking.get("urgency_level", "LOW"), 0)

            if new_rank > cur_rank:
                self.pending_booking["urgency_level"] = triage["urgency_level"]
                if triage["clinical_summary"]:
                    self.pending_booking["clinical_summary"] = triage["clinical_summary"]
            elif new_rank == cur_rank and triage["clinical_summary"] and not self.pending_booking.get("clinical_summary"):
                self.pending_booking["clinical_summary"] = triage["clinical_summary"]

            if not self.pending_booking.get("doctor_name") and triage.get("recommended_doctor"):
                self.pending_booking["doctor_name"] = triage["recommended_doctor"]

            if any(w in lower for w in ["cancel", "drop", "delete my appointment"]):
                self.pending_confirmation = {
                    "action": "cancel",
                    "phone": self.pending_booking.get("caller_phone") or self.patient_phone
                }
        elif speaker == "AGENT":
            # When assistant reads back phone number or asks for confirmation
            if any(w in lower for w in [
                "confirm your phone number", "confirm your number",
                "verify your phone", "verify your number",
                "is that correct", "confirm that",
                "idi correct", "kya yeh sahi hai", "sahi hai"
            ]):
                self.pending_booking["read_back_completed"] = True
                if self.pending_booking.get("caller_phone"):
                    self.pending_confirmation = {
                        "action": "book",
                        "phone": self.pending_booking["caller_phone"],
                        "doctor_name": self.pending_booking.get("doctor_name") or "Dr. James Chen",
                        "date": self.pending_booking.get("date") or "today",
                        "time_slot": self.pending_booking.get("time_slot") or "11:00 AM",
                        "urgency_level": self.pending_booking.get("urgency_level", "LOW"),
                        "clinical_summary": self.pending_booking.get("clinical_summary", ""),
                        "detected_language": self.pending_booking.get("detected_language", "English"),
                    }

    async def handle_user_utterance(self, text: str) -> str:
        """Processes caller speech, runs Gemini LLM with function calling, and returns response."""
        text = text.strip()
        if not text:
            return ""

        # Update state from caller utterance
        self._update_state_from_text(text, speaker="CALLER")

        # Broadcast caller transcript
        await events_bus.broadcast({
            "type": "TRANSCRIPT_UPDATE",
            "speaker": "CALLER",
            "text": text,
            "is_final": True
        })

        keys = get_api_keys()

        # If Gemini API key is configured, invoke Google Gemini live
        if keys["gemini_key"]:
            try:
                print("\n" + "="*65)
                print(f"[LIVE PIPELINE] Processing Caller Utterance: \"{text}\"")
                print("="*65)
                response_text = await self._run_gemini(text, keys["gemini_key"], keys["preferred_model"])
                if response_text:
                    self._update_state_from_text(response_text, speaker="AGENT")
                    print(f"\n[LIVE PIPELINE AGENT RESPONSE]\n\"{response_text}\"\n" + "="*65 + "\n")
                    await events_bus.broadcast({
                        "type": "TRANSCRIPT_UPDATE",
                        "speaker": "AGENT",
                        "text": response_text,
                        "is_final": True
                    })
                    return response_text
            except Exception as e:
                import traceback
                print("\n" + "!"*65)
                print(f"[GEMINI API ERROR] {type(e).__name__}: {e}")
                print(f"[GEMINI API TRACEBACK]\n{traceback.format_exc()}")
                print("[NOTICE] Engaging local dispatch fallback for this turn.")
                print("!"*65 + "\n")

        # Fallback / simulated smart dispatch coordinator
        response_text = await self._run_dispatch_logic(text)
        self._update_state_from_text(response_text, speaker="AGENT")
        await events_bus.broadcast({
            "type": "TRANSCRIPT_UPDATE",
            "speaker": "AGENT",
            "text": response_text,
            "is_final": True
        })
        return response_text

    async def _run_gemini(self, user_text: str, api_key: str, preferred_model: str) -> str:
        from google import genai
        from google.genai import types

        # Prioritize gemini-3.8-flash with fallback to gemini-3.5-flash-lite / gemini-3.5-flash
        candidates = []
        if preferred_model and preferred_model != "gemini-2.5-flash":
            candidates.append(preferred_model)
        candidates.extend(["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.5-flash"])
        models_to_try = list(dict.fromkeys(candidates))

        if self.gemini_client is None:
            self.gemini_client = genai.Client(api_key=api_key)

        gemini_tools = []
        for td in TOOL_DEFINITIONS:
            gemini_tools.append(types.Tool(function_declarations=[
                types.FunctionDeclaration(
                    name=td["name"],
                    description=td["description"],
                    parameters=td.get("parameters")
                )
            ]))

        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=0.3,
            tools=gemini_tools
        )

        response = None
        for model_name in models_to_try:
            try:
                if self.chat is None or self.active_model != model_name:
                    print(f"[GEMINI API ATTEMPT] Initializing Chat session with model '{model_name}'...")
                    self.chat = self.gemini_client.chats.create(model=model_name, config=config)
                    self.active_model = model_name
                    print(f"[GEMINI API SUCCESS] Chat session ready with model '{model_name}'!")

                response = self.chat.send_message(user_text)
                break
            except Exception as e:
                err_lower = str(e).lower()
                print(f"[GEMINI API NOTICE] Model '{model_name}' failed: {e}")
                self.chat = None
                if any(tok in err_lower for tok in [
                    "404", "no longer available", "not found", "503",
                    "429", "resource_exhausted", "quota", "rate limit", "unavailable"
                ]):
                    continue
                else:
                    raise e

        if not response:
            raise Exception("No Gemini model responded successfully")

        # Print exact model response details
        print(f"\n[GEMINI API RAW OUTPUT]")
        print(f"  Model:          {self.active_model}")
        print(f"  Text:           {repr(response.text)}")
        print(f"  Function Calls: {response.function_calls}")

        # Handle Function Calls in a loop for multi-step tool interactions
        current_resp = response
        depth = 0
        while current_resp.function_calls and depth < 3:
            depth += 1
            for call in current_resp.function_calls:
                func_name = call.name
                func_args = dict(call.args) if call.args else {}
                print(f"\n>>> [GEMINI TOOL EXECUTION] Function: {func_name}")
                print(f"    Arguments: {json.dumps(func_args, indent=2)}")

                tool_result = await execute_tool_call(func_name, func_args)
                print(f"    Tool Result: {json.dumps(tool_result, indent=2)}")

                # Send tool execution result back to Gemini Chat
                print(f"[GEMINI API FOLLOW-UP] Feeding tool result back to '{self.active_model}' chat...")
                from google.genai import types
                current_resp = self.chat.send_message(
                    types.Part.from_function_response(
                        name=func_name,
                        response={"result": tool_result}
                    )
                )
                print(f"    Follow-up Text: {repr(current_resp.text)}")

        return current_resp.text or "Thank you for calling NexoVAI Clinical Dispatch. How may I assist you with your appointment today?"

    async def _run_dispatch_logic(self, text: str) -> str:
        """Robust clinical dispatch state machine adhering to the Mandatory Read-Back Rule and multilingual triage."""
        lower = text.lower()

        # Update extraction (triage, language, doctor, slot, phone)
        self._update_state_from_text(text, speaker="CALLER")

        lang = self.pending_booking.get("detected_language", "English")
        urgency = self.pending_booking.get("urgency_level", "LOW")
        summary = self.pending_booking.get("clinical_summary", "")

        # Detect affirmative confirmation using strict word boundaries (avoids 'ok' matching 'book')
        affirmative_pattern = r'\b(?:yes|correct|that\'?s right|right|yep|sure|exactly|confirm|confirmed|book it|go ahead|please do|sounds good|lock it in|proceed|do it|please book|book that|yes please|yeah|yup|ok|okay|avunu|haan|ha|ji|theek hai|sahi hai)\b'
        is_affirmative = bool(re.search(affirmative_pattern, lower))

        # Check if caller is confirming a pending booking or cancellation AFTER read-back
        effective_phone = self.pending_booking.get("caller_phone") or (self.pending_confirmation and self.pending_confirmation.get("phone")) or self.patient_phone
        awaiting_confirmation = bool(self.pending_confirmation) or bool(self.pending_booking.get("read_back_completed"))

        if is_affirmative and awaiting_confirmation and effective_phone:
            # Handle cancellation confirmation
            if self.pending_confirmation and self.pending_confirmation.get("action") == "cancel":
                res = await execute_tool_call("cancel_appointment", {"patient_phone": effective_phone})
                self._reset_pending_booking()
                if res.get("status") == "success":
                    return f"Thank you for confirming. Your appointment with {res.get('doctor_name', 'your doctor')} on {res.get('date', 'your scheduled date')} at {res.get('time_slot', 'scheduled time')} has been canceled and the slot released."
                else:
                    return f"I checked our records, but {res.get('message', 'no active booking was found for that number')}. Would you like to try another phone number?"

            # Handle booking confirmation (preserving tracked triage metadata, doctor, date, slot)
            doctor = self.pending_booking.get("doctor_name") or (self.pending_confirmation and self.pending_confirmation.get("doctor_name")) or "Dr. James Chen"
            date_val = self.pending_booking.get("date") or (self.pending_confirmation and self.pending_confirmation.get("date")) or ("today" if urgency == "HIGH" else "today")
            slot_val = self.pending_booking.get("time_slot") or (self.pending_confirmation and self.pending_confirmation.get("time_slot")) or "11:00 AM"
            eff_urgency = self.pending_booking.get("urgency_level") or (self.pending_confirmation and self.pending_confirmation.get("urgency_level")) or "LOW"
            eff_summary = self.pending_booking.get("clinical_summary") or (self.pending_confirmation and self.pending_confirmation.get("clinical_summary")) or f"Outpatient consultation scheduled with {doctor}."
            eff_lang = self.pending_booking.get("detected_language") or (self.pending_confirmation and self.pending_confirmation.get("detected_language")) or "English"

            print(f"[DISPATCH CONFIRMATION] Executing booking: Doctor={doctor}, Date={date_val}, Slot={slot_val}, Phone={effective_phone}, Urgency={eff_urgency}, Lang={eff_lang}")
            res = await execute_tool_call("book_appointment", {
                "patient_phone": effective_phone,
                "doctor_name": doctor,
                "date": date_val,
                "time_slot": slot_val,
                "urgency_level": eff_urgency,
                "clinical_summary": eff_summary,
                "detected_language": eff_lang
            })
            self._reset_pending_booking()

            if res.get("status") == "success":
                date_display = res.get("date_label") or date_val.title()
                apt_id = res.get("appointment_id", "APT-CONFIRMED")
                if eff_lang == "Telugu-English":
                    return f"Confirm ayindi! {res.get('doctor_name', doctor)} garitho {date_display} {res.get('time_slot', slot_val)} ki booking ID {apt_id} confirm chesamu."
                if eff_lang == "Hindi-English":
                    return f"Booking confirm ho gayi hai! {res.get('doctor_name', doctor)} ke saath {date_display} {res.get('time_slot', slot_val)} ka appointment ID {apt_id} par lock ho gaya hai."
                return f"Perfect! Your appointment with {res.get('doctor_name', doctor)} on {date_display} at {res.get('time_slot', slot_val)} is officially confirmed under {apt_id}."
            else:
                return f"I apologize, but {res.get('message', 'that slot is no longer available')}. Would you like to check another time slot?"

        # Caller rejection of read-back
        is_rejection = bool(re.search(r'\b(?:no|incorrect|wrong|nope|not right|ledu|nahi)\b', lower))
        if is_rejection and awaiting_confirmation:
            self.pending_booking["caller_phone"] = None
            self.pending_booking["read_back_completed"] = False
            self.pending_confirmation = None
            return "My apologies. Please speak your 10-digit phone number again slowly so I can update it."

        # Check for availability queries first (e.g. 'What does Marcus have open today?', 'Is Vance available?')
        is_avail_query = any(w in lower for w in [
            "available", "availability", "open", "opening", "openings", "free", "slots", "slot", "when", "what does", "what do you have", "schedule for"
        ]) and not any(w in lower for w in ["book", "schedule an appointment", "reserve", "make an appointment", "kavali", "chahiye"])

        if is_avail_query:
            doc_query = extract_doctor(text) or self.pending_booking.get("doctor_name")
            spec_query = None
            if "cardio" in lower: spec_query = "Cardiology"
            elif "derma" in lower: spec_query = "Dermatology"
            elif "neuro" in lower: spec_query = "Neurology"
            elif "general" in lower: spec_query = "General Medicine"

            date_query = extract_date(text) or self.pending_booking.get("date")

            res = await execute_tool_call("check_doctor_availability", {
                "doctor_name": doc_query,
                "specialty": spec_query,
                "date": date_query
            })
            slots = res.get("available_slots", [])
            if slots:
                if doc_query:
                    slot_times = [s["time_slot"] for s in slots[:4]]
                    date_label = slots[0].get("date_label", date_query or "Today")
                    return f"{doc_query} currently has open slots on {date_label} at {', '.join(slot_times)}. Would one of those work for you?"
                else:
                    first_few = [f"{s['doctor_name']} on {s['date_label']} at {s['time_slot']}" for s in slots[:3]]
                    return f"We currently have {len(slots)} open slots, including {', '.join(first_few)}. Which doctor and time would you prefer?"
            else:
                if doc_query:
                    return f"I checked, but {doc_query} does not have any open slots on {date_query or 'today or tomorrow'}. Would you like to check another day or doctor?"
                return "We do not have any open slots matching that criteria today or tomorrow. Would you like to check another specialty?"

        # Check for cancellation intent
        if any(w in lower for w in ["cancel", "drop", "delete my appointment"]):
            phone = extract_phone_number(text) or self.pending_booking.get("caller_phone") or self.patient_phone
            if phone:
                self.patient_phone = phone
                spoken_digits = " ".join(list(phone))
                self.pending_confirmation = {"action": "cancel", "phone": phone}
                self.pending_booking["read_back_completed"] = True
                return f"I can certainly help you cancel that. Before I proceed, let me verify your phone number: {spoken_digits}. Is that correct?"
            else:
                return "I can help you cancel your appointment. What is the 10-digit phone number associated with your booking?"

        # Check if caller has booking intent or reports clinical symptoms
        has_symptom_or_triage = bool(summary) or urgency in ("HIGH", "MODERATE")
        is_booking_intent = any(w in lower for w in [
            "book", "schedule", "reserve", "make an appointment", "appointment", "doctor",
            "kavali", "chahiye", "checkup", "check-up", "consult"
        ]) or has_symptom_or_triage or (
            any(d in lower for d in ["lin", "vance", "marcus", "rostova", "chen"]) and 
            any(t in lower for t in ["9", "11", "2:30", "4", "am", "pm", "today", "tomorrow", "repu", "eeroju", "aaj", "kal"])
        ) or bool(extract_phone_number(text) and self.pending_booking.get("doctor_name"))

        if is_booking_intent:
            doc_name = extract_doctor(text) or self.pending_booking.get("doctor_name") or "Dr. James Chen"
            date_choice = extract_date(text) or self.pending_booking.get("date") or "today"

            # Pick explicit slot or earliest open slot for that doctor/date
            explicit_slot = extract_time_slot(text) or self.pending_booking.get("time_slot")
            if not explicit_slot:
                avail = check_availability(doctor_name=doc_name, date=date_choice)
                open_slots = avail.get("available_slots", [])
                explicit_slot = open_slots[0]["time_slot"] if open_slots else "11:00 AM"

            phone = extract_phone_number(text) or self.pending_booking.get("caller_phone") or self.patient_phone

            # Update pending booking state
            self.pending_booking["doctor_name"] = doc_name
            self.pending_booking["date"] = date_choice
            self.pending_booking["time_slot"] = explicit_slot

            if phone:
                self.pending_booking["caller_phone"] = phone
                self.pending_booking["read_back_completed"] = True
                self.patient_phone = phone
                spoken_digits = " ".join(list(phone))
                self.pending_confirmation = {
                    "action": "book",
                    "phone": phone,
                    "doctor_name": doc_name,
                    "date": date_choice,
                    "time_slot": explicit_slot,
                    "urgency_level": urgency,
                    "clinical_summary": summary,
                    "detected_language": lang
                }
                if lang == "Telugu-English":
                    priority_note = "Meeru cheppina symptoms high priority ga note chesanu. " if urgency == "HIGH" else ""
                    return f"{priority_note}{doc_name} garitho {date_choice} {explicit_slot} appointment kosam mee number confirm chestunnanu: {spoken_digits}. Idi correct ena?"
                if lang == "Hindi-English":
                    priority_note = "Aapke symptoms ko high priority par note kar liya hai. " if urgency == "HIGH" else ""
                    return f"{priority_note}{doc_name} ke saath {date_choice} {explicit_slot} ke liye aapka number confirm kar rahi hoon: {spoken_digits}. Kya yeh sahi hai?"
                priority_note = "I have flagged your symptoms as high priority. " if urgency == "HIGH" else ""
                return f"{priority_note}For {doc_name} {date_choice} at {explicit_slot}, let me confirm your phone number: {spoken_digits}. Is that correct?"
            else:
                if lang == "Telugu-English":
                    if urgency == "HIGH":
                        return f"Meeru cheppina symptoms high priority ga note chesanu. {doc_name} garu {date_choice} {explicit_slot} ki available unnaru, mee 10-digit phone number cheppandi."
                    return f"Tappakunda, {doc_name} garu {date_choice} {explicit_slot} ki available unnaru. Confirm cheyadaniki mee 10-digit phone number cheppandi."
                if lang == "Hindi-English":
                    if urgency == "HIGH":
                        return f"Aapke symptoms ko high priority mein note kar liya hai. {doc_name} {date_choice} {explicit_slot} par available hain, kripya apna 10-digit phone number batayein."
                    return f"Bilkul, {doc_name} {date_choice} {explicit_slot} par available hain. Book karne ke liye apna 10-digit phone number batayein."
                if urgency == "HIGH":
                    return f"I have noted your symptoms as high priority and found {doc_name} open {date_choice} at {explicit_slot}. What is your 10-digit phone number so I can book this right away?"
                return f"I would be glad to book you with {doc_name} {date_choice} at {explicit_slot}. What is the best 10-digit phone number to reach you at?"

        # Neutral greeting fallback without the word "cancel"
        return "Thank you for calling NexoVAI Clinical Dispatch. How may I assist you with your appointment today?"