# Extractor Implementation Remediation Plan

> **⚠️ OBSOLETE - This plan has been superseded**
>
> **Date Deprecated:** 2026-01-14
> **Superseded By:** Phase 18 in `IMPLEMENTATION_PLAN.md`
>
> This document has been consolidated into the central implementation plan.
> For the current security & quality improvement plan, see:
> - **IMPLEMENTATION_PLAN.md** → Phase 18: Security & Quality Improvements
>
> This file is kept for historical reference only.

---

# ~~Extractor Implementation Remediation Plan~~ (DEPRECATED)

**Document Version:** 1.0
**Date:** 2025-11-20
**Status:** ~~ACTIVE~~ **DEPRECATED - See Phase 18 in IMPLEMENTATION_PLAN.md**
**Target Completion:** 7-10 business days

---

## Executive Summary

This document provides a prioritized, actionable remediation plan to bring the three extractor implementations (BigQuery, dbt, Dataform) to production-ready status. The plan addresses **6 CRITICAL security vulnerabilities**, test coverage gaps, and missing TDD requirements.

**Total Estimated Effort:** 95-120 hours (12-15 days of focused development)

**Critical Path Timeline:**
- **Phase 1 (CRITICAL):** Days 1-3 - Security fixes (24 hours)
- **Phase 2 (HIGH):** Days 4-7 - Test coverage & missing features (41 hours)
- **Phase 3 (MEDIUM):** Days 8-10 - Quality improvements (30 hours)

---

## Phase 1: CRITICAL Security Fixes (Days 1-3)

**Goal:** Fix all security vulnerabilities that block production deployment
**Total Time:** 24 hours
**Owner:** Security-focused developer
**Acceptance Criteria:** All CRITICAL issues resolved, security test suite passing

### 1.1 BigQuery Extractor Security Fixes

#### Issue BQ-CRIT-001: Path Traversal in Credentials
**Priority:** 🔴 CRITICAL
**Time Estimate:** 2 hours
**File:** `knowledge_extraction/plugins/bigquery_extractor.py`

**Current Code (Line 246):**
```python
credentials = service_account.Credentials.from_service_account_file(
    self.config.credentials_path,  # ⚠️ No validation
    scopes=["https://www.googleapis.com/auth/bigquery.readonly"],
)
```

**Required Fix:**
```python
def _validate_credentials_path(self, path: str) -> Path:
    """Validate credentials path is safe and exists."""
    from pathlib import Path

    # Resolve to absolute path
    resolved = Path(path).resolve()

    # Ensure file exists
    if not resolved.is_file():
        raise ConfigurationException(f"Credentials file not found: {path}")

    # Ensure it's not a system file
    forbidden_prefixes = ["/etc", "/sys", "/proc", "/root", "C:\\Windows"]
    if any(str(resolved).startswith(prefix) for prefix in forbidden_prefixes):
        raise ConfigurationException(
            f"Credentials path in forbidden directory: {resolved}"
        )

    # Check file permissions (Unix only)
    if hasattr(resolved, 'stat'):
        stat_info = resolved.stat()
        # Ensure not world-readable (should be 0600)
        if stat_info.st_mode & 0o044:  # World or group readable
            self._logger.warning(
                f"Credentials file has insecure permissions: {oct(stat_info.st_mode)}"
            )

    return resolved

# In validate_config():
validated_path = self._validate_credentials_path(self.config.credentials_path)
credentials = service_account.Credentials.from_service_account_file(
    str(validated_path),
    scopes=["https://www.googleapis.com/auth/bigquery.readonly"],
)
```

**Test Required:**
```python
# tests/unit/test_bigquery_extractor_security.py

def test_credentials_path_traversal_blocked():
    """Verify path traversal attacks are blocked."""
    config = BigQueryExtractorConfig(
        project_id="test",
        auth_method=AuthenticationMethod.SERVICE_ACCOUNT,
        credentials_path="../../etc/passwd",
    )
    extractor = BigQueryExtractor(config)

    with pytest.raises(ConfigurationException, match="forbidden directory"):
        extractor.validate_config()

def test_credentials_system_directory_blocked():
    """Verify system directories are blocked."""
    for path in ["/etc/secret.json", "/root/key.json", "C:\\Windows\\key.json"]:
        config = BigQueryExtractorConfig(
            project_id="test",
            auth_method=AuthenticationMethod.SERVICE_ACCOUNT,
            credentials_path=path,
        )
        extractor = BigQueryExtractor(config)

        with pytest.raises(ConfigurationException):
            extractor.validate_config()
```

**Acceptance Criteria:**
- [ ] Path validation function implemented
- [ ] Forbidden directories blocked
- [ ] File existence validated
- [ ] Permission warnings logged
- [ ] Tests passing (2 new tests)

---

#### Issue BQ-CRIT-002: SQL Injection via Regex (View Parsing)
**Priority:** 🔴 CRITICAL
**Time Estimate:** 6 hours
**File:** `knowledge_extraction/plugins/bigquery_extractor.py`

**Current Code (Line 540-598):**
```python
def _parse_view_dependencies(self, view_query: str) -> List[str]:
    """Parse view query to extract table dependencies using regex."""
    pattern = r'`?([a-zA-Z0-9_-]+)\.([a-zA-Z0-9_-]+)\.([a-zA-Z0-9_-]+)`?'
    # ⚠️ Vulnerable to ReDoS
```

**Required Fix - Migrate to sqlglot:**
```python
# Add to pyproject.toml:
# sqlglot = ">=20.0.0"

from sqlglot import parse_one, exp
from sqlglot.errors import ParseError

def _parse_view_dependencies(self, view_query: str) -> List[str]:
    """Parse view query to extract table dependencies using sqlglot.

    Args:
        view_query: SQL view definition

    Returns:
        List of fully qualified table names (project.dataset.table)
    """
    dependencies = set()

    try:
        # Parse SQL with 1 second timeout
        parsed = parse_one(view_query, dialect="bigquery")

        # Extract all table references
        for table in parsed.find_all(exp.Table):
            # Get catalog (project), schema (dataset), table
            catalog = table.catalog or self.config.project_id
            schema = table.db
            name = table.name

            if schema and name:
                table_ref = f"{catalog}.{schema}.{name}"
                dependencies.add(table_ref)

    except ParseError as e:
        self._logger.warning(
            f"Failed to parse view query with sqlglot: {e}",
            extra={"query_preview": view_query[:200]}
        )
        # Graceful degradation - return empty list
        return []
    except Exception as e:
        self._logger.error(f"Unexpected error parsing view: {e}")
        return []

    return sorted(list(dependencies))
```

**Test Required:**
```python
def test_view_parsing_redos_protection():
    """Verify ReDoS patterns don't cause hangs."""
    import time

    # Pathological regex pattern that would cause ReDoS
    malicious_query = "SELECT * FROM " + "a" * 1000 + "!"

    start = time.time()
    extractor = BigQueryExtractor(mock_config)
    deps = extractor._parse_view_dependencies(malicious_query)
    elapsed = time.time() - start

    # Should complete in <2 seconds even with malicious input
    assert elapsed < 2.0
    assert deps == []  # Graceful failure

def test_view_parsing_complex_sql():
    """Test parsing of complex SQL with CTEs, subqueries."""
    query = """
    WITH base AS (
        SELECT * FROM `project.dataset.table1`
    )
    SELECT b.*, t2.col
    FROM base b
    JOIN `project.dataset.table2` t2 ON b.id = t2.id
    """

    extractor = BigQueryExtractor(mock_config)
    deps = extractor._parse_view_dependencies(query)

    assert "project.dataset.table1" in deps
    assert "project.dataset.table2" in deps
```

