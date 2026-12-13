# FastAPI dependency and query declarations intentionally use call expressions.
# ruff: noqa: B008

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.mappers import (
    context_response,
    course_response,
    curriculum_response,
    project_response,
    task_response,
)
from app.dependencies import course_service, database_session
from app.schemas.api import (
    ArchiveRequest,
    CourseCreate,
    CourseListResponse,
    CourseResponse,
    CourseStatsResponse,
    CourseUpdate,
    CurriculumResponse,
    ProjectCreate,
    ProjectResponse,
    ProjectUpdate,
    TaskCreate,
    TaskResponse,
    TaskUpdate,
    TechnicalContextResponse,
    TechnicalContextUpdate,
)
from app.schemas.v1 import LifecycleStatus
from app.services import CourseService

router = APIRouter(prefix="/api/v1/courses", tags=["courses"])


def service(session: Session = Depends(database_session)) -> CourseService:
    return course_service(session)


@router.post("", response_model=CourseResponse, status_code=status.HTTP_201_CREATED)
def create_course(request: CourseCreate, courses: CourseService = Depends(service)):
    return course_response(courses.create(request))


@router.get("", response_model=CourseListResponse)
def list_courses(
    q: str | None = Query(default=None, max_length=200),
    status_filter: LifecycleStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    courses: CourseService = Depends(service),
):
    items, total = courses.list(
        search=q, status=status_filter.value if status_filter else None, limit=limit, offset=offset
    )
    return CourseListResponse(
        items=[course_response(item) for item in items], total=total, limit=limit, offset=offset
    )


@router.get("/stats", response_model=CourseStatsResponse)
def course_stats(courses: CourseService = Depends(service)):
    return courses.stats()


@router.get("/{course_id}/curriculum", response_model=CurriculumResponse)
def curriculum(course_id: UUID, courses: CourseService = Depends(service)):
    return curriculum_response(courses.get_curriculum(course_id))


@router.get("/{course_id}/technical-context", response_model=TechnicalContextResponse)
def get_technical_context(course_id: UUID, courses: CourseService = Depends(service)):
    return context_response(courses.get_context(course_id))


@router.patch("/{course_id}/technical-context", response_model=TechnicalContextResponse)
def update_technical_context(
    course_id: UUID,
    request: TechnicalContextUpdate,
    courses: CourseService = Depends(service),
):
    return context_response(courses.update_context(course_id, request))


@router.get("/{course_id}", response_model=CourseResponse)
def get_course(course_id: UUID, courses: CourseService = Depends(service)):
    return course_response(courses.get(course_id))


@router.patch("/{course_id}", response_model=CourseResponse)
def update_course(
    course_id: UUID, request: CourseUpdate, courses: CourseService = Depends(service)
):
    return course_response(courses.update(course_id, request))


@router.post("/{course_id}/archive", response_model=CourseResponse)
def archive_course(
    course_id: UUID, request: ArchiveRequest, courses: CourseService = Depends(service)
):
    return course_response(courses.archive(course_id, request.expected_revision))


@router.post("/{course_id}/projects", response_model=ProjectResponse, status_code=201)
def create_project(
    course_id: UUID, request: ProjectCreate, courses: CourseService = Depends(service)
):
    return project_response(courses.create_project(course_id, request))


@router.get("/{course_id}/projects", response_model=list[ProjectResponse])
def list_projects(course_id: UUID, courses: CourseService = Depends(service)):
    return [project_response(item) for item in courses.list_projects(course_id)]


@router.get("/{course_id}/projects/{project_id}", response_model=ProjectResponse)
def get_project(course_id: UUID, project_id: UUID, courses: CourseService = Depends(service)):
    return project_response(courses.get_project(course_id, project_id))


@router.patch("/{course_id}/projects/{project_id}", response_model=ProjectResponse)
def update_project(
    course_id: UUID,
    project_id: UUID,
    request: ProjectUpdate,
    courses: CourseService = Depends(service),
):
    return project_response(courses.update_project(course_id, project_id, request))


@router.post(
    "/{course_id}/projects/{project_id}/tasks", response_model=TaskResponse, status_code=201
)
def create_task(
    course_id: UUID,
    project_id: UUID,
    request: TaskCreate,
    courses: CourseService = Depends(service),
):
    return task_response(courses.create_task(course_id, project_id, request))


@router.get("/{course_id}/projects/{project_id}/tasks", response_model=list[TaskResponse])
def list_tasks(course_id: UUID, project_id: UUID, courses: CourseService = Depends(service)):
    return [task_response(item) for item in courses.list_tasks(course_id, project_id)]


@router.get("/{course_id}/projects/{project_id}/tasks/{task_id}", response_model=TaskResponse)
def get_task(
    course_id: UUID, project_id: UUID, task_id: UUID, courses: CourseService = Depends(service)
):
    return task_response(courses.get_task(course_id, project_id, task_id))


@router.patch("/{course_id}/projects/{project_id}/tasks/{task_id}", response_model=TaskResponse)
def update_task(
    course_id: UUID,
    project_id: UUID,
    task_id: UUID,
    request: TaskUpdate,
    courses: CourseService = Depends(service),
):
    return task_response(courses.update_task(course_id, project_id, task_id, request))
