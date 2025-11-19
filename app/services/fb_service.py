import os
import json
import time
import requests
from fastapi import HTTPException
from playwright.async_api import async_playwright
from app.selenium_utils import get_driver, load_cookies, manual_login, IG_COOKIES_PATH, FB_COOKIES_PATH, IG_LOGIN_URL, FB_LOGIN_URL


async def procesar_descarga_social_video(url: str):
    if "instagram.com" in url:
        return await procesar_descarga_instagram_video(url)
    elif "facebook.com" in url:
        return await procesar_descarga_facebook_video(url)
    else:
        raise HTTPException(status_code=400, detail="URL no válida: debe ser de Instagram o Facebook.")

import html
async def procesar_descarga_instagram_video(url: str):
    print(f"\n🔗 Descargando desde INSTAGRAM: {url}")

    driver = get_driver()
    driver.set_window_size(1280, 600)
    driver.get(IG_LOGIN_URL)
    time.sleep(3)

    if os.path.exists(IG_COOKIES_PATH):
        load_cookies(driver, IG_COOKIES_PATH)
        driver.get(IG_LOGIN_URL)
        time.sleep(3)
        if "login" in driver.current_url:
            print("🔒 Cookies inválidas. Redirigiendo a login manual...")
            os.remove(IG_COOKIES_PATH)
            manual_login(driver, IG_COOKIES_PATH)
            time.sleep(3)
        else:
            print("✅ Cookies válidas detectadas.")
    else:
        print("🔓 No hay cookies. Redirigiendo a login manual...")
        manual_login(driver, IG_COOKIES_PATH)
        time.sleep(3)

    driver.quit()

    filename = f"video_instagram_{int(time.time())}.mp4"
    carpeta_destino = "videos"
    os.makedirs(carpeta_destino, exist_ok=True)
    output_path = os.path.join(carpeta_destino, filename)

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 15_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.2 Mobile/15E148 Safari/604.1"
            )

            if os.path.exists(IG_COOKIES_PATH):
                print(f"🍪 Cargando cookies desde {IG_COOKIES_PATH}...")
                with open(IG_COOKIES_PATH, "r") as f:
                    cookies = json.load(f)
                    await context.add_cookies([
                        {
                            "name": c["name"],
                            "value": c["value"],
                            "domain": ".instagram.com",
                            "path": c.get("path", "/"),
                            "expires": c.get("expiry", -1),
                            "httpOnly": c.get("httpOnly", False),
                            "secure": c.get("secure", False),
                            "sameSite": "Lax"
                        } for c in cookies
                    ])

            page = await context.new_page()
            video_url = None

            async def handle_request(request):
                nonlocal video_url
                if ".mp4" in request.url and not video_url:
                    video_url = request.url
                    print(f"🌟 [Método 1: request] URL: {video_url}")

            page.on("request", handle_request)

            print("🌐 Navegando al post de Instagram...")
            await page.goto(url, timeout=60000)
            await page.mouse.wheel(0, 1500)
            await page.wait_for_timeout(8000)

            if not video_url:
                raise Exception("❌ No se encontró un enlace de video válido en Instagram.")

            print(f"✅ Video detectado por método: request")
            print(f"⬇️ Descargando desde: {video_url}")

            response = requests.get(video_url, stream=True)
            if response.status_code == 200:
                with open(output_path, "wb") as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        f.write(chunk)
                print(f"✅ Video guardado en: {output_path}")
            else:
                raise Exception(f"Descarga fallida. HTTP {response.status_code}")

            await browser.close()
            return {"message": "Video IG descargado correctamente", "file": filename}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error IG: {str(e)}")


import re


