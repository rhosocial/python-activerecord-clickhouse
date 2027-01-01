# src/rhosocial/activerecord/backend/impl/clickhouse/mixins/dql.py
class ClickHouseDQLMixin:
    def supports_having_without_group_by(self) -> bool:
        """ClickHouse supports HAVING without GROUP BY from 25.11 onward.

        The feature is also gated by the server setting
        ``allow_having_without_group_by`` (or PostgreSQL dialect mode). The
        dialect answers by version; the setting remains a server-side
        prerequisite.
        """
        return self.version_at_least((25, 11))
