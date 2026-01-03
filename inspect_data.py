import sqlite3
from config import DB_NAME
from datetime import datetime

def inspect_position():
    try:
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # دریافت پوزیشن باز
        cursor.execute("SELECT * FROM positions WHERE status='OPEN'")
        row = cursor.fetchone()
        
        print("\n" + "="*40)
        print("🔍 REPORT: OPEN POSITION DETAILS")
        print("="*40)
        
        if row:
            data = dict(row)
            # تبدیل زمان به فرمت خوانا
            entry_time = datetime.fromtimestamp(data['entry_time']).strftime('%Y-%m-%d %H:%M:%S')
            
            print(f"💎 Symbol:          {data['symbol']}")
            print(f"📊 Status:          {data['status']}")
            print(f"📦 Quantity:        {data['quantity']:.8f}")
            print(f"💵 Entry Price:     {data['entry_price']:,.0f} TMN")
            print(f"💰 Total Cost:      {data['total_cost_tmn']:,.0f} TMN")
            print(f"💸 Entry Fee:       {data['entry_fee']:,.0f} TMN")
            print(f"⏰ Entry Time:      {entry_time}")
            print("-" * 40)
            print(f"🔑 Client Order ID: {data['client_order_id']}")
            print(f"🎯 Limit Sell ID:   {data['limit_sell_order_id']}")
            
            # محاسبه نقطه سر به سر (Break Even)
            # قیمت خرید + کارمزد خرید + کارمزد فروش تقریبی
            break_even = data['entry_price'] * (1 + 0.005) # فرض 0.25% + 0.25%
            print("-" * 40)
            print(f"🛡️ Est. Break-Even: ~{break_even:,.0f} TMN")
        else:
            print("✅ No OPEN positions found in database.")
            
        print("="*40 + "\n")
        conn.close()
        
    except Exception as e:
        print(f"❌ Error reading database: {e}")

if __name__ == "__main__":
    inspect_position()