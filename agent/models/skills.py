from django.conf import settings
from django.db import models


class Skill(models.Model):
    """A stored skill (SPEC 10.2). Built-in skills live in ``agent/skills/builtin/``."""

    name = models.CharField(max_length=64, unique=True)
    description = models.CharField(max_length=1024)
    body = models.TextField(blank=True)
    metadata_yaml = models.TextField(blank=True, default="")
    enabled = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "agent_skill"
        ordering = ["name"]

    def __str__(self):
        return self.name


class SkillFile(models.Model):
    """A text file of a stored skill, at a relative path inside the skill folder."""

    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="files")
    path = models.CharField(max_length=255)
    content = models.TextField(blank=True)

    class Meta:
        db_table = "agent_skill_file"
        ordering = ["skill", "path"]
        constraints = [
            models.UniqueConstraint(fields=["skill", "path"], name="agent_skill_file_path_unique"),
        ]

    def __str__(self):
        return f"{self.skill_id}:{self.path}"
