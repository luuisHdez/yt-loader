import time
import os
from selenium.webdriver.common.by import By
from app.selenium_utils import (
    get_driver,
    load_cookies,
    manual_login,
    IG_COOKIES_PATH,
    IG_LOGIN_URL
)

def extract_ig_videos(profile_url):
    driver = get_driver()
    driver.get("https://www.instagram.com/")
    time.sleep(3)

    cookies_loaded = False

    if os.path.exists(IG_COOKIES_PATH):
        load_cookies(driver, IG_COOKIES_PATH)
        cookies_loaded = True
        driver.get(profile_url)
        time.sleep(5)

        # Detectar modal visual de login
        modals = driver.find_elements(By.CSS_SELECTOR, '[role="dialog"]')
        if modals:
            print("⚠️ Modal de login detectado. Eliminando cookies.")
            os.remove(IG_COOKIES_PATH)
            cookies_loaded = False

    if not cookies_loaded:
        driver.get(IG_LOGIN_URL)
        manual_login(driver, IG_COOKIES_PATH)
        driver.get(profile_url)
        time.sleep(5)

    if "login" in driver.current_url:
        print("❌ Aún estás en login. El sistema esperará confirmación manual.")
        input("🔁 Presiona ENTER si ya logueaste y ves el perfil, o CTRL+C para abortar.")
        driver.get(profile_url)
        time.sleep(5)

    print("📄 Comenzando extracción de videos...")
    video_urls = set()
    last_video_count = 0
    retries = 0
    max_retries = 4

    for i in range(8):
        print(f"🔽 Scroll #{i + 1}")
        links = driver.find_elements(By.TAG_NAME, "a")
        for link in links:
            href = link.get_attribute("href")
            if href and ("/reel/" in href or "/tv/" in href or "/p/" in href):
                video_urls.add(href.split("?")[0])
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(5)

        if len(video_urls) > last_video_count:
            last_video_count = len(video_urls)
            retries = 0
        else:
            retries += 1
            print(f"⏳ Sin nuevos videos. Intento {retries}/{max_retries}")
            if retries >= max_retries:
                print("⏹️ No se detectó contenido nuevo tras múltiples intentos.")
                break

    print(f"✅ Videos encontrados: {len(video_urls)}")
    driver.quit()
    return list(video_urls)
