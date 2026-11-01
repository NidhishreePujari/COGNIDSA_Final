import os
import requests
from dotenv import load_dotenv

load_dotenv()
key = os.getenv("OPENROUTER_API_KEY")

payload = {
    "model": "qwen/qwen3.8-27b:free",
    "messages": [
        {"role": "system", "content": "You are a helpful assistant. Output valid JSON only."},
        {"role": "user", "content": "Return a JSON object with key 'result' set to 'success'."}
    ],
    "response_format": {"type": "json_object"}
}

res = requests.post(
    "https://openrouter.ai/api/v1/chat/completions",
    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    json=payload
)

print("Status:", res.status_code)
print("Output:", res.text)
