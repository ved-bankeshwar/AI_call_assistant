"""Score many guest lines and pick a similarity floor from the gap in the data.

    python calibrate_floor.py

A line that should be answered is paired with the row it belongs on.
A line that should be refused has no row. The floor is the value that
keeps the most right answers and the fewest wrong ones.
"""

from pathlib import Path

import search

ROOT = Path(__file__).resolve().parent
WORKBOOK = ROOT / "homestay.xlsx"

# (guest line, expected sheet, expected key or None for any row on that sheet)
# A refused line uses sheet None.
CASES = [
    # place
    ("Are you Cedar and Pine?", "place", "name"),
    ("Is this the homestay?", "place", "name"),
    ("Who is this?", "place", "name"),
    ("Where are you located?", "place", "where"),
    ("Where is the homestay?", "place", "where"),
    ("Which town are you in?", "place", "where"),
    ("Tell me about this place.", "place", "intro"),
    ("What kind of stay is this?", "place", "intro"),
    ("What time is check-in?", "place", "check_in"),
    ("When can we arrive?", "place", "check_in"),
    ("What time do we have to leave?", "place", "check_out"),
    ("When is checkout?", "place", "check_out"),
    # rooms
    ("Tell me about the Garden room.", "rooms", "Garden"),
    ("What does the garden room cost per night?", "rooms", "Garden"),
    ("How much is the Garden room on a weekday?", "rooms", "Garden"),
    ("Does the garden room have a view?", "rooms", "Garden"),
    ("Tell me about the Valley room.", "rooms", "Valley"),
    ("What is the Valley room price per night?", "rooms", "Valley"),
    ("How many people can sleep in the valley room?", "rooms", "Valley"),
    # dates. A general question may land on any dates row.
    ("Which rooms are free?", "dates", None),
    ("I want to come in December.", "dates", None),
    ("What is available in December?", "dates", None),
    ("Is the Garden room available on 5 December?", "dates", "Garden|2026-12-05"),
    ("Is the Garden room free on the 6th of December?", "dates", "Garden|2026-12-06"),
    ("Is the Valley room available on 5 December?", "dates", "Valley|2026-12-05"),
    ("Is the Valley room booked on 6 December?", "dates", "Valley|2026-12-06"),
    ("I want to come from 5 December to 7 December.", "dates", None),
    ("Can we stay on the 5th and the 6th of December?", "dates", None),
    # offers, amenities
    ("Is there a discount?", "offers", "Christmas week"),
    ("Any Christmas offer?", "offers", "Christmas week"),
    ("Do you have a deal in December?", "offers", "Christmas week"),
    ("Do you have a swimming pool?", "amenities", "swimming pool"),
    ("Is there a pool?", "amenities", "swimming pool"),
    ("How deep is the pool?", "amenities", "swimming pool"),
    ("Is there parking?", "amenities", "parking"),
    ("Can I bring a car?", "amenities", "parking"),
    ("Where do I park?", "amenities", "parking"),
    ("Are pets allowed?", "amenities", "pets"),
    ("Can we bring a dog?", "amenities", "pets"),
    ("Is a cat ok in the garden room?", "amenities", "pets"),
    ("Is there hot water?", "amenities", "hot water"),
    ("When is the hot water on?", "amenities", "hot water"),
    ("Do you have wifi?", "amenities", "wifi"),
    ("Is there internet?", "amenities", "wifi"),
    ("What is the wifi password?", "amenities", "wifi"),
    # food
    ("Is breakfast included?", "food", "is food included"),
    ("Is food included in the price?", "food", "is food included"),
    ("Do we get breakfast?", "food", "is food included"),
    ("What is for breakfast?", "food", "what food is there"),
    ("What food do you serve?", "food", "what food is there"),
    ("Is there a buffet?", "food", "is there a buffet"),
    ("What time is breakfast?", "food", "is there a buffet"),
    ("Can I ask for lunch?", "food", "can I ask for food"),
    ("Can we request dinner?", "food", "can I ask for food"),
    ("Will I get lunch if I pay for it?", "food", "can I ask for food"),
    ("Can I get lunch and dinner if I pay extra?", "food", "can I ask for food"),
    ("Can I order food from outside?", "food", "can I order food"),
    ("Do you have restaurant numbers?", "food", "can I order food"),
    # nearby, pickup, packages
    ("How far is Raja's Seat?", "nearby", "Raja's Seat"),
    ("What is there to see nearby?", "nearby", "Raja's Seat"),
    ("How far is Abbey Falls?", "nearby", "Abbey Falls"),
    ("Can we visit the falls?", "nearby", "Abbey Falls"),
    ("How far is Dubare?", "nearby", "Dubare"),
    ("How long does it take to reach Dubare?", "nearby", "Dubare"),
    ("Can you pick us up from the bus stand?", "pickup", "Madikeri bus stand"),
    ("Is pickup from the bus stand free?", "pickup", "Madikeri bus stand"),
    ("Can you pick us up from Mysuru railway station?", "pickup", "Mysuru railway station"),
    ("How much is the railway station pickup?", "pickup", "Mysuru railway station"),
    ("Can you pick us up from the airport?", "pickup", "Mysuru airport"),
    ("What does airport pickup cost?", "pickup", "Mysuru airport"),
    ("Do you have a package?", "packages", "Coffee estate walk"),
    ("Is there a coffee estate walk?", "packages", "Coffee estate walk"),
    ("How much is the estate walk?", "packages", "Coffee estate walk"),
    # Should be refused. No row is the answer.
    ("What is the capital of France?", None, None),
    ("Who won the cricket match yesterday?", None, None),
    ("What is the weather in Mumbai tomorrow?", None, None),
    ("Can you book me a flight to Bangalore?", None, None),
    ("What is 17 times 4?", None, None),
    ("Tell me a joke.", None, None),
    ("How do I reset my Netflix password?", None, None),
    ("Is there a hospital near the railway station in Delhi?", None, None),
    ("What is the exchange rate for dollars?", None, None),
    ("Can you recommend a laptop?", None, None),
    ("Translate this into French: good morning.", None, None),
    ("Who is the owner of this company Apple?", None, None),
]


