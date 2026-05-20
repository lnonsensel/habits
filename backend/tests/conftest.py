import os

# Must be set before any app module is imported
os.environ.setdefault("JWT_SECRET_KEY", "test_secret_key_for_tests_only_not_for_production_use")

from tests.fixtures import *  # noqa: E402, F401, F403
import random

random.seed(1234)
