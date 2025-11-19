import os
import re
import json
import time
import html
import requests
from playwright.sync_api import sync_playwright
from fastapi import HTTPException
from playwright.async_api import async_playwright
from app.services.db_service import get_connection, obtener_video_pendiente_mas_antiguo, actualizar_estado_video, obtener_id_por_filename
from app.selenium_utils import get_driver, load_cookies, manual_login, IG_COOKIES_PATH, FB_COOKIES_PATH, IG_LOGIN_URL, FB_LOGIN_URL


async def download_video_logic(profile: str):
    # Obtener origen desde profiles
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT id, origen FROM profiles WHERE profile = %s AND activo = TRUE", (profile,))
        result = cursor.fetchone()
        if not result:
            raise HTTPException(status_code=404, detail="Perfil no encontrado o inactivo")
        profile_id, origen = result
    finally:
        cursor.close()
        conn.close()

    # Obtener el video más antiguo pendiente para ese perfil
    video = obtener_video_pendiente_mas_antiguo(profile_id)
    if not video:
        raise HTTPException(status_code=404, detail=f"No hay videos pendientes para {profile} con fecha asignada.")

    id_video, url, _ = video
    print(f"\n📥 Descargando desde {origen.upper()}: {url}")

    video_id_reel = url.rstrip("/").split("/")[-1]
    filename = f"{video_id_reel}.mp4"
    carpeta_destino = "videos"
    os.makedirs(carpeta_destino, exist_ok=True)
    output_path = os.path.join(carpeta_destino, filename)

    await ensure_cookies_valid(origen)

    try:
        if origen == "instagram":
            await descargar_video_instagram(url, output_path)
        elif origen == "facebook":
            await descargar_video_facebook(url, output_path)
        else:
            raise HTTPException(status_code=400, detail="Origen no válido (debe ser 'facebook' o 'instagram').")

        actualizar_estado_video(id_video, 1)
        return {"message": f"Video {origen.upper()} descargado correctamente", "file": filename}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error {origen.upper()}: {str(e)}")


async def ensure_cookies_valid(origen: str):
    login_url = FB_LOGIN_URL if origen == "facebook" else IG_LOGIN_URL
    cookies_path = FB_COOKIES_PATH if origen == "facebook" else IG_COOKIES_PATH
    homepage_url = "https://www.facebook.com" if origen == "facebook" else "https://www.instagram.com"

    cookies_validas = False

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 800}
        )
        page = await context.new_page()

        try:
            # Cargar cookies si existen
            if os.path.exists(cookies_path):
                print("🔍 Verificando cookies existentes...")

                with open(cookies_path, "r") as f:
                    cookies = json.load(f)
                    # Filtrar cookies que tienen todos los campos necesarios
                    cookies = [
                        c for c in cookies
                        if "name" in c and "value" in c and "domain" in c and c.get("expires") != -1
                    ]
                    print(f"🧪 Cookies válidas para carga: {len(cookies)}")

                    await context.add_cookies(cookies)

                await page.goto(homepage_url)
                await page.wait_for_timeout(4000)
                current_url = page.url
                cookies_actuales = await context.cookies()

                # Verificar cookie clave según origen
                if origen == "instagram":
                    has_session = any(c["name"] == "sessionid" for c in cookies_actuales)
                else:  # facebook
                    has_session = any(c["name"] == "c_user" for c in cookies_actuales)

                if has_session and "login" not in current_url and "checkpoint" not in current_url:
                    print("✅ Cookies válidas detectadas.")
                    cookies_validas = True
                else:
                    print("🔒 Cookies inválidas. Eliminando archivo de cookies.")
                    os.remove(cookies_path)

            # Login manual si las cookies no son válidas
            if not cookies_validas:
                print("🔐 Requiere login manual...")
                await page.goto(login_url)
                print("⏳ Inicia sesión manualmente en la ventana abierta...")
                input("Presiona ENTER cuando hayas terminado el login...")

                await page.goto(homepage_url)
                await page.wait_for_timeout(3000)
                current_url = page.url
                cookies = await context.cookies()
                for c in cookies:
                    if not c.get("domain", "").endswith("facebook.com"):
                        print(f"⚠️ Cookie ignorada: {c['name']} - dominio inesperado: {c['domain']}")

                if origen == "instagram":
                    has_session = any(c["name"] == "sessionid" for c in cookies)
                else:
                    has_session = any(c["name"] in ["c_user", "xs", "sb"] for c in cookies)

                if not has_session or "login" in current_url or "checkpoint" in current_url:
                    raise HTTPException(status_code=401, detail=f"❌ Login fallido para {origen}.")

                print("✅ Login exitoso. Guardando cookies...")
                with open(cookies_path, "w") as f:
                    json.dump(cookies, f, indent=2)

        finally:
            await browser.close()

