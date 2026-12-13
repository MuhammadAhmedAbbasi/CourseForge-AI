"""Translate ORM entities into stable response contracts without exposing ORM state."""

from app.models import Course, CourseTechnicalContext, Project, Task
from app.schemas.api import (
    CourseResponse,
    CurriculumProject,
    CurriculumResponse,
    ProjectResponse,
    TaskResponse,
    TechnicalContextResponse,
)


def task_response(task: Task) -> TaskResponse:
    return TaskResponse(
        id=task.id,
        revision=task.revision,
        created_at=task.created_at,
        updated_at=task.updated_at,
        project_id=task.project_id,
        title_zh=task.title_zh,
        title_en=task.title_en,
        description=task.description,
        position=task.position,
        teaching_hours=task.teaching_hours,
        status=task.status,
        verification_status=task.verification_status,
        approval_status=task.approval_status,
    )


def project_response(project: Project) -> ProjectResponse:
    return ProjectResponse(
        id=project.id,
        revision=project.revision,
        created_at=project.created_at,
        updated_at=project.updated_at,
        course_id=project.course_id,
        title_zh=project.title_zh,
        title_en=project.title_en,
        description=project.description,
        learning_objectives=project.learning_objectives,
        position=project.position,
        teaching_hours=project.teaching_hours,
        status=project.status,
        task_count=len(project.tasks) if "tasks" in project.__dict__ else 0,
    )


def course_response(course: Course) -> CourseResponse:
    projects = course.projects if "projects" in course.__dict__ else []
    return CourseResponse(
        id=course.id,
        revision=course.revision,
        created_at=course.created_at,
        updated_at=course.updated_at,
        title_zh=course.title_zh,
        title_en=course.title_en,
        description=course.description,
        positioning=course.positioning,
        learning_objectives=course.learning_objectives,
        final_deliverable=course.final_deliverable,
        original_outline=course.original_outline,
        total_teaching_hours=course.total_teaching_hours,
        practical_teaching_hours=course.practical_teaching_hours,
        total_teaching_hours_requirement=course.total_teaching_hours_requirement,
        practical_teaching_hours_requirement=course.practical_teaching_hours_requirement,
        teaching_hours_requirement=(
            course.total_teaching_hours_requirement
            if course.total_teaching_hours_requirement
            == course.practical_teaching_hours_requirement
            else "unspecified"
        ),
        teaching_hours=course.total_teaching_hours,
        status=course.status,
        project_count=len(projects),
        task_count=sum(len(project.tasks) for project in projects if "tasks" in project.__dict__),
    )


def curriculum_response(course: Course) -> CurriculumResponse:
    projects = [
        CurriculumProject(
            **project_response(project).model_dump(),
            tasks=[task_response(task) for task in project.tasks],
        )
        for project in course.projects
    ]
    return CurriculumResponse(course=course_response(course), projects=projects)


def context_response(context: CourseTechnicalContext) -> TechnicalContextResponse:
    return TechnicalContextResponse(
        id=context.id,
        revision=context.revision,
        created_at=context.created_at,
        updated_at=context.updated_at,
        course_id=context.course_id,
        technologies=context.technologies,
        datasets=context.datasets,
        models=context.models,
        hardware=context.hardware,
        constraints=context.constraints,
        approved_notes=context.approved_notes,
    )
