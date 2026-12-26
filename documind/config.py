import os
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()
class Settings:
    data_dir = Path(os.getenv("DOCUMIND_DATA_DIR","data"))
    llm = os.getenv("DOCUMIND_LLM","extractive").lower()
    gemini_key = os.getenv("GEMINI_API_KEY","")
    gemini_model = os.getenv("GEMINI_MODEL","gemini-2.0-flash")
    ollama_url = os.getenv("OLLAMA_BASE_URL","http://localhost:11434")
    ollama_model = os.getenv("OLLAMA_MODEL","qwen2.5:3b")
    admin_password = os.getenv("DOCUMIND_ADMIN_PASSWORD","")
settings = Settings()
