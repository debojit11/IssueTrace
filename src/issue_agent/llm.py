from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_google_genai import ChatGoogleGenerativeAI


load_dotenv()


groq_model = ChatGroq(
    model="openai/gpt-oss-120b",
    temperature=0,
)

gemma_model = ChatGoogleGenerativeAI(
    model="gemini-3.5-flash-lite",
)


# Temporary model for today's Milestone 8 work.
model = gemma_model