# core_engine.py
# ------------------------------------------------------------------------------------------------
# نسخه نهایی و کامل: مجهز به سیستم ضد غبار (Anti-Dust Logic) + Hector API + Raw Gap Logging
# ویژگی حیاتی: قبل از ارسال سفارش، سود واقعی را با کسر "غبار غیرقابل فروش" محاسبه می‌کند.
# ------------------------------------------------------------------------------------------------

import wallex_client
import uuid
import sqlite3
import time
import math
from time import sleep
import json
import telegram_sender
from datetime import datetime, timezone

# --- Configuration Import ---
from config import (
    API_KEY, IS_LIVE_TRADING, VERBOSE_MODE, DB_NAME,
    WHITELIST, ENTRY_FEE_PERCENT, EXIT_FEE_PERCENT, MIN_NET_PROFIT_PERCENT,
    MIN_TRADE_SIZE_USDT, MIN_TRADE_VALUE_TMN, TOMAN_SYMBOL,
    USDT_SYMBOL, MARKET_PRECISIONS, POST_TRADE_DELAY,
    MAIN_LOOP_DELAY, SCAN_LOOP_DELAY, EXIT_TARGET_PROFIT_PERCENTAGE
)

# ================================================================================================
#  SECTION 1: INITIALIZATION & UTILITIES
# ================================================================================================

def initialize_market_precisions():
    """
    دریافت تعداد اعشار مجاز با استفاده از اندپوینت Hector و فیلد amount_precision
    طبق مستندات رسمی: result -> markets -> [ {symbol, amount_precision, ...} ]
    """
    print("\n⏳ [INIT] Fetching dynamic market precisions from Wallex API (Hector)...")
    loaded_count = 0
    try:
        # دریافت لیست بازارها (List of Dicts)
        markets_list = wallex_client.get_all_markets()
        
        if isinstance(markets_list, list) and len(markets_list) > 0:
            for market_info in markets_list:
                # طبق مستندات:
                # "symbol": "BCHTMN"
                # "amount_precision": تعداد رقم اعشار در حجم
                symbol = market_info.get('symbol')
                amount_prec = market_info.get('amount_precision')
                
                # فیلتر کردن بازارهای اسپات فعال (is_spot: true)
                is_spot = market_info.get('is_spot')

                if symbol and amount_prec is not None and is_spot:
                    MARKET_PRECISIONS[symbol] = int(amount_prec)
                    loaded_count += 1
            
            print(f"✅ [INIT] Successfully loaded precisions for {loaded_count} markets via Hector API.")
            
        else:
            print("⚠️ [INIT] WARNING: API returned empty list or unexpected format.")
            
    except Exception as e:
        print(f"❌ [INIT] Error parsing Hector API data: {e}")

    # --- بخش Fail-Safe (اگر باز هم به هر دلیلی 0 شد) ---
    if loaded_count == 0:
        print("⚠️ [INIT] CRITICAL: Using EMERGENCY DEFAULTS for precisions.")
        for coin in WHITELIST:
            tmn_sym = f"{coin}{TOMAN_SYMBOL}"
            usdt_sym = f"{coin}{USDT_SYMBOL}"
            # مقادیر امن دستی
            prec = 4 if coin in ['BTC', 'ETH', 'BCH'] else 2 
            if coin in ['SHIB', 'PEPE']: prec = 0
            
            MARKET_PRECISIONS[tmn_sym] = prec
            MARKET_PRECISIONS[usdt_sym] = prec
        print(f"✅ [INIT] Fail-safe active: Manually set precisions for {len(WHITELIST)} coins.")


