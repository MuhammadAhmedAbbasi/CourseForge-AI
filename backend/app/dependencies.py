from collections.abc import Generator

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import get_db_session
from app.services import CourseService


def database_session() -> Generator[Session, None, None]:
    try:
        yield from get_db_session()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Database is not configured") from exc
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Database is unavailable") from exc


def course_service(session: Session) -> CourseService:
    return CourseService(session)
