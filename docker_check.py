"""One typed turn against the database in this container."""

import asyncio

import app
import search
import store


async def main():
    app.load_env()
    rows = search.load_rows("homestay.xlsx")
    connection = await app.run_db(store.open_database)
    if connection is None:
        raise SystemExit("database did not open")
    conversation_id = await app.run_db(store.start_conversation, connection)
    pets, _stopped, _audio = await app.one_turn("Are pets allowed?", rows, connection, conversation_id)
    print(pets)
    booking, _stopped, _audio = await app.one_turn("Book it under Arnav.", rows, connection, conversation_id)
    print(booking)
    assert "Arnav" not in booking
    print("ok", conversation_id)
    await app.run_db(connection.close)


asyncio.run(main())
