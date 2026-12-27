"""The JSON body parser for every API call.

Kept apart from main/api.py: DRF loads this while ``rest_framework.views`` is
still being imported, so it must not import from there.
"""

from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser


class JsonObjectParser(JSONParser):
    """Every endpoint reads fields from the body, so it has to be an object."""

    def parse(self, stream, media_type=None, parser_context=None):
        data = super().parse(stream, media_type, parser_context)
        if not isinstance(data, dict):
            raise ParseError("Request body must be a JSON object.")
        return data
