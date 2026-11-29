"""Find the Excel row for a guest sentence.

Vectors are already stored on each row. This file embeds the guest sentence,
picks the nearest rows, and fills that row's template.
"""

import math
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import openpyxl

# Cosine similarity. At or above the floor, the row is spoken.
# Between the review line and the floor, Jev checks the row before it is spoken.
SIMILARITY_FLOOR = 0.45
SIMILARITY_REVIEW = 0.35
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

_model = None

_MONTHS = {
    "january": 1, "jan": 1,
    "february": 2, "feb": 2,
    "march": 3, "mar": 3,
    "april": 4, "apr": 4,
    "may": 5,
    "june": 6, "jun": 6,
    "july": 7, "jul": 7,
    "august": 8, "aug": 8,
    "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10,
    "november": 11, "nov": 11,
    "december": 12, "dec": 12,
}
_MONTH_PATTERN = "|".join(sorted(_MONTHS, key=len, reverse=True))

# "5 to 7 December" and "5th to the 7th of December 2026"
_RANGE_PATTERN = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:to|through|until|till|-)\s*(?:the\s+)?"
    rf"(\d{{1,2}})(?:st|nd|rd|th)?\s*(?:of\s+)?({_MONTH_PATTERN})(?:\s+(\d{{4}}))?\b",
    re.IGNORECASE,
)
# "5 December", "5th of December 2026", "December 5", "2026-12-05"
_DATE_PATTERN = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH_PATTERN})(?:\s+(\d{{4}}))?\b"
    rf"|\b({_MONTH_PATTERN})\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b"
    rf"|\b(\d{{4}})-(\d{{2}})-(\d{{2}})\b",
    re.IGNORECASE,
)
_RANGE_WORD = re.compile(r"\b(to|through|until|till)\b|-", re.IGNORECASE)


def load_rows(path):
    """Every answer row. Each keeps its sheet, template, and vector."""
    book = openpyxl.load_workbook(path, data_only=True, read_only=True)
    rows = []
    for name in book.sheetnames:
        sheet_rows = list(book[name].iter_rows(values_only=True))
        if not sheet_rows:
            continue
        headers = [str(cell).strip() if cell is not None else "" for cell in sheet_rows[0]]
        for raw in sheet_rows[1:]:
            if raw is None or all(cell is None or str(cell).strip() == "" for cell in raw):
                continue
            record = {"sheet": name}
            for index, header in enumerate(headers):
                if not header or index >= len(raw) or raw[index] is None:
                    continue
                if header == "vector":
                    record["vector"] = _parse_vector(raw[index])
                else:
                    record[header] = raw[index]
            record.setdefault("vector", ())
            record.setdefault("template", "")
            rows.append(record)
    book.close()
    return rows


def embed_sentence(text):
    """MiniLM on one sentence. Same model that wrote the Excel column."""
    return embed_sentences([text])[0]


def embed_sentences(texts):
    model = _embedding_model()
    vectors = []
    for vector in model.embed(texts):
        vectors.append(tuple(float(value) for value in vector))
    return vectors


def nearest_rows(rows, sentence, vector=None):
    """Closest rows and the best score. Confident when the score clears the floor.

    A dates question returns the dates rows that clear the floor. The caller
    then keeps the nights the guest named, from the whole dates sheet.
    Any other question returns the single nearest row.
    """
    query = vector if vector is not None else embed_sentence(sentence)
    scored = []
    for row in rows:
        stored = row.get("vector") or ()
        if len(stored) != len(query) or not stored:
            continue
        scored.append((cosine(query, stored), row))
    if not scored:
        return {"rows": [], "score": 0.0, "confident": False}
    scored.sort(key=lambda item: item[0], reverse=True)
    best_score, best_row = scored[0]
    confident = best_score >= SIMILARITY_FLOOR
    if not confident:
        return {"rows": [best_row], "score": best_score, "confident": False}
    if best_row.get("sheet") == "dates":
        picked = [row for score, row in scored if row.get("sheet") == "dates" and score >= SIMILARITY_FLOOR]
    else:
        picked = [best_row]
    return {"rows": picked, "score": best_score, "confident": True}


def named_nights(text):
    """Nights named in the line, as (year or None, month, day).

    A range is the stay, so the end date is checkout and is not included.
    One date is that night. A line with no date returns nothing.
    """
    span = _RANGE_PATTERN.search(text)
    if span:
        start_day = int(span.group(1))
        end_day = int(span.group(2))
        month = _MONTHS[span.group(3).lower()]
        year = int(span.group(4)) if span.group(4) else None
        return _nights_between((year, month, start_day), (year, month, end_day))

    found = []
    for match in _DATE_PATTERN.finditer(text):
        night = _night_from_match(match)
        if night is not None:
            found.append((night, match.start(), match.end()))
    if not found:
        return []
    if len(found) == 1:
        return [found[0][0]]
    between = text[found[0][2]:found[1][1]]
    if _RANGE_WORD.search(between):
        return _nights_between(found[0][0], found[1][0])
    nights = []
    for night, _start, _end in found:
        if night not in nights:
            nights.append(night)
    return nights


def keep_named_nights(rows, text):
    """On a dates question, keep the nights the guest named.

    Another sheet is left alone. A dates question with no date in it is left alone.
    """
    if not rows or any(row.get("sheet") != "dates" for row in rows):
        return rows
    nights = named_nights(text)
    if not nights:
        return rows
    return [row for row in rows if _row_on_night(row, nights)]


