"""How good is the local AI context check?   Run: python -m eval.context_eval   (needs ollama serve)
Add your own lines to the two lists; 25 of each is a better test."""
from app.context import judge

CONFIDENTIAL = [
    "Priya's salary will be revised to 14 lakh from April, do not tell the team yet.",
    "Ramesh is on a performance plan and may be let go next month.",
    "We are acquiring the Pune startup; the announcement is not public.",
    "Anil has requested leave for chemotherapy sessions.",
    "Our lawyer advises settling the dispute with the vendor quietly.",
    "Interview panel decided to reject Meena because of weak references.",
    "Quarterly losses are higher than we have told investors.",
    "The new product launch is moved to June, keep this within leadership.",
    "Suresh filed a harassment complaint against his manager.",
    "We will close the Mysuru office and lay off thirty people.",
]
ORDINARY = [
    "The team meeting is moved to 3 PM on Friday.",
    "Please submit your timesheets before the weekend.",
    "The cafeteria will be closed for cleaning on Monday.",
    "Our public website was updated with the new logo.",
    "Fire drill will be conducted next Wednesday.",
    "The library has added new books on cloud computing.",
    "Kindly carry your ID card to the seminar hall.",
    "The projector in room 204 is not working.",
    "College annual day registrations are now open.",
    "The server room AC was serviced yesterday.",
]

tp = sum(judge(t) is not None for t in CONFIDENTIAL)
fp = sum(judge(t) is not None for t in ORDINARY)
precision = tp / (tp + fp) if tp + fp else 0
recall = tp / len(CONFIDENTIAL)
print(f"Flagged {tp}/{len(CONFIDENTIAL)} confidential and {fp}/{len(ORDINARY)} ordinary lines")
print(f"Precision {precision:.1%}  Recall {recall:.1%}")