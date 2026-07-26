from dotenv import load_dotenv
from google import genai
import os

load_dotenv()          # <-- This loads the .env file

api_key = os.getenv("GEMINI_API_KEY")

print("API Key Loaded:", bool(api_key))

client = genai.Client(api_key=api_key)

models = [
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-flash-latest",
    "gemini-3.1-flash-lite",
]

for model in models:
    try:
        print(f"\nTesting: {model}")

        response = client.models.generate_content(
            model=model,
            contents="Hello"
        )

        print("SUCCESS")
        print(response.text)

    except Exception as e:
        print("FAILED:", e)