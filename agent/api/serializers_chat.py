"""Validated conversation inputs; ownership and history are never writable."""
from rest_framework import serializers
from agent.models import AgentSettings, Conversation, LLMConnection
from .common import StrictSerializer


class ConversationSerializer(StrictSerializer):
    connection = serializers.PrimaryKeyRelatedField(queryset=LLMConnection.objects.filter(enabled=True), allow_null=True, required=False)

    class Meta:
        model = Conversation
        fields = ['id', 'title', 'connection', 'model', 'permission_mode', 'thinking', 'use_memory', 'archived', 'created_at', 'updated_at']
        # Memory is always on.
        read_only_fields = ['id', 'use_memory', 'created_at', 'updated_at']

    def validate(self, attrs):
        if self.instance is None:
            attrs.setdefault('connection', LLMConnection.objects.filter(enabled=True, is_default=True).first())
            attrs.setdefault('permission_mode', AgentSettings.load().default_permission_mode)
        connection = attrs.get('connection', getattr(self.instance, 'connection', None))
        model = attrs.get('model', getattr(self.instance, 'model', ''))
        if connection and connection.supports_tools(model) is False:
            raise serializers.ValidationError({'model': ['This model cannot call tools.']})
        # A thinking level must be one the model's metadata offers; changing the model
        # drops a level the new model does not offer.
        thinking = attrs.get('thinking', getattr(self.instance, 'thinking', ''))
        offered = (connection.model_info(model).get('thinking') or []) if connection else []
        if thinking and thinking not in offered:
            if 'thinking' in attrs:
                raise serializers.ValidationError({'thinking': ['This model does not offer that thinking level.']})
            attrs['thinking'] = ''
        return attrs


class TextInput(serializers.Serializer):
    text = serializers.CharField(allow_blank=False, trim_whitespace=True, max_length=100000)

    def validate_text(self, value):
        if not isinstance(self.initial_data.get('text'), str):
            raise serializers.ValidationError('Expected a string.')
        return value


class DecisionInput(serializers.Serializer):
    tool_call_id = serializers.IntegerField(min_value=1)
    decision = serializers.ChoiceField(choices=['approve', 'deny'])
    remember = serializers.BooleanField(default=False)
    reason = serializers.CharField(default='', allow_blank=True, max_length=2000)
