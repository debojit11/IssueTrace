import os

from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI

load_dotenv()


groq_gpt_oss_model = ChatGroq(
    model="openai/gpt-oss-120b",
    temperature=0,
)

groq_qwen_model = ChatGroq(
    model="qwen/qwen3.8-27b",
    temperature=0,
    reasoning_effort="none",
)


gemini_model = ChatGoogleGenerativeAI(
    model="gemma-4-31b-it",
    # thinking_level="low",
)

gemma_model = ChatOpenAI(
    model="gemma-4-31b",
    api_key=os.getenv("CEREBRAS_API_KEY"),
    base_url="https://api.cerebras.ai/v1",
    temperature=0,
    max_completion_tokens=12860,
)

muse_model = ChatOpenAI(
    model="muse-spark-1.2-contributor",
    api_key=os.getenv("MODEL_API_KEY"),
    base_url="https://api.meta.ai/v1",
    use_responses_api=True,
    temperature=1,
    top_p=1,
    max_tokens=4096,
    extra_body={
        "reasoning": {
            "effort": "minimal",
        },
    },
)

cerebras_model = ChatOpenAI(
    model="gpt-oss-120b",
    api_key=os.getenv("CEREBRAS_API_KEY"),
    base_url="https://api.cerebras.ai/v1",
    temperature=0,
    max_tokens=8192,
    reasoning_effort="medium",
)


# Default / heavy workload
model = gemma_model
