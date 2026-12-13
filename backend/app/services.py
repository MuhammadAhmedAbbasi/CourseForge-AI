"""Transactional application services for course management."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Course, CourseTechnicalContext, Project, Task
from app.repositories import CourseRepository
from app.schemas.api import (
    CourseCreate,
    CourseUpdate,
    ProjectCreate,
    ProjectUpdate,
    TaskCreate,
    TaskUpdate,
    TechnicalContextUpdate,
)
from app.schemas.v1 import LifecycleStatus


class DomainError(Exception):
    status_code = 400
    code = "domain_error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class ResourceNotFound(DomainError):
    status_code = 404
    code = "resource_not_found"


class Conflict(DomainError):
    status_code = 409
    code = "conflict"


class DatabaseUnavailable(DomainError):
    status_code = 503
    code = "database_unavailable"


def _now() -> datetime:
    return datetime.now(UTC)


def _expected_revision(entity: Any, expected: int) -> None:
    if entity.revision != expected:
        raise Conflict(
            f"Revision conflict: expected revision {expected}, current revision {entity.revision}"
        )


def _lifecycle_transition(current: str, requested: str) -> None:
    if current == requested:
        return
    allowed = {
        "draft": {"active", "archived"},
        "active": {"completed", "archived"},
        "completed": {"archived"},
        "archived": set(),
    }
    if requested not in allowed.get(current, set()):
        raise Conflict(f"Cannot transition lifecycle from {current} to {requested}")


def _work_transition(current: str, requested: str) -> None:
    if current == requested:
        return
    allowed = {
        "pending": {"in_progress", "cancelled"},
        "in_progress": {"blocked", "completed", "failed", "cancelled"},
        "blocked": {"in_progress", "cancelled"},
        "failed": {"in_progress", "cancelled"},
        "completed": set(),
        "cancelled": set(),
    }
    if requested not in allowed.get(current, set()):
        raise Conflict(f"Cannot transition work status from {current} to {requested}")


def _verification_transition(current: str, requested: str) -> None:
    if current == requested:
        return
    allowed = {
        "not_verified": {"pending", "inconclusive"},
        "pending": {"passed", "failed", "inconclusive"},
        "inconclusive": {"pending"},
        "failed": {"pending"},
        "passed": set(),
    }
    if requested not in allowed.get(current, set()):
        raise Conflict(f"Cannot transition verification status from {current} to {requested}")


def _approval_transition(current: str, requested: str) -> None:
    if current == requested:
        return
    allowed = {
        "not_requested": {"pending"},
        "pending": {"approved", "rejected", "cancelled"},
        "approved": set(),
        "rejected": {"pending"},
        "cancelled": {"pending"},
    }
    if requested not in allowed.get(current, set()):
        raise Conflict(f"Cannot transition approval status from {current} to {requested}")


def _apply(entity: Any, values: dict[str, Any]) -> None:
    for field, value in values.items():
        setattr(entity, field, value.value if hasattr(value, "value") else value)
    entity.revision += 1
    entity.updated_at = _now()


def _touch(entity: Any) -> None:
    entity.revision += 1
    entity.updated_at = _now()


class CourseService:
    def __init__(self, session: Session):
        self.session = session
        self.repo = CourseRepository(session)

    def list(self, **kwargs: Any) -> tuple[list[Course], int]:
        return self.repo.list(**kwargs)

    def stats(self) -> dict[str, int]:
        return self.repo.stats()

    def get(self, course_id: UUID) -> Course:
        course = self.repo.get(course_id)
        if course is None:
            raise ResourceNotFound("Course was not found")
        return course

    def create(self, request: CourseCreate) -> Course:
        try:
            with self.session.begin():
                course = self.repo.add(
                    Course(
                        title_zh=request.title_zh,
                        title_en=request.title_en,
                        description=request.description,
                        positioning=request.positioning,
                        learning_objectives=list(request.learning_objectives),
                        final_deliverable=request.final_deliverable,
                        original_outline=request.original_outline,
                        total_teaching_hours=request.total_teaching_hours,
                        practical_teaching_hours=request.practical_teaching_hours,
                        teaching_hours_requirement=request.teaching_hours_requirement.value,
                    )
                )
                self.repo.add_context(CourseTechnicalContext(course_id=course.id))
            return course
        except IntegrityError as exc:
            raise Conflict("Course could not be saved") from exc

    def update(self, course_id: UUID, request: CourseUpdate) -> Course:
        try:
            with self.session.begin():
                course = self.get(course_id)
                _expected_revision(course, request.expected_revision)
                if course.status == LifecycleStatus.ARCHIVED.value:
                    raise Conflict("Archived courses cannot be modified")
                values = request.model_dump(exclude_unset=True, exclude={"expected_revision"})
                if "status" in values and values["status"] is not None:
                    requested = values["status"].value
                    _lifecycle_transition(course.status, requested)
                _apply(course, values)
            return course
        except IntegrityError as exc:
            raise Conflict("Course update conflicts with existing data") from exc

    def archive(self, course_id: UUID, expected_revision: int) -> Course:
        try:
            with self.session.begin():
                course = self.get(course_id)
                _expected_revision(course, expected_revision)
                if course.status != LifecycleStatus.ARCHIVED.value:
                    _lifecycle_transition(course.status, LifecycleStatus.ARCHIVED.value)
                    _apply(course, {"status": LifecycleStatus.ARCHIVED.value})
            return course
        except IntegrityError as exc:
            raise Conflict("Course could not be archived") from exc

    def create_project(self, course_id: UUID, request: ProjectCreate) -> Project:
        try:
            with self.session.begin():
                course = self.get(course_id)
                if course.status == LifecycleStatus.ARCHIVED.value:
                    raise Conflict("Archived courses cannot receive projects")
                position = request.position
                if position is None:
                    position = self.repo.next_project_position(course_id)
                project = self.repo.add_project(
                    Project(
                        course_id=course_id,
                        title_zh=request.title_zh,
                        title_en=request.title_en,
                        description=request.description,
                        learning_objectives=list(request.learning_objectives),
                        position=position,
                        teaching_hours=request.teaching_hours,
                        status=request.status.value,
                    )
                )
                _touch(course)
            return project
        except IntegrityError as exc:
            raise Conflict("Project position already exists in this course") from exc

    def get_project(self, course_id: UUID, project_id: UUID) -> Project:
        self.get(course_id)
        project = self.repo.get_project(course_id, project_id)
        if project is None:
            raise ResourceNotFound("Project was not found in this course")
        return project

    def list_projects(self, course_id: UUID) -> list[Project]:
        self.get(course_id)
        return self.repo.list_projects(course_id)

    def update_project(self, course_id: UUID, project_id: UUID, request: ProjectUpdate) -> Project:
        try:
            with self.session.begin():
                project = self.get_project(course_id, project_id)
                _expected_revision(project, request.expected_revision)
                if project.status == LifecycleStatus.ARCHIVED.value:
                    raise Conflict("Archived projects cannot be modified")
                course = self.get(course_id)
                if course.status == LifecycleStatus.ARCHIVED.value:
                    raise Conflict("Archived courses cannot be modified")
                values = request.model_dump(exclude_unset=True, exclude={"expected_revision"})
                if "status" in values and values["status"] is not None:
                    requested = values["status"].value
                    _lifecycle_transition(project.status, requested)
                _apply(project, values)
                _touch(course)
            return project
        except IntegrityError as exc:
            raise Conflict("Project update conflicts with existing data") from exc

    def create_task(self, course_id: UUID, project_id: UUID, request: TaskCreate) -> Task:
        try:
            with self.session.begin():
                project = self.get_project(course_id, project_id)
                if project.status == LifecycleStatus.ARCHIVED.value:
                    raise Conflict("Archived projects cannot receive tasks")
                course = self.get(course_id)
                if course.status == LifecycleStatus.ARCHIVED.value:
                    raise Conflict("Archived courses cannot receive tasks")
                position = request.position
                if position is None:
                    position = self.repo.next_task_position(project_id)
                task = self.repo.add_task(
                    Task(
                        project_id=project_id,
                        title_zh=request.title_zh,
                        title_en=request.title_en,
                        description=request.description,
                        position=position,
                        teaching_hours=request.teaching_hours,
                        status=request.status.value,
                        verification_status=request.verification_status.value,
                        approval_status=request.approval_status.value,
                    )
                )
                _touch(project)
                _touch(course)
            return task
        except IntegrityError as exc:
            raise Conflict("Task position already exists in this project") from exc

    def get_task(self, course_id: UUID, project_id: UUID, task_id: UUID) -> Task:
        self.get_project(course_id, project_id)
        task = self.repo.get_task(project_id, task_id)
        if task is None:
            raise ResourceNotFound("Task was not found in this project")
        return task

    def list_tasks(self, course_id: UUID, project_id: UUID) -> list[Task]:
        self.get_project(course_id, project_id)
        return self.repo.list_tasks(project_id)

    def update_task(
        self, course_id: UUID, project_id: UUID, task_id: UUID, request: TaskUpdate
    ) -> Task:
        try:
            with self.session.begin():
                task = self.get_task(course_id, project_id, task_id)
                _expected_revision(task, request.expected_revision)
                project = self.get_project(course_id, project_id)
                if project.status == LifecycleStatus.ARCHIVED.value:
                    raise Conflict("Archived projects cannot be modified")
                course = self.get(course_id)
                if course.status == LifecycleStatus.ARCHIVED.value:
                    raise Conflict("Archived courses cannot be modified")
                values = request.model_dump(exclude_unset=True, exclude={"expected_revision"})
                if "status" in values and values["status"] is not None:
                    _work_transition(task.status, values["status"].value)
                if "verification_status" in values and values["verification_status"] is not None:
                    _verification_transition(
                        task.verification_status, values["verification_status"].value
                    )
                if "approval_status" in values and values["approval_status"] is not None:
                    _approval_transition(task.approval_status, values["approval_status"].value)
                _apply(task, values)
                _touch(project)
                _touch(course)
            return task
        except IntegrityError as exc:
            raise Conflict("Task update conflicts with existing data") from exc

    def get_curriculum(self, course_id: UUID) -> Course:
        return self.get(course_id)

    def get_context(self, course_id: UUID) -> CourseTechnicalContext:
        self.get(course_id)
        context = self.repo.get_context(course_id)
        if context is None:
            raise Conflict("Course technical context is missing")
        return context

    def update_context(
        self, course_id: UUID, request: TechnicalContextUpdate
    ) -> CourseTechnicalContext:
        try:
            with self.session.begin():
                self.get(course_id)
                context = self.repo.get_context(course_id)
                if context is None:
                    context = self.repo.add_context(CourseTechnicalContext(course_id=course_id))
                _expected_revision(context, request.expected_revision)
                _apply(
                    context,
                    request.model_dump(exclude_unset=True, exclude={"expected_revision"}),
                )
                _touch(self.get(course_id))
            return context
        except IntegrityError as exc:
            raise Conflict("Technical context could not be saved") from exc
