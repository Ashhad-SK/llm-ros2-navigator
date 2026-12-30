import io
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from llm_ros2_nav.locations import LocationRegistry
from llm_ros2_nav.models import PlanValidationError
from llm_ros2_nav.planner import (
    GeminiBackend,
    LLMPlanner,
    OpenAICompatibleBackend,
    RuleBasedBackend,
    create_backend,
    extract_json,
)

CONFIG_PATH = Path(__file__).resolve().parent.parent / 'config' / 'locations.yaml'


class _FakeResponse:
    def __init__(self, body: dict):
        self._buf = io.BytesIO(json.dumps(body).encode('utf-8'))

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _StaticBackend:
    name = 'static_test'

    def __init__(self, text: str):
        self._text = text

    def generate(self, system_prompt: str, user_command: str, registry: LocationRegistry) -> str:
        return self._text


def test_extract_json_raw_and_fenced():
    assert extract_json('{"steps": []}') == {'steps': []}
    fenced = 'Sure!\n```json\n{"explanation": "ok", "steps": [{"action": "stop"}]}\n```'
    assert extract_json(fenced)['steps'] == [{'action': 'stop'}]
    with pytest.raises(ValueError):
        extract_json('not json at all')
    with pytest.raises(ValueError):
        extract_json('[1, 2, 3]')


def test_rule_based_multistep():
    registry = LocationRegistry.from_yaml(CONFIG_PATH)
    planner = LLMPlanner(registry, RuleBasedBackend())

    plan = planner.plan('go to the kitchen, wait 5 seconds, and come back')
    assert plan.provider == 'rule_based'
    assert [(s.action, s.target, s.duration_sec) for s in plan.steps] == [
        ('goto', 'kitchen', 0.0),
        ('wait', None, 5.0),
        ('return_home', None, 0.0),
    ]

    stop_plan = planner.plan('stop now')
    assert [s.action for s in stop_plan.steps] == ['stop']

    alias_plan = planner.plan('drive to the loading bay')
    assert [(s.action, s.target) for s in alias_plan.steps] == [('goto', 'loading bay')]


def test_openai_compatible_backend_mocked():
    registry = LocationRegistry.from_yaml(CONFIG_PATH)
    fake_api = {
        'choices': [
            {
                'message': {
                    'content': json.dumps({
                        'explanation': 'Head to kitchen',
                        'steps': [{'action': 'goto', 'target': 'kitchen'}],
                    })
                }
            }
        ]
    }
    backend = OpenAICompatibleBackend(api_key='test-key', model='fake-model')
    planner = LLMPlanner(registry, backend)

    with patch('urllib.request.urlopen', return_value=_FakeResponse(fake_api)) as mock_open:
        plan = planner.plan('go to the kitchen')
        assert mock_open.called
        assert plan.provider == 'openai_compatible'
        assert plan.steps[0].action == 'goto'
        assert plan.steps[0].target == 'kitchen'


def test_gemini_backend_mocked():
    registry = LocationRegistry.from_yaml(CONFIG_PATH)
    fake_api = {
        'candidates': [
            {
                'content': {
                    'parts': [
                        {
                            'text': json.dumps({
                                'explanation': 'Go home',
                                'steps': [{'action': 'return_home'}],
                            })
                        }
                    ]
                }
            }
        ]
    }
    backend = GeminiBackend(api_key='test-key', model='gemini-2.5-flash')
    planner = LLMPlanner(registry, backend)

    with patch('urllib.request.urlopen', return_value=_FakeResponse(fake_api)) as mock_open:
        plan = planner.plan('come back')
        assert mock_open.called
        assert plan.provider == 'gemini'
        assert plan.steps[0].action == 'return_home'


def test_create_backend_auto_and_offline(monkeypatch):
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    assert isinstance(create_backend('auto'), RuleBasedBackend)
    assert isinstance(create_backend('offline'), RuleBasedBackend)

    monkeypatch.setenv('OPENAI_API_KEY', 'dummy')
    assert isinstance(create_backend('auto'), OpenAICompatibleBackend)
    assert isinstance(create_backend('offline'), RuleBasedBackend)

    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    monkeypatch.setenv('GEMINI_API_KEY', 'dummy')
    assert isinstance(create_backend('auto'), GeminiBackend)


def test_invalid_planner_outputs_raise():
    registry = LocationRegistry.from_yaml(CONFIG_PATH)
    with pytest.raises(PlanValidationError):
        LLMPlanner(registry, _StaticBackend('garbage')).plan('go home')
    with pytest.raises(PlanValidationError):
        LLMPlanner(registry, _StaticBackend('{"steps": "not-a-list"}')).plan('go home')
    with pytest.raises(PlanValidationError):
        LLMPlanner(registry, _StaticBackend('{"steps": [123]}')).plan('go home')
