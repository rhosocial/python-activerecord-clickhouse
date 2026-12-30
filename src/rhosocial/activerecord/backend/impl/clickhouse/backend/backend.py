# src/rhosocial/activerecord/backend/impl/clickhouse/backend/backend.py
"""
ClickHouse-specific implementation of the StorageBackend.

This module provides the concrete implementation for interacting with ClickHouse databases,
handling connections, queries, transactions, and type adaptations tailored for ClickHouse's
specific behaviors and SQL dialect.
"""

import logging
import threading
import time
from typing import Any, List, Optional, Tuple

try:
    import clickhouse_connect
    from clickhouse_connect.dbapi import connect as clickhouse_connect_dbapi_connect
    from clickhouse_connect.driver.exceptions import Error as ClickHouseError
except ImportError:  # pragma: no cover
    clickhouse_connect = None  # type: ignore
    clickhouse_connect_dbapi_connect = None  # type: ignore
    ClickHouseError = Exception

from rhosocial.activerecord.backend.base import (
    StorageBackend,
    ensure_reconnect_allowed,
    retry_allowed,
)
from rhosocial.activerecord.backend.base.execution_logging import (
    log_batch_start,
    log_batch_summary,
    log_execution_error,
)
from rhosocial.activerecord.backend.base.operations import execution_log_context
from rhosocial.activerecord.backend.errors import (
    ConnectionError,
    DatabaseError,
    OperationalError,
    TransactionError,
    attach_diagnostics,
)
from rhosocial.activerecord.backend.explain import SyncExplainBackendMixin
from rhosocial.activerecord.backend.introspection.backend_mixin import IntrospectorBackendMixin
from rhosocial.activerecord.backend.options import (
    BulkInsertOptions,
    BulkUpdateOptions,
    DeleteOptions,
    ExecutionOptions,
    InsertOptions,
    StatementType,
    UpdateOptions,
)
from rhosocial.activerecord.backend.result import QueryResult
from rhosocial.activerecord.logging.redaction import unwrap_sensitive

from ..config import ClickHouseConnectionConfig
from ..dialect import ClickHouseDialect
from ..id_generator import generate_id, generate_id_sequence
from ..mixins import (
    ClickHouseBackendMixin,
    ClickHouseConcurrencyMixin,
    ClickHousePartitionMaintenanceMixin,
)
from ..transaction import ClickHouseTransactionManager


