# Configuration Files

This directory contains configuration files for ContextEngine components.

## Configuration Files

### plugins_demo.yaml

**Purpose**: Main configuration for demo data extraction

**Description**:
Production-ready configuration that extracts from BigQuery (ecommerce_analytics dataset), dbt (ecommerce_analytics project), and optionally Dataplex glossary.

**Usage**:
```bash
# Run extraction with default config
python demo/scripts/run_demo_extraction.py

# Run with this config explicitly
python demo/scripts/run_demo_extraction.py --config config/plugins_demo.yaml

# Mock mode (no GCP credentials required)
python demo/scripts/run_demo_extraction.py --mock
```

**Key Settings**:
- `storage.encrypted: false` - Neo4j Desktop doesn't use SSL by default
- `parallel_execution: false` - Sequential for better debugging
- `stop_on_error: false` - Continue even if one plugin fails

---

### test_config.yaml

**Purpose**: PluginManager configuration specifically for E2E testing

**Description**:
Test-specific configuration that sets up extractors with test datasets, debug logging, and sequential execution for easier debugging.

**Usage**:
```python
from context_engine.core.plugin_manager import PluginManager

manager = PluginManager(config_path="config/test_config.yaml")
manager.run_all_extractors()
```

**Structure**:
```yaml
# Storage Configuration
storage:
  type: neo4j
  uri: bolt://localhost:7687
  user: neo4j
  password: ${NEO4J_PASSWORD}
  database: test_kg  # Separate test database

# Global Settings
parallel_execution: false  # Sequential for debugging
stop_on_error: true        # Fail fast
batch_size: 100            # Smaller for testing
log_level: DEBUG           # Verbose logging

# Plugin Configurations
plugins:
  - name: BigQueryExtractor
    enabled: true
    config:
      project_id: ${GCP_PROJECT_ID}
      auth_method: SERVICE_ACCOUNT
      service_account_key: ${TEST_SERVICE_ACCOUNT_KEY}
      datasets:
        - test_analytics  # Only test datasets
        - test_raw
      extract_columns: true
      detect_pii: true

  - name: DbtExtractor
    enabled: true
    config:
      project_dir: ${TEST_DBT_PROJECT_DIR}
      manifest_path: ${TEST_DBT_PROJECT_DIR}/target/manifest.json
      catalog_path: ${TEST_DBT_PROJECT_DIR}/target/catalog.json
```

**Environment Variables**:
Configuration supports environment variable substitution:
```yaml
uri: ${NEO4J_URI:-bolt://localhost:7687}  # With default
password: ${NEO4J_PASSWORD}                # Required
```

**Key Differences from Production Config**:

| Setting | Test | Production |
|---------|------|------------|
| `parallel_execution` | `false` | `true` |
| `stop_on_error` | `true` | `false` |
| `batch_size` | `100` | `1000` |
| `log_level` | `DEBUG` | `INFO` |
| `datasets` | Test datasets only | All or filtered |
| `database` | `test_kg` | `neo4j` |

**Related Documentation**:
- E2E Testing TDD: Section 3 (Configuration)
- Usage: `tests/e2e/` test files
- Environment: `.env.test.example`

## Configuration Best Practices

### Environment Variables

**DO**:
- ✅ Use env vars for secrets (passwords, keys)
- ✅ Use env vars for environment-specific values (project IDs)
- ✅ Provide defaults where sensible
- ✅ Document all required env vars

**Example**:
```yaml
storage:
  uri: ${NEO4J_URI:-bolt://localhost:7687}  # Default provided
  password: ${NEO4J_PASSWORD}                # Required, no default
```

### Secrets Management

**DON'T**:
- ❌ Hardcode passwords
- ❌ Hardcode API keys
- ❌ Hardcode project IDs
- ❌ Commit secrets to git

**DO**:
- ✅ Use environment variables
- ✅ Use .env files (gitignored)
- ✅ Use secret management systems in production

### Configuration Validation

Validate configuration on load:
```python
def validate_config(config):
    assert config.get("storage"), "Storage config required"
    assert config["storage"].get("uri"), "Storage URI required"
    # ... more validation
```

## Adding New Configuration Files

### Template

