"""llama.cpp's advertised template efforts, through the real OpenAI-compatible client."""
import httpx
from django.test import SimpleTestCase

from agent.llm.base import ConnectionConfig
from agent.llm.openai_compat import OpenAICompatibleProvider
from agent.tests.test_openai_compat import Recorder, provider, simple_request, sse

THINKING_TEMPLATE = '{% if enable_thinking %}<think>{% else %}<think></think>{% endif %}'


def listed_model(props):
    def handle(request):
        if request.url.path.endswith('/models'):
            return httpx.Response(200, json={'data': [{'id': 'a', 'owned_by': 'llamacpp'}]})
        return httpx.Response(200, json=props)

    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        return OpenAICompatibleProvider(ConnectionConfig(kind='openai_compatible',
            base_url='https://llama.example/v1'), http_client=client).list_models()[0]


class LlamaCppMetadataTests(SimpleTestCase):
    def test_thinking_template_without_effort_levels_gets_budget_presets(self):
        info = listed_model({'chat_template': THINKING_TEMPLATE, 'chat_template_caps': {
            'supports_reasoning_effort': False, 'reasoning_effort_levels': []}})
        self.assertEqual(info.thinking, ['off', 'low', 'medium', 'high', 'max'])
        self.assertEqual(info.details['thinking_style'], 'llamacpp_budget')
        self.assertEqual(info.details['thinking_budget_presets'], {
            'off': 0, 'low': 512, 'medium': 2048, 'high': 8192, 'max': -1})
        self.assertEqual(info.details['llamacpp']['chat_template'], THINKING_TEMPLATE)

    def test_explicit_thinking_capability_works_without_a_template(self):
        for caps in ({'supports_preserve_reasoning': True, 'supports_reasoning_effort': False,
                      'reasoning_effort_levels': []}, {'supports_reasoning_effort': True}):
            info = listed_model({'chat_template_caps': caps})
            self.assertEqual(info.thinking, ['off', 'low', 'medium', 'high', 'max'])

    def test_native_efforts_take_priority_over_budget_fallback(self):
        info = listed_model({'chat_template': THINKING_TEMPLATE, 'chat_template_caps': {
            'supports_reasoning_effort': True, 'reasoning_effort_levels': ['low', 'xhigh']}})
        self.assertEqual(info.thinking, ['low', 'xhigh'])
        self.assertNotIn('thinking_budget_presets', info.details)

    def test_budget_choices_reach_the_wire_as_token_limits(self):
        for level, budget in [('off', 0), ('low', 512), ('medium', 2048), ('high', 8192), ('max', -1)]:
            with self.subTest(level=level):
                recorder = Recorder(sse('text_stream.sse'))
                adapter = provider(recorder, extra={'chat_template_kwargs': {'preserve_thinking': True}})
                list(adapter.stream(simple_request(params={'thinking': level, 'thinking_style': 'llamacpp_budget'})))
                body = recorder.body()
                self.assertEqual(body['reasoning_budget_tokens'], budget)
                self.assertEqual(body['chat_template_kwargs'], {
                    'preserve_thinking': True, 'enable_thinking': level != 'off'})
                if level == 'off':
                    self.assertEqual(body['reasoning_effort'], 'none')
                else:
                    self.assertNotIn('reasoning_effort', body)

    def test_default_budget_does_not_override_the_server(self):
        recorder = Recorder(sse('text_stream.sse'))
        list(provider(recorder).stream(simple_request(params={'thinking': '', 'thinking_style': 'llamacpp_budget'})))
        self.assertNotIn('reasoning_budget_tokens', recorder.body())
        self.assertNotIn('chat_template_kwargs', recorder.body())

    def test_template_text_and_comments_do_not_imply_thinking_support(self):
        for template in ('enable_thinking', '{{ "enable_thinking" }}', '{# enable_thinking #}',
                         '{% raw %}{{ enable_thinking }}{% endraw %}'):
            self.assertEqual(listed_model({'chat_template': template, 'chat_template_caps': {}}).thinking, [])

    def test_props_efforts_are_fetched_per_model_including_remote_servers(self):
        for base in ('http://localhost:8080/v1', 'https://llama.example/proxy/v1'):
            with self.subTest(base=base):
                requests = []

                def handle(request):
                    requests.append(request)
                    if request.url.path.endswith('/v1/models'):
                        return httpx.Response(200, json={'data': [
                            {'id': 'model-a', 'object': 'model', 'owned_by': 'llamacpp',
                             'meta': {'n_ctx_train': 131072}},
                            {'id': 'model-b', 'object': 'model', 'owned_by': 'llamacpp'},
                        ]})
                    if request.url.path.endswith('/props'):
                        self.assertEqual(request.url.params['autoload'], 'false')
                        self.assertEqual(request.headers['authorization'], 'Bearer test-key')
                        levels = ['low', 'medium', 'xhigh'] if request.url.params['model'] == 'model-a' else ['minimal', 'high', 'max']
                        return httpx.Response(200, json={
                            'chat_template_caps': {'supports_tools': True, 'supports_tool_calls': True,
                                                   'supports_reasoning_effort': True,
                                                   'reasoning_effort_levels': levels},
                            'default_generation_settings': {'n_ctx': 32768},
                        })
                    return httpx.Response(404, json={})

                with httpx.Client(transport=httpx.MockTransport(handle)) as client:
                    adapter = OpenAICompatibleProvider(ConnectionConfig(
                        kind='openai_compatible', base_url=base, api_key='test-key'), http_client=client)
                    models = adapter.list_models()
                self.assertEqual(models[0].thinking, ['low', 'medium', 'xhigh'])
                self.assertEqual(models[1].thinking, ['minimal', 'high', 'max'])
                self.assertEqual(models[0].context_window, 32768)
                self.assertEqual(len([r for r in requests if r.url.path.endswith('/props')]), 2)

    def test_missing_or_unavailable_efforts_are_not_invented(self):
        for props in (
            {'chat_template_caps': {'supports_reasoning_effort': False, 'reasoning_effort_levels': []}},
            {'chat_template_caps': {}},
            None,
        ):
            with self.subTest(props=props):
                def handle(request):
                    if request.url.path.endswith('/models'):
                        return httpx.Response(200, json={'data': [
                            {'id': 'a', 'owned_by': 'llamacpp', 'meta': {'n_ctx_train': 65536}}]})
                    return httpx.Response(200, json=props) if props is not None else httpx.Response(503)

                with httpx.Client(transport=httpx.MockTransport(handle)) as client:
                    info = OpenAICompatibleProvider(ConnectionConfig(kind='openai_compatible',
                        base_url='https://llama.example/v1'), http_client=client).list_models()[0]
                self.assertEqual(info.thinking, [])
                self.assertEqual(info.context_window, 65536)

    def test_inline_caps_need_no_additional_requests_and_ignore_invalid_entries(self):
        recorder = Recorder(httpx.Response(200, json={'data': [
            {'id': 'a', 'owned_by': 'llamacpp', 'chat_template_caps': {
                'supports_reasoning_effort': True,
                'reasoning_effort_levels': ['minimal', 'xhigh', 'xhigh', {}, None, 'unsupported', 'max']}}]}))
        info = provider(recorder).list_models()[0]
        self.assertEqual(info.thinking, ['minimal', 'xhigh', 'max'])
        self.assertEqual(len(recorder.requests), 1)

    def test_extended_efforts_reach_chat_completions_unchanged(self):
        for level in ('minimal', 'xhigh', 'max'):
            with self.subTest(level=level):
                recorder = Recorder(sse('text_stream.sse'))
                list(provider(recorder).stream(simple_request(params={'thinking': level})))
                self.assertEqual(recorder.body()['reasoning_effort'], level)
