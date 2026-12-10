# Character budget is a conservative size guard, not an exact tokenizer.
DEFAULT_CONTEXT_CHARS = 24000
MAX_QUESTION_CHARS = 4000


def fits_context(text: str, limit: int) -> bool:
    return len(text) <= limit
