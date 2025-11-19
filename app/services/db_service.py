import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()

def get_connection():
    return psycopg2.connect(
        dbname=os.getenv("POSTGRES_DB"),
        user=os.getenv("POSTGRES_USER"),
        password=os.getenv("POSTGRES_PASSWORD"),
        host=os.getenv("POSTGRES_HOST"),
        port=os.getenv("POSTGRES_PORT")
    )


def save_links(video_urls: list, origen: str, profile_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    inserted, skipped = 0, 0

    try:
        for url in video_urls:
            tipo = "reel" if "/reel/" in url else "video" if "/videos/" in url else "desconocido"

            cursor.execute("""
                INSERT INTO videos (url, origen, tipo, estado, profile_id)
                VALUES (%s, %s, %s, 'pendiente', %s)
                ON CONFLICT (url) DO NOTHING
            """, (url, origen, tipo, profile_id))

            if cursor.rowcount > 0:
                inserted += 1
            else:
                skipped += 1

        conn.commit()
    except Exception as e:
        print(f"❌ Error insertando {url}: {e}")
        conn.rollback()
    finally:
        cursor.close()
        conn.close()

    print(f"✅ Insertados: {inserted} | ⏭️ Omitidos (duplicados): {skipped}")


def get_links_sin_fecha(profile: str):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        # Obtener ID del perfil
        cursor.execute("SELECT id FROM profiles WHERE profile = %s AND activo = TRUE", (profile,))
        result = cursor.fetchone()
        if not result:
            return []

        profile_id = result[0]

        # Obtener URLs pendientes sin fecha
        cursor.execute("""
            SELECT url FROM videos
            WHERE fecha_publicado IS NULL AND profile_id = %s
        """, (profile_id,))
        links = [row[0] for row in cursor.fetchall()]
        return links

    finally:
        cursor.close()
        conn.close()

def actualizar_fecha_publicado(url: str, fecha_iso: str):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "UPDATE videos SET fecha_publicado = %s WHERE url = %s",
            (fecha_iso, url)
        )
        conn.commit()
    finally:
        cursor.close()
        conn.close()

def obtener_video_pendiente_mas_antiguo(profile_id: int):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT id, url, origen FROM videos
            WHERE estado = 'pendiente'
            AND fecha_publicado IS NOT NULL
            AND profile_id = %s
            ORDER BY fecha_publicado ASC
            LIMIT 1
        """, (profile_id,))
        result = cursor.fetchone()
    finally:
        cursor.close()
        conn.close()
    return result  # (id, url, origen) o None



def actualizar_estado_video(id_video: int, estado_num: int):
    conn = get_connection()
    cursor = conn.cursor()

    # Mapeo explícito: número => (nombre del estado, campo de fecha opcional)
    estados = {
        1: ("descargado", "fecha_descarga"),
        2: ("subido", "fecha_subido"),         # cargado a S3
        3: ("modificado", None),               # sin campo de fecha asociado
        4: ("publicado", "fecha_publicado"),
    }

    if estado_num not in estados:
        raise ValueError(f"Estado numérico inválido: {estado_num}")

    estado_str, campo_fecha = estados[estado_num]

    try:
        if campo_fecha:
            cursor.execute(
                f""" UPDATE videos SET estado = %s, {campo_fecha} = NOW() WHERE id = %s """,
                (estado_str, id_video)
            )
        else:
            cursor.execute(
                """ UPDATE videos SET estado = %sWHERE id = %s """,
                (estado_str, id_video)
            )
        conn.commit()
    finally:
        cursor.close()
        conn.close()

        

def listar_videos():
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT v.id, v.url, v.origen, v.estado, v.fecha_detectado, v.fecha_descarga, v.fecha_subido, v.tipo, p.profile AS profile, v.fecha_publicado
            FROM videos v
            JOIN profiles p ON v.profile_id = p.id
            ORDER BY v.fecha_detectado DESC NULLS LAST;
        """)
        columnas = [desc[0] for desc in cursor.description]
        resultados = [dict(zip(columnas, fila)) for fila in cursor.fetchall()]
        return resultados
    finally:
        cursor.close()
        conn.close()

