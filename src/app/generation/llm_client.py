import os

from dotenv import load_dotenv
from groq import Groq


class GroqEngine:
    def __init__(self):
        load_dotenv()
        key = os.getenv("GROQ_API_KEY")
        if not key:
            raise ValueError("GROQ_API_KEY is missing from .env")
        self.model = os.getenv("GROQ_MODEL") or "openai/gpt-oss-20b"
        self.client = Groq(api_key=key, timeout=60.0, max_retries=2)

    def generate(self, messages):
        completion = self.client.chat.completions.create(
            model=self.model, messages=messages, temperature=0.2,
            max_completion_tokens=8192, response_format={"type": "json_object"},
        )
        choice = completion.choices[0]
        if choice.finish_reason != "stop" or not choice.message.content:
            raise ValueError(f"Groq returned an incomplete answer (finish_reason={choice.finish_reason})")
        return choice.message.content

    def close(self):
        self.client.close()
