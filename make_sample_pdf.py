"""Creates data/sample.pdf with FAKE data, including lookalikes that must NOT be flagged."""
import random

import pymupdf

from app.validators import verhoeff_checkdigit


def fake_aadhaar(seed):
    rnd = random.Random(seed)
    body = str(rnd.randint(2, 9)) + "".join(str(rnd.randint(0, 9)) for _ in range(10))
    num = body + verhoeff_checkdigit(body)
    return f"{num[:4]} {num[4:8]} {num[8:]}"


PAGES = [
    [  # page 1: personal data
        "Employee Record - CONFIDENTIAL",
        "Name: Rahul Verma",
        f"Aadhaar: {fake_aadhaar(1)}",
        "PAN: ABCPD1234F",
        "Email: rahul.verma@examplecorp.com",
        "Phone: +91 9876543210",
    ],
    [  # page 2: credentials
        "Deployment notes",
        "aws_access_key_id = AKIAIOSFODNN7EXAMPLE",
        "aws_secret_access_key = wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
        "password: Winter2026!",
    ],
    [  # page 3: finance + lookalikes (should NOT be flagged)
        "Payment details",
        "Card: 4111 1111 1111 1111",
        "Order ID: 234567890123",          # 12 digits, looks like Aadhaar but fails checksum
        "Ref code: ABCDE1234Z",            # 4th letter D is not a valid PAN type
        "Invoice total: 2500 INR",
    ],
]

doc = pymupdf.open()
for lines in PAGES:
    page = doc.new_page()
    y = 80
    for line in lines:
        page.insert_text((60, y), line, fontsize=12)
        y += 28
doc.save("data/sample.pdf")
print("Created data/sample.pdf")
