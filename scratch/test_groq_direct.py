import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
client = OpenAI(base_url='https://api.groq.com/openai/v1', api_key=os.getenv('GROQ_API_KEY'))
resp = client.chat.completions.create(
    model=os.getenv('GROQ_MODEL', 'qwen/qwen3.8-27b'),
    messages=[{'role': 'user', 'content': 'Respond with JSON: {"status": "ok"}'}],
    response_format={'type': 'json_object'}
)
print('Response from Groq:', resp.choices[0].message.content)
