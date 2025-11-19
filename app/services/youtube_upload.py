import os
import json
from pathlib import Path
from googleapiclient.discovery import build
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.http import MediaFileUpload
from fastapi import HTTPException
from fastapi.responses import JSONResponse
from app.schemas import VideoUploadRequest
from app.services.db_service import obtener_datos_canal_por_filename, actualizar_estado_video,get_lastId

VIDEO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "videos"))
SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly"
]

def build_youtube_service_from_channel_data(channel_data: dict):
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.exceptions import RefreshError
    from googleapiclient.discovery import build

    token_path = Path(f"tokens/{channel_data['token_filename']}")
    creds = None

    # Leer JSON desde variable de entorno
    try:
        client_config = json.loads(os.environ["YT_CREDENTIALS_JSON"])
    except KeyError:
        raise HTTPException(status_code=500, detail="Falta la variable YT_CREDENTIALS_JSON en .env")
    except json.JSONDecodeError:
        raise HTTPException(status_code=500, detail="YT_CREDENTIALS_JSON no es un JSON válido")

    if not token_path.exists():
        print("🔐 Token no encontrado. Iniciando autenticación manual...")
        flow = InstalledAppFlow.from_client_config(client_config, SCOPES)
        creds = flow.run_local_server(prompt='consent')

        os.makedirs(token_path.parent, exist_ok=True)
        with open(token_path, 'w') as token_file:
            token_file.write(creds.to_json())
        print("✅ Nuevo token guardado:", token_path.name)

    else:
        try:
            creds = Credentials.from_authorized_user_file(token_path, SCOPES)
            if creds.expired and creds.refresh_token:
                creds.refresh(Request())
                print("🔄 Token actualizado automáticamente.")
            elif creds.expired:
                print("⚠️ Token expirado sin refresh_token. Iniciando login manual...")
                flow = InstalledAppFlow.from_client_config(client_config, SCOPES)
                creds = flow.run_local_server(prompt='consent')
                with open(token_path, 'w') as token_file:
                    token_file.write(creds.to_json())
        except RefreshError:
            print("❌ Error al refrescar el token. Iniciando login manual...")
            flow = InstalledAppFlow.from_client_config(client_config, SCOPES)
            creds = flow.run_local_server(prompt='consent')
            with open(token_path, 'w') as token_file:
                token_file.write(creds.to_json())

    # Verificación del canal_id asociado al token
    try:
        youtube_service = build("youtube", "v3", credentials=creds)
        channel_response = youtube_service.channels().list(
            part="snippet",
            mine=True
        ).execute()

        actual_channel_id = channel_response['items'][0]['id']

        if actual_channel_id != channel_data["channel_id"]:
            raise HTTPException(
                status_code=403,
                detail=f"El token no pertenece al canal esperado. Esperado: {channel_data['channel_id']}, obtenido: {actual_channel_id}"
            )

        print(f"✅ Canal verificado: {actual_channel_id}")
        return youtube_service

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al validar canal activo: {str(e)}")

import time

def eliminar_archivo_forzado(path, intentos=5):
    for intento in range(intentos):
        try:
            os.remove(path)
            print(f"🧹 Archivo eliminado exitosamente: {path}")
            return True
        except PermissionError as e:
            print(f"⏳ Intento {intento+1}: archivo en uso, reintentando...")
            time.sleep(1)
        except Exception as e:
            print(f"❌ Error inesperado al eliminar archivo: {e}")
            break
    print(f"⚠️ No se pudo eliminar el archivo tras {intentos} intentos.")
    return False


from fastapi import HTTPException
from fastapi.responses import JSONResponse
from googleapiclient.http import MediaFileUpload
from app.schemas import VideoUploadRequest
from app.services.db_service import (
    obtener_datos_canal_por_filename,
    obtener_id_por_filename,
    actualizar_estado_video,
    add_url
)
from app.services.s3_service import eliminar_video_de_s3

