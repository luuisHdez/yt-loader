import os
import cv2
import numpy as np
from moviepy.editor import VideoFileClip, CompositeVideoClip

# Ruta base donde están los videos
VIDEO_DIR = r"C:\Users\User\Documents\video_automation\videos"


def aplicar_fondo_borroso(filename: str):
    input_path = os.path.join(VIDEO_DIR, filename)
    base, ext = os.path.splitext(filename)
    output_path = os.path.join(VIDEO_DIR, base + "_blurred" + ext)
    temp_output = os.path.join(VIDEO_DIR, base + "_blurred.tmp" + ext)

    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"Archivo no encontrado: {input_path}")

    try:
        clip = VideoFileClip(input_path)
        fps = clip.fps or 24
        original_w, original_h = clip.size

        def blur_frame(image):
            return cv2.GaussianBlur(image, (51, 51), 25)

        # Fondo desenfocado del mismo tamaño original
        blurred_bg = clip.fl_image(blur_frame).resize(width=original_w, height=original_h)

        # Reducción proporcional
        if original_h >= original_w:
            # 📱 Vertical: mantener ancho, reducir altura
            scaled_clip = clip.resize(height=int(original_h * 0.70))
        else:
            # 🖥 Horizontal: mantener altura, reducir ancho
            scaled_clip = clip.resize(width=int(original_w * 0.80))

        # Composición centrada
        final_clip = CompositeVideoClip([
            blurred_bg.set_position("center"),
            scaled_clip.set_position("center")
        ], size=(original_w, original_h))

        # Escritura segura a archivo temporal
        final_clip.write_videofile(
            temp_output,
            codec="libx264",
            audio_codec="aac",
            fps=fps,
            bitrate="10000k",
            preset="veryslow",
            ffmpeg_params=["-crf", "18"]
        )

        os.replace(temp_output, output_path)
        print(f"✅ Video procesado y guardado como: {output_path}")

    except Exception as e:
        if os.path.exists(temp_output):
            os.remove(temp_output)
        raise RuntimeError(f"Error al procesar el video: {e}")
