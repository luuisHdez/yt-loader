import os
from typing import Optional
from fastapi import FastAPI, Form, Query, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from app.schemas import CanalRequest
# Servicios locales
from app.services.editor_service import edit_video
from app.services.db_service import (
    listar_perfiles,
    listar_videos,
    add_social_link_logic,
    guardar_canal_en_bd,

)
from app.services.profile_service import fetch_and_process_profile_logic
from app.services.date_service import actualizar_fechas_publicacion_logic
from app.services.s3_service import (
    get_latest_s3_videos,
    upload_first_video_to_s3,
    
)
from app.schemas import LinkUpdateRequest, VideoUploadTy, VideoUploadRequest
from app.services.video_service import download_video_logic
from app.services.youtube_upload import subir_video_a_youtube


# FastAPI
app = FastAPI()

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Ruta a carpeta videos/
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VIDEO_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "videos"))
EMOJI_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "emojis"))

@app.get("/fetch-profile/")
def fetch_and_process_profile(profile: str = Query(..., description="Nombre del perfil, como 'by_teredoll'")):
    try:
        return fetch_and_process_profile_logic(profile)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/s3-videos/")
def obtener_videos_s3():
    return get_latest_s3_videos()

@app.get("/download-video/")
async def download_video(profile: str = Query(..., description="Nombre del perfil, como 'by_teredoll'")):
    try:
        return await download_video_logic(profile)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al descargar video: {str(e)}")

@app.post("/upload-to-s3/")
def upload_to_s3(payload: VideoUploadRequest):
    try:
        return upload_first_video_to_s3(payload.filename, payload.id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al cargar video en S3 Bucket: {str(e)}")
    
@app.post("/update-link/")
def add_link(data: LinkUpdateRequest):
    try:
        return add_social_link_logic(data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al guardar el registro en BD: {str(e)}")

@app.get("/videos/")
def obtener_todos_los_videos():
    try:
        return listar_videos()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al obtener videos: {str(e)}")

@app.get("/perfiles/")
def obtener_perfiles():
    try:
        perfiles = listar_perfiles()
        return {"perfiles": perfiles}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al obtener perfiles: {str(e)}")

from fastapi import Form
from typing import Optional

# Ruta a carpeta videos/
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
VIDEO_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "videos"))
EMOJI_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "emojis"))

@app.post("/edit-video/")
def edit_video_endpoint(
    filename: str                  = Form(...),
    speed: Optional[float]        = Form(None),
    margin: Optional[int]         = Form(None),
    color_factor: Optional[float] = Form(None),
    rotate_angle: Optional[float] = Form(None),
    lum: Optional[float]          = Form(None),
    contrast: Optional[float]     = Form(None),
    contrast_thr: Optional[float] = Form(None),
    text: Optional[str]           = Form(None),
    fade: Optional[float]         = Form(None),
    animate: Optional[bool]       = Form(False),
    emoji_name: Optional[str]     = Form(None),
    blurred_margin: Optional[str] = Form("false")  # ← asegura string por defecto
):
    input_path = os.path.join(VIDEO_DIR, filename)
    output_path = input_path  # sobrescribe

    # Conversión segura de string a bool
    is_blurred = blurred_margin.lower() == "true"

    emoji_path = None
    filter = os.path.splitext(filename)[0]

    if emoji_name:
        candidate_path = os.path.join(EMOJI_DIR, f"{emoji_name}.png")
        if os.path.isfile(candidate_path):
            emoji_path = candidate_path
        else:
            raise HTTPException(status_code=400, detail=f"Emoji '{emoji_name}' no encontrado.")

    try: 
        edit_video(
            input_path       = input_path,
            output_path      = output_path,
            speed_factor     = speed,
            add_margin       = margin,
            color_factor     = color_factor,
            rotate_angle     = rotate_angle,
            lum              = lum,
            contrast         = contrast,
            contrast_thr     = contrast_thr,
            add_text         = text,
            fade_duration    = fade,
            animate_overlay  = animate,
            emoji            = emoji_path,
            filter           = filter,
            blurred_margin   = is_blurred  # ← seguro y correcto
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))

    return {"status": "ok", "output_file": filename}




@app.get("/actualizar-fechas/")
def actualizar_fechas_publicacion(profile: str = Query(..., description="Nombre del perfil, como 'by_teredoll'")):
    try:
        return actualizar_fechas_publicacion_logic(profile)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    
  

@app.post("/registrar-canal/")
def registrar_canal(data: CanalRequest):
    try:
        # Aquí llamas a tu lógica de base de datos (separada)
        return guardar_canal_en_bd(data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al registrar canal: {str(e)}")
    
@app.post("/upload-youtube/")
def upload_youtube(request: VideoUploadTy):
    print(request,"datos")
    try:
        return subir_video_a_youtube(request)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al subir el video a YouTube: {str(e)}")




from app.services.video_test_service import aplicar_fondo_borroso  # ajusta si cambia de carpeta

@app.post("/prueba-blur/")
def prueba_blur_endpoint(filename: str = Form(...)):
    input_path = os.path.join(VIDEO_DIR, filename)

    if not os.path.isfile(input_path):
        raise HTTPException(status_code=404, detail="Archivo no encontrado")

    try:
        aplicar_fondo_borroso(filename)  # ← solo se pasa el nombre, no paths
        return {
            "status": "ok",
            "message": "✔ Fondo borroso aplicado correctamente",
            "output_file": f"{os.path.splitext(filename)[0]}_blurred{os.path.splitext(filename)[1]}"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al aplicar blur: {str(e)}")