```yaml
# [Purpose] Configuration
# Description of what this config is for

# Storage Configuration
storage:
  type: neo4j  # or other storage type
  # ... storage-specific config

# Global Settings
parallel_execution: true
stop_on_error: false
batch_size: 1000
log_level: INFO

# Plugin Configurations
plugins:
  - name: PluginName
    enabled: true
    plugin_class: PluginClassName
    config:
      # Plugin-specific configuration
      setting1: value1
      setting2: ${ENV_VAR}
```

### Configuration File Naming

- `[environment]_config.yaml` - Environment-specific
- `[feature]_config.yaml` - Feature-specific
- `config.yaml` - Default/production

Examples:
- `test_config.yaml` - Test environment
- `dev_config.yaml` - Development environment
- `prod_config.yaml` - Production environment

## Configuration Loading

### From File

```python
import yaml

with open("config/test_config.yaml") as f:
    config = yaml.safe_load(f)
```

### With Environment Variable Substitution

```python
import os
import yaml
import re

def load_config(path):
    with open(path) as f:
        content = f.read()

    # Replace ${VAR} or ${VAR:-default}
    def replace_env(match):
        var_expr = match.group(1)
        if ":-" in var_expr:
            var, default = var_expr.split(":-")
            return os.getenv(var, default)
        return os.getenv(var_expr, match.group(0))

    content = re.sub(r'\$\{([^}]+)\}', replace_env, content)
    return yaml.safe_load(content)
```

### With Validation

```python
from cerberus import Validator

schema = {
    'storage': {
        'type': 'dict',
        'required': True,
        'schema': {
            'type': {'type': 'string', 'required': True},
            'uri': {'type': 'string', 'required': True},
        }
    },
    'plugins': {
        'type': 'list',
        'required': True,
    }
}

validator = Validator(schema)
if not validator.validate(config):
    raise ValueError(f"Invalid config: {validator.errors}")
```

## Configuration for Different Environments

### Local Development

```yaml
# config/dev_config.yaml
storage:
  uri: bolt://localhost:7687
  database: dev_kg

log_level: DEBUG
```

### CI/CD Testing

```yaml
# config/ci_config.yaml
storage:
  uri: ${CI_NEO4J_URI}
  database: ci_kg

parallel_execution: false  # Avoid race conditions
```

### Production

```yaml
# config/prod_config.yaml
storage:
  uri: ${PROD_NEO4J_URI}
  database: neo4j

parallel_execution: true
batch_size: 10000
log_level: INFO
```

## Configuration Documentation

Each configuration file should have:

1. **Header comment**: Purpose and usage
2. **Section comments**: Explain each section
3. **Inline comments**: Clarify specific settings
4. **Examples**: Show typical values

Example:
```yaml
# BigQuery Extractor Configuration for E2E Testing
# This config extracts only test datasets for validation

plugins:
  - name: BigQueryExtractor
    enabled: true
    config:
      # GCP project containing test data
      project_id: ${GCP_PROJECT_ID}

      # Only extract test datasets (not production data)
      datasets:
        - test_analytics  # Business data
        - test_raw        # Event data

      # Extract all metadata features
      extract_columns: true      # Column-level metadata
      detect_pii: true           # PII detection
      extract_partitioning: true # Partition info
```

## Troubleshooting

### Configuration File Not Found

```python
# Error: FileNotFoundError: config/test_config.yaml

# Solution: Check path relative to working directory
import os
config_path = os.path.join(os.getcwd(), "config", "test_config.yaml")
assert os.path.exists(config_path), f"Config not found: {config_path}"
```

### Environment Variable Not Set

```yaml
# Error: Environment variable NEO4J_PASSWORD not set

# Solution 1: Set in .env file
# .env
NEO4J_PASSWORD=your_password

# Solution 2: Set in shell
export NEO4J_PASSWORD=your_password

# Solution 3: Provide default in config
uri: ${NEO4J_URI:-bolt://localhost:7687}
```

### Invalid YAML Syntax

```yaml
# Error: yaml.scanner.ScannerError

# Common issues:
# - Missing quotes around special characters
# - Incorrect indentation
# - Missing colons

# Bad:
uri: bolt://localhost:7687:invalid

# Good:
uri: "bolt://localhost:7687:invalid"
```

## Related Documentation

- **Environment**: `../.env.test.example` (environment variables)
- **E2E Tests**: `../tests/e2e/README.md` (test configuration usage)
- **Plugin Manager**: Source code for configuration loading

---

**Last Updated**: 2026-01-13
**Configuration Files**: 2 (plugins_demo.yaml, test_config.yaml)