def subir_video_a_youtube(request: VideoUploadRequest):
    """
    Sube un video a YouTube usando los datos del canal asociados al archivo.
    Requiere: video_filename y title. La descripción es opcional.
    """
    if not request.video_filename or not request.title:
        raise HTTPException(status_code=400, detail="Faltan parámetros obligatorios: video_filename o title.")

    # Obtener datos del canal
    try:
        print("📥 Buscando datos del canal por filename...")
        canal = obtener_datos_canal_por_filename(request.video_filename)
        if not canal:
            raise HTTPException(status_code=404, detail="No se encontraron datos del canal para este video.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al obtener canal: {str(e)}")

    # Obtener ID del video desde filename
    try:
        id_video, profile_id = obtener_id_por_filename(request.video_filename)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al obtener ID del video: {str(e)}")

    # Construir servicio YouTube
    try:
        print("🔐 Construyendo servicio YouTube para canal:", canal["channel_name"])
        youtube = build_youtube_service_from_channel_data(canal)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al construir servicio de YouTube: {str(e)}")

    # Verificar existencia del archivo
    video_path = os.path.join(VIDEO_DIR, request.video_filename)
    if not os.path.exists(video_path):
        raise HTTPException(status_code=404, detail="El archivo de video no existe.")

    default_tags = canal.get("default_tags")

    # Armar descripción final
    descripcion_usuario = (request.description or "").strip()

    descripcion_bd = (canal.get("default_description") or "").strip()


    # 🔁 Obtener último video publicado del mismo canal
    try:
        last_url = get_lastId(profile_id, id_video)
    except Exception as e:
        print(f"⚠️ No se pudo obtener el último video publicado: {str(e)}")
        last_url = ""

    descripcion_final = ""
    if descripcion_usuario and descripcion_bd:
        descripcion_final = f"{descripcion_usuario}\n\n{descripcion_bd}"
    elif descripcion_usuario:
        descripcion_final = descripcion_usuario
    elif descripcion_bd:
        descripcion_final = descripcion_bd

    # 🔗 Agregar link del video anterior si existe
    if last_url:
        descripcion_final += f"\n\n🎬 Mira también: {last_url}"

    # Construcción del cuerpo de la solicitud
    snippet = {
        'title': request.title,
        'categoryId': '23',
        'defaultLanguage': 'es',
        'defaultAudioLanguage': 'es'
    }
    if descripcion_final:
        snippet['description'] = descripcion_final

    if default_tags:
        # Asegúrate de que esté en forma de lista
        if isinstance(default_tags, str):
            tags_list = [tag.strip() for tag in default_tags.split(",") if tag.strip()]
            if tags_list:
                snippet['tags'] = tags_list

    request_body = {
        'snippet': snippet,
        'status': {
            'privacyStatus': 'public',
            'embeddable': True,
            'madeForKids': False,
            'publicStatsViewable': True,
            'license': 'youtube'
        }
    }

    media = MediaFileUpload(video_path, mimetype='video/mp4', resumable=True)

    print("🚚 Subiendo video a YouTube...")
    try:
        response = youtube.videos().insert(
            part="snippet,status",
            body=request_body,
            media_body=media
        ).execute()
        if hasattr(media, '_fd') and not media._fd.closed:
            media._fd.close()

        # Actualizar estado a "publicado" (estado 4)
        try:
            actualizar_estado_video(id_video=id_video, estado_num=4)
        except Exception as db_error:
            print(f"⚠️ Error al actualizar estado del video en BD: {str(db_error)}")

        # Eliminar archivo de S3
        try:
            eliminar_video_de_s3(request.video_filename)
        except Exception as s3_error:
            print(f"⚠️ Error al eliminar archivo de S3: {str(s3_error)}")

        try:
            local_path = os.path.join(VIDEO_DIR, request.video_filename)
            if os.path.exists(local_path):
                print(f"🧪 Intentando eliminar archivo: {local_path}")
                print(f"🧪 Existe: {os.path.exists(local_path)} — Permisos: {os.access(local_path, os.W_OK)}")
                eliminar_archivo_forzado(local_path)
        except Exception as local_error:
            print(f"⚠️ Error al eliminar archivo local: {str(local_error)}")

        print("respuesta de carga",response)
        video_id = response.get("id")
        video_url = f"https://www.youtube.com/shorts/{video_id}"
        try:
            add_url(id_video, video_url)
        except Exception as url_error:
            print(f"⚠️ Error al guardar video_url: {str(url_error)}")
        return JSONResponse({"status": "ok", "videoId": response.get("id")})
    
    except Exception as e:
        print("❌ Error al subir video:", str(e))
        raise HTTPException(status_code=500, detail=f"Error al subir video: {str(e)}")
