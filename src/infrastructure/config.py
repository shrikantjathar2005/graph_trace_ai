"""
Default configuration and environment parameters for GraphTrace AI.

Provides centralized configuration defaults for storage directories,
ingestion limits, and local execution paths.
"""

from pathlib import Path
from src.domain.models import IngestionConfig

# Project filesystem roots
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
STORAGE_DIR = PROJECT_ROOT / "storage"
SNAPSHOTS_DIR = STORAGE_DIR / "snapshots"

# Default ingestion settings instance
DEFAULT_INGESTION_CONFIG = IngestionConfig()
