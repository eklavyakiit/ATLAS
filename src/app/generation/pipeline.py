import re

from pydantic import ValidationError

from ..schemas.answer import AtlasAnswer, ModelAnswer
from ..schemas.retrieval import HybridResult
from .context_budget import DEFAULT_CONTEXT_CHARS, MAX_QUESTION_CHARS
from .context_builder import build_context
from .prompts import build_messages


def generate_answer(result: HybridResult, llm, max_chars=DEFAULT_CONTEXT_CHARS) -> AtlasAnswer:
    if not result.query.strip() or len(result.query) > MAX_QUESTION_CHARS:
        raise ValueError("Question must contain 1 to 4000 characters")
    context, sources = build_context(result, max_chars)
    if not sources:
        return AtlasAnswer(answer="Not enough retrieved source evidence to answer this question.",
                           citations=[], insufficient_context=True)
    messages = build_messages(result.query, context)
    for attempt in range(2):
        try:
            raw = llm.generate(messages)
            parsed = ModelAnswer.model_validate_json(raw)
            # Accept [S1], [S1, S2], and adjacent citation markers.
            groups = re.findall(r"\[\s*(S\d+(?:(?:\s*[,;]\s*|\s+)S\d+)*)\s*\]", parsed.answer)
            inline = list(dict.fromkeys(source_id for group in groups
                                       for source_id in re.findall(r"S\d+", group)))
            # Inline citations are the single source of truth.
            if any(source_id not in sources for source_id in inline):
                raise ValueError("LLM answer contains invalid citations")
            if not inline and not parsed.insufficient_context:
                raise ValueError("LLM returned an answer without supporting citations")
            return AtlasAnswer(answer=parsed.answer, citations=[sources[source_id] for source_id in inline],
                               insufficient_context=parsed.insufficient_context)
        except (ValidationError, ValueError) as exc:
            if attempt:
                raise ValueError("Answer generation failed after retry: invalid JSON, citations or incomplete response") from exc
            messages = messages + [{"role": "user", "content": "Try again. Return complete valid JSON and cite each source separately, e.g. [S1] [S2]. Never use IDs absent from evidence."}]
