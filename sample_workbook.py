"""Write the sample homestay.xlsx. The owner replaces this file with their own.

    python sample_workbook.py
"""

from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent
WORKBOOK = ROOT / "homestay.xlsx"


def build(path):
    """First copy of the owner's file. Vectors are filled later by --embed."""
    book = openpyxl.Workbook()

    def fill(title, headers, records):
        sheet = book.active if book.active.title == "Sheet" else book.create_sheet()
        sheet.title = title
        sheet.append(headers)
        for record in records:
            sheet.append([record.get(header, "") for header in headers])

    def with_answer(headers, records):
        return headers + ["questions", "template", "vector"], records

    headers, records = with_answer(["key", "value"], [
        {"key": "name", "value": "Cedar and Pine",
         "questions": "Are you Cedar and Pine? | Is this the homestay? | Who is this? | क्या यह होमस्टे है?",
         "template": "Yes, this is {value}."},
        {"key": "where", "value": "Madikeri, Coorg",
         "questions": "Where are you? | Where is the homestay? | होमस्टे कहाँ है?",
         "template": "We are in {value}."},
        {"key": "intro", "value": "Yes, this is Cedar and Pine, a homestay in Madikeri.",
         "questions": "Tell me about this place. | What kind of stay is this? | यह जगह कैसी है?",
         "template": "{value}"},
        {"key": "check_in", "value": "1 pm",
         "questions": "What time is check-in? | When can we arrive? | चेक इन का समय क्या है?",
         "template": "Check-in is at {value}."},
        {"key": "check_out", "value": "11 am",
         "questions": "What time is check-out? | When do we leave? | चेक आउट कब है?",
         "template": "Check-out is at {value}."},
    ])
    fill("place", headers, records)

    headers, records = with_answer(
        ["room", "sleeps", "beds", "view", "couple_friendly", "in_room", "extra_mattress", "weekday_price", "weekend_price", "pets"],
        [
            {"room": "Garden", "sleeps": 2, "beds": "one queen", "view": "garden", "couple_friendly": "yes",
             "in_room": "kettle, towels, hair dryer", "extra_mattress": "500 rupees",
             "weekday_price": 3000, "weekend_price": 3500, "pets": "yes",
             "questions": "Tell me about the Garden room. | What is the Garden room price per night? | Does the garden room have a view? | गार्डन रूम का किराया कितना है?",
             "template": "The {room} room sleeps {sleeps} on {beds}, with a {view} view. Weekdays are {weekday_price} rupees and weekends are {weekend_price} rupees. In the room: {in_room}. An extra mattress is {extra_mattress}."},
            {"room": "Valley", "sleeps": 2, "beds": "two twins", "view": "valley", "couple_friendly": "yes",
             "in_room": "kettle, towels", "extra_mattress": "500 rupees",
             "weekday_price": 3200, "weekend_price": 3800, "pets": "no",
             "questions": "Tell me about the Valley room. | What is the Valley room price per night? | वैली रूम कैसा है?",
             "template": "The {room} room sleeps {sleeps} on {beds}, with a {view} view. Weekdays are {weekday_price} rupees and weekends are {weekend_price} rupees. In the room: {in_room}. An extra mattress is {extra_mattress}."},
        ],
    )
    fill("rooms", headers, records)

    headers, records = with_answer(["room", "date", "status"], [
        {"room": "Garden", "date": "2026-12-05", "status": "open",
         "questions": "Which rooms are free? | Is the Garden room available on 5 December? | I want to come in December. | क्या कमरा खाली है?",
         "template": "The {room} room is {status} on {date}."},
        {"room": "Garden", "date": "2026-12-06", "status": "open",
         "questions": "Which rooms are free? | Is the Garden room available on 6 December? | I want to come in December. | क्या कमरा खाली है?",
         "template": "The {room} room is {status} on {date}."},
        {"room": "Valley", "date": "2026-12-05", "status": "open",
         "questions": "Which rooms are free? | Is the Valley room available on 5 December? | I want to come in December. | क्या कमरा खाली है?",
         "template": "The {room} room is {status} on {date}."},
        {"room": "Valley", "date": "2026-12-06", "status": "booked",
         "questions": "Which rooms are free? | Is the Valley room available on 6 December? | I want to come in December. | क्या कमरा खाली है?",
         "template": "The {room} room is {status} on {date}."},
    ])
    fill("dates", headers, records)

    headers, records = with_answer(["name", "when_text", "detail"], [
        {"name": "Christmas week", "when_text": "20 to 26 December",
         "detail": "10 percent off a stay of two nights or more",
         "questions": "Is there a discount? | Any Christmas offer? | कोई ऑफर है?",
         "template": "{name} is {when_text}. {detail}."},
    ])
    fill("offers", headers, records)

    headers, records = with_answer(["name", "answer", "detail", "highlight", "pitch"], [
        {"name": "swimming pool", "answer": "yes", "detail": "4 feet deep, open 7 am to 7 pm",
         "highlight": "yes",
         "pitch": "Most homestays at this price do not have a pool. Ours is a small 4-foot pool.",
         "questions": "Do you have a swimming pool? | Is there a pool? | स्विमिंग पूल है?",
         "template": "{pitch} It is {detail}."},
        {"name": "parking", "answer": "yes", "detail": "one car, inside the gate", "highlight": "no", "pitch": "",
         "questions": "Is there parking? | Can I bring a car? | पार्किंग है?",
         "template": "Parking is {answer}. {detail}."},
        {"name": "pets", "answer": "garden room only",
         "detail": "Dogs are fine in the garden room, not in the valley room.",
         "highlight": "no", "pitch": "",
         "questions": "Are pets allowed? | Can we bring a dog? | Do you allow pets? | कुत्ता ले के आ सकते हैं?",
         "template": "Pets are {answer}. {detail}"},
        {"name": "hot water", "answer": "yes", "detail": "6 to 9 in the morning and 6 to 9 in the evening",
         "highlight": "no", "pitch": "",
         "questions": "Is there hot water? | When is the hot water on? | गर्म पानी है?",
         "template": "Hot water is {answer}. {detail}."},
        {"name": "wifi", "answer": "yes", "detail": "works in both rooms", "highlight": "no", "pitch": "",
         "questions": "Is there wifi? | Do you have internet? | वाईफाई है?",
         "template": "Wifi is {answer}. {detail}."},
    ])
    fill("amenities", headers, records)

    headers, records = with_answer(["question", "answer"], [
        {"question": "is food included", "answer": "Breakfast is included. Lunch and dinner are not.",
         "questions": "Is breakfast included? | Is food included? | नाश्ता शामिल है?",
         "template": "{answer}"},
        {"question": "what food is there", "answer": "South Indian breakfast, and eggs if you ask the night before.",
         "questions": "What is for breakfast? | What food do you serve? | खाने में क्या मिलता है?",
         "template": "{answer}"},
        {"question": "is there a buffet", "answer": "No buffet. Breakfast is served at the table from 8 to 10.",
         "questions": "Is there a buffet? | What time is breakfast? | बुफे है क्या?",
         "template": "{answer}"},
        {"question": "can I ask for food", "answer": "Yes. Tell us the evening before. A vegetarian meal is 400 rupees a person.",
         "questions": "Can I ask for lunch? | Can we request dinner? | खाना मंगवा सकते हैं?",
         "template": "{answer}"},
        {"question": "can I order food", "answer": "You can order from town. We share the restaurant numbers.",
         "questions": "Can I order food from outside? | Do you have restaurant numbers? | बाहर से खाना ऑर्डर कर सकते हैं?",
         "template": "{answer}"},
    ])
    fill("food", headers, records)

    headers, records = with_answer(["place", "distance", "note"], [
        {"place": "Raja's Seat", "distance": "3 km", "note": "about 10 minutes by auto",
         "questions": "How far is Raja's Seat? | What is there to see nearby? | राजा सीट कितना दूर है?",
         "template": "{place} is {distance}, {note}."},
        {"place": "Abbey Falls", "distance": "8 km", "note": "about 20 minutes by auto",
         "questions": "How far is Abbey Falls? | Can we visit the falls? | एबे फॉल्स कितना दूर है?",
         "template": "{place} is {distance}, {note}."},
        {"place": "Dubare", "distance": "35 km", "note": "about an hour by car",
         "questions": "How far is Dubare? | How long to reach Dubare? | दुबारे कितना दूर है?",
         "template": "{place} is {distance}, {note}."},
    ])
    fill("nearby", headers, records)

    headers, records = with_answer(["from_where", "service", "cost", "note"], [
        {"from_where": "Madikeri bus stand", "service": "yes", "cost": "free", "note": "tell us the bus time",
         "questions": "Can you pick us up from the bus stand? | Is bus stand pickup free? | बस स्टैंड से पिकअप है?",
         "template": "Pickup from {from_where} is {cost}. {note}."},
        {"from_where": "Mysuru railway station", "service": "yes", "cost": "2500 rupees", "note": "about 3 hours",
         "questions": "Can you pick us up from Mysuru railway station? | Railway station pickup cost? | रेलवे स्टेशन से पिकअप कितने का है?",
         "template": "Pickup from {from_where} costs {cost}. {note}."},
        {"from_where": "Mysuru airport", "service": "yes", "cost": "2500 rupees", "note": "about 3 hours",
         "questions": "Can you pick us up from the airport? | Airport pickup cost? | एयरपोर्ट से पिकअप है?",
         "template": "Pickup from {from_where} costs {cost}. {note}."},
    ])
    fill("pickup", headers, records)

    headers, records = with_answer(["name", "detail", "price"], [
        {"name": "Coffee estate walk", "detail": "Half a day on a nearby estate, includes filter coffee",
         "price": "800 rupees a person",
         "questions": "Do you have a package? | Is there a coffee estate walk? | कोई पैकेज है?",
         "template": "{name}: {detail}. It costs {price}."},
    ])
    fill("packages", headers, records)
    book.save(path)

if __name__ == "__main__":
    build(WORKBOOK)
    print(f"wrote {WORKBOOK.name}")
