"""Second check with wording that is NOT in the 100-document test.   Run: python -m eval.holdout"""
from app.detectors import find_matches
from app.validators import verhoeff_checkdigit

a = "48213907654" + verhoeff_checkdigit("48213907654")
key = "Qm7Xv2Lp9Rt4Ks8Nw1Yb6Hd3Fg5Jc0Za2Ue7Io9x"
SENSITIVE = [
    ("Reach me at priya.k (at) example.org", "EMAIL"),
    ("Contact: dev_team [at] example.co.in", "EMAIL"),
    ("Admin pwd is Orange!4821", "PASSWORD"),
    ("Your temporary password is Kite#9931.", "PASSWORD"),
    (f"SECRET KEY => {key}", "AWS_SECRET_KEY"),
    (f"secret_key: {key}", "AWS_SECRET_KEY"),
    (f"UIDAI {a[:4]}.{a[4:8]}.{a[8:]}", "AADHAAR"),
    (f"Identity {a[:4]}-{a[4:8]}-{a[8:]}", "AADHAAR"),
    ("Call her on 9845012345", "PHONE_IN"),
    ("Emergency contact number: 9900112233", "PHONE_IN"),
    ("Login passcode -> Tiger$5520", "PASSWORD"),
    ("Mail id: ravi dot s at example dot com", "EMAIL"),
]
HARMLESS = ["The password is required to continue", "Password is not shared by email",
            "Tracking number: 9876501234", "Order no 8123456790", "Ticket ID: 7012345678",
            "Meet us (at) the main office", "The secret key to success is practice"]

found = sum(any(m[0] == cat for m in find_matches(line)) for line, cat in SENSITIVE)
alarms = sum(bool(find_matches(line)) for line in HARMLESS)
print(f"Found {found} of {len(SENSITIVE)} sensitive lines; false alarms on {alarms} of {len(HARMLESS)} harmless lines")