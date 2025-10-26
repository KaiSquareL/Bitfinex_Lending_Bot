import requests
import json
import time
import hmac
import hashlib
import config


BASE_URL = "https://api.bitfinex.com"

def _sign_payload(api_path, body):
    """
    (與之前相同) 產生 Bitfinex API v2 所需的認證簽章
    """
    nonce = str(int(time.time() * 1000))
    body_json_string = json.dumps(body) if body else ""
    
    sig_payload = f"/api{api_path}{nonce}{body_json_string}"

    # 使用 config 檔案中的金鑰
    signature = hmac.new(
        config.API_SECRET.encode('utf-8'), # <--- 2. 修改
        sig_payload.encode('utf-8'),
        hashlib.sha384
    ).hexdigest()

    headers = {
        'bfx-nonce': nonce,
        'bfx-apikey': config.API_KEY,      # <--- 2. 修改
        'bfx-signature': signature,
        'Content-Type': 'application/json'
    }
    
    return headers, body_json_string

def get_available_funding_balance(currency: str) -> float:
    """
    取得指定幣種在「融資錢包」中的「可用」餘額。
    """
    api_path = "/v2/auth/r/wallets"
    body = {}
    
    print(f"正在取得 {currency} 錢包餘額...")
    try:
        headers, body_payload = _sign_payload(api_path, body)
        url = f"{BASE_URL}{api_path}"
        
        r = requests.post(url, headers=headers, data=body_payload, timeout=10)
        
        if r.status_code == 200:
            wallets = r.json()
            for wallet in wallets:
                w_type, w_currency, w_balance, _, w_available, *rest = wallet
                
                if w_type == "funding" and w_currency == currency:
                    print(f"  -> 找到融資錢包: {w_currency}, 總餘額: {w_balance}, **可用: {w_available}**")
                    return float(w_available) 
            
            print(f"  -> 錯誤：在錢包中未找到 {currency} 的 'funding' 錢包。")
            return 0.0
        else:
            print(f"API 請求失敗: {r.status_code} - {r.text}")
            return 0.0

    except Exception as e:
        print(f"取得餘額時發生錯誤: {e}")
        return 0.0

def submit_funding_offer(currency: str, amount: float, period: int) -> bool:
    """
    送出一筆新的放貸訂單 (FRR + 自動續借)
    """
    api_path = "/v2/auth/w/funding/offer/submit"
    amount_str = str(amount)

    rate_to_use = config.STRATEGY_RATE
    flags_to_use = config.STRATEGY_FLAGS
    
    body = {
        "type": "LIMIT",
        "symbol": f"f{currency}",
        "amount": amount_str,
        "rate": rate_to_use,            # FRR
        "period": period,
        "flags": flags_to_use              # AUTO-RENEW
    }

    # 建立一個動態的描述，用於 log
    rate_desc = "FRR" if rate_to_use == "0.0" else f"固定利率 {rate_to_use}"
    flags_desc = "+ 自動續借" if flags_to_use == 512 else "(單次)"
    
    print(f"正在送出 {amount_str} {currency} 的 {period} 天放貸訂單 (FRR + 自動續借)...")
    
    try:
        headers, body_payload = _sign_payload(api_path, body)
        url = f"{BASE_URL}{api_path}"
        
        r = requests.post(url, headers=headers, data=body_payload, timeout=10)
        
        if r.status_code == 200:
            response = r.json()
            if response[6] == "SUCCESS":
                print("  -> 訂單成功送出！")
                return True
            else:
                print(f"  -> 訂單送出失敗: {response[7]}")
                return False
        else:
            print(f"API 請求失敗: {r.status_code} - {r.text}")
            return False
            
    except Exception as e:
        print(f"送出訂單時發生錯誤: {e}")
        return False

# --- 執行程式 ---
if __name__ == "__main__":
    # 檢查 config.py 中的金鑰是否已填寫
    if config.API_KEY == "YOUR_API_KEY" or config.API_SECRET == "YOUR_API_SECRET": # <--- 3. 修改
        print("錯誤：請先在 config.py 檔案中填入你的 API_KEY 和 API_SECRET！")
    else:
        print(f"--- Bitfinex 自動放貸機器人 (v1.0 FRR) ---")
        
        # 1. 從 config 讀取設定
        currency_to_lend = config.LEND_CURRENCY
        min_amount = config.MIN_LENDING_AMOUNT
        period_days = config.LENDING_PERIOD
        
        print(f"設定: 幣種={currency_to_lend}, 最低={min_amount}, 天數={period_days}")

        # 2. 取得可用餘額
        available_balance = get_available_funding_balance(currency_to_lend)
        
        # 3. 檢查餘額是否足夠
        if available_balance >= min_amount:
            print(f"可用餘額 {available_balance} {currency_to_lend} >= 最低金額 {min_amount}")
            
            # 4. 送出訂單
            success = submit_funding_offer(currency_to_lend, available_balance, period_days)
            
            if success:
                print(f"成功將 {available_balance} {currency_to_lend} 送出放貸。")
            else:
                print("本次執行送出訂單失敗。")
                
        else:
            print(f"可用餘額 {available_balance} {currency_to_lend} < 最低金額 {min_amount}，本次不執行任何操作。")
            
        print("--- 執行完畢 ---")