def ensure_database_exists():
    """بررسی و ساخت خودکار دیتابیس در صورت نبودن"""
    try:
        conn = sqlite3.connect(DB_NAME, timeout=30)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='positions';")
        if cursor.fetchone() is None:
            print("⚠️ [DB] Creating 'positions' table...")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS positions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    client_order_id TEXT NOT NULL UNIQUE,
                    symbol TEXT NOT NULL,
                    status TEXT NOT NULL,
                    quantity REAL NOT NULL,
                    entry_price REAL NOT NULL,
                    entry_time INTEGER NOT NULL,
                    total_cost_tmn REAL NOT NULL,
                    entry_fee REAL NOT NULL,
                    limit_sell_order_id TEXT,
                    exit_price REAL,
                    exit_time INTEGER,
                    pnl_tmn REAL
                );
            """)
            conn.commit()
            print("✅ [DB] Database table 'positions' created successfully.")
        conn.close()
    except sqlite3.Error as e:
        print(f"❌ [DB] CRITICAL ERROR: {e}")


def calculate_smart_buy_quantity(target_net_qty, fee_percent, precision):
    """
    محاسبه حجم خرید با منطق Ceiling (سقف) جهت اطمینان از پوشش قطعی کارمزد.
    تضمین می‌کند که پس از کسر کارمزد، موجودی کمتر از هدف (target_net_qty) نشود.
    """
    fee_rate = fee_percent / 100
    if fee_rate >= 1: return target_net_qty 

    # فرمول مهندسی معکوس برای به دست آوردن حجم ناخالص مورد نیاز
    required_gross_qty = target_net_qty / (1 - fee_rate)
    
    # گرد کردن به سمت بالا (Ceiling) بر اساس دقت اعشار صرافی
    factor = 10 ** precision
    smart_qty = math.ceil(required_gross_qty * factor) / factor
    
    return smart_qty


def simulate_realized_profit(gross_buy_qty, buy_price, sell_price, fee_in_pct, fee_out_pct, precision):
    """
    --- ANTI-DUST LOGIC CORE ---
    این تابع کل پروسه معامله را شبیه‌سازی می‌کند تا ببیند آیا سود نهایی
    بیشتر از ارزش غبار (Dust) باقی‌مانده در کیف پول هست یا خیر.
    
    Returns:
        net_pnl_tmn (float): سود خالص تومانی (با کسر غبار)
        net_pnl_percent (float): درصد سود واقعی
        dust_value_tmn (float): ارزش تومانی غبار سوخت شده
    """
    # 1. کل پولی که از جیب می‌رود (سرمایه اولیه)
    total_cost_tmn = gross_buy_qty * buy_price
    
    # 2. محاسبه مقدار خالصی که پس از کسر کارمزد خرید وارد کیف پول می‌شود
    fee_qty = gross_buy_qty * (fee_in_pct / 100)
    net_wallet_qty = gross_buy_qty - fee_qty
    
    # 3. محاسبه مقدار قابل فروش (Truncate شده طبق اعشار صرافی)
    sellable_qty = wallex_client._floor_truncate(net_wallet_qty, precision)
    
    # 4. محاسبه غبار (مقداری که در کیف پول می‌ماند و قابل فروش نیست)
    dust_qty = net_wallet_qty - sellable_qty
    dust_value_tmn = dust_qty * buy_price # این پول عملاً سوخت شده است
    
    # 5. درآمد حاصل از فروش (با کسر کارمزد فروش)
    gross_revenue_tmn = sellable_qty * sell_price
    fee_value_out_tmn = gross_revenue_tmn * (fee_out_pct / 100)
    net_revenue_tmn = gross_revenue_tmn - fee_value_out_tmn
    
    # 6. سود نهایی واقعی
    # (درآمد نهایی - هزینه اولیه). چون هزینه اولیه شامل پول غبار هم بوده، 
    # اینجا به صورت خودکار ضرر غبار از سود کم شده است.
    net_pnl_tmn = net_revenue_tmn - total_cost_tmn
    
    if total_cost_tmn > 0:
        net_pnl_percent = (net_pnl_tmn / total_cost_tmn) * 100
    else:
        net_pnl_percent = 0
        
    return net_pnl_tmn, net_pnl_percent, dust_value_tmn


# ================================================================================================
#  SECTION 2: DATABASE OPERATIONS
# ================================================================================================

def get_open_position():
    """دریافت پوزیشن باز از دیتابیس"""
    try:
        conn = sqlite3.connect(DB_NAME, timeout=30)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM positions WHERE status = 'OPEN' LIMIT 1;")
        position = cursor.fetchone()
        conn.close()
        return dict(position) if position else None
    except sqlite3.Error as e:
        print(f"❌ [DB ERROR] get_open_position: {e}")
        return None


def record_entry_position(order_response, symbol):
    """
    ثبت خرید در دیتابیس.
    مجهز به لایه محافظتی برای جلوگیری از کرش در صورت خطای صرافی.
    """
    if order_response is None or not order_response.get('success'):
        # چاپ دلیل دقیق خطا برای دیباگ
        error_msg = order_response.get('message', 'No message') if order_response else 'Network Error'
        print(f"⚠️ [RECORD SKIP] Order failed or rejected for {symbol}: {error_msg}")
        return False

    result = order_response.get('result', {})
    fills = result.get('fills', [])
    
    if fills:
        # جمع‌بندی تراکنش‌های خرد
        total_qty_filled = sum(float(f['quantity']) for f in fills)
        total_cost = sum(float(f['sum']) for f in fills)
        total_fee = sum(float(f['fee']) for f in fills)
        
        # محاسبه مقدار خالص (Net Quantity)
        net_qty = total_qty_filled - total_fee
        
        avg_price = total_cost / total_qty_filled if total_qty_filled > 0 else 0.0

        print(f"📝 [DB RECORD] Symbol: {symbol}")
        print(f"   Gross Bought: {total_qty_filled:.6f} | Fee: {total_fee:.6f}")
        print(f"   👉 NET Sellable Qty: {net_qty:.6f}")

        try:
            conn = sqlite3.connect(DB_NAME, timeout=30)
            cursor = conn.cursor()
            
            params = (
                result.get('clientOrderId', f"unknown-{uuid.uuid4()}"), 
                symbol, 
                'OPEN',
                net_qty,        
                avg_price,
                int(time.time()), 
                total_cost,     
                total_fee
            )
            
            cursor.execute("""
                INSERT INTO positions 
                (client_order_id, symbol, status, quantity, entry_price, entry_time, total_cost_tmn, entry_fee) 
                VALUES (?, ?, ?, ?, ?, ?, ?, ?);
            """, params)
            
            conn.commit()
            conn.close()
            print("✅ Position successfully saved to database.")
            return True
            
        except sqlite3.Error as e:
            print(f"❌ [DB ERROR] record_entry_position: {e}")
            return False
    else:
        print(f"⚠️ [ORDER WARNING] Order placed but no fills returned immediately. Check Wallex.")
        return False


def update_position_to_closed(position_id, exit_price, pnl):
    """بستن پوزیشن در دیتابیس"""
    try:
        conn = sqlite3.connect(DB_NAME, timeout=30)
        cursor = conn.cursor()
        params = ('CLOSED', exit_price, int(time.time()), pnl, position_id)
        cursor.execute("UPDATE positions SET status=?, exit_price=?, exit_time=?, pnl_tmn=? WHERE id=?", params)
        conn.commit()
        conn.close()
        print(f"🏁 [DB] Position CLOSED. Final PnL: {pnl:,.0f} TMN")
    except sqlite3.Error as e:
        print(f"❌ [DB ERROR] update_position_to_closed: {e}")


def update_limit_order_id(position_id, limit_order_id):
    """بروزرسانی شناسه سفارش فروش"""
    try:
        conn = sqlite3.connect(DB_NAME, timeout=30)
        cursor = conn.cursor()
        cursor.execute("UPDATE positions SET limit_sell_order_id = ? WHERE id = ?;", (limit_order_id, position_id))
        conn.commit()
        conn.close()
    except sqlite3.Error as e:
        print(f"❌ [DB ERROR] update_limit_order_id: {e}")


# ================================================================================================
#  SECTION 3: CORE LOGIC & MAIN LOOP
# ================================================================================================

def run_scanner_cycle(shared_state, lock):
    """
    چرخه اصلی ربات:
    1. مدیریت پوزیشن باز (فروش).
    2. اسکن بازار (خرید هوشمند + ضد غبار).
    """
    
    ensure_database_exists()
    initialize_market_precisions()
    
    mode_msg = "LIVE TRADING" if IS_LIVE_TRADING else "SIMULATION"
    print(f"\n🚀 Bot Started in [{mode_msg}] MODE. Anti-Dust Logic: ACTIVE.")

    while True:
        try:
            # ----------------------------------------------------------------
            # PHASE 1: POSITION MANAGEMENT (مدیریت فروش)
            # ----------------------------------------------------------------
            open_position = get_open_position()
            
            if open_position:
                symbol = open_position['symbol']
                print(f"\n--- 🔄 Managing Open Position: {symbol} (ID: {open_position['id']}) ---")
                
                # A. اگر سفارش فروش هنوز گذاشته نشده است
                if not open_position.get('limit_sell_order_id'):
                    
                    net_qty = open_position['quantity']
                    entry_price = open_position['entry_price']
                    
                    if net_qty <= 0:
                        print("❌ Critical Error: Net Quantity is 0 or negative! Skipping cycle.")
                        sleep(10); continue

                    # محاسبه حجم قابل فروش طبق اعشار واقعی بارگذاری شده
                    precision = MARKET_PRECISIONS.get(symbol, MARKET_PRECISIONS["DEFAULT"])
                    sellable_qty = wallex_client._floor_truncate(net_qty, precision)
                    
                    # اگر کل دارایی تبدیل به غبار شده باشد (برای ارزهای خیلی ریز)
                    if sellable_qty <= 0:
                        print(f"❌ CRITICAL: Entire position is DUST ({net_qty:.8f}). Cannot Sell.")
                        # اینجا می‌توانید منطق بستن دستی یا هشدار خاص را اضافه کنید
                        sleep(60); continue

                    # === قیمت هدف دقیقاً طبق فرمول استراتژی خالص ===
                    target_sell_price = entry_price * (1 + (EXIT_TARGET_PROFIT_PERCENTAGE / 100))
                    
                    print(f"🎯 Pure Strategy Exit: Target Price = {target_sell_price:,.0f} TMN")
                    print(f"   Sellable Qty: {sellable_qty}")

                    if IS_LIVE_TRADING:
                        limit_client_id = f"arbbot-exit-{uuid.uuid4()}"
                        
                        # ارسال سفارش LIMIT SELL
                        res = wallex_client.place_order(
                            API_KEY, 
                            symbol=symbol, 
                            side="sell", 
                            order_type="limit", 
                            price=target_sell_price, 
                            quantity=sellable_qty, 
                            client_order_id=limit_client_id, 
                            precision=precision
                        )
                        
                        if res and res.get('success'):
                            order_id = res['result']['clientOrderId']
                            update_limit_order_id(open_position['id'], order_id)
                            print(f"✅ Limit Sell Order Placed. ID: {order_id}")
                        else:
                            print("❌ Failed to place Limit Sell Order. Will retry.")
                    else:
                        print(f"--- SIMULATION: Limit Sell Order placed at {target_sell_price:,.0f} ---")
                        update_limit_order_id(open_position['id'], "SIM_EXIT_ID_123")

                # B. بررسی وضعیت سفارش فروش
                else:
                    limit_order_id = open_position['limit_sell_order_id']
                    
                    if IS_LIVE_TRADING:
                        details = wallex_client.get_order_details(API_KEY, limit_order_id)
                        
                        if details and details.get('success'):
                            status = details['result']['status']
                            
                            if status == 'FILLED':
                                print(f"💰 Take-Profit Order FILLED! Closing position.")
                                fills = details['result'].get('fills', [])
                                if fills:
                                    total_sell_value = sum(float(f['sum']) for f in fills)
                                    pnl = total_sell_value - open_position['total_cost_tmn']
                                    exit_price = total_sell_value / open_position['quantity']
                                else:
                                    pnl = 0; exit_price = 0
                                
                                update_position_to_closed(open_position['id'], exit_price, pnl)
                                print("💤 Resting for POST_TRADE_DELAY...")
                                sleep(POST_TRADE_DELAY)
                                
                            elif status in ['CANCELED', 'REJECTED', 'EXPIRED']:
                                print(f"⚠️ Order {limit_order_id} was {status}. Removing ID to re-calculate.")
                                update_limit_order_id(open_position['id'], None)
                            else:
                                if VERBOSE_MODE:
                                    print(f"⏳ Waiting for Target... Current Status: {status}")
                        else:
                            print(f"⚠️ Warning: Could not fetch order details for {limit_order_id}")
                    else:
                        pass 

                sleep(MAIN_LOOP_DELAY)
                continue

            # ----------------------------------------------------------------
            # PHASE 2: MARKET SCANNING (اسکن بازار برای ورود)
            # ----------------------------------------------------------------
            print("\n--- 📡 Scanning Market (Gap Strategy + Anti-Dust Logic) ---")
            
            # 1. دریافت قیمت تتر (مرجع)
            usdt_symbol_full = f"{USDT_SYMBOL}{TOMAN_SYMBOL}"
            usdt_res = wallex_client.get_order_book(usdt_symbol_full)
            
            if not usdt_res or not usdt_res.get('result', {}).get('ask'): 
                sleep(SCAN_LOOP_DELAY); continue
            
            actual_usdt_ask = float(usdt_res['result']['ask'][0]['price'])
            trade_executed = False 

            # 2. اسکن لیست سفید
            for coin in WHITELIST:
                tmn_sym = f"{coin}{TOMAN_SYMBOL}"
                usdt_sym = f"{coin}{USDT_SYMBOL}"
                
                tmn_res = wallex_client.get_order_book(tmn_sym)
                usdt_res = wallex_client.get_order_book(usdt_sym)
                
                if not (tmn_res and usdt_res): continue
                
                tmn_ob = tmn_res.get('result', {})
                usdt_ob = usdt_res.get('result', {})
                
                if not (tmn_ob.get('ask') and usdt_ob.get('ask')): continue

                coin_tmn_ask = float(tmn_ob['ask'][0]['price'])
                coin_usdt_ask = float(usdt_ob['ask'][0]['price'])
                
                if coin_usdt_ask == 0: continue

                # محاسبه گپ خام (صرفاً جهت اطلاع)
                implied_usdt = coin_tmn_ask / coin_usdt_ask
                
                # --- NEW: محاسبه دقیق درصد گپ برای لاگ ---
                raw_gap_percent = ((implied_usdt - actual_usdt_ask) / actual_usdt_ask) * 100
                
                # --- Anti-Dust Pre-Check ---
                precision = MARKET_PRECISIONS.get(tmn_sym, 2)
                
                # 1. چقدر می‌خواهیم بخریم؟
                t_net_val = max(MIN_TRADE_VALUE_TMN, MIN_TRADE_SIZE_USDT * actual_usdt_ask)
                raw_qty = t_net_val / coin_tmn_ask
                smart_order_qty = calculate_smart_buy_quantity(raw_qty, ENTRY_FEE_PERCENT, precision)
                
                # 2. روی چه قیمتی قرار است بفروشیم؟ (تارگت استراتژی)
                target_sell_price = coin_tmn_ask * (1 + (EXIT_TARGET_PROFIT_PERCENTAGE / 100))
                
                # 3. شبیه‌سازی دقیق: آیا (سود فروش - غبار) مثبت است؟
                real_pnl_tmn, real_pnl_pct, dust_loss = simulate_realized_profit(
                    smart_order_qty, coin_tmn_ask, target_sell_price,
                    ENTRY_FEE_PERCENT, EXIT_FEE_PERCENT, precision
                )

                if VERBOSE_MODE and real_pnl_pct > 0.01:
                    print(f"  > {coin}: Projected PnL: {real_pnl_tmn:.0f} TMN ({real_pnl_pct:.2f}%) | Dust Cost: {dust_loss:.0f} TMN")

                # --- تصمیم‌گیری ورود ---
                # شرط ورود: درصد سود واقعی (بعد از کسر غبار) باید از حداقل مجاز بیشتر باشد
                # همچنین سود ریالی باید مثبت باشد (مثلاً بالای ۰)
                if real_pnl_pct >= MIN_NET_PROFIT_PERCENT and real_pnl_tmn > 0:
                    
                    print(f"💎 [SIGNAL] Valid BUY {coin}")
                    
                    # --- این خط جدید اضافه شده است ---
                    print(f"   📊 Raw Market Gap: {raw_gap_percent:.2f}%") 
                    # ---------------------------------
                    
                    print(f"   ✅ Real Net Profit (After Dust): {real_pnl_pct:.2f}% | {real_pnl_tmn:.0f} TMN")
                    print(f"   🗑️ Dust Cost Impact: -{dust_loss:.0f} TMN")
                    
                    telegram_sender.notify_arbitrage_opportunity(
                        coin, coin_tmn_ask, 0, 0, real_pnl_pct
                    )
                    
                    with lock:
                        shared_state["last_updated"] = datetime.now(timezone.utc).isoformat()
                        shared_state["opportunities"] = [{"asset_name": coin, "type": "BUY_CRYPTO", "net_profit": real_pnl_pct}]

                    if IS_LIVE_TRADING:
                        print(f"🧮 Smart Sizing: Ordering {smart_order_qty} (Target Net after fee)")
                        print(f"⚡ Executing LIMIT BUY for {coin} at {coin_tmn_ask}...")
                        
                        res = wallex_client.place_order(
                            API_KEY, symbol=tmn_sym, side="buy", order_type="limit", 
                            quantity=smart_order_qty, 
                            client_order_id=f"arb-{coin}-{uuid.uuid4()}", 
                            precision=precision, price=coin_tmn_ask
                        )
                        
                        if record_entry_position(res, tmn_sym):
                            trade_executed = True
                            break

                sleep(SCAN_LOOP_DELAY)

            if trade_executed:
                print("--- Trade Executed. Switching to Management Mode ---")
            else:
                print(f"--- Cycle finished. Waiting {MAIN_LOOP_DELAY}s ---")
                sleep(MAIN_LOOP_DELAY)

        except Exception as e:
            print(f"❌ [CRITICAL LOOP ERROR] {e}")
            sleep(10)
