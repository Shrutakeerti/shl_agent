import os
from groq import Groq
from dotenv import load_dotenv

load_dotenv()
client = Groq(api_key=os.getenv("GROQ_API_KEY"))
MODEL = "llama-3.3-70b-versatile"

def chat_completion(messages, timeout: float = 12.0):
    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            temperature=0.2,
            timeout=timeout,
        )
        return response.choices[0].message.content
    except Exception as e:
        print(f"[groq_client] LLM call failed: {e}")
        return None