"""Profile pictures. Like names and bios, everyone who is logged in can see them, also on
private profiles. The upload rules (size, real pictures only) are the same as for covers."""

import secrets

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, undefer

from app.auth import UNAUTHORIZED_RESPONSE, current_user
from app.covers import image_response, uploaded_image
from app.database import get_db
from app.models import User, UserPicture
from app.schemas import ErrorResponse, UserRead

PICTURE_NOT_FOUND = "Picture not found"
router = APIRouter(tags=["social"])


@router.put(
    "/users/me/picture",
    response_model=UserRead,
    responses={
        **UNAUTHORIZED_RESPONSE,
        status.HTTP_413_CONTENT_TOO_LARGE: {"model": ErrorResponse},
        status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: {"model": ErrorResponse},
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"image/*": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
def upload_picture(
    user: User = Depends(current_user),
    image: tuple[bytes, str] = Depends(uploaded_image),
    db: Session = Depends(get_db),
) -> User:
    """Set your profile picture (the request body, at most 1 MB)."""
    picture = user.picture or UserPicture()
    picture.image, picture.media_type = image
    picture.token = secrets.token_urlsafe(16)  # a new address, so no browser shows the old one
    user.picture = picture
    db.commit()
    db.refresh(user)
    return user


@router.delete("/users/me/picture", response_model=UserRead, responses=UNAUTHORIZED_RESPONSE)
def remove_picture(user: User = Depends(current_user), db: Session = Depends(get_db)) -> User:
    """Remove your profile picture; your initials show again."""
    user.picture = None
    db.commit()
    db.refresh(user)
    return user


@router.get(
    "/avatars/{token}",
    response_class=Response,
    responses={
        200: {"content": {"image/*": {}}},
        **UNAUTHORIZED_RESPONSE,
        404: {"model": ErrorResponse, "description": PICTURE_NOT_FOUND},
    },
    dependencies=[Depends(current_user)],
)
def get_picture(token: str, db: Session = Depends(get_db)) -> Response:
    """A profile picture; its address is the user's `avatar_url`."""
    picture = db.scalar(
        select(UserPicture).where(UserPicture.token == token).options(undefer(UserPicture.image))
    )
    if picture is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=PICTURE_NOT_FOUND)
    return image_response(picture.image, picture.media_type)
