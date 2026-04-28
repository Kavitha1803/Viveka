import os
from dotenv import load_dotenv

# Load .env file if present (development convenience).
# In production, real environment variables take precedence.
load_dotenv()

GEMINI_API_KEY: str = os.environ.get("GEMINI_API_KEY", "")
TEMP_DIR: str = os.environ.get("TEMP_DIR", "/tmp/viveka_sessions")
