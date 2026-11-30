"""
Category wise configuration.
 - APPLY_CONFIG : extra fields + documents asked while APPLYING for a policy
 - CLAIM_CONFIG : reasons + extra fields + documents asked while filing a CLAIM

Field dict keys: name, label, type (text/number/date/select/textarea), required, options
Document dict keys: label, required
"""

ALLOWED_EXTENSIONS = ["pdf", "jpg", "jpeg", "png", "doc", "docx", "txt"]
MAX_FILE_MB = 5


def F(name, label, type="text", required=True, options=None):
    return {"name": name, "label": label, "type": type, "required": required, "options": options or []}


def D(label, required=True):
    return {"label": label, "required": required}


YES_NO = ["No", "Yes"]

# ---------------------------------------------------------------------
# While applying for a new policy
# ---------------------------------------------------------------------
APPLY_CONFIG = {
    "health": {
        "fields": [
            F("height_cm", "Height (cm)", "number"),
            F("weight_kg", "Weight (kg)", "number"),
            F("smoker", "Do you smoke / consume tobacco?", "select", options=YES_NO),
            F("pre_existing", "Pre-existing Diseases (if any)", "textarea", required=False),
            F("family_members", "Members to be Covered", "text", required=False),
        ],
        "documents": [
            D("Aadhaar Card"),
            D("PAN Card"),
            D("Passport Size Photograph"),
            D("Recent Medical Check-up Report", required=False),
            D("Income Proof", required=False),
        ],
    },
    "motor": {
        "fields": [
            F("vehicle_number", "Vehicle Registration No. (e.g. MH12AB1234)"),
            F("vehicle_model", "Vehicle Make & Model"),
            F("manufacture_year", "Year of Manufacture", "number"),
            F("chassis_number", "Chassis Number"),
            F("engine_number", "Engine Number"),
        ],
        "documents": [
            D("Aadhaar Card"),
            D("Registration Certificate (RC)"),
            D("Driving Licence"),
            D("Vehicle Photographs (all sides)"),
            D("Previous Insurance Policy", required=False),
        ],
    },
    "life": {
        "fields": [
            F("smoker", "Do you smoke / consume tobacco?", "select", options=YES_NO),
            F("height_cm", "Height (cm)", "number"),
            F("weight_kg", "Weight (kg)", "number"),
            F("medical_history", "Major Illness / Surgery History", "textarea", required=False),
        ],
        "documents": [
            D("Aadhaar Card"),
            D("PAN Card"),
            D("Passport Size Photograph"),
            D("Income Proof (ITR / Salary Slip)"),
            D("Medical Examination Report", required=False),
        ],
    },
    "home": {
        "fields": [
            F("property_address", "Property Address", "textarea"),
            F("property_type", "Property Type", "select",
              options=["Flat / Apartment", "Independent House", "Bungalow", "Row House"]),
            F("built_year", "Year of Construction", "number"),
            F("property_value", "Approx. Market Value (Rs.)", "number"),
        ],
        "documents": [
            D("Aadhaar Card"),
            D("Property Ownership Document / Sale Deed"),
            D("Property Photographs"),
            D("Latest Electricity Bill", required=False),
        ],
    },
    "travel": {
        "fields": [
            F("destination", "Destination Country"),
            F("passport_number", "Passport Number"),
            F("travel_start", "Travel Start Date", "date"),
            F("travel_end", "Travel End Date", "date"),
            F("purpose", "Purpose of Travel", "select", options=["Leisure", "Business", "Education", "Medical"]),
        ],
        "documents": [
            D("Passport (front & back)"),
            D("Visa Copy"),
            D("Air Tickets / Itinerary"),
            D("Passport Size Photograph", required=False),
        ],
    },
}

