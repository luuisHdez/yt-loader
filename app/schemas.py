from pydantic import BaseModel, HttpUrl
from typing import Optional

class LinkUpdateRequest(BaseModel):
    url: HttpUrl
    profile_name: Optional[str] = None

class CanalRequest(BaseModel):
    profile_name: str
    channel_id: str
    channel_name: str
    authorized_email: str
    token_filename: str
    default_description: Optional[str] = None
    default_tags: Optional[str] = None


class VideoUploadTy(BaseModel):
    video_filename: str
    title: str
    description: Optional[str] = ""


class VideoUploadRequest(BaseModel):
    filename: str
    id: int