# config.py

# --- Wallex API Configuration ---
API_KEY = "17651|s05Oiu9vZD7PE4uoJ0QBPBjsk0mPGXHtaI2KwdXB"

# --- Telegram Configuration ---
TELEGRAM_BOT_TOKEN = "7435237309:AAEAXXkce1VU8Wk-NqxX1v6VKnSMaydbErs"
TELEGRAM_GROUP_CHAT_ID = -1002684336789
TELEGRAM_MESSAGE_THREAD_ID = 6380

# --- TRADING MODE ---
IS_LIVE_TRADING = True
VERBOSE_MODE = True 

# --- DB Settings ---
DB_NAME = "trades.db"

# --- Bot Timing (in seconds) ---
POST_TRADE_DELAY = 300  
MAIN_LOOP_DELAY = 60    
SCAN_LOOP_DELAY = 2     

# --- Hybrid Exit Strategy Config ---
EXIT_TARGET_PROFIT_PERCENTAGE = 0.8 

# --- Smart Precision Dictionary ---
# مقادیر پیش‌فرض در صورت عدم پاسخگویی API
MARKET_PRECISIONS = {
    "DEFAULT": 5, 
    "TMN_PRICE_DEFAULT": 0,
    "USDTTMN": 2  # اصلاح شد به 2 مطابق واقعیت تتر
}

# --- Whitelist & Filters ---
WHITELIST = ["BTC", "ETH", "SOL", "ADA", "XRP", "DOT", "BNB", "TRX", "LTC", "BCH", "LINK", "ATOM", "AVAX", "NEAR", "FIL", "DOGE"]

# تفکیک بر اساس تیکر و میکر
ENTRY_FEE_PERCENT = 0.3   # کارمزد تیکر برای خرید از سرخط
EXIT_FEE_PERCENT = 0.25   # کارمزد میکر برای فروش در تارگت لیمیت

MIN_NET_PROFIT_PERCENT = 0.05
MIN_TRADE_SIZE_USDT = 1
MIN_TRADE_VALUE_TMN = 50000.0
TOMAN_SYMBOL = "TMN"
USDT_SYMBOL = "USDT"

# --- External URLs ---
WALLEX_BASE_URL = "https://wallex.ir/app/trade/"

# --- API Server Config ---
API_HOST = '0.0.0.0'
API_PORT = 8889