def listar_perfiles():
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT profile
            FROM profiles
            WHERE activo = TRUE
            ORDER BY profile ASC
        """)
        perfiles = [row[0] for row in cursor.fetchall()]
        return perfiles
    finally:
        cursor.close()
        conn.close()


from app.schemas import LinkUpdateRequest
from fastapi import HTTPException 

def add_social_link_logic(data: LinkUpdateRequest):
    import re
    url = str(data.url).strip()

    # Validar que siempre venga profile_name
    if not data.profile_name or not data.profile_name.strip():
        raise HTTPException(
            status_code=400,
            detail="El nombre del perfil (profile_name) es obligatorio en todos los casos."
        )
    profile_name = data.profile_name.strip()

    # Determinar origen
    if "instagram.com" in url:
        origen = "instagram"
    elif "facebook.com" in url:
        origen = "facebook"
    else:
        raise HTTPException(status_code=400, detail="Origen no soportado. Solo Instagram o Facebook.")

    external_id = None

    try:
        if "profile.php?id=" in url:
            match = re.search(r"id=(\d+)", url)
            if not match:
                raise ValueError("No se pudo extraer el ID del perfil")
            external_id = match.group(1)
        else:
            # No se extrae profile_name de la URL
            external_id = url.strip("/").split("/")[-1]  # ← esta línea ahora se guarda como external_id
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"URL inválida: {str(e)}")

    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute("""
            INSERT INTO profiles (profile, url, origen, external_id, activo)
            VALUES (%s, %s, %s, %s, TRUE)
            ON CONFLICT (profile) DO UPDATE SET url = EXCLUDED.url, origen = EXCLUDED.origen, external_id = EXCLUDED.external_id, activo = TRUE
        """, (profile_name, url, origen, external_id))

        conn.commit()
        return {
            "message": "✅ Perfil registrado o actualizado",
            "profile": profile_name,
            "origen": origen,
            "external_id": external_id
        }

    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Error al guardar perfil: {str(e)}")
    finally:
        cursor.close()
        conn.close()


    try:
        cursor.execute("""
            INSERT INTO profiles (profile, url, origen, external_id, activo)
            VALUES (%s, %s, %s, %s, TRUE)
            ON CONFLICT (profile) DO UPDATE SET url = EXCLUDED.url, origen = EXCLUDED.origen, external_id = EXCLUDED.external_id, activo = TRUE
        """, (profile_name, url, origen, external_id))

        conn.commit()
        return {"message": "✅ Perfil registrado o actualizado", "profile": profile_name, "origen": origen}

    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Error al guardar perfil: {str(e)}")
    finally:
        cursor.close()
        conn.close()

from typing import Tuple

def obtener_id_por_filename(filename: str) -> Tuple[int, int]:
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            SELECT id, profile_id FROM videos
            WHERE url LIKE %s
            LIMIT 1
        """, (f"%{filename.split('.')[0]}%",))
        row = cursor.fetchone()
        if row:
            return row[0], row[1]  # ✅ Devuelve id y profile_id
        else:
            raise ValueError("ID no encontrado para el filename")
    finally:
        cursor.close()
        conn.close()


def guardar_canal_en_bd(data):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        # Buscar ID del perfil por nombre
        cursor.execute("SELECT id FROM profiles WHERE profile = %s", (data.profile_name,))
        result = cursor.fetchone()
        if not result:
            raise ValueError(f"No se encontró el perfil: {data.profile_name}")
        
        profile_id = result[0]

        # Insertar o actualizar el canal (solo uno por perfil)
        cursor.execute("""
            INSERT INTO youtube_channels (
                profile_id, channel_id, channel_name, authorized_email,
                token_filename, default_description, default_tags
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (profile_id) DO UPDATE SET
                channel_id = EXCLUDED.channel_id,
                channel_name = EXCLUDED.channel_name,
                authorized_email = EXCLUDED.authorized_email,
                token_filename = EXCLUDED.token_filename,
                default_description = EXCLUDED.default_description,
                default_tags = EXCLUDED.default_tags
        """, (
            profile_id,
            data.channel_id,
            data.channel_name,
            data.authorized_email,
            data.token_filename,
            data.default_description,
            data.default_tags
        ))

        conn.commit()
        return {"message": "✅ Canal registrado o actualizado correctamente"}

    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=500, detail=f"Error al guardar canal: {str(e)}")
    finally:
        cursor.close()
        conn.close()



def obtener_datos_canal_por_filename(filename: str):
    import os
    filename_sin_extension = os.path.splitext(filename)[0]
    conn = get_connection()
    cursor = conn.cursor()
    try:
        query = """
            SELECT 
                c.channel_id, 
                c.channel_name, 
                c.authorized_email, 
                c.token_filename,
                c.default_description,
                c.default_tags
            FROM videos v
            JOIN profiles p ON v.profile_id = p.id
            JOIN youtube_channels c ON c.profile_id = p.id
            WHERE v.url LIKE %s
            LIMIT 1
        """
        pattern = f"%{filename_sin_extension}%"
        print(f"Buscando en base de datos con patrón: {pattern}")
        cursor.execute(query, (pattern,))
        row = cursor.fetchone()
        if row:
            return {
                "channel_id": row[0],
                "channel_name": row[1],
                "authorized_email": row[2],
                "token_filename": row[3],
                "default_description": row[4],
                "default_tags": row[5]
            }
        else:
            raise ValueError("No se encontraron datos del canal para ese filename.")
    finally:
        cursor.close()
        conn.close()

def add_url(id_video: int, video_url: str):
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            UPDATE videos
            SET video_url = %s
            WHERE id = %s
        """, (video_url, id_video))
        conn.commit()
        print(f"🔗 video_url guardado correctamente: {video_url}")
    finally:
        cursor.close()
        conn.close()

def get_lastId(profile_id: int, exclude_id: int) -> str:
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("""
        SELECT video_url
        FROM videos
        WHERE profile_id = %s
        AND id != %s
        AND COALESCE(NULLIF(video_url, ''), '') != ''
        AND estado ILIKE 'publicado'
        AND fecha_publicado IS NOT NULL
        AND fecha_publicado <= NOW()
        ORDER BY fecha_publicado DESC
        LIMIT 1
    """, (profile_id, exclude_id))
        row = cursor.fetchone()
        return row[0] if row else ""
    finally:
        cursor.close()
        conn.close()