async def procesar_descarga_facebook_video(url: str):
    print(f"\n🔗 Descargando desde FACEBOOK: {url}")

    # --- Login y validación de cookies ---
    driver = get_driver()
    driver.set_window_size(1280, 600)
    driver.get(FB_LOGIN_URL)
    time.sleep(3)

    cookies_validas = False
    if os.path.exists(FB_COOKIES_PATH):
        load_cookies(driver, FB_COOKIES_PATH)
        driver.get(FB_LOGIN_URL)
        time.sleep(3)
        if "login" not in driver.current_url:
            print("✅ Cookies válidas detectadas.")
            cookies_validas = True
        else:
            print("🔒 Cookies inválidas o vencidas. Redirigiendo a login manual...")
    else:
        print("🔓 Redirigiendo al login manual...")

    if not cookies_validas:
        manual_login(driver, FB_COOKIES_PATH)
        input("⏳ Inicia sesión manualmente y presiona ENTER cuando hayas terminado...")
        driver.get(FB_LOGIN_URL)
        time.sleep(3)
        if "login" in driver.current_url:
            driver.quit()
            raise HTTPException(status_code=401, detail="❌ Aún estás en la pantalla de login. Login fallido.")
        print("✅ Login exitoso. Continuando...")

    driver.quit()

    # --- Preparar ruta de descarga ---
    video_id = url.rstrip("/").split("/")[-1]
    filename = f"{video_id}.mp4"
    carpeta_destino = "videos"
    os.makedirs(carpeta_destino, exist_ok=True)
    output_path = os.path.join(carpeta_destino, filename)

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 15_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.2 Mobile/15E148 Safari/604.1"
            )

            if os.path.exists(FB_COOKIES_PATH):
                with open(FB_COOKIES_PATH, "r") as f:
                    cookies = json.load(f)
                    await context.add_cookies([
                        {
                            "name": c["name"],
                            "value": c["value"],
                            "domain": ".facebook.com",
                            "path": c.get("path", "/"),
                            "expires": c.get("expiry", -1),
                            "httpOnly": c.get("httpOnly", False),
                            "secure": c.get("secure", False),
                            "sameSite": "Lax"
                        } for c in cookies
                    ])

            page = await context.new_page()
            print("🌐 Navegando a la página del video...")
            await page.goto(url, timeout=60000)
            await page.mouse.wheel(0, 3000)
            await page.wait_for_timeout(8000)

            print("🔍 Extrayendo contenido HTML...")
            html_content = await page.content()
            await browser.close()

            # --- Múltiples estrategias ---
            video_url = None
            metodo_usado = None

            # 1. HD directo
            hd_match = re.search(r'"hd_src_no_ratelimit":"(https:[^"]+\.mp4[^"]*)"', html_content)
            if hd_match:
                video_url = html.unescape(hd_match.group(1))
                metodo_usado = "hd_src"
                print(f"🎥 HD directo encontrado: {video_url}")

            # 2. SD directo
            if not video_url:
                sd_match = re.search(r'"sd_src_no_ratelimit":"(https:[^"]+\.mp4[^"]*)"', html_content)
                if sd_match:
                    video_url = html.unescape(sd_match.group(1))
                    metodo_usado = "sd_src"
                    print(f"📼 SD directo encontrado: {video_url}")

            # 3. DASH (.mpd) manifest
            if not video_url:
                mpd_match = re.search(r'(https:[^"]+\.mpd[^"]*)', html_content)
                if mpd_match:
                    video_url = mpd_match.group(1)
                    metodo_usado = "mpd_manifest"
                    print(f"🎬 DASH manifest encontrado (no descargado aún): {video_url}")

            # 4. Fallback: regex genérico
            if not video_url:
                matches = re.findall(r'https[^"]+\.mp4[^"]*', html_content)
                if matches:
                    video_url = html.unescape(matches[0])
                    metodo_usado = "regex_fallback"
                    print(f"🌟 Fallback por regex: {video_url}")
                else:
                    raise Exception("❌ No se encontró ninguna fuente de video reproducible.")

            # Comentar la descarga real para evitar sobreescritura si es .mpd
            if metodo_usado == "mpd_manifest":
                print("⚠️ Este video requiere descarga por segmentos (.mpd). Implementación pendiente.")
            else:
                print(f"⬇️ Iniciando descarga ({metodo_usado})...")
                response = requests.get(video_url, stream=True)
                if response.status_code == 200:
                    with open(output_path, "wb") as f:
                        for chunk in response.iter_content(chunk_size=8192):
                            f.write(chunk)
                    print(f"✅ Video guardado en: {output_path}")
                else:
                    raise Exception(f"Descarga fallida. HTTP {response.status_code}")

            return {
                "message": f"Video procesado con método: {metodo_usado}",
                "url_utilizada": video_url,
                "file": filename
            }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error FB: {str(e)}")
