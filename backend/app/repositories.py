"""Persistence queries kept separate from HTTP and business rules."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Course, CourseTechnicalContext, Project, Task


class CourseRepository:
    def __init__(self, session: Session):
        self.session = session

    def list(
        self, *, search: str | None, status: str | None, limit: int, offset: int
    ) -> tuple[list[Course], int]:
        filters = []
        if status:
            filters.append(Course.status == status)
        if search:
            pattern = f"%{search}%"
            filters.append(Course.title_zh.ilike(pattern) | Course.title_en.ilike(pattern))
        total = self.session.scalar(select(func.count(Course.id)).where(*filters)) or 0
        courses = self.session.scalars(
            select(Course)
            .where(*filters)
            .options(selectinload(Course.projects).selectinload(Project.tasks))
            .order_by(Course.updated_at.desc(), Course.id)
            .limit(limit)
            .offset(offset)
        ).all()
        return courses, total

    def get(self, course_id: UUID, *, for_update: bool = False) -> Course | None:
        statement = (
            select(Course)
            .where(Course.id == course_id)
            .options(selectinload(Course.projects).selectinload(Project.tasks))
        )
        if for_update:
            statement = statement.with_for_update(of=Course)
        return self.session.scalar(statement)

    def stats(self) -> dict[str, int]:
        return {
            "active_courses": self.session.scalar(
                select(func.count(Course.id)).where(Course.status == "active")
            )
            or 0,
            "non_archived_courses": self.session.scalar(
                select(func.count(Course.id)).where(Course.status != "archived")
            )
            or 0,
            "archived_courses": self.session.scalar(
                select(func.count(Course.id)).where(Course.status == "archived")
            )
            or 0,
            "projects": self.session.scalar(select(func.count(Project.id))) or 0,
            "tasks": self.session.scalar(select(func.count(Task.id))) or 0,
        }

    def add(self, course: Course) -> Course:
        self.session.add(course)
        self.session.flush()
        return course

    def get_project(
        self, course_id: UUID, project_id: UUID, *, for_update: bool = False
    ) -> Project | None:
        statement = (
            select(Project)
            .where(Project.id == project_id, Project.course_id == course_id)
            .options(selectinload(Project.tasks))
        )
        if for_update:
            statement = statement.with_for_update(of=Project)
        return self.session.scalar(statement)

    def list_projects(self, course_id: UUID) -> list[Project]:
        return list(
            self.session.scalars(
                select(Project)
                .where(Project.course_id == course_id)
                .options(selectinload(Project.tasks))
                .order_by(Project.position, Project.id)
            ).all()
        )

    def next_project_position(self, course_id: UUID) -> int:
        maximum = self.session.scalar(
            select(func.max(Project.position)).where(Project.course_id == course_id)
        )
        return 0 if maximum is None else maximum + 1

    def add_project(self, project: Project) -> Project:
        self.session.add(project)
        self.session.flush()
        return project

    def get_task(self, project_id: UUID, task_id: UUID, *, for_update: bool = False) -> Task | None:
        statement = select(Task).where(Task.id == task_id, Task.project_id == project_id)
        if for_update:
            statement = statement.with_for_update(of=Task)
        return self.session.scalar(statement)

    def list_tasks(self, project_id: UUID) -> list[Task]:
        return list(
            self.session.scalars(
                select(Task).where(Task.project_id == project_id).order_by(Task.position, Task.id)
            ).all()
        )

    def next_task_position(self, project_id: UUID) -> int:
        maximum = self.session.scalar(
            select(func.max(Task.position)).where(Task.project_id == project_id)
        )
        return 0 if maximum is None else maximum + 1

    def add_task(self, task: Task) -> Task:
        self.session.add(task)
        self.session.flush()
        return task

    def get_context(self, course_id: UUID) -> CourseTechnicalContext | None:
        return self.session.scalar(
            select(CourseTechnicalContext).where(CourseTechnicalContext.course_id == course_id)
        )

    def add_context(self, context: CourseTechnicalContext) -> CourseTechnicalContext:
        self.session.add(context)
        self.session.flush()
        return context
