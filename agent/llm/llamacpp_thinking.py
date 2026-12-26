"""llama.cpp template effort discovery and server-enforced thinking budget presets."""
from jinja2 import Environment, TemplateSyntaxError

from . import thinking as th

BUDGET_STYLE = 'llamacpp_budget'
BUDGETS = {'off': 0, 'low': 512, 'medium': 2048, 'high': 8192, 'max': -1}
CONTROLS_VERSION = 1
TEMPLATES = ('chat_template', 'chat_template_tool_use')


def efforts(caps):
    advertised = caps.get('reasoning_effort_levels') if isinstance(caps, dict) else None
    if not isinstance(advertised, list) or caps.get('supports_reasoning_effort') is False:
        return []
    return list(dict.fromkeys(level for level in advertised
                             if isinstance(level, str) and level in th.REASONING_EFFORTS))


def controls(props):
    caps = props.get('chat_template_caps')
    caps = caps if isinstance(caps, dict) else {}
    native = efforts(caps)
    if native:
        return native, 'llamacpp_effort'
    supported = any(caps.get(key) is True for key in (
        'supports_reasoning_effort', 'supports_preserve_reasoning', 'supports_thinking'))
    if not supported:
        for key in TEMPLATES:
            template = props.get(key)
            if not isinstance(template, str):
                continue
            try:
                # Lex only: never compile or execute a server-supplied template. Names
                # inside quoted strings, comments and raw blocks do not count.
                supported = any(kind == 'name' and value == 'enable_thinking'
                                for _, kind, value in Environment().lex(template))
            except TemplateSyntaxError:
                continue
            if supported:
                break
    return (list(BUDGETS), BUDGET_STYLE) if supported else ([], '')


def metadata(props):
    # Templates are model metadata, while connect codes and server paths stay private.
    keys = (*TEMPLATES, 'chat_template_caps', 'default_generation_settings', 'modalities',
            'build_info', 'is_sleeping')
    return {**{key: props[key] for key in keys if key in props},
            'thinking_controls_version': CONTROLS_VERSION}


def budget_body(level):
    if level not in BUDGETS:
        return {}
    return {'reasoning_budget_tokens': BUDGETS[level],
            'chat_template_kwargs': {'enable_thinking': level != 'off'},
            **({'reasoning_effort': 'none'} if level == 'off' else {})}