class ClickHouseBackend(
    SyncExplainBackendMixin,
    IntrospectorBackendMixin,
    ClickHouseBackendMixin,
    ClickHousePartitionMaintenanceMixin,
    ClickHouseConcurrencyMixin,
    StorageBackend,
):
    """ClickHouse-specific backend implementation."""

    def __init__(self, **kwargs: Any) -> None:
        """Initialize ClickHouse backend with connection configuration.

        Args:
            version: Expected ClickHouse server version tuple (major, minor, patch).
                    Used for dialect and type adapter initialization.
                    If None, actual version will be detected via introspect_and_adapt().
                    Can be passed as 'version' in kwargs.
        """
        # Extract version from kwargs if provided
        version = kwargs.pop("version", None)

        # Ensure we have proper ClickHouse configuration
        connection_config = kwargs.get("connection_config")

        if connection_config is None:
            # Extract ClickHouse-specific parameters from kwargs
            config_params = {}
            clickhouse_specific_params = [
                "host",
                "port",
                "database",
                "username",
                "password",
                "timezone",
                "version",
                "ssl_ca",
                "ssl_cert",
                "ssl_key",
                "ssl_verify_cert",
                "ssl_verify_identity",
                "log_queries",
                "log_level",
                "autocommit",
                "connect_timeout",
                "send_receive_timeout",
                "compress",
                "settings",
                "options",
                "dsn",
            ]

            for param in clickhouse_specific_params:
                if param in kwargs:
                    config_params[param] = kwargs[param]

            # Set defaults if not provided
            if "autocommit" not in config_params:
                config_params["autocommit"] = True
            if "host" not in config_params:
                config_params["host"] = "localhost"
            if "port" not in config_params:
                config_params["port"] = 8123

            kwargs["connection_config"] = ClickHouseConnectionConfig(**config_params)

        super().__init__(**kwargs)

        # Serialises connect/disconnect/reconnect/ping. clickhouse-connect is
        # not safe to share across threads (threadsafety=1), and without the
        # lock concurrent callers each opened a connection and overwrote (and
        # leaked) the previous one. Re-entrant because connect() initialises
        # the session through helpers that may themselves reconnect, and ping()
        # calls connect()/disconnect() while holding it.
        self._connection_lock = threading.RLock()

        # Store the expected ClickHouse server version
        self._version = version
        # Initialize ClickHouse-specific components (lazy load dialect)
        self._dialect = None
        # Initialize transaction manager (will use backend.execute())
        self._transaction_manager = ClickHouseTransactionManager(self, self.logger)

        # Register ClickHouse-specific type adapters (uses self._version)
        self._register_clickhouse_adapters()

        self.log(logging.INFO, "ClickHouseBackend initialized")

    def _create_introspector(self) -> Any:
        """Create a ClickHouseIntrospector backed by a IntrospectorExecutor."""
        from rhosocial.activerecord.backend.introspection.executor import IntrospectorExecutor

        from ..introspection import ClickHouseIntrospector

        return ClickHouseIntrospector(self, IntrospectorExecutor(self))

    def introspect_and_adapt(self) -> None:
        """Introspect backend and adapt backend instance to actual server capabilities.

        This method ensures a connection exists, queries the actual ClickHouse server version,
        and updates the backend's internal state (version, dialect, type adapters) accordingly.
        """
        # Ensure connection exists
        if not self._connection:
            self.connect()
        actual_version = self.get_server_version()
        if self._version != actual_version:
            self._version = actual_version
            self._dialect = ClickHouseDialect(actual_version)
            self._register_clickhouse_adapters()
            self.log(logging.INFO, f"Adapted to ClickHouse server version {actual_version}")

    def insert(self, options: InsertOptions) -> QueryResult:
        """Insert a record, generating an integer primary key if needed.

        ClickHouse has no ``AUTO_INCREMENT`` and no ``INSERT ... RETURNING``,
        so when the model relies on an auto-generated integer primary key
        (``__pk_auto_generated__``), the backend generates a snowflake-style
        ID in the client, includes it in the INSERT, and reports it through
        ``QueryResult.last_insert_id`` for the model layer to assign back.
        """
        pk = options.primary_key
        generated_id = None
        if pk and not isinstance(pk, tuple):
            col = pk
            if options.data.get(col) is None:
                generated_id = generate_id()
                options.data = {**options.data, col: generated_id}

        result = super().insert(options)

        if generated_id is not None:
            result.last_insert_id = generated_id
        if result.affected_rows == 0:
            result.affected_rows = 1
        return result

    def bulk_insert(self, options: BulkInsertOptions) -> QueryResult:
        """Bulk-insert rows, generating consecutive integer primary keys if needed.

        ClickHouse has no ``AUTO_INCREMENT`` and no ``INSERT ... RETURNING``, so
        when the model relies on auto-generated integer primary keys, the backend
        generates consecutive snowflake-style IDs in the client, injects them as a
        new leading column, and reports the first ID through
        ``QueryResult.last_insert_id`` so the model layer can assign ids as
        ``last_insert_id + j``.
        """
        pk = options.primary_key
        generated_ids = None
        if pk and not isinstance(pk, tuple) and pk not in options.columns:
            count = len(options.rows)
            generated_ids = generate_id_sequence(count)
            new_columns = [pk] + list(options.columns)
            new_rows = [
                [gid] + list(row) for gid, row in zip(generated_ids, options.rows, strict=False)
            ]
            options = BulkInsertOptions(
                table=options.table,
                schema_name=options.schema_name,
                columns=new_columns,
                rows=new_rows,
                column_adapters=options.column_adapters,
                column_mapping=options.column_mapping,
                returning_columns=options.returning_columns,
                auto_commit=options.auto_commit,
                primary_key=options.primary_key,
                log_context=execution_log_context(options, "bulk_insert"),
            )

        result = super().bulk_insert(options)

        if generated_ids:
            result.last_insert_id = generated_ids[0]
        if result.affected_rows == 0 and options.rows:
            result.affected_rows = len(options.rows)
        return result

    def update(self, options: UpdateOptions) -> QueryResult:
        """Update records, stripping primary key columns from SET clause.

        ClickHouse refuses to UPDATE a column that is part of the table's
        ``ORDER BY`` (sorting key).  Some model mixins (e.g. ``UUIDMixin``)
        re-inject the primary key into the update data, which would fail.
        We drop any primary-key column from the SET assignments before
        executing the UPDATE.
        """
        pk = options.primary_key
        if pk:
            pk_cols = (pk,) if isinstance(pk, str) else pk
            stripped = {k: v for k, v in options.data.items() if k not in pk_cols}
            if len(stripped) != len(options.data):
                options = UpdateOptions(
                    table=options.table,
                    schema_name=options.schema_name,
                    data=stripped,
                    where=options.where,
                    column_adapters=options.column_adapters,
                    column_mapping=options.column_mapping,
                    returning_columns=options.returning_columns,
                    auto_commit=options.auto_commit,
                    primary_key=options.primary_key,
                    log_context=execution_log_context(options, "update"),
                )
        # ClickHouse cannot report how many rows a mutation affected, so capture
        # the matching-row count BEFORE running the mutation (the WHERE columns
        # may be modified by the UPDATE itself).
        expected = (
            self._count_predicate_rows(options.table, options.schema_name, options.where)
            if options.where
            else 0
        )
        result = super().update(options)
        if expected >= 0 and options.where is not None:
            result.affected_rows = expected
        return result

    def delete(self, options: DeleteOptions) -> QueryResult:
        """Delete records, recalculating the affected-row count.

        ClickHouse DELETE is an asynchronous mutation whose reported
        ``rowcount`` is always 0/1, so the real number of deleted rows is
        derived from a pre-count on the same WHERE predicate.
        """
        expected = (
            self._count_predicate_rows(options.table, options.schema_name, options.where)
            if options.where
            else 0
        )
        result = super().delete(options)
        if options.where is not None:
            result.affected_rows = expected
        return result

    def bulk_update(self, options: BulkUpdateOptions) -> QueryResult:
        """Bulk-update via a single UPDATE, recalculating the affected-row count.

        ClickHouse mutations report ``rowcount=1`` no matter how many rows were
        touched, so we count the rows matched by the ``IN (pk, ...)`` predicate
        and use that value as the affected-row count.
        """
        expected = 0
        if options.pk_values:
            from rhosocial.activerecord.backend.expression import Column
            from rhosocial.activerecord.backend.expression.value_types import Parameter
            from rhosocial.activerecord.backend.expression.predicates import InPredicate

            pk_col = Column(self.dialect, options.pk_column)
            pk_literals = Parameter(self.dialect, options.pk_values)
            predicate = InPredicate(self.dialect, pk_col, pk_literals)
            expected = self._count_predicate_rows(options.table, options.schema_name, predicate)
        result = super().bulk_update(options)
        if options.pk_values:
            result.affected_rows = expected
        return result

    def _count_predicate_rows(self, table: str, schema_name: Optional[str], where) -> int:
        """Count rows matched by a WHERE predicate without running a mutation.

        ClickHouse cannot report how many rows an UPDATE/DELETE mutation
        affected, so we translate the same predicate into a ``SELECT count()``
        and use its result as the affected-row count.

        The predicate goes in as the node it already is. The concatenated form
        formatted it, then stripped the leading ``WHERE`` word back off the text,
        which put the query's structure in a string twice over.
        """
        from rhosocial.activerecord.backend.impl.clickhouse.expression.introspection import (
            ClickHouseRowCountQuery,
        )

        if where is None:
            return 0
        sql, params = ClickHouseRowCountQuery(
            self.dialect, table, where, schema_name=schema_name
        ).to_sql()
        result = self.execute(sql, params)
        if result.data and result.data[0]:
            return int(next(iter(result.data[0].values())))
        return 0

    @staticmethod
    def _escape_literal_percent(sql: str) -> str:
        """Escape literal ``%`` in SQL so it survives clickhouse-connect's ``%`` interpolation.

        clickhouse-connect's DB-API layer interpolates parameters client-side with
        Python's ``%`` operator when the query uses ``%s`` placeholders. Any literal
        ``%`` in the SQL text then raises ``ValueError: unsupported format character``
        (e.g. ``LIKE 'foo%'``). This escapes every ``%`` that is not part of a ``%s``
        placeholder to ``%%``; the driver's ``%`` operator turns it back into a single
        ``%`` before the statement reaches the server. Already-escaped ``%%`` is
        preserved (becomes ``%%%%`` then ``%%`` again after formatting).
        """
        parts = sql.split("%s")
        parts = [part.replace("%", "%%") for part in parts]
        return "%s".join(parts)

    def _execute_query(self, cursor, sql: str, params: Optional[Tuple]):
        """Execute a query with ClickHouse compatibility settings.

        - ``mutations_sync=1``: UPDATE/DELETE are asynchronous mutations by
          default; the ``rowcount`` is meaningless and subsequent reads may
          not observe the change. This makes each statement block until the
          mutation is applied.

        The companion setting that used to ride along --
        ``joined_subquery_requires_alias=0`` -- is gone. ClickHouse does
        require a subquery in a JOIN to be named and does not expose the
        aliases inside a parenthesised join tree, and the generic formatter
        answers neither. Rather than relaxing the server for every statement,
        the ClickHouse join formatter now formats the engine's own spelling:
        a chain flattened so each ``ON`` sits at one level, and every subquery
        side named. Measured on 26.7.38.18: the formatted SQL is accepted with
        no session settings at all.
        """
        settings = {"mutations_sync": 1}
        if params:
            cursor.execute(self._escape_literal_percent(sql), params, settings=settings)
        else:
            cursor.execute(sql, settings=settings)
        return cursor

    def connect(self) -> None:
        """Establish connection to ClickHouse database.

        Uses clickhouse-connect's DB-API 2.0 layer (HTTP interface).

        Concurrent callers are serialised: the first opens the connection and
        the rest reuse it, so two threads that both saw "no connection" cannot
        overwrite (and leak) each other's session.
        """
        with self._connection_lock:
            if self._connection is not None:
                return
            try:
                # Prepare connection parameters from config
                conn_params = {
                    "host": self.config.host,
                    "port": self.config.port if self.config.port else 8123,
                    "database": self.config.database,
                    "username": self.config.username,
                    "password": self.config.password or "",
                }

                # Enable HTTPS/TLS when SSL is requested. clickhouse-connect
                # keys: secure (use https), verify (validate server cert incl.
                # hostname), ca_cert (CA root path when verify=True), client_cert
                # / client_cert_key (mTLS).
                ssl_mode = vars(self.config).get("ssl_mode", None)
                ssl_ca = vars(self.config).get("ssl_ca", None)
                ssl_cert = vars(self.config).get("ssl_cert", None)
                ssl_key = vars(self.config).get("ssl_key", None)
                ssl_verify_cert = vars(self.config).get("ssl_verify_cert", False)

                # HTTPS is used for any explicit SSL mode other than disabled,
                # or whenever CA/client-cert/verify flags are set.
                use_tls = (ssl_mode and ssl_mode != "disabled") or bool(
                    ssl_ca or ssl_cert or ssl_verify_cert
                )
                if use_tls:
                    conn_params["secure"] = True
                if ssl_ca:
                    conn_params["ca_cert"] = ssl_ca
                if ssl_cert:
                    conn_params["client_cert"] = ssl_cert
                if ssl_key:
                    conn_params["client_cert_key"] = ssl_key
                # clickhouse-connect's verify is boolean: True validates the server
                # certificate chain AND hostname; False disables all validation.
                # (verify-ca — validate CA but not hostname — is not natively
                # supported by clickhouse-connect; to validate without hostname
                # mismatch, connect via the certificate's hostname or use a host
                # alias that resolves to the server.)
                if ssl_verify_cert:
                    conn_params["verify"] = True

                # Add driver settings
                connect_timeout = vars(self.config).get("connect_timeout", None)
                if connect_timeout:
                    conn_params["connect_timeout"] = connect_timeout
                send_receive_timeout = vars(self.config).get("send_receive_timeout", None)
                if send_receive_timeout:
                    conn_params["send_receive_timeout"] = send_receive_timeout
                compress = vars(self.config).get("compress", None)
                if compress is not None:
                    conn_params["compress"] = compress

                # Map generic options into driver settings
                options = vars(self.config).get("options", None)
                if options:
                    settings = dict(options.get("settings", {}))
                    if "settings" in options:
                        conn_params["settings"] = settings

                self._connection = clickhouse_connect_dbapi_connect(**conn_params)

                self.log(
                    logging.INFO,
                    f"Connected to ClickHouse database: {self.config.host}:"
                    f"{conn_params['port']}/{self.config.database}",
                )
                self._fetch_concurrency_hint()
            except ClickHouseError as e:
                self.log(
                    logging.DEBUG,
                    f"Failed to connect to ClickHouse database, exception will be re-raised: {str(e)}",
                )
                raise attach_diagnostics(
                    ConnectionError(f"Failed to connect to ClickHouse: {str(e)}"),
                    operation="connect",
                    driver_code=vars(e).get("code", None),
                    backend="clickhouse",
                    transient=False,
                ) from e

    def disconnect(self) -> None:
        """Close connection to ClickHouse database."""
        with self._connection_lock:
            if self._connection:
                conn = self._connection
                self._connection = None  # Clear reference first to prevent recursion
                try:
                    # Rollback any active transaction
                    if self.in_transaction:
                        try:
                            self.transaction_manager.rollback()
                        except Exception:
                            pass  # Ignore rollback failure during disconnect

                    conn.close()
                    self.log(logging.INFO, "Disconnected from ClickHouse database")
                except (ClickHouseError, BrokenPipeError, OSError) as e:
                    # Closing a connection the server has already dropped (e.g. after
                    # KILL CONNECTION) writes to a socket the peer has closed, and
                    # the OS reports that as BrokenPipeError/OSError. That comes from
                    # the socket layer, not from a server release, so it is treated
                    # as expected at any version: disconnect is always successful
                    # since the reference is already cleared.
                    self.log(logging.WARNING, f"Error during disconnection (ignored): {str(e)}")

    def _get_cursor(self) -> Any:
        """Get a database cursor, ensuring connection is active.

        This method implements automatic connection health checking (Plan A):
        - Checks if connection object exists
        - Checks if connection is still valid using is_connected()
        - Automatically reconnects if connection was lost -- but never while a
          transaction owns the connection (see ``ensure_reconnect_allowed``)
        """
        if not self._connection:
            self.log(logging.DEBUG, "No connection, connecting...")
            self.connect()
        else:
            # Verify the connection is still alive via a lightweight query.
            try:
                from rhosocial.activerecord.backend.impl.clickhouse.expression.introspection import (
                    ClickHouseConnectionProbeQuery,
                )

                probe_sql, probe_params = ClickHouseConnectionProbeQuery(self.dialect).to_sql()
                cursor = self._connection.cursor()
                cursor.execute(probe_sql, probe_params)
                cursor.fetchone()
                cursor.close()
            except (BrokenPipeError, OSError, ClickHouseError) as error:
                self.log(logging.DEBUG, "Connection lost, reconnecting...")
                ensure_reconnect_allowed(self, "reconnect after a lost connection")
                if not self._reconnect():
                    raise ConnectionError(
                        "Failed to reconnect to ClickHouse after the connection was lost"
                    ) from error

        return self._connection.cursor()

    def execute_many(
        self,
        sql: str,
        params_list: List[Tuple],
        *,
        options: Optional[ExecutionOptions] = None,
    ) -> QueryResult:
        """Execute the same SQL statement multiple times with different parameters.

        ClickHouse executes the statement once per parameter set, because the
        driver's ``executemany`` path does not report per-row counts. The batch
        DEBUG record and its INFO summary come from the shared execution-logging
        helpers, so the canonical SQL line is not duplicated here.

        Every failure goes through ``_handle_error`` like ``execute`` does, so a
        driver timeout or syntax error carries the same semantic type on both
        paths. The batch is auto-committed before the result is returned, and a
        cursor that refuses to close cannot replace the error already
        propagating.
        """
        if options is None:
            options = ExecutionOptions(stmt_type=StatementType.DML)
        params_list = [unwrap_sensitive(params) for params in params_list]
        log_batch_start(self, sql, params_list, options)

        if not self._connection:
            self.connect()

        cursor = None
        start_time = time.perf_counter()

        try:
            cursor = self._get_cursor()

            # Execute multiple statements
            escaped_sql = self._escape_literal_percent(sql)
            affected_rows = 0
            for params in params_list:
                cursor.execute(escaped_sql, params)
                affected_rows += cursor.rowcount

            # Auto-commit before reporting success: a commit failure must abort
            # the batch instead of returning a result for rows that were never
            # persisted.
            self._handle_auto_commit_if_needed()

            duration = time.perf_counter() - start_time

            result = QueryResult(affected_rows=affected_rows, data=None, duration=duration)

            log_batch_summary(self, sql, params_list, affected_rows, duration, options)
            return result

        except Exception as e:
            log_execution_error(self, e, options)
            if isinstance(e, DatabaseError):
                raise
            self._handle_error(e)
            # _handle_error() is required to raise. Keep a defensive fallback so
            # a handler that returns cannot turn a failure into a None result.
            raise DatabaseError(str(e)) from e
        finally:
            if cursor:
                try:
                    cursor.close()
                except Exception as close_error:
                    self.log(
                        logging.WARNING,
                        f"Failed to close cursor after execute_many: {str(close_error)}",
                    )

    def get_server_version(self) -> Tuple[int, int, int]:
        """Get ClickHouse server version."""
        if self._version and self._version != (0, 0, 0):
            return self._version
        if not self._connection:
            self.connect()

        cursor = None
        try:
            cursor = self._get_cursor()
            from rhosocial.activerecord.backend.impl.clickhouse.expression.introspection import (
                ClickHouseVersionQuery,
            )

            version_sql, version_params = ClickHouseVersionQuery(self.dialect).to_sql()
            cursor.execute(version_sql, version_params)
            version_row = cursor.fetchone()
            version_str = version_row[0] if version_row else "26.0.0"

            # Parse version string (e.g., "26.7.3.19" or "26.7.3.19-alpine")
            version_clean = version_str.split("-")[0]  # Remove suffix like "-alpine"
            version_parts = version_clean.split(".")

            major = int(version_parts[0]) if len(version_parts) > 0 else 0
            minor = int(version_parts[1]) if len(version_parts) > 1 else 0
            patch = int(version_parts[2]) if len(version_parts) > 2 else 0

            version_tuple = (major, minor, patch)

            self.log(logging.INFO, f"ClickHouse server version: {major}.{minor}.{patch}")
            return version_tuple
        except Exception as e:
            self.log(
                logging.WARNING,
                f"Could not determine ClickHouse version: {str(e)}, defaulting to 26.0.0",
            )
            return (26, 0, 0)  # Default to a recent version
        finally:
            if cursor:
                cursor.close()

    def ping(self, reconnect: bool = True) -> bool:
        """
        Ping the ClickHouse server to check if the connection is alive.

        Args:
            reconnect: If True, attempt to reconnect if the connection is dead.
                      If False, just return the current connection status.

        Returns:
            True if the connection is alive (or was successfully reconnected),
            False if the connection is dead and reconnect is False or reconnection failed.

        Raises:
            ConnectionLostError: If a reconnect is needed while a transaction
                is active. The transaction owns the connection; replacing it
                would split the caller's work across two sessions.
        """
        with self._connection_lock:
            if not self._connection:
                self.log(logging.DEBUG, "No active connection during ping")
                if not reconnect:
                    return False
                ensure_reconnect_allowed(self, "ping")
                try:
                    self.log(logging.INFO, "Reconnecting during ping")
                    self.connect()
                    return True
                except (ConnectionError, ClickHouseError, OSError) as e:
                    self.log(logging.WARNING, f"Reconnection failed during ping: {str(e)}")
                    return False

            # Verify connection with the liveness probe
            try:
                from rhosocial.activerecord.backend.impl.clickhouse.expression.introspection import (
                    ClickHouseConnectionProbeQuery,
                )

                probe_sql, probe_params = ClickHouseConnectionProbeQuery(self.dialect).to_sql()
                cursor = self._connection.cursor()
                try:
                    cursor.execute(probe_sql, probe_params)
                    cursor.fetchone()
                finally:
                    cursor.close()
                return True
            except (BrokenPipeError, OSError, ClickHouseError) as e:
                self.log(logging.WARNING, f"Ping failed: {str(e)}")
                if not reconnect:
                    return False
                # Raises ConnectionLostError instead of returning False when a
                # transaction owns the connection.
                if self._reconnect():
                    return True
                self.log(logging.WARNING, "Reconnection failed after ping")
                return False

    def _reconnect(self) -> bool:
        """
        Attempt to reconnect to the ClickHouse server.

        This method safely disconnects and reconnects, handling any errors
        that might occur during the process.

        Returns:
            True if reconnection was successful, False otherwise

        Raises:
            ConnectionLostError: If a transaction owns the connection; the
                caller must roll it back or abort it first.
        """
        stale = self._connection
        with self._connection_lock:
            # Another thread may have replaced the connection while this one
            # waited for the lock; reconnecting again would kill a healthy one.
            if self._connection is not None and self._connection is not stale:
                return True
            ensure_reconnect_allowed(self, "reconnect")
            try:
                self.log(logging.INFO, "Attempting to reconnect...")
                self.disconnect()
                self.connect()
                self.log(logging.INFO, "Reconnection successful")
                return True
            except Exception as e:
                self.log(logging.ERROR, f"Reconnection failed: {str(e)}")
                return False

    def _handle_auto_commit(self) -> None:
        """Commit the connection when autocommit is off and no transaction is active.

        This method will commit the current connection if:
        1. The connection exists and is open
        2. There is no active transaction managed by transaction_manager
        3. The connection config has ``autocommit`` disabled

        It's used by insert/update/delete operations to ensure changes are
        persisted immediately when auto_commit=True is specified.

        A failed commit is not swallowed: the statement already ran, so
        returning a successful result for rows that were never persisted would
        report data loss as success. The driver failure is raised as
        :class:`TransactionError` with the original exception as its cause.
        """
        if not self._connection:
            return

        if self.in_transaction:
            return

        # For ClickHouse, if autocommit is disabled, we need to commit explicitly
        if vars(self.config).get("autocommit", True):
            return

        try:
            self._connection.commit()
        except Exception as exc:
            raise attach_diagnostics(
                TransactionError(f"Auto-commit failed: {str(exc)}"),
                operation="commit",
                backend="clickhouse",
            ) from exc
        self.log(logging.DEBUG, "Auto-committed operation (not in active transaction)")

    def _handle_auto_commit_if_needed(self) -> None:
        """
        Handle auto-commit for ClickHouse.

        ClickHouse respects the autocommit setting, but we also need to handle
        explicit commits. Delegates to :meth:`_handle_auto_commit` so that the
        commit-failure contract is identical on both call paths.
        """
        self._handle_auto_commit()

    def execute(
        self,
        sql: str,
        params: Optional[Tuple] = None,
        *,
        options: Optional[ExecutionOptions] = None,
        max_retries: int = 2,
        **kwargs: Any,
    ) -> QueryResult:
        """Execute a SQL statement with automatic reconnection and options construction.

        This method combines:
        1. Automatic ExecutionOptions construction when none is provided
        2. Retry logic for transient connection failures (Plan B error recovery)

        A transient connection failure is only replayed when the caller opted
        in with ``retry_on_transient`` AND the statement is read-only; by
        default the original error is re-raised unchanged (see
        ``retry_allowed``). A write is never replayed, because it may already
        have taken effect on the server before the connection died.

        Args:
            sql: The SQL statement to execute
            params: Optional tuple of parameter values
            options: ExecutionOptions object (constructed automatically if None)
            max_retries: Maximum number of retry attempts (default: 2)
            **kwargs: Additional keyword arguments (column_mapping, column_adapters)

        Returns:
            QueryResult object containing execution results

        Raises:
            DatabaseError: the translated framework error, raised unchanged once
                retries are exhausted or the failure is not transient.
        """
        # If no options provided, create default options from kwargs
        if options is None:
            # Determine statement type based on SQL
            sql_upper = sql.strip().upper()
            if sql_upper.startswith(("SELECT", "WITH", "SHOW", "DESCRIBE", "PRAGMA", "EXPLAIN")):
                stmt_type = StatementType.DQL
            elif sql_upper.startswith(("INSERT", "UPDATE", "DELETE", "REPLACE")):
                stmt_type = StatementType.DML
            else:
                stmt_type = StatementType.DDL

            # Extract column_mapping and column_adapters from kwargs if present
            column_mapping = kwargs.get("column_mapping")
            column_adapters = kwargs.get("column_adapters")

            options = ExecutionOptions(
                stmt_type=stmt_type,
                process_result_set=None,  # Let the base logic determine this based on stmt_type
                column_adapters=column_adapters,
                column_mapping=column_mapping,
            )
        else:
            # If options is provided but column_mapping or column_adapters are explicitly passed in kwargs,
            # update the options with these values
            if "column_mapping" in kwargs:
                options.column_mapping = kwargs["column_mapping"]
            if "column_adapters" in kwargs:
                options.column_adapters = kwargs["column_adapters"]

        # Execute with retry logic for transient connection failures.
        #
        # ``super().execute()`` already translates driver exceptions through
        # ``_handle_error``, so the errors reaching this loop are framework
        # ``DatabaseError`` subclasses. Catching driver exception types here
        # never matched, and translating the framework error a second time
        # rewrote a type that was already correct.
        #
        # A replay is only safe when the caller opted in (``retry_allowed``)
        # AND the statement is read-only. A lost connection says nothing about
        # whether the statement's effects reached the server first: a killed
        # INSERT ... SELECT has been observed running three times and
        # duplicating its rows. Writes are therefore never replayed, even with
        # the opt-in; the statement type comes from the execution options,
        # never from guessing at the SQL text.
        for attempt in range(max_retries + 1):
            try:
                return super().execute(sql, params, options=options)
            except (ConnectionError, OperationalError) as exc:
                if exc.transient is not True:
                    raise
                if attempt >= max_retries:
                    raise
                if not retry_allowed(self):
                    raise
                if options.stmt_type not in (StatementType.DQL, StatementType.SELECT):
                    raise
                if not self._reconnect():
                    raise
                self.log(
                    logging.WARNING,
                    f"Transient error on attempt {attempt + 1}/{max_retries + 1}, "
                    f"reconnected and retrying: {str(exc)}",
                )

        # Unreachable for max_retries >= 0 (the loop always returns or raises);
        # kept so a negative max_retries cannot turn a failure into ``None``.
        raise DatabaseError(f"Execution failed after {max_retries + 1} attempts")

    def executescript(self, sql_script: str) -> None:
        """Execute a multi-statement SQL script.

        Handles clickhouse-connector-python version differences:
        - 9.2.0+: Uses execute() + nextset() (multi parameter removed)
        - < 9.2.0: Uses execute(sql, multi=True)

        Args:
            sql_script: A string containing one or more SQL statements separated
                       by semicolons.
        """
        self.log(logging.DEBUG, "Executing SQL script.")
        start_time = time.perf_counter()

        if not self._connection:
            self.connect()

        cursor = None
        try:
            cursor = self._connection.cursor()
            cursor.execute(sql_script)
            if cursor.description:
                cursor.fetchall()

            duration = time.perf_counter() - start_time
            self.log(logging.INFO, f"SQL script executed successfully, duration={duration:.3f}s")

        except ClickHouseError as e:
            self.log(
                logging.DEBUG,
                f"Error executing SQL script, exception will be re-raised: {str(e)}",
            )
            self._handle_error(e)
        finally:
            if cursor:
                cursor.close()

    def _parse_explain_result(self, raw_rows, sql, duration):
        """Return a typed ClickHouseExplainResult over the plan text rows.

        ClickHouse answers ``EXPLAIN <stmt>``, ``EXPLAIN ANALYZE <stmt>`` and
        ``EXPLAIN QUERY TREE <stmt>`` with plan text in a single ``explain``
        column (``EXPLAIN json=1`` too, as one opaque JSON cell per row). Each
        raw row therefore becomes a ``ClickHouseExplainRow`` carrying exactly
        that cell. An empty row list is a valid empty result.

        A column set other than ``explain`` (for example ``EXPLAIN ESTIMATE``'s
        estimate table) raises when the row is validated instead of producing
        typed rows whose fields are all ``None``.

        Note: This method must be defined on the backend class directly (not in
        ClickHouseBackendMixin) because _ExplainMixinBase appears earlier in the MRO
        and would otherwise take precedence.
        """
        from ..explain import ClickHouseExplainResult, ClickHouseExplainRow

        rows = [ClickHouseExplainRow(**row) for row in raw_rows]
        return ClickHouseExplainResult(raw_rows=raw_rows, sql=sql, duration=duration, rows=rows)
