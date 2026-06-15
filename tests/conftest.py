"""Shared test setup.

Redirect the arm command log to a throwaway dir so constructing ArmInterface during
tests never writes into (and dirties) the tracked package source tree. Set at import
time so it is in the environment before any FakeArm server subprocess is forked.
"""

import os
import tempfile

_logdir = tempfile.mkdtemp(prefix="fd-test-logs-")
os.environ.setdefault("FD_ARM_LOG_DIR", _logdir)
os.environ.setdefault("FD_SAFETY_LOG_DIR", _logdir)
