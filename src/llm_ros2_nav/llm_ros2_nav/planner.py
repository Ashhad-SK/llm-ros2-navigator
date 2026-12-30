"""Natural-language navigation planners using stdlib HTTP or an offline rule parser."""

from __future__ import annotations

import json
import os
import re
from typing import Any, Protocol
import urllib.error
import urllib.parse
import urllib.request

from .locations import LocationRegistry
from .models import NavPlan, NavStep, PlanValidationError

_FENCE_RE = re.compile(r'```(?:json)?\s*(.*?)\s*```', re.DOTALL | re.IGNORECASE)
_CLAUSE_SPLIT_RE = re.compile(r'\s*(?:,|;|\band\s+then\b|\bthen\b|\band\b)\s*', re.IGNORECASE)
_STOP_RE = re.compile(r'^(?:stop|halt|cancel|abort)(?:\s+now|\s+moving|\s+navigation)?$', re.IGNORECASE)
_WAIT_RE = re.compile(
    r'^(?:wait|pause|stay)(?:\s+for)?\s+(\d+(?:\.\d+)?)\s*(?:seconds?|secs?|s)$',
    re.IGNORECASE,
)
_RETURN_RE = re.compile(
    r'^(?:come\s+back|return\s+home|go\s+back|return\s+to\s+base|return\s+to\s+dock|go\s+home)$',
    re.IGNORECASE,
)
_GOTO_RE = re.compile(
    r'^(?:go|navigate|move|head|drive|visit)(?:\s+to)?\s+(.+)$',
    re.IGNORECASE,
)
_LEADING_ARTICLE_RE = re.compile(r'^(?:the|a|an)\s+', re.IGNORECASE)


class PlannerBackend(Protocol):
    name: str

    def generate(self, system_prompt: str, user_command: str, registry: LocationRegistry) -> str:
        ...


def extract_json(text: str) -> dict[str, Any]:
    """Extract a JSON object from raw text or a markdown code fence."""
    stripped = text.strip()
    if not stripped:
        raise ValueError('Empty response from planner backend')

    match = _FENCE_RE.search(stripped)
    candidate = match.group(1).strip() if match else stripped

    parsed = json.loads(candidate)
    if not isinstance(parsed, dict):
        raise ValueError(f'Expected JSON object, got {type(parsed).__name__}')
    return parsed


