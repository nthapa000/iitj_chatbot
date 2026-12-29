"""A valid golden case to change in the golden tests."""


def case(**changes) -> dict:
    values = {
        "case_id": "fees-0001",
        "question": "What is the hostel fee for M.Tech?",
        "lang": "en",
        "cohort": {"program": "MTech", "mode": "regular", "joined": 202607},
        "category": "fees",
        "type": "fee",
        "expected_status": "answered",
        "must_contain": ["3800"],
        "gold_spans": [{"version_id": "doc_a-1", "page": 2, "quote": "Hostel fee Rs 3800"}],
    }
    return values | changes