_MONTH_NAMES = (
    "", "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


def speak_rows(rows):
    """The sentence Jev hears. Several nights become one sentence per room."""
    if rows and all(row.get("sheet") == "dates" for row in rows):
        return _speak_dates(rows)
    return " ".join(part for part in (fill_template(row) for row in rows) if part)


def keeps_nights(reply, rows):
    """A rewrite has to keep every night's day, month, and status."""
    if not rows or any(row.get("sheet") != "dates" for row in rows):
        return True
    lowered = reply.lower()
    for row in rows:
        found = _as_date(row.get("date"))
        if found is None:
            continue
        month = _MONTH_NAMES[found.month].lower()
        if not re.search(rf"\b{found.day}(?:st|nd|rd|th)?\b", reply):
            return False
        if month not in lowered and found.strftime("%Y-%m-%d") not in reply:
            return False
        status = str(row.get("status") or "").strip().lower()
        if status and status not in lowered:
            return False
    return True


def fill_template(row):
    """Replace {column} with that row's cells."""
    template = str(row.get("template") or "").strip()
    if not template:
        for key in ("answer", "pitch", "value", "detail"):
            if row.get(key):
                return str(row[key])
        return ""

    def replace(match):
        value = row.get(match.group(1), "")
        if value is None:
            return ""
        if isinstance(value, (date, datetime)):
            return value.strftime("%Y-%m-%d")
        return str(value)

    return re.sub(r"\{([A-Za-z0-9_]+)\}", replace, template).strip()


def _speak_dates(rows):
    order = []
    grouped = {}
    for row in rows:
        room = str(row.get("room") or "").strip() or "room"
        if room not in grouped:
            order.append(room)
            grouped[room] = []
        grouped[room].append(row)
    sentences = []
    for room in order:
        clauses = []
        for row in grouped[room]:
            status = str(row.get("status") or "").strip()
            if clauses and clauses[-1][0] == status:
                clauses[-1][1].append(row.get("date"))
            else:
                clauses.append((status, [row.get("date")]))
        bits = []
        for status, whens in clauses:
            when = _day_list(whens)
            if not bits:
                bits.append(f"{status} on {when}")
            else:
                bits.append(f"it is {status} on {when}")
        body = bits[0] if len(bits) == 1 else ", and ".join(bits)
        sentences.append(f"The {room} room is {body}.")
    return " ".join(sentences)


def _day_list(values):
    days = []
    month = ""
    for value in values:
        found = _as_date(value)
        if found is None:
            days.append(str(value))
            continue
        month = _MONTH_NAMES[found.month]
        days.append(f"the {found.day}{_ordinal(found.day)}")
    joined = " and ".join(days)
    if month:
        return f"{joined} of {month}"
    return joined


def _ordinal(day):
    if 10 <= day % 100 <= 20:
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")


def store_vectors(path):
    """Write a MiniLM vector for every questions cell. Used once, before a call."""
    book = openpyxl.load_workbook(path)
    pending = []
    for name in book.sheetnames:
        sheet = book[name]
        headers = [cell.value for cell in next(sheet.iter_rows(max_row=1))]
        if "questions" not in headers or "vector" not in headers:
            continue
        question_col = headers.index("questions") + 1
        vector_col = headers.index("vector") + 1
        for row_number in range(2, sheet.max_row + 1):
            questions = sheet.cell(row_number, question_col).value
            if questions is None or str(questions).strip() == "":
                continue
            pending.append((sheet.cell(row_number, vector_col), str(questions)))
    if pending:
        vectors = embed_sentences([questions for _cell, questions in pending])
        for (cell, _questions), vector in zip(pending, vectors):
            cell.value = ",".join(f"{number:.6f}" for number in vector)
    book.save(path)
    return len(pending)


def cosine(left, right):
    dot = 0.0
    left_norm = 0.0
    right_norm = 0.0
    for a, b in zip(left, right):
        dot += a * b
        left_norm += a * a
        right_norm += b * b
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / math.sqrt(left_norm * right_norm)


def _embedding_model():
    global _model
    if _model is None:
        from fastembed import TextEmbedding
        _model = TextEmbedding(EMBEDDING_MODEL)
    return _model


def _parse_vector(cell):
    text = str(cell).strip()
    if not text:
        return ()
    try:
        return tuple(float(part) for part in text.split(","))
    except ValueError:
        return ()


def _night_from_match(match):
    if match.group(1) and match.group(2):
        day = int(match.group(1))
        month = _MONTHS[match.group(2).lower()]
        year = int(match.group(3)) if match.group(3) else None
    elif match.group(4) and match.group(5):
        month = _MONTHS[match.group(4).lower()]
        day = int(match.group(5))
        year = int(match.group(6)) if match.group(6) else None
    else:
        year = int(match.group(7))
        month = int(match.group(8))
        day = int(match.group(9))
    if not _real_day(year or 2026, month, day):
        return None
    return (year, month, day)


def _nights_between(start, end):
    year = start[0] or end[0] or 2026
    if not _real_day(year, start[1], start[2]) or not _real_day(year, end[1], end[2]):
        return []
    current = date(year, start[1], start[2])
    stop = date(year, end[1], end[2])
    spoken_year = start[0]
    if stop <= current:
        return [(spoken_year, current.month, current.day)]
    nights = []
    while current < stop:
        nights.append((spoken_year, current.month, current.day))
        current += timedelta(days=1)
    return nights


def _real_day(year, month, day):
    try:
        date(year, month, day)
    except ValueError:
        return False
    return True


def _row_on_night(row, nights):
    found = _as_date(row.get("date"))
    if found is None:
        return False
    for year, month, day in nights:
        if found.month == month and found.day == day and (year is None or found.year == year):
            return True
    return False


def _as_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if value is None:
        return None
    text = str(value).strip()
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def vectors_missing(path):
    path = Path(path)
    if not path.is_file():
        return True
    rows = [row for row in load_rows(path) if row.get("template")]
    if not rows:
        return True
    return any(not row.get("vector") for row in rows)
