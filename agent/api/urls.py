"""The session-authenticated API under /api/agent/ (SPEC 12)."""
from django.urls import path
from rest_framework.permissions import IsAuthenticated
from . import views_chat as chat, views_config as config, views_memory as memory
from . import views_mcp as mcp, views_skills as skills

app_name='agent'
urlpatterns=[
    path('providers/',config.Providers.as_view()),
    path('connections/',config.Connections.as_view()),
    path('connections/<int:pk>/',config.ConnectionDetail.as_view()),
    path('connections/<int:pk>/test/',config.ConnectionAction.as_view(action='check')),
    path('connections/<int:pk>/models/refresh/',config.ConnectionAction.as_view(action='refresh_models', permission_classes=[IsAuthenticated])),
    path('settings/',config.Settings.as_view()),
    path('tools/',config.Tools.as_view()),
    path('tools/policy/',config.ToolPolicies.as_view()),
    path('conversations/',chat.Conversations.as_view()),
    path('conversations/<int:pk>/',chat.ConversationDetail.as_view()),
    path('conversations/<int:pk>/messages/',chat.Messages.as_view()),
    path('runs/<int:pk>/',chat.RunDetail.as_view()),
    path('runs/<int:pk>/events/',chat.RunEvents.as_view()),
    path('runs/<int:pk>/approvals/',chat.RunAction.as_view(action='approvals')),
    path('runs/<int:pk>/cancel/',chat.RunAction.as_view(action='cancel')),
    path('runs/<int:pk>/resume/',chat.RunAction.as_view(action='resume')),
    path('tool-calls/',chat.ToolCalls.as_view()),
    path('mcp-servers/',mcp.Servers.as_view()),
    path('mcp-servers/<int:pk>/',mcp.ServerDetail.as_view()),
    path('mcp-servers/<int:pk>/test/',mcp.ServerTest.as_view()),
    path('skills/',skills.Skills.as_view()),
    path('skills/import/',skills.SkillImport.as_view()),
    path('skills/builtin/<slug:name>/',skills.BuiltinSkill.as_view()),
    path('skills/<int:pk>/',skills.SkillDetail.as_view()),
    path('skills/<int:pk>/export/',skills.SkillExport.as_view()),
    path('memory/',memory.Memory.as_view()),
    path('memory/<int:pk>/',memory.MemoryDetail.as_view()),
]
