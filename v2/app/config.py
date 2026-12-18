"""Configuración leída de variables de entorno (12-factor)."""
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./v2_local.db")
# Si REDIS_URL está definido, las cargas de ficheros van a una cola RQ y las procesa el worker.
# Si no, se procesan en segundo plano dentro de la API (útil en local y en los tests).
REDIS_URL = os.getenv("REDIS_URL")
# Carpeta donde se guarda el CSV original (en producción sería S3/GCS).
RAW_STORAGE_DIR = os.getenv("RAW_STORAGE_DIR", "./raw")
API_KEY = os.getenv("API_KEY", "change-me")
BATCH_SIZE = 1000
