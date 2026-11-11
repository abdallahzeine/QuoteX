"""Tests for the agent module (SPEC 17).

A fixed encryption key is put in the environment before any test runs, so no test can
fall through to generating a key and appending it to the real ``.env``. Tests of key
generation patch the environment and point ``AGENT["ENV_FILE"]`` at a temporary file.
"""

import os

TEST_ENCRYPTION_KEY = "2OIZ75UNAZ9bVhXai2IS-DI-21O6ulSqhss6ji91VLU="

os.environ.setdefault("AGENT_ENCRYPTION_KEY", TEST_ENCRYPTION_KEY)
