from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = REPO_ROOT / "data"
RAW_EVENTS_DIR = DATA_DIR / "raw"
OFFLINE_FEATURE_DIR = DATA_DIR / "offline" / "features"
ONLINE_CACHE_DIR = DATA_DIR / "online"

ARTIFACT_DIR = REPO_ROOT / "artifacts"
BUILD_ARTIFACT_DIR = ARTIFACT_DIR / "build"
VALIDATION_ARTIFACT_DIR = ARTIFACT_DIR / "validation"
PUBLISH_ARTIFACT_DIR = ARTIFACT_DIR / "publish"
MONITORING_ARTIFACT_DIR = ARTIFACT_DIR / "monitoring"
TRIGGER_ARTIFACT_DIR = ARTIFACT_DIR / "triggers"
BACKFILL_ARTIFACT_DIR = ARTIFACT_DIR / "backfill"

CONTRACT_PATH = REPO_ROOT / "contracts" / "recommendation_features.yaml"
FEATURE_SQL_PATH = REPO_ROOT / "sql" / "feature_build.sql"
LEAKAGE_SQL_PATH = REPO_ROOT / "sql" / "validation_leakage.sql"

FEATURE_SET_NAME = "recommendation_features"
FEATURE_VERSION = "v1"
PIPELINE_CADENCE_MINUTES = 15
DEFAULT_RANDOM_SEED = 4242

