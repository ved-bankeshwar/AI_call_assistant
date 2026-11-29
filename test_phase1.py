"""Offline checks for the enquiry turn. No network, no model download.

    python test_phase1.py

This file is temporary. It goes away once the phase is settled.
"""

import search


def main():
    assert search.named_nights("I want to come from 5 December to 7 December.") == [(None, 12, 5), (None, 12, 6)]
    assert search.named_nights("Is the room free on 6 December?") == [(None, 12, 6)]
    assert search.named_nights("I want to come from Friday to Sunday.") == []

    pets = {"answer": "garden room only", "detail": "Dogs are fine in the garden room.",
            "template": "Pets are {answer}. {detail}"}
    assert search.fill_template(pets) == "Pets are garden room only. Dogs are fine in the garden room."

    rows = [
        {"sheet": "amenities", "name": "pets", "template": "Pets are allowed.", "vector": (1.0, 0.0, 0.0)},
        {"sheet": "food", "name": "food", "template": "Breakfast is included.", "vector": (0.0, 1.0, 0.0)},
    ]
    hit = search.nearest_rows(rows, "", vector=(1.0, 0.0, 0.0))
    assert hit["confident"] and hit["rows"][0]["name"] == "pets"
    miss = search.nearest_rows(rows, "", vector=(0.0, 0.0, 1.0))
    assert miss["score"] < search.SIMILARITY_FLOOR
    assert not miss["confident"]

    dates = [
        {"sheet": "dates", "room": "Garden", "date": "2026-12-05", "status": "open",
         "template": "The {room} room is {status} on {date}."},
        {"sheet": "dates", "room": "Garden", "date": "2026-12-06", "status": "open",
         "template": "The {room} room is {status} on {date}."},
        {"sheet": "dates", "room": "Valley", "date": "2026-12-05", "status": "open",
         "template": "The {room} room is {status} on {date}."},
        {"sheet": "dates", "room": "Valley", "date": "2026-12-06", "status": "booked",
         "template": "The {room} room is {status} on {date}."},
    ]
    kept = search.keep_named_nights(dates, "I want to come from 5 December to 7 December.")
    assert [row["room"] + " " + row["date"] for row in kept] == [
        "Garden 2026-12-05", "Garden 2026-12-06", "Valley 2026-12-05", "Valley 2026-12-06",
    ]
    spoken = search.speak_rows(kept)
    assert spoken == (
        "The Garden room is open on the 5th and the 6th of December. "
        "The Valley room is open on the 5th of December, and it is booked on the 6th of December."
    )
    assert not search.keeps_nights(
        "The Garden room is available for those dates, but the Valley room is booked on the second night.",
        kept,
    )
    assert search.keep_named_nights(rows, "I want to come from 5 December to 7 December.") == rows
    print("ok")


if __name__ == "__main__":
    main()
