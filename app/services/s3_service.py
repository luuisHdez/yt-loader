import os
import boto3
from fastapi import HTTPException
from dotenv import load_dotenv
from app.services.db_service import actualizar_estado_video
load_dotenv()

BUCKET_NAME = os.getenv("BUCKET_NAME")
AWS_PROFILE = os.getenv("AWS_PROFILE", "s3-user")

if not BUCKET_NAME or not isinstance(BUCKET_NAME, str):
    raise RuntimeError("❌ BUCKET_NAME inválido o no definido en el entorno.")

# Crear sesión de boto3 usando perfil de AWS
session = boto3.Session(profile_name=AWS_PROFILE)
s3 = session.client("s3")


def upload_first_video_to_s3(filename: str, id: int):
    carpeta = "videos"

    # Asegura que .mp4 esté presente o prueba ambas variantes
    filename_mp4 = filename if filename.endswith(".mp4") else f"{filename}.mp4"
    ruta_mp4 = os.path.join(carpeta, filename_mp4)
    ruta_sin_ext = os.path.join(carpeta, filename)

    if os.path.exists(ruta_mp4):
        ruta_completa = ruta_mp4
        final_name = filename_mp4
    elif os.path.exists(ruta_sin_ext):
        ruta_completa = ruta_sin_ext
        final_name = filename
    else:
        raise HTTPException(status_code=404, detail=f"Archivo '{filename}' no encontrado en la carpeta 'videos'.")

    print(f"📁 Ruta encontrada: {ruta_completa}")

    try:
        s3.upload_file(
            ruta_completa,
            BUCKET_NAME,
            f"videos-ytp/{final_name}",
            ExtraArgs={'ContentType': 'video/mp4'}
        )

        # 🔁 Actualizar estado a "subido" (id = 2)
        actualizar_estado_video(id, 2)

        url = s3.generate_presigned_url(
            'get_object',
            Params={
                'Bucket': BUCKET_NAME,
                'Key': f'videos-ytp/{final_name}'  # o la carpeta correcta que uses
            },
            ExpiresIn=3600  # válido por 1 hora
        )
        return {                       # ⬅️ añade esto
            "message": "Archivo subido correctamente",
            "nombre": final_name,
            "url": url
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al subir a S3: {str(e)}")

def get_latest_s3_videos(limit=2):
    try:
        response = s3.list_objects_v2(Bucket=BUCKET_NAME, Prefix="videos-ytp/")
        archivos = response.get("Contents", [])
        if not archivos:
            return {"videos": []}

        archivos_ordenados = sorted(archivos, key=lambda x: x["LastModified"], reverse=True)[:limit]

        urls = [
            s3.generate_presigned_url(
                'get_object',
                Params={'Bucket': BUCKET_NAME, 'Key': archivo['Key']},
                ExpiresIn=3600  # 1 hora
            )
            for archivo in archivos_ordenados
        ]


        return {"videos": urls}

    except Exception as e:
        print(f"❌ Error boto3 (perfil: {AWS_PROFILE}): {e}")
        raise HTTPException(status_code=500, detail=f"Error al listar videos en S3: {str(e)}")

def eliminar_video_de_s3(filename: str):
    try:
        # Asegura que termine con .mp4
        filename_mp4 = filename if filename.endswith(".mp4") else f"{filename}.mp4"
        s3.delete_object(Bucket=BUCKET_NAME, Key=f"videos-ytp/{filename_mp4}")
        print(f"🗑️ Archivo eliminado de S3: videos-ytp/{filename_mp4}")
    except Exception as e:
        print(f"❌ Error al eliminar archivo de S3: {str(e)}")