**Acceptance Criteria:**
- [ ] sqlglot integration complete
- [ ] Handles all BigQuery SQL patterns (CTEs, subqueries, JOINs)
- [ ] Graceful degradation on parse errors
- [ ] ReDoS protection verified (timeout)
- [ ] Tests passing (5+ new tests for various SQL patterns)

---

#### Issue BQ-CRIT-003: Regex Injection in Dataset Filtering
**Priority:** 🔴 CRITICAL
**Time Estimate:** 3 hours
**File:** `knowledge_extraction/plugins/bigquery_extractor.py`

**Current Code (Line 321):**
```python
if self.config.exclude_datasets:
    exclude_patterns = [re.compile(pattern) for pattern in self.config.exclude_datasets]
    # ⚠️ No validation, no timeout
```

**Required Fix:**
```python
def _compile_safe_patterns(self, patterns: List[str], pattern_type: str) -> List[re.Pattern]:
    """Compile regex patterns with validation and timeout protection.

    Args:
        patterns: List of regex patterns
        pattern_type: Type description for error messages

    Returns:
        List of compiled, validated patterns
    """
    compiled = []

    for pattern in patterns:
        # Validate pattern syntax
        try:
            # Pre-compile to catch syntax errors
            compiled_pattern = re.compile(pattern)

            # Test with empty string to ensure it terminates quickly
            import signal

            def timeout_handler(signum, frame):
                raise TimeoutError("Regex pattern timeout")

            # Set 100ms timeout for test match
            signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(1)  # 1 second max

            try:
                compiled_pattern.match("test_string_for_validation")
            finally:
                signal.alarm(0)  # Cancel alarm

            compiled.append(compiled_pattern)

        except re.error as e:
            raise ConfigurationException(
                f"Invalid {pattern_type} regex pattern: {pattern}",
                details={"error": str(e)}
            )
        except TimeoutError:
            raise ConfigurationException(
                f"Regex pattern too complex (timeout): {pattern}",
                details={"hint": "Simplify the pattern to avoid catastrophic backtracking"}
            )

    return compiled

# In _list_datasets():
if self.config.exclude_datasets:
    exclude_patterns = self._compile_safe_patterns(
        self.config.exclude_datasets,
        "exclude_datasets"
    )
```

**Alternative simpler fix (if above is too complex):**
```python
# Option 2: Escape user input and only allow simple wildcards
def _escape_and_compile(self, patterns: List[str]) -> List[re.Pattern]:
    """Convert simple wildcard patterns to safe regex."""
    compiled = []
    for pattern in patterns:
        # Only allow alphanumeric, underscore, hyphen, and asterisk
        if not re.match(r'^[a-zA-Z0-9_*-]+$', pattern):
            raise ConfigurationException(
                f"Invalid pattern (use only letters, numbers, *, -, _): {pattern}"
            )

        # Convert simple wildcards to regex
        safe_pattern = pattern.replace('*', '.*')
        safe_pattern = f'^{safe_pattern}$'
        compiled.append(re.compile(safe_pattern))

    return compiled
```

**Test Required:**
```python
def test_regex_injection_blocked():
    """Verify malicious regex patterns are blocked."""
    malicious_patterns = [
        "(a+)+b",  # ReDoS pattern
        "(?:(?:(?:(?:a)*)*)*)*b",  # Nested quantifiers
        "a*a*a*a*a*a*a*a*a*a*a*b",  # Catastrophic backtracking
    ]

    for pattern in malicious_patterns:
        config = BigQueryExtractorConfig(
            project_id="test",
            exclude_datasets=[pattern],
        )

        extractor = BigQueryExtractor(config)
        with pytest.raises(ConfigurationException, match="timeout|Invalid"):
            extractor.validate_config()

def test_safe_regex_patterns_work():
    """Verify legitimate patterns still work."""
    config = BigQueryExtractorConfig(
        project_id="test",
        exclude_datasets=["test_*", "staging_*"],
    )

    extractor = BigQueryExtractor(config)
    # Should not raise
    extractor.validate_config()
```

**Acceptance Criteria:**
- [ ] Regex validation implemented
- [ ] Timeout protection added
- [ ] Malicious patterns blocked
- [ ] Legitimate patterns work
- [ ] Tests passing (3+ tests)

---

