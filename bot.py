import os, asyncio
import yfinance as yf
import pandas as pd
from google import genai
from google.genai import types
from telegram import Update
from telegram.ext import Application, MessageHandler, filters, ContextTypes
from flask import Flask
from threading import Thread

# 1. API CONFIG
GEMINI_KEY = os.environ.get("GEMINI_API_KEY")
TELE_TOKEN = os.environ.get("TELEGRAM_TOKEN")
client = genai.Client(api_key=GEMINI_KEY)

# 2. RENDER KEEP-ALIVE (FLASK)
app = Flask(__name__)
@app.route('/')
def health(): return "Quant Bot Online"

def run_web():
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 8080)))

# 3. QUANT ANALYSIS ENGINE
def fetch_market_intelligence(ticker_symbol):
    try:
        ticker = yf.Ticker(ticker_symbol)
        df = ticker.history(period="1mo")
        if df.empty: return None

        # Technical Indicators
        price = df['Close'].iloc[-1]
        rsi = 100 - (100 / (1 + (df['Close'].diff().where(df['Close'].diff() > 0, 0).rolling(14).mean() / 
                               -df['Close'].diff().where(df['Close'].diff() < 0, 0).rolling(14).mean())))
        
        # Recent News
        news = [n['title'] for n in ticker.news[:3]]
        
        return {
            "price": round(price, 2),
            "rsi": round(rsi.iloc[-1], 2),
            "news": news,
            "summary": ticker.info.get('longBusinessSummary', '')[:300]
        }
    except: return None

# 4. AI AGENT HANDLER
async def chat_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_query = update.message.text
    status_msg = await update.message.reply_text("🧠 Analyzing market data...")

    # Intelligence Gathering
    context_data = ""
    # Extract ticker (e.g., if user says "Tell me about TSLA")
    potential_tickers = [word.upper() for word in user_query.split() if len(word) <= 5 and word.isalpha()]
    
    for t in potential_tickers:
        data = fetch_market_intelligence(t)
        if data:
            context_data += f"\nDATA FOR {t}: Price ${data['price']}, RSI: {data['rsi']}. News: {data['news']}"

    # Generate Response
    prompt = f"""
    You are a professional Quant Analyst. 
    Context: {context_data if context_data else 'General market query.'}
    User Question: {user_query}
    
    Instructions:
    1. If data is provided, analyze the RSI (Under 30 is Buy, Over 70 is Sell).
    2. If the user asks for the 'best stock', mention trending sectors like AI infrastructure or Indian MSMEs.
    3. Use a confident, analytical tone. End with a standard financial disclaimer.
    """
    
    response = client.models.generate_content(
        model="gemini-2.5-flash-preview-09-2025", # Latest 2026 Preview
        contents=prompt
    )
    
    await status_msg.edit_text(response.text, parse_mode="Markdown")

# 5. MAIN
if __name__ == "__main__":
    Thread(target=run_web).start()
    bot = Application.builder().token(TELE_TOKEN).build()
    bot.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, chat_handler))
    print("Bot starting...")

    bot.run_polling()
