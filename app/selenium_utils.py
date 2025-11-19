import os
import json
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

# Rutas específicas para cada origen
IG_COOKIES_PATH = "instagram_cookies.json"
FB_COOKIES_PATH = "facebook_cookies.json"

IG_LOGIN_URL = "https://www.instagram.com/?flo=true"
FB_LOGIN_URL = "https://www.facebook.com/login"

def get_driver():
    options = Options()
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-notifications")
    options.add_argument('--disable-blink-features=AutomationControlled')
    return webdriver.Chrome(options=options)

def load_cookies(driver, path):
    print(f"🍪 Cargando cookies desde {path}...")
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, "r") as f:
            cookies = json.load(f)
            for cookie in cookies:
                driver.add_cookie(cookie)
        print("✅ Cookies cargadas.")
    else:
        print(f"⚠️ No hay cookies guardadas en {path}")

def manual_login(driver, path):
    print("🔓 Redirigiendo al login manual...")
    input("⏳ Inicia sesión manualmente y presiona ENTER cuando hayas terminado...")
    if "login" not in driver.current_url:
        with open(path, "w") as f:
            json.dump(driver.get_cookies(), f)
        print(f"✅ Cookies guardadas en {path}")
    else:
        print("❌ Aún estás en la pantalla de login.")
