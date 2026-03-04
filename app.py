import os
import pickle
import pandas as pd
import re
import numpy as np
from PyPDF2 import PdfReader
from openai import OpenAI

# ---------------- Global Memory ---------------- #

stored_summaries = []
tool_logs = []

# Load Excel Records
records_df = pd.read_excel("records.xlsx")

# OpenAI Client
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# ---------------- PDF Extraction ---------------- #

def extract_patient_details_from_pdf(file_path):
    reader = PdfReader(file_path)
    text = ""

    for page in reader.pages:
        text += page.extract_text() + "\n"

    name_match = re.search(r"Patient:\s*(.*)", text)
    dob_match = re.search(r"DOB:\s*(.*)", text)
    phone_match = re.search(r"Phone:\s*(.*)", text)
    diagnosis_match = re.search(r"Diagnosis:\s*(.*)", text)
    plan_match = re.search(r"Plan Notes:\s*(.*)", text)

    return {
        "Name": name_match.group(1).strip() if name_match else "Not Found",
        "DOB": dob_match.group(1).strip() if dob_match else "Not Found",
        "Phone": phone_match.group(1).strip() if phone_match else "Not Found",
        "Diagnosis": diagnosis_match.group(1).strip() if diagnosis_match else "Not Found",
        "Plan": plan_match.group(1).strip() if plan_match else "Not Found",
    }

# ---------------- Excel Matching ---------------- #

def match_patient(phone_number):
    match = records_df[records_df["Phone_number"] == phone_number]
    if not match.empty:
        return match.iloc[0].to_dict()
    return None

# ---------------- Summary Generator ---------------- #

def generate_summary(pdf_details, excel_record):

    if excel_record:
        existing_summary = excel_record.get("Summary", "")
        age = excel_record.get("Age", "Unknown")
        gender = excel_record.get("Gender", "Unknown")
        address = excel_record.get("Address", "Unknown")
    else:
        existing_summary = "New patient record."
        age = "Unknown"
        gender = "Unknown"
        address = "Unknown"

    summary = f"""
    Patient Name: {pdf_details['Name']}
    Age: {age}
    Gender: {gender}
    Address: {address}

    Previous Summary:
    {existing_summary}

    Latest Diagnosis:
    {pdf_details['Diagnosis']}

    Treatment Plan:
    {pdf_details['Plan']}
    """

    return summary

# ---------------- Memory Storage ---------------- #

def store_in_memory(summary):
    stored_summaries.append(summary)

# ---------------- TOOL 1: Retrieve History ---------------- #

def retrieve_patient_history(query):
    if len(stored_summaries) == 0:
        return "No patient records available."

    return "\n\n".join(stored_summaries)

# ---------------- TOOL 2: Appointment Booking ---------------- #

def book_appointment(query):
    return "Appointment booked successfully with a Nephrologist on Monday at 10 AM."

# ---------------- TOOL 3: Medical Info Search ---------------- #

def search_medical_info(query):
    return "Latest treatment methods include medication management, lifestyle changes, dialysis, and transplant options depending on disease severity."

# ---------------- LLM Answer Generator ---------------- #

def generate_answer(query, tool_output_list):

    context = "\n\n".join(tool_output_list)

    prompt = f"""
    You are a clinical AI assistant.

    Use the following information to answer the question clearly.

    Context:
    {context}

    Question:
    {query}

    Provide a structured medical response.
    """

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
    )

    return response.choices[0].message.content

# ---------------- Agent Chat Function ---------------- #
def chat_direct(query: str):

    if len(stored_summaries) == 0:
        return {"message": "No patient records available. Please upload and process a patient report first."}

    query_lower = query.lower()

    plan_steps = []
    tool_outputs = []
    tools_used = []

    # ---------------- SMART INTENT DETECTION ---------------- #

    greeting_keywords = ["hi", "hello", "hey"]
    booking_keywords = ["book", "appointment", "schedule", "consultation"]
    history_keywords = ["history", "summary", "diagnosis", "record"]
    medical_keywords = ["treatment", "disease", "therapy", "management", "dialysis", "transplant"]

    # Greeting Intent
    if any(word in query_lower for word in greeting_keywords):
        plan_steps.append("Identify greeting intent")
        tools_used.append("Greeting Handler")
        tool_outputs.append("Hello! I am your Agentic Healthcare Assistant. How can I assist you today?")

    # History Intent
    if any(word in query_lower for word in history_keywords):
        plan_steps.append("Retrieve patient history")
        tools_used.append("History Retrieval Tool")
        tool_outputs.append(retrieve_patient_history(query))

    # Appointment Intent
    if any(word in query_lower for word in booking_keywords):
        plan_steps.append("Book appointment")
        tools_used.append("Appointment Tool")
        tool_outputs.append(book_appointment(query))

    # Medical Info Intent
    if any(word in query_lower for word in medical_keywords):
        plan_steps.append("Search medical information")
        tools_used.append("Medical Info Search Tool")
        tool_outputs.append(search_medical_info(query))

    # If no intent matched
    if not tools_used:
        plan_steps.append("Default to medical info search")
        tools_used.append("Medical Info Search Tool")
        tool_outputs.append(search_medical_info(query))

    # ---------------- BUILD PLAN STRING ---------------- #

    plan = "\n".join([f"Step {i+1}: {step}" for i, step in enumerate(plan_steps)])

    # ---------------- LOG TOOL USAGE ---------------- #

    for tool in tools_used:
        tool_logs.append({
            "query": query,
            "tool_used": tool
        })

    # ---------------- GENERATE FINAL ANSWER ---------------- #

    # If only greeting
    if tools_used == ["Greeting Handler"]:
        final_answer = tool_outputs[0]
    else:
        final_answer = generate_answer(query, tool_outputs)

    return {
        "plan": plan,
        "answer": final_answer,
        "tool_used": tools_used
    }



# ---------------- Direct PDF Processing ---------------- #

def process_pdf_direct(file_bytes):

    with open("temp.pdf", "wb") as f:
        f.write(file_bytes)

    pdf_details = extract_patient_details_from_pdf("temp.pdf")
    matched = match_patient(pdf_details["Phone"])
    summary = generate_summary(pdf_details, matched)

    store_in_memory(summary)

    return {
        "message": "Patient processed successfully",
        "patient_summary": summary
    }