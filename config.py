from dotenv import load_dotenv
import os

load_dotenv()

def require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Переменная окружения {name} не задана")
    return value

TOKEN       = require_env("TOKEN")
ADMIN_ID    = int(os.getenv("ADMIN_ID", "0"))
UTC         = int(os.getenv("UTC", "0"))
