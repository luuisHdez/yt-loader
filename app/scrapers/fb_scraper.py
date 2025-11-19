import time
import os
from selenium.webdriver.common.by import By
from app.selenium_utils import (
    get_driver,
    load_cookies,
    manual_login,
    FB_COOKIES_PATH,
    FB_LOGIN_URL
)

def extract_fb_videos(profile_url):
    driver = get_driver()
    driver.get("https://www.facebook.com/")
    time.sleep(3)

    cookies_loaded = False
    if os.path.exists(FB_COOKIES_PATH):
        load_cookies(driver, FB_COOKIES_PATH)
        driver.get(profile_url)
        time.sleep(5)
        if "login" in driver.current_url:
            print("⚠️ Cookies de Facebook inválidas. Eliminando archivo.")
            os.remove(FB_COOKIES_PATH)
        else:
            cookies_loaded = True

    if not cookies_loaded:
        driver.get(FB_LOGIN_URL)
        manual_login(driver, FB_COOKIES_PATH)
        driver.get(profile_url)
        time.sleep(5)

    print(f"📄 Comenzando extracción de videos desde: {profile_url}")
    video_urls = set()
    previous_height = 0

    # Detectar tipo de contenido según URL
    is_reel_tab = "reels_tab" in profile_url
    is_videos_tab = "sk=videos" in profile_url

    for i in range(8):
        print(f"🔽 Scroll #{i + 1}")
        links = driver.find_elements(By.TAG_NAME, "a")
        for link in links:
            href = link.get_attribute("href")
            if not href:
                continue
            # Filtrar por tipo
            if is_reel_tab and "/reel/" in href:
                video_urls.add(href.split("?")[0])
            elif is_videos_tab and "/videos/" in href:
                video_urls.add(href.split("?")[0])
            elif not is_reel_tab and not is_videos_tab:
                # Si no se especifica tab, recolectar ambos
                if "/reel/" in href or "/videos/" in href:
                    video_urls.add(href.split("?")[0])

        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(4)
        new_height = driver.execute_script("return document.body.scrollHeight")
        if new_height == previous_height:
            print("⏹️ Fin del scroll.")
            break
        previous_height = new_height

    print(f"✅ Videos encontrados: {len(video_urls)}")
    driver.quit()
    return list(video_urls)
