# src/rhosocial/activerecord/backend/impl/clickhouse/examples/partition_cli_regression.ps1
<#
.SYNOPSIS
    Live CLI regression for ClickHouse partition maintenance.

.DESCRIPTION
    Walks through the real backend CLI
    (``python -m rhosocial.activerecord.backend.impl.clickhouse partition ...``)
    against a scratch MergeTree table, printing every command before its output.
    It is the command-line counterpart of ``partition_maintenance_regression.py``
    and doubles as a walkthrough of the CLI.

    The default is a dry run: the scratch tables are created, the read-only
    commands (status, list, plan) run, and the tables are dropped. ``-Apply``
    also runs the DDL-bearing commands (apply, freeze, unfreeze,
    clear-in-partition, optimize-final, replace) against those scratch tables.
    Every command's exit code is checked against the expected one: 0 for a
    valued answer, 1 for a refusal, 2 for no action, 3 for a structurally
    absent operation and 4 for a usage error.

    Connection settings come from the same ``CLICKHOUSE_*`` environment
    variables the CLI reads, so the printed commands never carry credentials.

.EXAMPLE
    $env:CLICKHOUSE_HOST='127.0.0.1'; $env:CLICKHOUSE_PORT='8123'
    $env:CLICKHOUSE_DATABASE='test_db'
    $env:CLICKHOUSE_USER='root'; $env:CLICKHOUSE_PASSWORD='password'
    ./partition_cli_regression.ps1 -Apply
#>
[CmdletBinding()]
param(
    [switch]$Apply
)

$ErrorActionPreference = 'Stop'

$module = 'rhosocial.activerecord.backend.impl.clickhouse'
$scratch = 'ar_partition_cli_regression'
$stage = 'ar_partition_cli_regression_stage'
$backup = 'ar_partition_cli_regression_backup'
$python = if ($env:PYTHON) { $env:PYTHON } else { 'python' }

$script:passed = 0
$script:skipped = 0
$script:failed = @()

function Write-Command {
    param([string[]]$Arguments)
    Write-Host ''
    Write-Host ('$ python -m {0} {1}' -f $module, ($Arguments -join ' ')) -ForegroundColor Cyan
}

function Invoke-Cli {
    param(
        [string[]]$Arguments,
        [int]$Expect = 0,
        [switch]$ApplyOnly
    )
    if ($ApplyOnly -and -not $Apply) {
        Write-Command -Arguments (@('partition') + $Arguments)
        Write-Host '# skipped (pass -Apply to run it)' -ForegroundColor DarkGray
        $script:skipped++
        return
    }
    $full = @('partition') + $Arguments
    Write-Command -Arguments $full
    & $python -m $module @full
    $code = $LASTEXITCODE
    if ($code -eq $Expect) {
        $script:passed++
    }
    else {
        $script:failed += ('{0} -> {1} (expected {2})' -f ($full -join ' '), $code, $Expect)
        Write-Host ('!! exit {0}, expected {1}' -f $code, $Expect) -ForegroundColor Red
    }
}

function Invoke-Sql {
    param([string]$Sql)
    Write-Host ''
    Write-Host ('$ python -m {0} query {1}' -f $module, $Sql) -ForegroundColor DarkCyan
    & $python -m $module query $Sql
    if ($LASTEXITCODE -ne 0) { throw "setup query failed with exit $LASTEXITCODE" }
}

function Clear-Scratch {
    # A frozen backup outlives its table, so remove it before dropping the table.
    & $python -m $module partition unfreeze --table $scratch --backup-name $backup --yes *> $null
    & $python -m $module query "DROP TABLE IF EXISTS $scratch" | Out-Null
    & $python -m $module query "DROP TABLE IF EXISTS $stage" | Out-Null
}

Write-Host "CLI regression for $module" -ForegroundColor Green
Write-Host 'connection comes from the CLICKHOUSE_* environment variables'

# ClickHouse partitions by expression on a MergeTree table; the partition id
# is derived by the server (toYYYYMM -> '202601' ...), not declared in the DDL.
$ddl = @'
CREATE TABLE {0} (
  id Int64,
  created_at Date,
  payload String
) ENGINE = MergeTree()
PARTITION BY toYYYYMM(created_at)
ORDER BY (id)
'@

Clear-Scratch
Invoke-Sql ($ddl -f $scratch)
Invoke-Sql "INSERT INTO $scratch VALUES (1, '2026-01-15', 'jan'), (2, '2026-02-15', 'feb'), (3, '2026-03-15', 'mar')"
Invoke-Sql ($ddl -f $stage)
Invoke-Sql "INSERT INTO $stage VALUES (10, '2026-01-20', 'jan-stage')"

