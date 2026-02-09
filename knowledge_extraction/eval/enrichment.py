"""Enrichment trigger — shell out to daily_intelligence.sh after feedback."""

import logging
import subprocess

logger = logging.getLogger(__name__)


def trigger_enrichment(config_path: str = "config/plugins.yaml") -> bool:
    """Run daily_intelligence.sh after feedback ingestion."""
    try:
        result = subprocess.run(
            ["bash", "scripts/daily_intelligence.sh", config_path],
            capture_output=True,
            text=True,
            timeout=600,
        )
        if result.returncode == 0:
            logger.info("Enrichment completed successfully")
            return True
        else:
            logger.error(f"Enrichment failed: {result.stderr}")
            return False
    except subprocess.TimeoutExpired:
        logger.error("Enrichment timed out after 600s")
        return False
    except Exception as e:
        logger.error(f"Enrichment error: {e}")
        return False
