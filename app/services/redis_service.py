import json
import logging
from redis import Redis
import os
from dotenv import load_dotenv
import time

load_dotenv()

logging.basicConfig(
    filename="video_downloader.log",
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

logger = logging.getLogger(__name__)
REDIS_URL = os.getenv("REDIS_URL")
r = Redis.from_url(REDIS_URL, decode_responses=True)

def get_profile():
    try:
        perfiles = r.zrange("socialN_link", 0, -1)

        if not perfiles:
            logger.warning("Redis conectado pero no hay perfiles en 'socialN_link'.")
            return None

        try:
            perfil = json.loads(perfiles[0])
            logger.info(f"Perfil obtenido: {perfil}")
            return perfil
        except json.JSONDecodeError:
            logger.error(f"Error al decodificar JSON: {perfiles[0]}")
            return None

    except Exception as e:
        logger.critical(f"Error al conectar o consultar Redis: {e}")
        return None



import json
import logging
from redis import Redis
import os
from dotenv import load_dotenv
import time

load_dotenv()

logging.basicConfig(
    filename="video_downloader.log",
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

logger = logging.getLogger(__name__)
REDIS_URL = os.getenv("REDIS_URL")
r = Redis.from_url(REDIS_URL, decode_responses=True)

def get_profile():
    try:
        perfiles = r.zrange("socialN_link", 0, -1)

        if not perfiles:
            logger.warning("Redis conectado pero no hay perfiles en 'socialN_link'.")
            return None

        try:
            perfil = json.loads(perfiles[0])
            logger.info(f"Perfil obtenido: {perfil}")
            return perfil
        except json.JSONDecodeError:
            logger.error(f"Error al decodificar JSON: {perfiles[0]}")
            return None

    except Exception as e:
        logger.critical(f"Error al conectar o consultar Redis: {e}")
        return None