try {
    Invoke-Cli @('status')
    Invoke-Cli @('status', '--table', $scratch)
    Invoke-Cli @('list', '--table', $scratch)
    Invoke-Cli @('list', '--table', $scratch, '--stats')

    # A partition appears with its first row; there is no ADD PARTITION.
    Invoke-Cli -Expect 2 @('plan', '--table', $scratch, '--op', 'add')
    Invoke-Cli -Expect 2 @('plan', '--table', $scratch, '--op', 'add', '--definition', '202604=2026-04-01')

    # ClickHouse has no SPLIT / MERGE / COALESCE / REMOVE PARTITIONING.
    Invoke-Cli -Expect 1 @('plan', '--table', $scratch, '--op', 'split', '--source', '202603')
    Invoke-Cli -Expect 1 @('plan', '--table', $scratch, '--op', 'merge', '--name', '202601', '--name', '202602')
    Invoke-Cli -Expect 3 @('plan', '--table', $scratch, '--op', 'coalesce', '--count', '1')
    Invoke-Cli -Expect 1 @('plan', '--table', $scratch, '--op', 'remove_partitioning')

    # The maintenance statements ClickHouse does have, addressed by partition id.
    Invoke-Cli @('plan', '--table', $scratch, '--op', 'drop', '--name', '202601')
    Invoke-Cli -Expect 1 @('plan', '--table', $scratch, '--op', 'drop')
    Invoke-Cli @('plan', '--table', $scratch, '--op', 'detach', '--name', '202602')
    Invoke-Cli @('plan', '--table', $scratch, '--op', 'attach', '--name', '202602')
    # A MOVE target is deployment-specific: really moving needs a second
    # configured disk/volume, so this one is planned, never executed.
    Invoke-Cli @('plan', '--table', $scratch, '--op', 'move', '--name', '202601', '--destination', 'default', '--destination-kind', 'disk')
    Invoke-Cli -Expect 1 @('plan', '--table', $scratch, '--op', 'move', '--name', '202601')

    # Retention retires an explicit id list; a cutoff alone is never read.
    Invoke-Cli @('plan', '--table', $scratch, '--op', 'retention', '--definition', '202601', '--cutoff', '2026-02-01')
    Invoke-Cli -Expect 2 @('plan', '--table', $scratch, '--op', 'retention')

    # --key becomes a Column expression, which is what the build suggestion
    # consumes; ClickHouse renders it as an inline PARTITION BY clause.
    Invoke-Cli @('plan', '--table', $scratch, '--op', 'build', '--key', 'created_at')

    # The table-lifecycle pair: the DROP TABLE plan, in text and JSON, and the
    # --yes gate. There is no separate create-table operation -- the table is
    # created by the ``query`` calls above, and ``build`` is its partition clause.
    Invoke-Cli @('plan', '--table', $scratch, '--op', 'table_drop')
    Invoke-Cli @('plan', '--table', $scratch, '--op', 'table_drop', '--format', 'json')
    Invoke-Cli -Expect 4 @('apply', '--table', $scratch, '--op', 'table_drop')

    # ClickHouse has one namespace level: --schema is refused by name.
    Invoke-Cli -Expect 4 @('plan', '--table', $scratch, '--schema', 'public', '--op', 'drop', '--name', '202601')

    # An apply of a valued chain needs --yes; without it the answer is usage.
    Invoke-Cli -Expect 4 -ApplyOnly @('apply', '--table', $scratch, '--op', 'drop', '--name', '202601')

    # ClickHouse-only verbs: without --yes they render the SQL and exit 4.
    Invoke-Cli -Expect 4 @('freeze', '--table', $scratch, '--name', '202602', '--backup-name', $backup)
    Invoke-Cli -ApplyOnly @('freeze', '--table', $scratch, '--name', '202602', '--backup-name', $backup, '--yes')
    Invoke-Cli -Expect 4 @('unfreeze', '--table', $scratch, '--name', '202602', '--backup-name', $backup)
    Invoke-Cli -ApplyOnly @('unfreeze', '--table', $scratch, '--name', '202602', '--backup-name', $backup, '--yes')
    Invoke-Cli -Expect 4 @('clear-in-partition', '--table', $scratch, '--kind', 'COLUMN', '--object', 'payload', '--name', '202602')
    Invoke-Cli -ApplyOnly @('clear-in-partition', '--table', $scratch, '--kind', 'COLUMN', '--object', 'payload', '--name', '202602', '--yes')
    Invoke-Cli -Expect 4 @('optimize-final', '--table', $scratch, '--name', '202602')
    Invoke-Cli -ApplyOnly @('optimize-final', '--table', $scratch, '--name', '202602', '--yes')
    Invoke-Cli -Expect 4 @('replace', '--table', $scratch, '--name', '202601', '--source', $stage)
    Invoke-Cli -ApplyOnly @('replace', '--table', $scratch, '--name', '202601', '--source', $stage, '--yes')

    # The shared apply verbs against the live table.
    Invoke-Cli -ApplyOnly @('apply', '--table', $scratch, '--op', 'drop', '--name', '202601', '--yes')
    Invoke-Cli -ApplyOnly @('apply', '--table', $scratch, '--op', 'detach', '--name', '202602', '--yes')
    Invoke-Cli -ApplyOnly @('apply', '--table', $scratch, '--op', 'attach', '--name', '202602', '--yes')
    Invoke-Cli -ApplyOnly @('apply', '--table', $scratch, '--op', 'retention', '--definition', '202603', '--yes')
    Invoke-Cli -ApplyOnly @('apply', '--table', $scratch, '--op', 'table_drop', '--yes')
}
finally {
    Clear-Scratch
}

Write-Host ''
Write-Host ('summary: passed={0} skipped={1} failed={2}' -f $script:passed, $script:skipped, $script:failed.Count)
foreach ($failure in $script:failed) {
    Write-Host "  failure: $failure" -ForegroundColor Red
}
if ($script:failed.Count -gt 0) { exit 1 }
