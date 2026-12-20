"""Keep tests independent of deployment credentials in local .env files."""
import os

os.environ.update(ENVIRONMENT="development", LOCAL_DEMO="true",
                  SUPABASE_URL="", SUPABASE_PUBLISHABLE_KEY="", GEMINI_API_KEY="")
