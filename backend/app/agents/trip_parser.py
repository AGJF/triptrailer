"""Trip parser: the traveller's one-sentence trip description -> TripProfile."""

from app.llm import LLMClient
from app.prompt_loader import load_prompt
from app.schemas import TripProfile


class EmptyTrip(Exception):
    user_message = "Please describe your trip in a sentence, for example where you're going and for how long."


async def parse_trip(client: LLMClient, text: str) -> TripProfile:
    if not text.strip():
        raise EmptyTrip()
    return await client.call_json(
        "trip_parser", "fast", load_prompt("trip_parser"), f"Trip description:\n{text.strip()}", TripProfile
    )