def build_system_prompt(registry: LocationRegistry) -> str:
    """Build the system instruction constraining the LLM to emit strict navigation JSON."""
    return (
        'You are a robot navigation planner for a ROS 2 / Nav2 mobile robot.\n'
        'Convert the user command into a JSON object with this exact schema:\n'
        '{\n'
        '  "explanation": "brief summary of the plan",\n'
        '  "steps": [\n'
        '    {"action": "goto", "target": "<location_name>"},\n'
        '    {"action": "wait", "duration_sec": <positive_number>},\n'
        '    {"action": "return_home"},\n'
        '    {"action": "stop"}\n'
        '  ]\n'
        '}\n\n'
        'Rules:\n'
        '- Respond with JSON only. No prose outside the JSON.\n'
        '- Allowed actions: goto, wait, return_home, stop.\n'
        '- Use ONLY the known locations listed below.\n'
        f'- Wait duration must be > 0 and <= {registry.max_wait_sec} seconds.\n'
        f'- At most {registry.max_steps} steps per command.\n'
        '- If asked to stop/cancel/abort, output a single {"action": "stop"} step.\n\n'
        'Known locations:\n'
        f'{registry.format_for_prompt()}\n'
    )


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any]:
    data = json.dumps(payload).encode('utf-8')
    req_headers = {'Content-Type': 'application/json', **headers}
    req = urllib.request.Request(url, data=data, headers=req_headers, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode('utf-8')
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode('utf-8', errors='replace') if exc.fp else str(exc)
        raise RuntimeError(f'HTTP {exc.code} from {url}: {detail}') from exc
    return json.loads(body)


def _is_localhost_url(url: str) -> bool:
    host = urllib.parse.urlparse(url).hostname or ''
    return host in ('localhost', '127.0.0.1', '::1', 'host.docker.internal')


class OpenAICompatibleBackend:
    """Backend for OpenAI-compatible chat completion endpoints (OpenAI, Groq, Ollama, OpenRouter)."""

    def __init__(
        self,
        api_key: str,
        model: str = 'gpt-4o-mini',
        base_url: str = 'https://api.openai.com/v1',
        timeout: float = 30.0,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.name = 'openai_compatible'

    def generate(self, system_prompt: str, user_command: str, registry: LocationRegistry) -> str:
        del registry  # already formatted into system_prompt
        url = f'{self.base_url}/chat/completions'
        headers: dict[str, str] = {}
        if self.api_key:
            headers['Authorization'] = f'Bearer {self.api_key}'
        payload = {
            'model': self.model,
            'temperature': 0.0,
            'response_format': {'type': 'json_object'},
            'messages': [
                {'role': 'system', 'content': system_prompt},
                {'role': 'user', 'content': user_command},
            ],
        }
        response = _post_json(url, payload, headers, self.timeout)
        return str(response['choices'][0]['message']['content'])


class GeminiBackend:
    """Backend for the Google Gemini REST generateContent endpoint."""

    def __init__(
        self,
        api_key: str,
        model: str = 'gemini-2.5-flash',
        timeout: float = 30.0,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.name = 'gemini'

    def generate(self, system_prompt: str, user_command: str, registry: LocationRegistry) -> str:
        del registry  # already formatted into system_prompt
        url = (
            f'https://generativelanguage.googleapis.com/v1beta/models/'
            f'{self.model}:generateContent?key={urllib.parse.quote(self.api_key)}'
        )
        payload = {
            'systemInstruction': {'parts': [{'text': system_prompt}]},
            'contents': [{'role': 'user', 'parts': [{'text': user_command}]}],
            'generationConfig': {
                'responseMimeType': 'application/json',
                'temperature': 0.0,
            },
        }
        response = _post_json(url, payload, {}, self.timeout)
        return str(response['candidates'][0]['content']['parts'][0]['text'])


class RuleBasedBackend:
    """Deterministic offline parser for smoke tests, CI, and API-free operation."""

    name = 'rule_based'

    def generate(self, system_prompt: str, user_command: str, registry: LocationRegistry) -> str:
        del system_prompt
        clauses = [c.strip(' .!?;:') for c in _CLAUSE_SPLIT_RE.split(user_command.strip())]
        steps: list[dict[str, Any]] = []
        notes: list[str] = []

        for clause in clauses:
            if not clause:
                continue
            if _STOP_RE.match(clause):
                steps.append({'action': 'stop'})
                notes.append('stop')
                continue

            wait_match = _WAIT_RE.match(clause)
            if wait_match:
                sec = float(wait_match.group(1))
                steps.append({'action': 'wait', 'duration_sec': sec})
                notes.append(f'wait {sec:g}s')
                continue

            if _RETURN_RE.match(clause):
                steps.append({'action': 'return_home'})
                notes.append('return home')
                continue

            goto_match = _GOTO_RE.match(clause)
            if goto_match:
                target = _LEADING_ARTICLE_RE.sub('', goto_match.group(1).strip()).strip()
                steps.append({'action': 'goto', 'target': target})
                notes.append(f'go to {target}')
                continue

            if registry.resolve(clause) is not None:
                target = _LEADING_ARTICLE_RE.sub('', clause).strip()
                steps.append({'action': 'goto', 'target': target})
                notes.append(f'go to {target}')
                continue

            # Pass unrecognized clause as a goto target so the validator rejects it explicitly.
            steps.append({'action': 'goto', 'target': clause})
            notes.append(f'unrecognized clause: {clause}')

        explanation = 'Parsed offline: ' + ', '.join(notes) if notes else 'No actionable clauses found'
        return json.dumps({'explanation': explanation, 'steps': steps})


def create_backend(provider: str = 'auto', model: str = '', base_url: str = '') -> PlannerBackend:
    """Create a planner backend from explicit selection or available environment variables."""
    prov = (provider or 'auto').strip().lower()
    env_base_url = os.environ.get('OPENAI_BASE_URL', '').strip()
    effective_base_url = base_url.strip() or env_base_url or 'https://api.openai.com/v1'
    openai_key = os.environ.get('OPENAI_API_KEY', '').strip()
    gemini_key = os.environ.get('GEMINI_API_KEY', '').strip()

    if prov in ('offline', 'rule_based'):
        return RuleBasedBackend()

    if prov in ('openai', 'openai_compatible'):
        if not openai_key and not _is_localhost_url(effective_base_url):
            raise ValueError(
                'OPENAI_API_KEY is required for provider=openai unless --base-url points to localhost.'
            )
        return OpenAICompatibleBackend(
            api_key=openai_key,
            model=model or 'gpt-4o-mini',
            base_url=effective_base_url,
        )

    if prov == 'gemini':
        if not gemini_key:
            raise ValueError('GEMINI_API_KEY is required for provider=gemini.')
        return GeminiBackend(api_key=gemini_key, model=model or 'gemini-2.5-flash')

    if prov == 'auto':
        if openai_key:
            return OpenAICompatibleBackend(
                api_key=openai_key,
                model=model or 'gpt-4o-mini',
                base_url=effective_base_url,
            )
        if gemini_key:
            return GeminiBackend(api_key=gemini_key, model=model or 'gemini-2.5-flash')
        return RuleBasedBackend()

    raise ValueError(f'Unknown provider: {provider!r}')


class LLMPlanner:
    """Wraps a LocationRegistry and backend to produce structured NavPlan objects."""

    def __init__(self, registry: LocationRegistry, backend: PlannerBackend) -> None:
        self.registry = registry
        self.backend = backend

    def plan(self, command: str) -> NavPlan:
        if not command or not command.strip():
            raise PlanValidationError('Command cannot be empty.')

        system_prompt = build_system_prompt(self.registry)
        raw_output = self.backend.generate(system_prompt, command.strip(), self.registry)
        try:
            data = extract_json(raw_output)
        except ValueError as exc:
            raise PlanValidationError(f'Invalid JSON from planner backend: {exc}') from exc

        raw_steps = data.get('steps')
        if not isinstance(raw_steps, list):
            raise PlanValidationError('Planner output field "steps" must be a list.')

        steps: list[NavStep] = []
        for idx, item in enumerate(raw_steps):
            if not isinstance(item, dict):
                raise PlanValidationError(f'Step {idx} must be a JSON object.')
            action = item.get('action')
            if not isinstance(action, str):
                raise PlanValidationError(f'Step {idx} is missing string field "action".')
            target_raw = item.get('target')
            target = str(target_raw) if target_raw is not None else None
            duration_raw = item.get('duration_sec', 0.0)
            try:
                duration_sec = float(duration_raw) if duration_raw is not None else 0.0
            except (TypeError, ValueError) as exc:
                raise PlanValidationError(
                    f'Step {idx} has non-numeric duration_sec: {duration_raw!r}'
                ) from exc

            steps.append(
                NavStep(
                    action=action.strip().lower(),
                    target=target,
                    duration_sec=duration_sec,
                )
            )

        explanation = str(data.get('explanation', ''))
        return NavPlan(
            steps=steps,
            raw_command=command.strip(),
            explanation=explanation,
            provider=getattr(self.backend, 'name', 'unknown'),
        )