#### Issue BQ-HIGH-001: Missing Retry Logic
**Priority:** 🟠 HIGH (but doing in Phase 1 since it's quick)
**Time Estimate:** 3 hours
**File:** `knowledge_extraction/plugins/bigquery_extractor.py`

**Current Code:** `with_retry` imported (line 49) but never used

**Required Fix:**
```python
from knowledge_extraction.utils.retry import with_retry
from google.api_core.exceptions import TooManyRequests, RetryError, ServiceUnavailable

# Apply to all BigQuery API calls:

@with_retry(
    max_attempts=3,
    initial_delay=2.0,
    backoff_factor=2.0,
    retryable_exceptions=(TooManyRequests, RetryError, ServiceUnavailable),
)
def _list_datasets_with_retry(self) -> List[bigquery.Dataset]:
    """List datasets with automatic retry on transient errors."""
    client = self._get_bigquery_client()
    return list(client.list_datasets(self.config.project_id))

@with_retry(
    max_attempts=3,
    initial_delay=1.0,
    backoff_factor=2.0,
    retryable_exceptions=(TooManyRequests, RetryError, ServiceUnavailable),
)
def _get_table_with_retry(self, table_ref) -> bigquery.Table:
    """Get table details with automatic retry."""
    return self._client.get_table(table_ref)

# Apply to lines: 311 (list_datasets), 615 (get_table), 745 (list_tables)
```

**Test Required:**
```python
def test_retry_on_rate_limit(mock_client):
    """Verify retry on TooManyRequests."""
    mock_client.list_datasets.side_effect = [
        TooManyRequests("Rate limit exceeded"),
        TooManyRequests("Rate limit exceeded"),
        iter([Mock(dataset_id="test")]),  # Success on 3rd try
    ]

    extractor = BigQueryExtractor(config)
    datasets = extractor._list_datasets_with_retry()

    assert len(datasets) == 1
    assert mock_client.list_datasets.call_count == 3
```

**Acceptance Criteria:**
- [ ] All BigQuery API calls wrapped with `@with_retry`
- [ ] Transient errors retried (TooManyRequests, ServiceUnavailable)
- [ ] Non-retryable errors fail fast (PermissionDenied, NotFound)
- [ ] Tests passing (3+ retry scenarios)

---

### 1.2 dbt Extractor Security Fixes

#### Issue DBT-CRIT-001: Path Traversal Vulnerability
**Priority:** 🔴 CRITICAL
**Time Estimate:** 3 hours
**File:** `knowledge_extraction/plugins/dbt_extractor.py`

**Current Code (Lines 124, 141):**
```python
self.project_dir = Path(self.project_dir).resolve()
self.manifest_path = Path(self.manifest_path).resolve()
# ⚠️ No validation that manifest_path is within project_dir
```

**Required Fix:**
```python
def __post_init__(self):
    """Validate configuration after initialization."""
    # Resolve project_dir first
    self.project_dir = Path(self.project_dir).resolve()

    # Validate project_dir is not a system directory
    forbidden_prefixes = ["/", "/etc", "/sys", "/proc", "/root", "C:\\", "C:\\Windows"]
    project_str = str(self.project_dir)

    if any(project_str == prefix or project_str.startswith(prefix + "/")
           for prefix in forbidden_prefixes):
        raise ConfigurationException(
            f"Access to system directory forbidden: {project_str}"
        )

    # Resolve and validate artifact paths
    if self.manifest_path:
        self.manifest_path = self._validate_path_within_project(
            Path(self.manifest_path),
            "manifest_path"
        )

    if self.catalog_path:
        self.catalog_path = self._validate_path_within_project(
            Path(self.catalog_path),
            "catalog_path"
        )

    if self.run_results_path:
        self.run_results_path = self._validate_path_within_project(
            Path(self.run_results_path),
            "run_results_path"
        )

def _validate_path_within_project(self, path: Path, description: str) -> Path:
    """Validate that a path is within the project directory.

    Args:
        path: Path to validate
        description: Description for error messages

    Returns:
        Resolved path

    Raises:
        ConfigurationException: If path is outside project_dir
    """
    resolved = path.resolve()

    try:
        # Check if resolved path is within project_dir
        resolved.relative_to(self.project_dir)
    except ValueError:
        raise ConfigurationException(
            f"{description} must be within project directory.\n"
            f"  {description}: {resolved}\n"
            f"  project_dir: {self.project_dir}"
        )

    return resolved
```

**Test Required:**
```python
def test_manifest_path_traversal_blocked():
    """Verify manifest path cannot escape project directory."""
    with pytest.raises(ConfigurationException, match="must be within project"):
        DbtExtractorConfig(
            project_dir="/tmp/project",
            manifest_path="/tmp/project/../../../../etc/passwd"
        )

def test_system_directory_blocked():
    """Verify system directories cannot be used as project_dir."""
    for path in ["/", "/etc", "/root", "C:\\"]:
        with pytest.raises(ConfigurationException, match="system directory forbidden"):
            DbtExtractorConfig(project_dir=path)

def test_valid_paths_accepted():
    """Verify legitimate paths are accepted."""
    config = DbtExtractorConfig(
        project_dir="/tmp/my_project",
        manifest_path="/tmp/my_project/target/manifest.json"
    )
    # Should not raise
    assert config.manifest_path.is_absolute()
```

**Acceptance Criteria:**
- [ ] Path validation function implemented
- [ ] All artifact paths validated within project_dir
- [ ] System directories blocked
- [ ] Tests passing (5+ security tests)

---

#### Issue DBT-HIGH-001: File Size Limits
**Priority:** 🟠 HIGH
**Time Estimate:** 2 hours
**File:** `knowledge_extraction/plugins/dbt_extractor.py`

**Current Code (Lines 355, 403, 440):** No size limits on JSON/YAML files

**Required Fix:**
```python
# Add to config (line 69):
max_manifest_size_mb: int = 100  # 100MB default
max_yaml_size_mb: int = 10       # 10MB default

# Create helper method:
def _safe_read_json(self, path: Path, max_size_mb: int, description: str) -> Dict:
    """Safely read JSON file with size limit.

    Args:
        path: Path to JSON file
        max_size_mb: Maximum file size in megabytes
        description: Description for error messages

    Returns:
        Parsed JSON dictionary

    Raises:
        ConfigurationException: If file too large or invalid JSON
    """
    max_bytes = max_size_mb * 1024 * 1024

    # Check file size before reading
    if path.stat().st_size > max_bytes:
        raise ConfigurationException(
            f"{description} exceeds size limit of {max_size_mb}MB",
            details={
                "path": str(path),
                "size_mb": round(path.stat().st_size / (1024 * 1024), 2),
                "limit_mb": max_size_mb
            }
        )

    try:
        with open(path, 'r', encoding='utf-8') as f:
            # Read with size limit
            content = f.read(max_bytes + 1)
            if len(content) > max_bytes:
                raise ConfigurationException(
                    f"{description} exceeds size limit during read"
                )
            return json.loads(content)
    except json.JSONDecodeError as e:
        raise ValidationException(
            f"Invalid JSON in {description}: {e}",
            details={"path": str(path)}
        )

# Replace all json.load() calls:
# Line 355:
self._manifest = self._safe_read_json(
    self.config.manifest_path,
    self.config.max_manifest_size_mb,
    "manifest.json"
)

# Line 403:
self._catalog = self._safe_read_json(
    self.config.catalog_path,
    self.config.max_manifest_size_mb,
    "catalog.json"
)

# Line 440:
self._run_results = self._safe_read_json(
    self.config.run_results_path,
    self.config.max_manifest_size_mb // 2,  # Smaller limit for run_results
    "run_results.json"
)
```

**Test Required:**
```python
def test_large_manifest_rejected():
    """Verify oversized manifests are rejected."""
    # Create 200MB manifest file
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        # Write large JSON
        f.write('{"metadata": {}, "nodes": {')
        for i in range(1000000):  # ~200MB
            f.write(f'"model_{i}": {{"name": "test"}},')
        f.write('"end": {}}}')
        large_file = f.name

    config = DbtExtractorConfig(
        project_dir="/tmp",
        manifest_path=large_file,
        max_manifest_size_mb=100
    )

    extractor = DbtExtractor(config)
    with pytest.raises(ConfigurationException, match="exceeds size limit"):
        extractor.validate_config()
```

**Acceptance Criteria:**
- [ ] File size validation before reading
- [ ] Configurable size limits
- [ ] Clear error messages with actual vs limit sizes
- [ ] Tests passing (3+ size limit tests)

---

### 1.3 Dataform Extractor Security Fixes

#### Issue DF-CRIT-001: Disable Git Parsing Permanently
**Priority:** 🔴 CRITICAL
**Time Estimate:** 1 hour
**File:** `knowledge_extraction/extractors/dataform_extractor.py`

**Current Code (Lines 118-120):**
```python
use_git_parser: bool = False  # Parse SQLX from Git
git_repository_url: Optional[str] = None  # not implemented yet
git_branch: str = "main"  # not implemented yet
```

**Required Fix:**
```python
def __post_init__(self):
    """Validate configuration after initialization."""

    # CRITICAL: Git-based SQLX parsing has unresolved security issues
    # See REMEDIATION_PLAN.md for details
    if self.use_git_parser:
        raise ConfigurationException(
            "Git-based SQLX parsing is disabled due to security concerns.\n"
            "The JavaScript config parsing implementation is vulnerable to code injection.\n"
            "Use API-based extraction (use_git_parser=False) instead.\n\n"
            "To implement Git parsing securely:\n"
            "1. Use PyMini-racer for JavaScript sandboxing\n"
            "2. Implement proper input validation\n"
            "3. Add comprehensive security tests\n"
            "See docs/REMEDIATION_PLAN.md section 3.1 for details."
        )

    # Validate other config...
```

**Test Required:**
```python
def test_git_parser_blocked():
    """Verify Git parser cannot be enabled."""
    config = DataformExtractorConfig(
        project_id="test",
        location="us-central1",
        use_git_parser=True,  # Try to enable
        git_repository_url="https://github.com/test/repo"
    )

    with pytest.raises(ConfigurationException, match="disabled due to security"):
        extractor = DataformExtractor(config)
        extractor.validate_config()
```

**Acceptance Criteria:**
- [ ] Hard block on `use_git_parser=True`
- [ ] Clear error message with remediation steps
- [ ] Test verifies block
- [ ] Documentation updated with security warning

---

#### Issue DF-CRIT-002: Service Account Security
**Priority:** 🔴 CRITICAL
**Time Estimate:** 2 hours
**File:** `knowledge_extraction/extractors/dataform_extractor.py`

**Current Code (Lines 196-200):**
```python
if self.service_account_path:
    sa_path = Path(self.service_account_path)
    if not sa_path.exists():
        raise ConfigurationException(...)
    # ⚠️ No permission check
```

**Required Fix:**
```python
def __post_init__(self):
    """Validate configuration after initialization."""

    if self.service_account_path:
        self.service_account_path = self._validate_service_account_path(
            Path(self.service_account_path)
        )

def _validate_service_account_path(self, path: Path) -> Path:
    """Validate service account file is secure.

    Args:
        path: Path to service account JSON file

    Returns:
        Resolved path

    Raises:
        ConfigurationException: If file is insecure
    """
    resolved = path.resolve()

    # Check existence
    if not resolved.exists():
        raise ConfigurationException(
            f"Service account file not found: {path}"
        )

    # Check it's a file (not directory)
    if not resolved.is_file():
        raise ConfigurationException(
            f"Service account path must be a file: {resolved}"
        )

    # Check extension
    if resolved.suffix.lower() != ".json":
        raise ConfigurationException(
            f"Service account file must be JSON: {resolved}"
        )

    # Check file permissions (Unix-like systems)
    if hasattr(resolved, 'stat'):
        import stat
        stat_info = resolved.stat()
        mode = stat_info.st_mode

        # Check if world-readable or group-readable
        if mode & stat.S_IROTH:
            raise ConfigurationException(
                f"Service account file is world-readable (security risk).\n"
                f"File: {resolved}\n"
                f"Permissions: {oct(mode)[-3:]}\n"
                f"Run: chmod 600 {resolved}"
            )

        if mode & stat.S_IRGRP:
            self._logger.warning(
                f"Service account file is group-readable (potential security risk)",
                extra={"path": str(resolved), "permissions": oct(mode)[-3:]}
            )

    # Validate JSON structure (don't log contents!)
    try:
        with open(resolved, 'r') as f:
            data = json.load(f)
            required_fields = ["type", "project_id", "private_key_id", "private_key"]
            missing = [f for f in required_fields if f not in data]
            if missing:
                raise ConfigurationException(
                    f"Service account JSON missing required fields: {missing}"
                )
    except json.JSONDecodeError as e:
        raise ConfigurationException(
            f"Service account file is not valid JSON: {e}"
        )

    return resolved

# Update logging (line 517) to sanitize path:
self._logger.info(
    "Authenticating with Google Cloud",
    extra={
        "project_id": self.config.project_id,
        "location": self.config.location,
        "auth_method": "service_account" if self.config.service_account_path else "ADC",
        # Don't log full path - security risk
        "service_account_file": "***CONFIGURED***" if self.config.service_account_path else None
    }
)
```

**Test Required:**
```python
import tempfile
import os
import stat

def test_service_account_world_readable_blocked():
    """Verify world-readable service accounts are rejected."""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        json.dump({
            "type": "service_account",
            "project_id": "test",
            "private_key_id": "123",
            "private_key": "-----BEGIN PRIVATE KEY-----\n..."
        }, f)
        sa_file = f.name

    # Make world-readable (chmod 644)
    os.chmod(sa_file, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)

    config = DataformExtractorConfig(
        project_id="test",
        location="us-central1",
        service_account_path=sa_file
    )

    with pytest.raises(ConfigurationException, match="world-readable"):
        DataformExtractor(config)

def test_service_account_invalid_json_blocked():
    """Verify invalid service account JSON is rejected."""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
        f.write("not valid json")
        invalid_file = f.name

    config = DataformExtractorConfig(
        project_id="test",
        location="us-central1",
        service_account_path=invalid_file
    )

    with pytest.raises(ConfigurationException, match="not valid JSON"):
        DataformExtractor(config)
```

**Acceptance Criteria:**
- [ ] File permission validation (Unix)
- [ ] JSON structure validation
- [ ] No credential logging
- [ ] Clear error messages
- [ ] Tests passing (5+ security tests)

---

#### Issue DF-HIGH-001: Implement API Retry Logic
**Priority:** 🟠 HIGH
**Time Estimate:** 3 hours
**File:** `knowledge_extraction/extractors/dataform_extractor.py`

**Current Code:** Config has `max_api_retries` but unused

**Required Fix:**
```python
from google.api_core import retry as google_retry

# Create retry decorator specific to Dataform API
def _create_api_retry_decorator(self):
    """Create retry decorator with config-based settings."""
    return google_retry.Retry(
        predicate=google_retry.if_transient_error,
        initial=1.0,
        maximum=10.0,
        multiplier=2.0,
        deadline=self.config.api_timeout_seconds,
        timeout=self.config.api_timeout_seconds
    )

# Apply to all API methods:
def _list_repositories(self) -> Iterator[Any]:
    """List Dataform repositories with retry."""
    try:
        client = self._get_dataform_client()

        # Create retry wrapper
        retry_decorator = self._create_api_retry_decorator()

        # Wrap API call with retry
        def _list_call():
            request = dataform.ListRepositoriesRequest(
                parent=f"projects/{self.config.project_id}/locations/{self.config.location}"
            )
            return client.list_repositories(request=request)

        # Execute with retry
        repositories = retry_decorator(_list_call)()

        for repository in repositories:
            yield repository

    except google.api_core.exceptions.GoogleAPIError as e:
        raise ExtractionException(...)

# Similarly for: _get_repository, _get_compilation_result, _list_workflows
```

**Acceptance Criteria:**
- [ ] Retry decorator applied to all API calls
- [ ] Uses config `max_api_retries` and `api_timeout_seconds`
- [ ] Transient errors retried
- [ ] Non-retryable errors fail fast
- [ ] Tests passing (3+ retry scenarios)

---

### 1.4 Security Test Suite

**Priority:** 🔴 CRITICAL
**Time Estimate:** 4 hours
**Files:** Create new security test files

**Required Tests:**

```python
# tests/security/test_bigquery_security.py
- test_credentials_path_traversal
- test_system_directory_access_blocked
- test_regex_injection_redos
- test_malicious_exclude_patterns
- test_view_query_injection

# tests/security/test_dbt_security.py
- test_manifest_path_traversal
- test_project_dir_system_access
- test_large_file_dos_attack
- test_malicious_yaml_content

# tests/security/test_dataform_security.py
- test_git_parser_disabled
- test_service_account_permissions
- test_javascript_code_injection (if ever enabled)
- test_api_response_injection

# tests/security/conftest.py
- Common fixtures for security testing
- Malicious input generators
- Permission manipulation helpers
```

**Acceptance Criteria:**
- [ ] Minimum 20 security tests across all extractors
- [ ] All CRITICAL vulnerabilities have test coverage
- [ ] Tests run in CI/CD pipeline
- [ ] Tests documented with attack scenarios

---

## Phase 1 Summary

**Total Time:** 24 hours (3 days)
**Deliverables:**
- [ ] 6 CRITICAL security issues fixed
- [ ] 3 HIGH priority security issues fixed
- [ ] 20+ security tests added
- [ ] All security tests passing
- [ ] Security documentation updated

**Validation:**
```bash
# Run security test suite
pytest tests/security/ -v

# Run full test suite
pytest tests/ --cov=knowledge_extraction --cov-report=html

# Verify no obvious vulnerabilities
bandit -r knowledge_extraction/
```

**Milestone:** ✅ Code safe for staging deployment

---

## Phase 2: HIGH Priority - Test Coverage & Features (Days 4-7)

**Goal:** Increase test coverage to >80% and implement missing TDD features
**Total Time:** 41 hours
**Owner:** Development team

### 2.1 BigQuery Test Coverage Enhancement

**Priority:** 🟠 HIGH
**Time Estimate:** 8 hours

**Missing Tests:**
1. Integration tests with real BigQuery (or emulator)
2. Performance tests (1000 tables benchmark)
3. Edge cases (empty schemas, 1000+ columns, deep nesting)
4. Error recovery scenarios

**Required Work:**

```python
# tests/integration/test_bigquery_real.py (4 hours)

@pytest.mark.integration
@pytest.mark.skipif(not os.getenv('BIGQUERY_PROJECT_ID'), reason="Requires BigQuery")
def test_extract_real_bigquery_dataset():
    """Test extraction from real BigQuery project."""
    config = BigQueryExtractorConfig(
        project_id=os.getenv('BIGQUERY_PROJECT_ID'),
        datasets=['test_dataset'],
        auth_method=AuthenticationMethod.ADC
    )

    extractor = BigQueryExtractor(config)
    results = list(extractor.extract())

    assert len(results) > 0
    assert results[0].entities
    assert results[0].relationships

# tests/performance/test_bigquery_performance.py (2 hours)

def test_1000_tables_under_2_minutes(benchmark):
    """Verify 1000 tables extracted in <120 seconds."""
    # Generate mock 1000 tables
    mock_tables = [create_mock_table(f"table_{i}") for i in range(1000)]

    def extraction():
        extractor = BigQueryExtractor(config)
        return list(extractor.extract())

    result = benchmark(extraction)
    assert benchmark.stats.mean < 120.0  # seconds

# tests/unit/test_bigquery_edge_cases.py (2 hours)

def test_empty_table_schema():
    """Handle tables with no columns."""
    ...

def test_1000_column_table():
    """Handle tables with 1000+ columns."""
    ...

def test_deeply_nested_records_5_levels():
    """Handle RECORD types nested 5+ levels."""
    ...
```

**Acceptance Criteria:**
- [ ] Integration tests pass against test BigQuery project
- [ ] Performance test validates <120s for 1000 tables
- [ ] Coverage increases from 75% to 85%+
- [ ] All edge cases tested

---

### 2.2 dbt Test Coverage Enhancement

**Priority:** 🟠 HIGH
**Time Estimate:** 6 hours

**Missing Tests:**
1. Manifest version v4 and v11 fixtures
2. Circular dependency detection
3. Empty manifest sections
4. Performance tests

**Required Work:**

```python
# tests/fixtures/dbt/manifest_v4.json (2 hours)
# Create comprehensive v4 manifest (dbt 1.0-1.3)

# tests/fixtures/dbt/manifest_v11.json (2 hours)
# Create comprehensive v11 manifest (dbt 1.7)

# tests/unit/test_dbt_version_compatibility.py (2 hours)

def test_manifest_v4_parsing():
    """Test parsing dbt 1.0-1.3 manifests."""
    ...

def test_manifest_v11_parsing():
    """Test parsing dbt 1.7 manifests."""
    ...

def test_circular_dependency_detection():
    """Test that circular dependencies are detected."""
    manifest = {
        "nodes": {
            "model.proj.a": {"depends_on": {"nodes": ["model.proj.b"]}},
            "model.proj.b": {"depends_on": {"nodes": ["model.proj.a"]}}
        }
    }
    # Should detect cycle and raise error
```

**Acceptance Criteria:**
- [ ] v4 and v11 manifest fixtures created
- [ ] Version compatibility tests pass
- [ ] Circular dependency test added
- [ ] Coverage maintained at 80%+

---

### 2.3 Dataform Test Coverage Enhancement

**Priority:** 🟠 HIGH
**Time Estimate:** 10 hours

**Missing Tests:**
1. All API methods (`_list_repositories`, `_get_compilation_result`, etc.)
2. Full extraction workflow integration test
3. Error scenarios (API failures, malformed responses)
4. Performance test

**Required Work:**

```python
# tests/unit/test_dataform_api_methods.py (4 hours)

def test_list_repositories_success():
def test_list_repositories_empty():
def test_get_repository_not_found():
def test_get_compilation_result_latest():
def test_list_workflows_pagination():

# tests/integration/test_dataform_integration.py (4 hours)

@pytest.mark.integration
def test_full_extraction_workflow():
    """Test complete extraction from repository to entities."""
    ...

# tests/unit/test_dataform_error_handling.py (2 hours)

def test_authentication_failure():
def test_api_timeout():
def test_malformed_compilation_result():
def test_missing_target_fields():
```

**Acceptance Criteria:**
- [ ] All API methods have unit tests
- [ ] Integration test covers full workflow
- [ ] Error scenarios tested
- [ ] Coverage increases from 60% to 80%+

---

### 2.4 BigQuery Missing Features

#### Feature: Foreign Key Detection (REFERENCES relationships)

**Priority:** 🟠 HIGH
**Time Estimate:** 8 hours
**TDD Reference:** BIGQUERY_EXTRACTOR_TDD.md § 4.6

**Implementation:**

```python
# Add to BigQueryExtractor class

def _discover_foreign_keys(
    self,
    table: bigquery.Table,
    all_tables: Dict[str, bigquery.Table]
) -> List[ExtractedRelationship]:
    """Discover foreign key relationships through naming conventions.

    Heuristics:
    1. Column named {table}_id likely references {table}
    2. Column ending in _id with matching table name
    3. Schema.json foreign_keys property (if available)

    Args:
        table: Table to analyze
        all_tables: Dict of all tables in dataset for matching

    Returns:
        List of REFERENCES relationships
    """
    relationships = []
    table_id = f"bigquery:{table.project}.{table.dataset_id}.{table.table_id}"

    for field in table.schema:
        # Heuristic 1: {table}_id pattern
        if field.name.endswith('_id'):
            potential_table = field.name[:-3]  # Remove '_id'

            # Check if table exists
            for other_table in all_tables.values():
                if other_table.table_id.lower() == potential_table.lower():
                    # Found potential foreign key
                    source_col_id = f"{table_id}.{field.name}"
                    target_table_id = f"bigquery:{other_table.project}.{other_table.dataset_id}.{other_table.table_id}"
                    target_col_id = f"{target_table_id}.id"  # Assume 'id' column

                    relationships.append(ExtractedRelationship(
                        source_id=source_col_id,
                        target_id=target_col_id,
                        type=RelationshipType.REFERENCES,
                        properties={
                            "inference_method": "naming_convention",
                            "pattern": "{table}_id",
                            "confidence_score": 0.7  # Heuristic-based
                        },
                        confidence=0.7
                    ))

    return relationships

# Integrate into main extraction (line ~780):
if self.config.discover_foreign_keys:  # Add config option
    fk_relationships = self._discover_foreign_keys(table, dataset_tables)
    relationship_batch.extend(fk_relationships)
```

**Test Required:**

```python
def test_foreign_key_discovery_user_id():
    """Test FK discovery for user_id column."""
    orders_table = Mock(
        table_id="orders",
        schema=[
            Mock(name="id", field_type="INTEGER"),
            Mock(name="user_id", field_type="INTEGER"),
        ]
    )
    users_table = Mock(table_id="users")

    extractor = BigQueryExtractor(config)
    relationships = extractor._discover_foreign_keys(
        orders_table,
        {"users": users_table, "orders": orders_table}
    )

    assert len(relationships) == 1
    assert relationships[0].type == RelationshipType.REFERENCES
    assert "user_id" in relationships[0].source_id
    assert "users" in relationships[0].target_id
```

**Acceptance Criteria:**
- [ ] Foreign key detection implemented
- [ ] Naming convention heuristics work
- [ ] Confidence scores provided
- [ ] Configurable (can disable)
- [ ] Tests passing (5+ FK scenarios)

**Time:** 8 hours

---

### 2.5 Dataform Missing Features

#### Feature: Containment Relationships

**Priority:** 🟠 HIGH
**Time Estimate:** 4 hours

**Current Code (Lines 1496-1511):** Placeholder returns nothing

**Required Implementation:**

```python
def _extract_containment_relationships(self) -> Iterator[ExtractedRelationship]:
    """Extract containment hierarchy: Repository → Workflows → Tables.

    Creates relationships:
    - Repository CONTAINS Workflow
    - Workflow CONTAINS Table/Assertion/Operation/Declaration

    Yields:
        Containment relationships
    """
    if not self._entity_cache:
        return

    # Group entities by type
    entities_by_type = {}
    for entity_id, entity in self._entity_cache.items():
        entity_type = entity.type
        if entity_type not in entities_by_type:
            entities_by_type[entity_type] = []
        entities_by_type[entity_type].append(entity)

    # Repository CONTAINS Workflow
    repositories = entities_by_type.get(EntityType.DATAFORM_REPOSITORY, [])
    workflows = entities_by_type.get(EntityType.DATAFORM_WORKFLOW, [])

    for repo in repositories:
        for workflow in workflows:
            # Check if workflow belongs to this repository
            # Parse from workflow ID: dataform_workflow:project:repo:workflow
            workflow_repo = workflow.id.split(':')[2] if len(workflow.id.split(':')) > 2 else None
            repo_name = repo.properties.get('repository_name')

            if workflow_repo == repo_name:
                yield ExtractedRelationship(
                    source_id=repo.id,
                    target_id=workflow.id,
                    type=RelationshipType.CONTAINS,
                    properties={
                        "relationship_type": "repository_workflow",
                        "container": "repository",
                        "contained": "workflow"
                    },
                    confidence=1.0
                )

    # Workflow CONTAINS Tables/Assertions/Operations
    tables = entities_by_type.get(EntityType.DATAFORM_TABLE, [])
    assertions = entities_by_type.get(EntityType.DATAFORM_ASSERTION, [])
    operations = entities_by_type.get(EntityType.DATAFORM_OPERATION, [])

    for workflow in workflows:
        workflow_id_parts = workflow.id.split(':')
        if len(workflow_id_parts) < 4:
            continue
        workflow_full_id = ':'.join(workflow_id_parts[1:4])  # project:repo:workflow

        # Check all tables/assertions/operations
        for entity in tables + assertions + operations:
            # Check if entity was part of this workflow's compilation
            entity_compilation = entity.properties.get('compilation_result_name')
            workflow_compilation = workflow.properties.get('invocation_id')

            if entity_compilation == workflow_compilation:
                yield ExtractedRelationship(
                    source_id=workflow.id,
                    target_id=entity.id,
                    type=RelationshipType.CONTAINS,
                    properties={
                        "relationship_type": "workflow_entity",
                        "container": "workflow",
                        "contained": entity.type.value
                    },
                    confidence=1.0
                )
```

**Test Required:**

```python
def test_containment_relationships_repository_to_workflow():
    """Test Repository CONTAINS Workflow relationships."""
    extractor = DataformExtractor(config)
    # ... setup entity cache with repo and workflows

    relationships = list(extractor._extract_containment_relationships())

    repo_workflow_rels = [r for r in relationships
                          if "repository_workflow" in r.properties.get("relationship_type", "")]
    assert len(repo_workflow_rels) > 0

def test_containment_relationships_workflow_to_tables():
    """Test Workflow CONTAINS Table relationships."""
    # ... setup and verify workflow contains tables
```

**Acceptance Criteria:**
- [ ] Repository → Workflow containment
- [ ] Workflow → Table/Assertion/Operation containment
- [ ] Proper entity matching logic
- [ ] Tests passing (3+ containment scenarios)

**Time:** 4 hours

---

### 2.6 Documentation Updates

**Priority:** 🟠 HIGH
**Time Estimate:** 5 hours

**Required Updates:**

1. **Security documentation** (2 hours)
   - Document all security fixes
   - Update best practices guide
   - Add threat model documentation

2. **Test coverage reports** (1 hour)
   - Generate and commit coverage reports
   - Document coverage targets
   - Add coverage badges to README

3. **Configuration guides** (2 hours)
   - Update extractor config examples
   - Add security configuration section
   - Document all new config options

**Acceptance Criteria:**
- [ ] docs/SECURITY.md updated
- [ ] README.md has coverage badges
- [ ] All config options documented
- [ ] Examples updated with security best practices

---

## Phase 2 Summary

**Total Time:** 41 hours (4 days)
**Deliverables:**
- [ ] Test coverage >80% for all extractors
- [ ] Missing TDD features implemented (foreign keys, containment)
- [ ] Manifest v4/v11 fixtures added
- [ ] Integration tests added
- [ ] Performance tests added
- [ ] Documentation updated

**Validation:**
```bash
# Verify coverage
pytest --cov=knowledge_extraction --cov-report=term-missing --cov-fail-under=80

# Run integration tests
pytest tests/integration/ -v

# Run performance tests
pytest tests/performance/ -v --benchmark-only
```

**Milestone:** ✅ Code ready for beta testing

---

## Phase 3: MEDIUM Priority - Quality Improvements (Days 8-10)

**Goal:** Code quality, maintainability, observability
**Total Time:** 30 hours
**Owner:** Development team

### 3.1 Code Quality Improvements

**Priority:** 🟡 MEDIUM
**Time Estimate:** 10 hours

**Tasks:**

1. **Extract magic numbers to constants** (2 hours)
   - BigQuery: `1024 * 1024`, `max_results=1`
   - dbt: `[:1000]`, `[:500]`
   - Dataform: Query truncation values

2. **Reduce code duplication** (4 hours)
   - Extract common entity metadata builders
   - Consolidate relationship creation patterns
   - Create shared validation helpers

3. **Fix type hints** (3 hours)
   - Replace `Any` with proper types
   - Add generic type parameters
   - Enable mypy strict mode

4. **Add architectural diagrams** (1 hour)
   - Class diagrams for each extractor
   - Sequence diagrams for extraction workflow

**Acceptance Criteria:**
- [ ] No magic numbers in code
- [ ] Code duplication <5%
- [ ] mypy strict passes
- [ ] Architecture diagrams in docs/

**Time:** 10 hours

---

### 3.2 Performance Optimization

**Priority:** 🟡 MEDIUM
**Time Estimate:** 8 hours

**Tasks:**

1. **BigQuery batching optimization** (3 hours)
   - Implement pagination for table listing
   - Fix batch size checking logic
   - Add connection pooling configuration

2. **dbt streaming improvements** (2 hours)
   - Fix double iteration anti-pattern
   - Cache manifest version detection
   - Stream batches directly

3. **Dataform entity cache optimization** (2 hours)
   - Implement LRU cache with max size
   - Clear cache between repositories
   - Add cache statistics logging

4. **Performance profiling** (1 hour)
   - Profile hot paths with cProfile
   - Identify bottlenecks
   - Document findings

**Acceptance Criteria:**
- [ ] All performance targets met (verified with tests)
- [ ] Memory usage <500MB for large projects
- [ ] Profiling report documented

**Time:** 8 hours

---

### 3.3 Observability Enhancement

**Priority:** 🟡 MEDIUM
**Time Estimate:** 8 hours

**Tasks:**

1. **Structured logging improvements** (4 hours)
   - Add correlation IDs to all log messages
   - Standardize log format across extractors
   - Add log levels documentation
   - Sanitize all sensitive data

2. **Metrics collection** (3 hours)
   - Add extraction duration metrics
   - Entity/relationship count metrics
   - Error rate tracking
   - API call timing

3. **Health checks** (1 hour)
   - Add health check method to each extractor
   - Verify connectivity and auth
   - Return structured status

**Implementation Example:**

```python
# Add to base extractor mixin
class ObservabilityMixin:
    """Mixin for observability features."""

    def __init__(self):
        self._correlation_id = str(uuid.uuid4())
        self._metrics = {
            "extraction_start": None,
            "extraction_end": None,
            "entities_extracted": 0,
            "relationships_extracted": 0,
            "errors_encountered": 0,
            "api_calls": 0,
        }

    def _log_with_context(self, level: str, message: str, **kwargs):
        """Log with correlation ID and metrics."""
        extra = kwargs.get('extra', {})
        extra['correlation_id'] = self._correlation_id
        extra['extractor'] = self.__class__.__name__
        kwargs['extra'] = extra
        getattr(self._logger, level)(message, **kwargs)

    def get_metrics(self) -> Dict[str, Any]:
        """Get extraction metrics."""
        if self._metrics['extraction_start'] and self._metrics['extraction_end']:
            self._metrics['duration_seconds'] = (
                self._metrics['extraction_end'] - self._metrics['extraction_start']
            ).total_seconds()
        return self._metrics

    def health_check(self) -> Dict[str, Any]:
        """Perform health check.

        Returns:
            Health status dict with connectivity, auth, and config status
        """
        status = {
            "status": "unknown",
            "checks": {},
            "timestamp": datetime.now().isoformat()
        }

        try:
            # Test connectivity
            self.validate_connection()
            status["checks"]["connectivity"] = "ok"

            # Test config
            self.validate_config()
            status["checks"]["configuration"] = "ok"

            status["status"] = "healthy"

        except Exception as e:
            status["status"] = "unhealthy"
            status["error"] = str(e)

        return status
```

**Acceptance Criteria:**
- [ ] All logs have correlation IDs
- [ ] Metrics collected and accessible
- [ ] Health check endpoint works
- [ ] No sensitive data in logs

**Time:** 8 hours

---

### 3.4 Error Handling Improvements

**Priority:** 🟡 MEDIUM
**Time Estimate:** 4 hours

**Tasks:**

1. **Standardize exception handling** (2 hours)
   - Consistent exception types across extractors
   - Clear error messages with remediation hints
   - Proper error context

2. **Add circuit breakers** (2 hours)
   - Stop extraction if error rate >50%
   - Exponential backoff on repeated failures
   - Clear failure reporting

**Implementation Example:**

```python
class CircuitBreaker:
    """Circuit breaker for extraction."""

    def __init__(self, failure_threshold: int = 10, timeout: int = 60):
        self.failure_threshold = failure_threshold
        self.timeout = timeout
        self.failures = 0
        self.last_failure_time = None
        self.state = "closed"  # closed, open, half-open

    def call(self, func, *args, **kwargs):
        """Execute function with circuit breaker protection."""
        if self.state == "open":
            if time.time() - self.last_failure_time > self.timeout:
                self.state = "half-open"
            else:
                raise CircuitBreakerOpenError("Circuit breaker is open")

        try:
            result = func(*args, **kwargs)
            if self.state == "half-open":
                self.state = "closed"
                self.failures = 0
            return result
        except Exception as e:
            self.failures += 1
            self.last_failure_time = time.time()

            if self.failures >= self.failure_threshold:
                self.state = "open"

            raise
```

**Acceptance Criteria:**
- [ ] Exception handling standardized
- [ ] Circuit breaker implemented
- [ ] Tests for failure scenarios

**Time:** 4 hours

---

## Phase 3 Summary

**Total Time:** 30 hours (3 days)
**Deliverables:**
- [ ] Code quality improved (no magic numbers, less duplication)
- [ ] Performance optimized (meets all targets)
- [ ] Observability enhanced (metrics, health checks)
- [ ] Error handling improved (circuit breakers)

**Milestone:** ✅ Production-ready code

---

## Implementation Schedule

### Week 1: Critical Security Fixes

| Day | Focus | Tasks | Hours |
|-----|-------|-------|-------|
| Mon | BigQuery Security | CRIT-001, CRIT-002 | 8h |
| Tue | BigQuery + dbt Security | CRIT-003, DBT-CRIT-001, Retry | 8h |
| Wed | Dataform Security + Tests | DF-CRIT-001, DF-CRIT-002, Test Suite | 8h |

**End of Week 1:** ✅ All CRITICAL issues fixed, security tests passing

---

### Week 2: Test Coverage & Features

| Day | Focus | Tasks | Hours |
|-----|-------|-------|-------|
| Thu | BigQuery Tests & FK | Test coverage, Foreign key detection | 8h |
| Fri | dbt Tests | Manifest fixtures, version tests | 6h |
| Mon | Dataform Tests | API tests, integration tests | 8h |
| Tue | Integration & Perf | Integration tests, performance tests | 8h |
| Wed | Features & Docs | Containment relationships, documentation | 5h |

**End of Week 2:** ✅ Test coverage >80%, missing features implemented

---

### Week 3: Quality & Polish (Optional)

| Day | Focus | Tasks | Hours |
|-----|-------|-------|-------|
| Thu | Code Quality | Magic numbers, duplication, type hints | 8h |
| Fri | Performance | Optimization, profiling | 8h |
| Mon | Observability | Metrics, logging, health checks | 8h |
| Tue | Error Handling | Standardization, circuit breakers | 4h |

**End of Week 3:** ✅ Production-ready, high-quality code

---

## Success Criteria

### Phase 1 (CRITICAL) - Required for Staging

- [ ] All 6 CRITICAL security issues fixed
- [ ] 20+ security tests passing
- [ ] No high-severity vulnerabilities (verified with bandit)
- [ ] Security documentation updated

### Phase 2 (HIGH) - Required for Production

- [ ] Test coverage >80% for all extractors
- [ ] Integration tests passing
- [ ] Performance tests passing (meet TDD targets)
- [ ] Missing TDD features implemented
- [ ] All HIGH priority issues resolved

### Phase 3 (MEDIUM) - Required for GA

- [ ] Code quality score >85%
- [ ] mypy strict mode passing
- [ ] Observability features working
- [ ] Performance optimized
- [ ] Documentation complete

---

## Risk Management

### High Risk Items

1. **sqlglot migration complexity** (BQ-CRIT-002)
   - Mitigation: Start early, allocate 6 hours
   - Fallback: Keep regex with timeout as temporary fix

2. **Integration test environment setup**
   - Mitigation: Use mocked services if real services unavailable
   - Fallback: Skip integration tests, increase unit test coverage

3. **Performance targets not met**
   - Mitigation: Profile early, optimize hot paths
   - Fallback: Document actual performance, adjust targets

### Medium Risk Items

1. **Time estimates too optimistic**
   - Mitigation: Buffer of 20% built into estimates
   - Fallback: Defer Phase 3 work to future sprint

2. **Test coverage difficult to achieve**
   - Mitigation: Focus on critical paths first
   - Fallback: Accept 75% if critical code has 100%

---

## Resource Requirements

### Team Composition

**Phase 1 (Critical):**
- 1 security-focused developer (full-time, 3 days)

**Phase 2 (High):**
- 1-2 developers (full-time, 4 days)
- Access to test BigQuery project
- Access to test GCP project with Dataform

**Phase 3 (Medium):**
- 1 developer (full-time, 3 days)

### Infrastructure

- Test BigQuery project with sample datasets
- Test GCP project with Dataform repositories
- CI/CD pipeline with security scanning
- Code coverage reporting tool

---

## Tracking & Reporting

### Daily Standup Format

```markdown
## Progress Update - [Date]

**Yesterday:**
- [ ] Completed tasks
- [ ] Test results
- [ ] Issues encountered

**Today:**
- [ ] Planned tasks
- [ ] Expected completion

**Blockers:**
- None / [List blockers]

**Metrics:**
- Tests passing: X/Y
- Coverage: X%
- Security issues remaining: X
```

### Weekly Report Format

```markdown
## Week [N] Summary

**Phase:** [1/2/3]

**Completed:**
- [List completed issues]

**In Progress:**
- [List ongoing work]

**Metrics:**
- Security issues: X fixed, Y remaining
- Test coverage: X% (target: 80%)
- Tests passing: X/Y

**Risks/Issues:**
- [List any blockers or concerns]

**Next Week:**
- [Planned focus areas]
```

---

## Acceptance & Sign-off

### Phase 1 Acceptance Criteria

**Security Validation:**
```bash
# Run security scanner
bandit -r knowledge_extraction/ -ll -f json > security_report.json

# Verify no high/critical issues
grep -c '"issue_severity": "HIGH"' security_report.json  # Should be 0
grep -c '"issue_severity": "CRITICAL"' security_report.json  # Should be 0

# Run security test suite
pytest tests/security/ -v --tb=short

# Verify all pass
pytest tests/security/ --co | wc -l  # Count tests (should be 20+)
```

**Sign-off Required:**
- [ ] Security review completed
- [ ] All CRITICAL issues verified fixed
- [ ] Security test suite passing
- [ ] Code review approved

---

### Phase 2 Acceptance Criteria

**Test Coverage Validation:**
```bash
# Generate coverage report
pytest --cov=knowledge_extraction --cov-report=term-missing --cov-report=html --cov-fail-under=80

# Run all tests
pytest tests/ -v --tb=short

# Run performance tests
pytest tests/performance/ -v --benchmark-only
```

**Sign-off Required:**
- [ ] Test coverage >80% verified
- [ ] All tests passing
- [ ] Performance targets met
- [ ] Code review approved

---

### Phase 3 Acceptance Criteria

**Quality Validation:**
```bash
# Type checking
mypy knowledge_extraction/ --strict

# Code quality
pylint knowledge_extraction/ --fail-under=8.5

# Check for duplication
radon cc knowledge_extraction/ -a
```

**Sign-off Required:**
- [ ] Code quality metrics met
- [ ] Type checking passing
- [ ] Documentation complete
- [ ] Final code review approved

---

## Appendix A: Quick Reference

### Priority Legend

- 🔴 **CRITICAL** - Blocks production deployment (security, data loss, corruption)
- 🟠 **HIGH** - Should fix before GA release (missing features, incomplete tests)
- 🟡 **MEDIUM** - Quality improvements (performance, maintainability)
- 🟢 **LOW** - Nice to have (future enhancements)

### Time Estimates Guide

- Small (1-2 hours): Bug fix, simple test
- Medium (3-4 hours): Feature addition, test suite
- Large (6-8 hours): Complex feature, major refactoring
- X-Large (10+ hours): Integration, performance work

### Command Reference

```bash
# Security
bandit -r knowledge_extraction/
safety check

# Testing
pytest tests/ -v
pytest --cov=knowledge_extraction --cov-report=html --cov-fail-under=80
pytest tests/security/ -v
pytest tests/integration/ -v -m integration
pytest tests/performance/ -v --benchmark-only

# Code Quality
black knowledge_extraction/ tests/
ruff check knowledge_extraction/
mypy knowledge_extraction/ --strict
pylint knowledge_extraction/ --fail-under=8.5

# Performance
python -m cProfile -o profile.stats scripts/run_extraction.py
python -m pstats profile.stats
```

---

## Document Control

**Version:** 1.0
**Status:** ACTIVE
**Owner:** Development Team
**Reviewers:** Security Team, Technical Lead
**Next Review:** After Phase 1 completion

**Change Log:**
- 2025-11-20: Initial version created
- [Date]: Phase 1 completion review
- [Date]: Phase 2 completion review
- [Date]: Phase 3 completion review

---

**END OF REMEDIATION PLAN**
