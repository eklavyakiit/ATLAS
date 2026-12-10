import re
import json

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
    messages = build_messages(result.query, context, result.traversal_direction)
    for attempt in range(2):
        try:
            raw = llm.generate(messages)
            parsed = ModelAnswer.model_validate_json(raw)
            # Accept [S1], [S1, S2], and adjacent citation markers.
            groups = re.findall(r"\[\s*(S\d+(?:(?:\s*[,;]\s*|\s+)S\d+)*)\s*\]", parsed.answer)
            inline = list(dict.fromkeys(source_id for group in groups
                                       for source_id in re.findall(r"S\d+", group)))
            # Reject malformed citation-like groups rather than silently ignoring them.
            for marker in re.findall(r"\[([^\]\n]*?)\]", parsed.answer):
                if re.match(r"\s*S\d+", marker, re.I) and not re.fullmatch(
                    r"\s*S\d+(?:(?:\s*[,;]\s*|\s+)S\d+)*\s*", marker
                ):
                    raise ValueError("LLM answer contains malformed citations")
            # Inline citations are the single source of truth.
            if any(source_id not in sources for source_id in inline):
                raise ValueError("LLM answer contains invalid citations")
            if not inline and not parsed.insufficient_context:
                raise ValueError("LLM returned an answer without supporting citations")
            return AtlasAnswer(answer=parsed.answer, citations=[sources[source_id] for source_id in inline],
                               insufficient_context=parsed.insufficient_context)
        except (ValidationError, ValueError) as exc:
            if attempt:
                if result.traversal_direction in ("in", "out"):
                    # Never attach citations to unsupported model prose. Report only
                    # relationships actually present in the budgeted evidence.
                    edges = json.loads(context)["relationships"]
                    used = {}
                    lines = []
                    for edge in edges:
                        a, b = edge["source"], edge["target"]
                        used[a], used[b] = sources[a], sources[b]
                        lines.append(f"- {sources[a].qualified_name} [{a}] "
                                     f"--{edge['type']} ({edge['status']})--> "
                                     f"{sources[b].qualified_name} [{b}]")
                    if lines:
                        return AtlasAnswer(
                            answer="The model could not produce a validated explanation. "
                                   "Retrieved static dependency evidence (caller/dependent points to dependency):\n"
                                   + "\n".join(lines)
                                   + "\nThese are candidate relationships, not an exhaustive impact analysis. "
                                     "Use /impact or /deps with the exact symbol for a focused traversal.",
                            citations=list(used.values()), insufficient_context=True)
                    return AtlasAnswer(answer="Unable to produce a grounded dependency answer. "
                                       "Use /impact or /deps with the exact function name.",
                                       citations=[], insufficient_context=True)
                raise ValueError("Answer generation failed after retry: invalid JSON, citations or incomplete response") from exc
            messages = messages + [{"role": "user", "content": "Previous response failed validation. Generate a new answer from the evidence. Every factual claim must end with its actual source marker, e.g. [S1]. If you cannot support a claim, omit it. Return valid JSON. Allowed IDs: " + ", ".join(sources) + ". Set insufficient_context=true if necessary."}]