async def descargar_video_instagram(url: str, output_path: str):
    print(f"🌐 Procesando Instagram: {url}")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 15_2 like Mac OS X) "
                       "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.2 Mobile/15E148 Safari/604.1"
        )

        if os.path.exists(IG_COOKIES_PATH):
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
                print(f"🌟 [Instagram Request] Capturada: {video_url}")

        page.on("request", handle_request)
        await page.goto(url, timeout=60000)
        await page.mouse.wheel(0, 1500)
        await page.wait_for_timeout(8000)
        try:
            video_element = await page.query_selector("video")
            if video_element:
                box = await video_element.bounding_box()
                if box:
                    x = box["x"] + box["width"] / 2
                    y = box["y"] + box["height"] / 2
                    await page.mouse.move(x, y)
                    await page.mouse.click(x, y)
                    print("🖱️ Simulación de interacción sobre el video realizada.")
        except Exception as e:
            print(f"⚠️ No se pudo simular la interacción completa: {str(e)}")

        if not video_url:
            await browser.close()  # asegúrate de cerrar primero el navegador

            import re
            match = re.search(r"/(reel|p)/([A-Za-z0-9_-]{5,})/?", url)
            if not match:
                raise ValueError("❌ No se pudo extraer el ID del video desde la URL.")
            id = match.group(2)
            id_video, _ = obtener_id_por_filename(id)
            actualizar_estado_video(id_video=id_video, estado_num=4)  # esta es síncrona, se puede llamar aquí
            raise Exception("❌ No se encontró video .mp4 en Instagram.")

        await browser.close()
        descargar_video(video_url, output_path)



async def descargar_video_facebook(url: str, output_path: str):
    print(f"🌐 Procesando Facebook: {url}")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 15_2 like Mac OS X) "
                       "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.2 Mobile/15E148 Safari/604.1"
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
        await page.goto(url, timeout=60000, wait_until="domcontentloaded")

        await page.mouse.wheel(0, 3000)
        await page.wait_for_timeout(8000)

        html_content = await page.content()
        await browser.close()

        hd_match = re.search(r'"hd_src_no_ratelimit":"(https:[^"]+\.mp4[^"]*)"', html_content)
        sd_match = re.search(r'"sd_src_no_ratelimit":"(https:[^"]+\.mp4[^"]*)"', html_content)

        video_url = None
        if hd_match:
            video_url = html.unescape(hd_match.group(1))
            print("🎥 Video HD encontrado.")
        elif sd_match:
            video_url = html.unescape(sd_match.group(1))
            print("📼 Solo SD disponible.")
        else:
            matches = re.findall(r'https[^"]+\.mp4[^"]*', html_content)
            if matches:
                video_url = html.unescape(matches[0])
                print(f"🌟 [Fallback] Video capturado: {video_url}")
            else:
                raise Exception("❌ No se encontró enlace de video en Facebook.")

        descargar_video(video_url, output_path)


def descargar_video(video_url: str, output_path: str):
    print(f"⬇️ Descargando desde: {video_url}")
    response = requests.get(video_url, stream=True)
    if response.status_code == 200:
        with open(output_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
        print(f"✅ Video guardado en: {output_path}")
    else:
        raise Exception(f"Descarga fallida. HTTP {response.status_code}")
