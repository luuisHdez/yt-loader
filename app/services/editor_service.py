import os
import math
import numpy as np
from typing import Optional
from PIL import Image
import cv2
from moviepy.editor import (
    VideoFileClip, CompositeVideoClip, TextClip, ImageClip, vfx
)
from app.services.db_service import obtener_id_por_filename, actualizar_estado_video
from moviepy.config import change_settings

# Configurar ImageMagick
change_settings({
    "IMAGEMAGICK_BINARY": r"C:\Program Files\ImageMagick-7.1.1-Q16-HDRI\magick.exe"
})

from moviepy.video.fx.all import colorx, lum_contrast

def edit_video(
    input_path: str,
    output_path: str,
    speed_factor: Optional[float] = None,
    add_margin: Optional[int] = None,
    color_factor: Optional[float] = None,
    rotate_angle: Optional[float] = None,
    lum: Optional[int] = None,
    contrast: Optional[float] = None,
    contrast_thr: Optional[int] = None,
    add_text: Optional[str] = None,
    fade_duration: Optional[float] = None,
    animate_overlay: Optional[bool] = False,
    emoji: Optional[str] = None,
    filter: str = None,
    blurred_margin: Optional[bool] = False
):
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"Archivo de entrada no encontrado: {input_path}")

    base, ext = os.path.splitext(output_path)
    temp_output = base + ".tmp" + ext

    try:
        print(filter, " nombre del archivo")
        clip = VideoFileClip(input_path)
        fps = clip.fps or 24
        overlays = []

        width, height = clip.size

        if blurred_margin:
            print("🎞 Aplicando fondo borroso con proporción respetada...")

            def blur_frame(image):
                return cv2.GaussianBlur(image, (51, 51), 25)

            original_w, original_h = clip.size
            target_w, target_h = original_w, original_h

            blurred_bg = clip.fl_image(blur_frame).resize(width=target_w, height=target_h)

            if original_h >= original_w:
                scaled_clip = clip.resize(height=int(original_h * 0.75))
            else:
                scaled_clip = clip.resize(width=int(original_w * 0.75))

            clip = CompositeVideoClip([
                blurred_bg.set_position("center"),
                scaled_clip.set_position("center")
            ], size=(target_w, target_h))

        if speed_factor:
            clip = clip.fx(vfx.speedx, speed_factor)

        if add_margin:
            clip = clip.margin(
                top=add_margin, bottom=add_margin,
                left=add_margin, right=add_margin,
                color=(0, 0, 0)
            )

        if color_factor:
            clip = clip.fx(colorx, color_factor)

        if rotate_angle is not None:
            def safe_rotate(get_frame, t):
                frame = get_frame(t)
                if frame.dtype != np.uint8:
                    frame = frame.astype(np.uint8)
                return np.array(Image.fromarray(frame).rotate(rotate_angle, expand=True))
            clip = clip.fl(safe_rotate)

        if any(param is not None for param in [lum, contrast, contrast_thr]):
            clip = clip.fx(
                lum_contrast,
                lum=lum or 0,
                contrast=contrast or 1,
                contrast_thr=contrast_thr or 127
            )

        # Añadir texto y/o emoji ajustados al margen superior borroso
        if blurred_margin:
            margin_height = int(height * 0.25)
            y_base = int(margin_height / 2)

            if add_text:
                text = (TextClip(add_text, fontsize=40, color='white', font='Arial')
                        .set_duration(clip.duration))
                text = text.set_position(("center", y_base - 30))
                overlays.append(text)

            if emoji and os.path.isfile(emoji):
                emoji_clip = (ImageClip(emoji)
                              .resize(height=60)
                              .set_duration(clip.duration))
                emoji_clip = emoji_clip.set_position(("center", y_base + 30))
                overlays.append(emoji_clip)

        else:
            if add_text:
                text = (TextClip(add_text, fontsize=20, color='white', font='Arial')
                        .set_duration(clip.duration))
                text = text.set_position(("center", 50))
                overlays.append(text)

            if emoji and os.path.isfile(emoji):
                emoji_clip = (ImageClip(emoji)
                              .resize(height=50)
                              .set_duration(clip.duration))
                emoji_clip = emoji_clip.set_position((20, 20))
                overlays.append(emoji_clip)

        if animate_overlay and overlays:
            overlays = [
                ov.set_position(lambda t: ("center", 50 + int(10 * t))) for ov in overlays
            ]

        if fade_duration:
            clip = clip.fadein(fade_duration).fadeout(fade_duration)

        final_clip = CompositeVideoClip([clip, *overlays]) if overlays else clip

        os.makedirs(os.path.dirname(temp_output), exist_ok=True)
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

        try:
            id, _ = obtener_id_por_filename(filter)
        except Exception as e:
            print(f"❌ Error al obtener ID del video: {e}")
            return

        modificado = any([
            speed_factor,
            add_margin,
            color_factor,
            rotate_angle is not None,
            lum is not None,
            contrast is not None,
            contrast_thr is not None,
            add_text,
            fade_duration,
            animate_overlay,
            emoji,
            blurred_margin
        ])

        if modificado:
            try:
                actualizar_estado_video(id, 3)
            except Exception as e:
                print(f"❌ Error al actualizar estado del video: {e}")
        else:
            print("ℹ️ No se aplicó ninguna modificación. Estado no actualizado.")

    except Exception as e:
        if os.path.exists(temp_output):
            os.remove(temp_output)
        raise RuntimeError(f"Error al procesar el video: {e}")
