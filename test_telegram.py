# test_telegram_response.py
# این اسکریپت پاسخ کامل سرور تلگرام را برای عیب‌یابی چاپ می‌کند

import requests
import json
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_GROUP_CHAT_ID, TELEGRAM_MESSAGE_THREAD_ID

def send_and_get_response(message):
    """Sends a message and returns the full JSON response from the server."""
    print("\nSending message and waiting for server response...")
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        'chat_id': TELEGRAM_GROUP_CHAT_ID,
        'message_thread_id': TELEGRAM_MESSAGE_THREAD_ID,
        'text': message,
        'parse_mode': 'Markdown'
    }
    try:
        response = requests.post(url, json=payload, timeout=10)
        print(f"-> HTTP Status Code: {response.status_code}")
        # پاسخ کامل JSON را برمی‌گردانیم
        return response.json()
    except Exception as e:
        print(f"-> An error occurred: {e}")
        return None

if __name__ == "__main__":
    print("--- Running Definitive Telegram Diagnostic Test ---")
    if "YOUR_TOKEN" in TELEGRAM_BOT_TOKEN or TELEGRAM_GROUP_CHAT_ID == 0:
        print("Please set your Telegram token and chat ID in config.py first.")
    else:
        test_msg = "این یک پیام تست تشخیصی برای بررسی پاسخ سرور است."

        response_data = send_and_get_response(test_msg)

        print("\n--- Full JSON Response from Telegram Server ---")
        if response_data:
            # پاسخ JSON را به صورت خوانا و زیبا چاپ می‌کنیم
            print(json.dumps(response_data, indent=2, ensure_ascii=False))
        else:
            print("Did not receive a valid JSON response.")
        print("---------------------------------------------")