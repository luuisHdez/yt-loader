from fastapi import HTTPException
from app.services.db_service import get_connection  # ✅ Asegúrate que esto apunta a donde definiste get_connection()
from app.services.db_service import save_links
from app.scrapers.ig_scraper import extract_ig_videos
from app.scrapers.fb_scraper import extract_fb_videos

def fetch_and_process_profile_logic(profile: str):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        # Obtener url, origen e ID del perfil
        cursor.execute("""
            SELECT id, url, origen
            FROM profiles
            WHERE profile = %s AND activo = TRUE
            LIMIT 1
        """, (profile,))
        result = cursor.fetchone()

        if not result:
            raise HTTPException(status_code=404, detail="Perfil no encontrado o inactivo")

        profile_id, url_base, origen = result
        all_video_urls = []

        if origen == "facebook":
            if "profile.php?id=" in url_base:
                from urllib.parse import urlparse, parse_qs

                try:
                    parsed = urlparse(url_base)
                    query = parse_qs(parsed.query)
                    fb_id = query.get("id", [None])[0]
                    if not fb_id:
                        raise ValueError("ID de perfil no válido.")
                except Exception as e:
                    raise HTTPException(status_code=400, detail=f"Error al parsear URL: {str(e)}")

                # Intentar extraer reels
                try:
                    reels_url = f"https://www.facebook.com/profile.php?id={fb_id}&sk=reels_tab"
                    print(f"🔎 Extrayendo reels de: {reels_url}")
                    reels = extract_fb_videos(reels_url)
                    all_video_urls.extend(reels)
                except Exception as e:
                    print(f"⚠️ Error al extraer reels: {str(e)}")

                # Intentar extraer videos
                try:
                    videos_url = f"https://www.facebook.com/profile.php?id={fb_id}&sk=videos"
                    print(f"🔎 Extrayendo videos de: {videos_url}")
                    videos = extract_fb_videos(videos_url)
                    all_video_urls.extend(videos)
                except Exception as e:
                    print(f"⚠️ Error al extraer videos: {str(e)}")

            else:
                try:
                    print(f"🔎 Extrayendo videos de: {url_base}")
                    all_video_urls = extract_fb_videos(url_base)
                except Exception as e:
                    raise HTTPException(status_code=500, detail=f"Error al extraer videos de Facebook: {str(e)}")

        elif origen == "instagram":
            try:
                print(f"🔎 Extrayendo videos IG de: {url_base}")
                all_video_urls = extract_ig_videos(url_base)
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Error al extraer videos de Instagram: {str(e)}")

        else:
            raise HTTPException(status_code=400, detail="Origen no soportado")

        if not all_video_urls:
            raise HTTPException(status_code=204, detail="No se encontraron videos")

        try:
            save_links(list(set(all_video_urls)), origen, profile_id)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Error al guardar enlaces: {str(e)}")

        return {
            "message": "Videos encontrados y guardados",
            "origen": origen,
            "url": url_base,
            "cantidad": len(all_video_urls)
        }

    finally:
        cursor.close()
        conn.close()
