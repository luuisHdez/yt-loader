import os
import time
import re
import cv2

import pytesseract
from datetime import datetime
from selenium.webdriver.common.by import By
from app.services.db_service import get_connection, get_links_sin_fecha, actualizar_fecha_publicado
from app.selenium_utils import (
    get_driver, load_cookies, manual_login,
    IG_COOKIES_PATH, FB_COOKIES_PATH,
    IG_LOGIN_URL, FB_LOGIN_URL
)

# Regex para fechas tipo "2 de mayo" o "2 de mayo de 2023"
FECHA_REGEX = re.compile(
    r"(\d{1,2})\s+de\s+(enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)(?:\s+de\s+(\d{4}))?",
    re.IGNORECASE
)
MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
    "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
    "septiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12
}

def actualizar_fechas_publicacion_logic(profile: str):
    # Obtener el origen desde la tabla profiles
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT origen FROM profiles WHERE profile = %s AND activo = TRUE", (profile,))
        result = cursor.fetchone()
        if not result:
            return {"message": f"Perfil '{profile}' no encontrado o inactivo"}
        origen = result[0]
    finally:
        cursor.close()
        conn.close()

    # Obtener los links pendientes por ese perfil
    links = get_links_sin_fecha(profile)
    if not links:
        return {"message": f"No hay enlaces pendientes para {profile}."}

    # Lógica según origen
    if origen == "instagram":
        return procesar_instagram_links(links)
    elif origen == "facebook":
        return procesar_facebook_links(links)
    else:
        return {"message": "Origen no válido"}

def procesar_instagram_links(links):
    driver = get_driver()
    driver.get(IG_LOGIN_URL)
    time.sleep(3)

    if os.path.exists(IG_COOKIES_PATH):
        load_cookies(driver, IG_COOKIES_PATH)
        driver.get(IG_LOGIN_URL)
        time.sleep(3)
        if "login" in driver.current_url:
            os.remove(IG_COOKIES_PATH)
            manual_login(driver, IG_COOKIES_PATH)
            time.sleep(3)
    else:
        manual_login(driver, IG_COOKIES_PATH)
        time.sleep(3)

    for url in links:
        print(f"\n🔗 Abriendo: {url}")
        driver.get(url)
        time.sleep(4)
        try:
            t = driver.find_element(By.TAG_NAME, "time")
            fecha = t.get_attribute("datetime")
            print("📅 IG fecha:", fecha)
            actualizar_fecha_publicado(url, fecha)
        except:
            print("❌ No se encontró <time> en Instagram")

    driver.quit()
    return {"message": "Fechas actualizadas en Instagram"}

from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta


def procesar_facebook_links(links):
    driver = get_driver()
    driver.set_window_size(1280, 600)
    driver.get(FB_LOGIN_URL)
    time.sleep(3)

    if os.path.exists(FB_COOKIES_PATH):
        load_cookies(driver, FB_COOKIES_PATH)
        driver.get(FB_LOGIN_URL)
        time.sleep(3)
        if "login" in driver.current_url:
            os.remove(FB_COOKIES_PATH)
            manual_login(driver, FB_COOKIES_PATH)
            time.sleep(3)
    else:
        manual_login(driver, FB_COOKIES_PATH)
        time.sleep(3)

    for url in links:
        print(f"\n🔗 Abriendo: {url}")
        driver.get(url)
        time.sleep(6)

        if "reel" in url:
            fecha = datetime.utcnow().isoformat()
            print("📅 FB Reel → asignando fecha actual:", fecha)
            actualizar_fecha_publicado(url, fecha)
            continue

        try:
            # Captura y OCR
            screenshot_path = "screenshot_fb.png"
            driver.save_screenshot(screenshot_path)

            img = cv2.imread(screenshot_path)
            h, w, _ = img.shape
            x1, y1 = int(w * 0.60), int(h * 0.33)
            x2, y2 = int(w * 0.85), int(h * 0.38)
            recorte = img[y1:y2, x1:x2]

            # # Guardar el recorte como archivo (opcional, comentado)
            # recorte_path = "recorte_ocr.png"
            # cv2.imwrite(recorte_path, recorte)
            # print(f"🖼️ Recorte guardado en: {recorte_path}")

            # # Mostrar recorte (comentado)
            # try:
            #     cv2.imshow("Recorte OCR", recorte)
            #     cv2.waitKey(0)
            #     cv2.destroyAllWindows()
            # except Exception as e:
            #     print(f"⚠️ No se pudo mostrar el recorte: {e}")

            gray = cv2.cvtColor(recorte, cv2.COLOR_BGR2GRAY)
            _, thresh = cv2.threshold(gray, 170, 255, cv2.THRESH_BINARY)
            config = r'--psm 6'
            text = pytesseract.image_to_string(thresh, config=config)

            print("\n🧾 Texto OCR detectado (mejorado):\n")
            print(text.strip())

            match = FECHA_REGEX.search(text)
            if match:
                dia, mes_texto, anio = match.groups()
                mes = MONTHS.get(mes_texto.lower())
                anio = int(anio) if anio else datetime.now().year
                fecha = datetime(anio, mes, int(dia))
                print(f"\n📅 Fecha extraída: {match.group(0)}")
                print("🕒 Fecha formateada:", fecha.isoformat())
                actualizar_fecha_publicado(url, fecha.isoformat())
                continue

            # Si no hay fecha absoluta, intentamos relativa
            text_lower = text.lower()
            if "ayer" in text_lower:
                fecha = datetime.utcnow() - timedelta(days=1)
                print("\n📅 Fecha relativa detectada: ayer")
                print("🕒 Fecha calculada:", fecha.isoformat())
                actualizar_fecha_publicado(url, fecha.isoformat())
                continue

            rel_match = re.search(r"(\d{1,2})\s*(h|min|día|días|sem|mes|meses|año|años)", text_lower)
            if rel_match:
                valor, unidad = rel_match.groups()
                valor = int(valor)
                if "min" in unidad:
                    delta = timedelta(minutes=valor)
                elif "h" in unidad:
                    delta = timedelta(hours=valor)
                elif "día" in unidad:
                    delta = timedelta(days=valor)
                elif "sem" in unidad:
                    delta = timedelta(weeks=valor)
                elif "mes" in unidad:
                    delta = relativedelta(months=valor)
                elif "año" in unidad:
                    delta = relativedelta(years=valor)
                else:
                    delta = timedelta(0)

                fecha = datetime.utcnow() - delta
                print(f"\n⏰ Fecha relativa detectada: {rel_match.group(0)}")
                print("🕒 Fecha calculada:", fecha.isoformat())
                actualizar_fecha_publicado(url, fecha.isoformat())
            else:
                raise ValueError("No se detectó ninguna fecha absoluta ni relativa.")
        
        except Exception as e:
            print(f"⚠️ Error procesando {url}, se usará fecha actual. Detalle: {e}")
            fecha = datetime.utcnow().isoformat()
            actualizar_fecha_publicado(url, fecha)

    driver.quit()
    return {"message": "Fechas actualizadas en Facebook"}


