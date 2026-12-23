"""Creates 100 FAKE PDFs (20 of them scanned images) with known answers.
Run from the project folder:   python -m eval.make_dataset"""
import json
import random
import string
from pathlib import Path

import pymupdf

from app.validators import luhn_valid, verhoeff_checkdigit, verhoeff_valid

OUT = Path("data/dataset")
rnd = random.Random(42)                      # fixed seed: same dataset every run
UP = string.ascii_uppercase


def chars(pool, n):
    return "".join(rnd.choice(pool) for _ in range(n))


def digits(n):
    return chars(string.digits, n)


def aadhaar(sep=" "):
    body = str(rnd.randint(2, 9)) + digits(10)
    n = body + verhoeff_checkdigit(body)
    return sep.join([n[:4], n[4:8], n[8:]])


def card():
    body = "4" + digits(14)
    n = next(body + str(d) for d in range(10) if luhn_valid(body + str(d)))
    return " ".join(n[i:i + 4] for i in range(0, 16, 4))


def order_id():                              # 12 digits that fail the Aadhaar checksum
    while True:
        n = str(rnd.randint(2, 9)) + digits(11)
        if not verhoeff_valid(n):
            return n


def secret():
    return chars(string.ascii_letters + string.digits, 40)


NORMAL = [  # (label, category, value maker)
    ("Aadhaar: ", "AADHAAR", aadhaar),
    ("PAN: ", "PAN", lambda: chars(UP, 3) + "P" + chars(UP, 1) + digits(4) + chars(UP, 1)),
    ("Card: ", "CREDIT_CARD", card),
    ("Email: ", "EMAIL", lambda: f"user{digits(3)}@example.com"),
    ("Mobile: ", "PHONE_IN", lambda: "+91 9" + digits(9)),
    ("aws_access_key_id = ", "AWS_ACCESS_KEY", lambda: "AKIA" + chars(UP + string.digits, 16)),
    ("aws_secret_access_key = ", "AWS_SECRET_KEY", secret),
    ("password: ", "PASSWORD", lambda: "Fake@" + digits(5)),
]
HARD = [    # written in ways simple rules often miss: they stay in the answer key
    ("Aadhaar: ", "AADHAAR", lambda: aadhaar(".")),
    ("The login password is ", "PASSWORD", lambda: "Fake#" + digits(5)),
    ("Secret key -> ", "AWS_SECRET_KEY", secret),
    ("Write to ", "EMAIL", lambda: f"user{digits(3)} [at] example.com"),
]
DECOYS = [  # lookalikes: must NOT be flagged
    lambda: f"Order ID: {order_id()}",
    lambda: f"Ref code: {chars(UP, 3)}D{chars(UP, 1)}{digits(4)}{chars(UP, 1)}",
    lambda: f"Invoice total: {rnd.randint(100, 99999)} INR",
    lambda: f"Ticket number: {digits(6)}",
    lambda: f"Tracking no: {rnd.randint(6, 9)}{digits(9)}",     # looks just like a phone number
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    truth = {}
    for i in range(100):
        name, items, scanned = f"doc_{i:03}.pdf", [], i % 5 == 4
        doc = pymupdf.open()
        for page_no in range(1, rnd.randint(1, 2) + 1):
            lines = [rnd.choice(DECOYS)() for _ in range(2)]
            for _ in range(rnd.randint(0, 3) if i % 10 else 0):     # every 10th document is clean
                label, category, make = rnd.choice(HARD if rnd.random() < 0.12 else NORMAL)
                value = make()
                lines.append(label + value)
                items.append({"page": page_no, "category": category, "value": value})
            rnd.shuffle(lines)
            page = doc.new_page()
            for k, line in enumerate(["Internal record (all data is fake)"] + lines):
                page.insert_text((50, 80 + 30 * k), line, fontsize=12)
        if scanned:                              # turn the pages into pictures, like a scanner
            images = pymupdf.open()
            for page in doc:
                p = images.new_page(width=page.rect.width, height=page.rect.height)
                p.insert_image(p.rect, stream=page.get_pixmap(dpi=200).tobytes("png"))
            doc.close()
            doc = images
        doc.save(OUT / name, deflate=True)
        doc.close()
        truth[name] = {"scanned": scanned, "items": items}
    (OUT / "ground_truth.json").write_text(json.dumps(truth, indent=2))
    print(f"Created {len(truth)} PDFs with {sum(len(t['items']) for t in truth.values())} labelled items in {OUT}")


if __name__ == "__main__":
    main()