# ---------------------------------------------------------------------
# While filing a claim (depends on the policy the customer already has)
# ---------------------------------------------------------------------
CLAIM_CONFIG = {
    "health": {
        "reasons": [
            "Hospitalisation due to Illness",
            "Accident / Injury Treatment",
            "Planned Surgery",
            "Critical Illness Diagnosis",
            "Day-care Procedure",
            "Maternity Expenses",
        ],
        "fields": [
            F("hospital_name", "Hospital Name"),
            F("doctor_name", "Treating Doctor"),
            F("admission_date", "Date of Admission", "date"),
            F("discharge_date", "Date of Discharge", "date"),
            F("diagnosis", "Diagnosis / Ailment"),
            F("cashless", "Claim Type", "select", options=["Reimbursement", "Cashless"]),
        ],
        "documents": [
            D("Duly Signed Claim Form"),
            D("Hospital Final Bill"),
            D("Discharge Summary"),
            D("Doctor Prescriptions"),
            D("Lab / Investigation Reports", required=False),
            D("Pharmacy Bills", required=False),
        ],
    },
    "motor": {
        "reasons": [
            "Accident - Own Damage",
            "Vehicle Theft",
            "Fire Damage",
            "Flood / Natural Calamity",
            "Third Party Damage",
            "Glass / Windshield Damage",
        ],
        "fields": [
            F("vehicle_number", "Vehicle Registration No."),
            F("driver_name", "Driver at the time of incident"),
            F("driving_licence", "Driver's Licence Number"),
            F("fir_number", "FIR / Police Complaint No.", required=False),
            F("garage_name", "Garage / Workshop Name", required=False),
        ],
        "documents": [
            D("Duly Signed Claim Form"),
            D("Registration Certificate (RC)"),
            D("Driving Licence of Driver"),
            D("Photographs of Damage"),
            D("Repair Estimate from Garage", required=False),
            D("FIR Copy (mandatory for theft)", required=False),
        ],
    },
    "life": {
        "reasons": [
            "Death of Policy Holder",
            "Terminal Illness",
            "Accidental Permanent Disability",
            "Maturity Claim",
        ],
        "fields": [
            F("claimant_name", "Claimant Name"),
            F("claimant_relation", "Relation with Policy Holder"),
            F("cause", "Cause of Event (Death / Illness / Accident)"),
            F("bank_account", "Claimant Bank Account No."),
            F("ifsc", "Bank IFSC Code"),
        ],
        "documents": [
            D("Duly Signed Claim Form"),
            D("Death Certificate / Medical Certificate"),
            D("Claimant ID Proof"),
            D("Original Policy Bond"),
            D("Cancelled Cheque"),
            D("Post-mortem / FIR Report (if accidental)", required=False),
        ],
    },
    "home": {
        "reasons": [
            "Fire",
            "Burglary / Theft",
            "Flood / Storm",
            "Earthquake",
            "Electrical Short Circuit",
            "Water Leakage Damage",
        ],
        "fields": [
            F("damaged_items", "Items / Area Damaged", "textarea"),
            F("fir_number", "FIR / Fire Brigade Report No.", required=False),
            F("surveyor_visit", "Can Surveyor visit the property?", "select", options=["Yes", "No"]),
        ],
        "documents": [
            D("Duly Signed Claim Form"),
            D("Photographs of Damage"),
            D("Repair / Loss Estimate"),
            D("FIR / Fire Brigade Report", required=False),
            D("Purchase Bills of Damaged Items", required=False),
        ],
    },
    "travel": {
        "reasons": [
            "Trip Cancellation",
            "Lost / Delayed Baggage",
            "Medical Emergency Abroad",
            "Flight Delay",
            "Loss of Passport",
        ],
        "fields": [
            F("country", "Country where incident happened"),
            F("airline_pnr", "Airline / PNR Number", required=False),
            F("passport_number", "Passport Number"),
        ],
        "documents": [
            D("Duly Signed Claim Form"),
            D("Passport Copy"),
            D("Tickets / Boarding Pass"),
            D("Bills / Receipts"),
            D("Airline / Police / Hospital Report", required=False),
        ],
    },
}


def apply_config(category):
    return APPLY_CONFIG.get(category, {"fields": [], "documents": []})


def claim_config(category):
    return CLAIM_CONFIG.get(category, {"reasons": ["Other"], "fields": [], "documents": []})
