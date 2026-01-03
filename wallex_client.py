# wallex_client.py
import requests
import json
import math
from config import MARKET_PRECISIONS, API_KEY

# طبق مستندات ارسالی کاربر، آدرس پایه برای برخی سرویس‌ها متفاوت است
# اما برای سفارش‌گذاری همان v1 معتبر است.
API_BASE_URL = "https://api.wallex.ir/v1"
MARKETS_URL = "https://api.wallex.ir/hector/web/v1/markets"

def _floor_truncate(quantity, precision):
    """
    مقدار را به جای گرد کردن، به سمت پایین برش می‌زند تا از خطای موجودی ناکافی جلوگیری شود.
    """
    if precision == 0:
        return math.floor(quantity)
    factor = 10 ** precision
    return math.floor(quantity * factor) / factor

def place_order(api_key, symbol, side, quantity, client_order_id, precision, order_type="market", price=None):
    """
    ارسال سفارش به صرافی والکس طبق مستندات (v1/account/orders).
    """
    url = f"{API_BASE_URL}/account/orders"
    headers = {'Content-Type': 'application/json', 'x-api-key': api_key}
    
    # برش دقیق مقدار بر اساس اعشار مجاز صرافی
    final_quantity = _floor_truncate(quantity, precision)
    
    payload = {
        "symbol": symbol, 
        "side": side.upper(), 
        "type": order_type.upper(), 
        "quantity": str(final_quantity), 
        "client_order_id": client_order_id
    }
    
    # مدیریت سفارش‌های لیمیت طبق مستندات والکس
    if order_type.upper() == "LIMIT":
        if price is None:
            print("❌ Error: Price is required for LIMIT orders.")
            return None
        # قیمت تومانی معمولاً بدون اعشار است (price_precision)
        price_precision = MARKET_PRECISIONS.get("TMN_PRICE_DEFAULT", 0)
        payload['price'] = str(round(price, price_precision))
    
    print(f"\nPlacing {order_type.upper()} {side.upper()} order for {final_quantity} of {symbol}...")
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=15)
        response_data = response.json()
        print(f"Server Response: {json.dumps(response_data, ensure_ascii=False)}")
        return response_data
    except requests.exceptions.RequestException as e:
        print(f"❌ Order placement failed: A network error occurred: {e}")
        return None

def get_all_markets():
    """
    دریافت لیست تمام بازارها از آدرس جدید (Hector API) طبق مستندات.
    """
    try:
        # استفاده از آدرس دقیق مستندات: /hector/web/v1/markets
        response = requests.get(MARKETS_URL, timeout=10)
        response.raise_for_status()
        data = response.json()
        
        # طبق مستندات: result -> markets (که یک لیست است)
        if data and "result" in data and "markets" in data["result"]:
            return data["result"]["markets"]
        return []
    except requests.exceptions.RequestException as e:
        print(f"-> API Error (get_all_markets): {e}")
        return []

def get_order_book(symbol):
    """دریافت دفترچه سفارشات برای قیمت‌های سرخط"""
    try:
        response = requests.get(f"{API_BASE_URL}/depth?symbol={symbol}", timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"-> API Error for '{symbol}': {e}")
        return None

def get_order_details(api_key, client_order_id):
    """استعلام وضعیت سفارش طبق مستندات والکس"""
    url = f"{API_BASE_URL}/account/orders/{client_order_id}"
    try:
        response = requests.get(url, headers={'x-api-key': api_key}, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"-> API Error getting order details for '{client_order_id}': {e}")
        return None

def get_balances(api_key):
    """دریافت موجودی کیف پول"""
    try:
        response = requests.get(f"{API_BASE_URL}/account/balances", headers={'x-api-key': api_key}, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"-> API Error trying to get balances: {e}")
        return None