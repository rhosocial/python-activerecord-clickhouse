# tests/rhosocial/activerecord_clickhouse_test/feature/backend/construct/suggestion/conftest.py
"""Thin bridge that reuses the shared backend-suggestion fixtures."""

from rhosocial.activerecord.testsuite.feature.backend.suggestion.batch_limits.conftest import *  # noqa: F401,F403
from rhosocial.activerecord.testsuite.feature.backend.suggestion.change_points.conftest import *  # noqa: F401,F403
from rhosocial.activerecord.testsuite.feature.backend.suggestion.column_types.conftest import *  # noqa: F401,F403
from rhosocial.activerecord.testsuite.feature.backend.suggestion.conftest import *  # noqa: F401,F403
from rhosocial.activerecord.testsuite.feature.backend.suggestion.data_adapters.conftest import *  # noqa: F401,F403
