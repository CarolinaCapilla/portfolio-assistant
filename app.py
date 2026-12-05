import os

import gradio as gr
from dotenv import load_dotenv

from assistant import Assistant
from rag_assistant import RagAssistant

load_dotenv(override=True)

if __name__ == "__main__":
    if os.getenv("ASSISTANT_VARIANT", "rag") == "baseline":
        bot, fn = Assistant(), None
        fn = bot.chat
    else:
        bot = RagAssistant()
        fn = bot.reply
    gr.ChatInterface(fn, type="messages").launch()
