import logging

from openai import OpenAI
from openai.types.chat import ChatCompletionMessageParam

from backend.config import ReasoningEffort, settings

logger = logging.getLogger(__name__)

_openai_client: OpenAI | None = None


def get_openai_client() -> OpenAI:
    global _openai_client

    if _openai_client is None:
        if not settings.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY is not set")

        _openai_client = OpenAI(api_key=settings.OPENAI_API_KEY)
        logger.info("OpenAI client initialized")
    return _openai_client


def generate_response(
    prompt: str,
    system_prompt: str | None = None,
    model: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    *,
    reasoning_effort: ReasoningEffort | None = None,
) -> str:
    client = get_openai_client()
    selected_model = model or settings.LLM_MODEL
    token_limit = settings.LLM_MAX_COMPLETION_TOKENS if max_tokens is None else max_tokens

    messages: list[ChatCompletionMessageParam] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    logger.info("Generating response with model %s", selected_model)
    if selected_model.startswith(("gpt-6-luna", "gpt-5.6-luna")):
        response = client.chat.completions.create(
            model=selected_model,
            messages=messages,
            reasoning_effort=reasoning_effort or settings.LLM_REASONING_EFFORT,
            max_completion_tokens=token_limit,
        )
    else:
        response = client.chat.completions.create(
            model=selected_model,
            messages=messages,
            temperature=settings.LLM_TEMPERATURE if temperature is None else temperature,
            max_tokens=token_limit,
        )

    choice = response.choices[0] if response.choices else None
    if choice and choice.finish_reason == "length":
        raise RuntimeError(f"Model {selected_model} reached the completion token limit")
    content = choice.message.content if choice else None
    if not content or not content.strip():
        raise RuntimeError(f"Model {selected_model} returned no answer text")
    logger.info("Response generated with model %s", selected_model)
    return content
