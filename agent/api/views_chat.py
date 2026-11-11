"""Owner-scoped chat and persisted run controls."""
from django.shortcuts import get_object_or_404
from django.db import transaction
from agent.models.choices import ACTIVE_RUN_STATUSES
from rest_framework.response import Response
from agent.models import Conversation, Run, ToolCall
from agent.runtime import runs
from agent.runtime.dispatcher import ApprovalDecision
from .common import AgentView, boolean, integer, page
from .serializers_chat import ConversationSerializer, TextInput, DecisionInput
from . import payloads


def conversations(user):
    return Conversation.objects.filter(owner=user).select_related('connection')


class Conversations(AgentView):
    def get(self, request):
        rows = conversations(request.user)
        if 'archived' in request.query_params:
            rows = rows.filter(archived=boolean(request.query_params, 'archived'))
        rows = rows.filter(title__icontains=request.query_params.get('search', ''))
        return Response(page(rows, request, lambda row: ConversationSerializer(row).data))

    def post(self, request):
        serializer = ConversationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(owner=request.user)
        return Response(serializer.data, status=201)


class ConversationDetail(AgentView):
    def get(self, request, pk):
        row = get_object_or_404(conversations(request.user), pk=pk)
        data = dict(ConversationSerializer(row).data)
        latest = row.runs.order_by('-created_at', '-id').first()
        data['latest_run'] = payloads.run(latest) if latest else None
        return Response(data)

    def patch(self, request, pk):
        row = get_object_or_404(conversations(request.user), pk=pk)
        serializer = ConversationSerializer(row, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, pk):
        # Serialize against send/resume using the same conversation row lock.
        with transaction.atomic():
            row = get_object_or_404(Conversation.objects.select_for_update(), pk=pk, owner=request.user)
            if row.runs.filter(status__in=ACTIVE_RUN_STATUSES).exists():
                raise runs.RunActive('Cancel the active run and wait for it to stop before deleting this conversation.')
            row.delete()
        return Response(status=204)


class Messages(AgentView):
    def get(self, request, pk):
        row = get_object_or_404(conversations(request.user), pk=pk)
        after = integer(request.query_params, 'after')
        limit = integer(request.query_params, 'limit', 50, 200) or 50
        rows = list(row.messages.filter(seq__gt=after).order_by('seq')[:limit+1])
        selected = rows[:limit]
        return Response({'results': [payloads.message(m) for m in selected],
                         'has_more': len(rows)>limit, 'next_seq': selected[-1].seq if selected else after})

    def post(self, request, pk):
        row = get_object_or_404(conversations(request.user), pk=pk)
        serializer = TextInput(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(payloads.run(runs.send_message(row, serializer.validated_data['text'])), status=202)


class RunDetail(AgentView):
    def get(self, request, pk):
        row = get_object_or_404(Run, pk=pk, conversation__owner=request.user)
        return Response(payloads.run(row))


class RunEvents(AgentView):
    def get(self, request, pk):
        row = get_object_or_404(Run, pk=pk, conversation__owner=request.user)
        after = integer(request.query_params, 'after')
        events = list(row.events.filter(seq__gt=after).order_by('seq')[:501])
        selected = events[:500]
        return Response({'status': row.status, 'events': [payloads.sanitize(payloads.fields(e, 'seq type payload created_at')) for e in selected],
                         'next_seq': selected[-1].seq if selected else after, 'has_more': len(events)>500})


class RunAction(AgentView):
    action = None

    def post(self, request, pk):
        row = get_object_or_404(Run, pk=pk, conversation__owner=request.user)
        if self.action == 'approvals':
            serializer = DecisionInput(data=request.data, many=True, allow_empty=False)
            serializer.is_valid(raise_exception=True)
            decisions = [ApprovalDecision(d['tool_call_id'], d['decision']=='approve', d['remember'], d['reason'])
                         for d in serializer.validated_data]
            row = runs.approve(row, decisions)
        else:
            row = getattr(runs, self.action)(row)
        return Response(payloads.run(row))


class ToolCalls(AgentView):
    def get(self, request):
        rows = ToolCall.objects.all().order_by('-id')
        if not request.user.is_staff:
            rows = rows.filter(run__conversation__owner=request.user)
        for name in ['name', 'source', 'risk', 'status']:
            if name in request.query_params:
                rows = rows.filter(**{name: request.query_params[name]})
        for name, field in [('run', 'run_id'), ('conversation', 'run__conversation_id')]:
            if name in request.query_params:
                rows = rows.filter(**{field: integer(request.query_params, name)})
        return Response(page(rows, request, payloads.tool_call))