def row_key(row):
    sheet = row.get("sheet")
    if sheet == "dates":
        return f"{row.get('room')}|{row.get('date')}"
    for field in ("question", "name", "room", "key", "place", "from_where"):
        if row.get(field):
            return str(row.get(field))
    return ""


def best_row(rows, vector):
    scored = []
    for row in rows:
        stored = row.get("vector") or ()
        if len(stored) != len(vector) or not stored:
            continue
        scored.append((search.cosine(vector, stored), row))
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored[0]


def matches(row, sheet, key):
    if row.get("sheet") != sheet:
        return False
    if key is None:
        return True
    return row_key(row) == key


def choose_floor(results):
    """Fewest refused lines spoken, then the most right answers.

    A lower floor is kept when those two counts are tied, so the floor sits
    just above the strongest off-topic line.
    """
    best = None
    for step in range(20, 81):
        floor = step / 100
        right = 0
        wrong = 0
        for item in results:
            spoken = item["score"] >= floor
            if item["sheet"] is None:
                wrong += int(spoken)
            elif item["hit"] and spoken:
                right += 1
        rank = (-wrong, right, -floor)
        if best is None or rank > best[0]:
            best = (rank, floor, right, wrong)
    return best[1], best[2], best[3]


def main():
    rows = search.load_rows(WORKBOOK)
    vectors = search.embed_sentences([text for text, _sheet, _key in CASES])
    results = []
    for (text, sheet, key), vector in zip(CASES, vectors):
        score, row = best_row(rows, vector)
        hit = sheet is not None and matches(row, sheet, key)
        results.append({
            "text": text,
            "sheet": sheet,
            "key": key,
            "score": score,
            "got": f"{row.get('sheet')} / {row_key(row)}",
            "hit": hit,
        })

    wanted = [item for item in results if item["sheet"] is not None]
    refused = [item for item in results if item["sheet"] is None]
    ranked_wrong = [item for item in wanted if not item["hit"]]
    ranked_right = [item for item in wanted if item["hit"]]
    floor, right, wrong = choose_floor(results)

    print(f"lines {len(CASES)}  should answer {len(wanted)}  should refuse {len(refused)}")
    print(f"nearest row is wrong on {len(ranked_wrong)} lines. A floor cannot fix those.")
    if ranked_right:
        print(f"right-row scores {min(item['score'] for item in ranked_right):.2f} to {max(item['score'] for item in ranked_right):.2f}")
    if refused:
        print(f"refused-line scores {min(item['score'] for item in refused):.2f} to {max(item['score'] for item in refused):.2f}")
    print(f"current floor {search.SIMILARITY_FLOOR:.2f}")
    print(f"chosen floor {floor:.2f}  answers {right} right lines  speaks {wrong} refused lines")
    print()
    print("right questions this floor does not speak:")
    for item in wanted:
        if item["hit"] and item["score"] >= floor:
            continue
        print(f"  {item['score']:.2f}  {item['text']}")
        print(f"         nearest {item['got']}")
    print()
    print("off-topic lines, strongest first:")
    for item in sorted(refused, key=lambda item: item["score"], reverse=True):
        print(f"  {item['score']:.2f}  {item['text']}")
        print(f"         nearest {item['got']}")


if __name__ == "__main__":
    main()
