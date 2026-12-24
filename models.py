"""Validated data models shared by the planner, executor, and UI."""

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TaskStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"
    AWAITING_APPROVAL = "awaiting_approval"
    REJECTED = "rejected"


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-zA-Z0-9_-]+$")
    title: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=1, max_length=1000)
    dependencies: list[str] = Field(default_factory=list)
    expected_output: str = Field(min_length=1, max_length=500)
    status: TaskStatus = TaskStatus.PENDING
    requires_approval: bool = False
    critical: bool = False
    attempts: int = Field(default=0, ge=0)
    approval_granted: bool = False
    output: str | None = None


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    goal: str = Field(min_length=1, max_length=2000)
    tasks: list[Task] = Field(min_length=3, max_length=10)

    @model_validator(mode="after")
    def validate_dependencies(self) -> "Plan":
        task_ids = [task.id for task in self.tasks]
        if len(task_ids) != len(set(task_ids)):
            raise ValueError("Task IDs must be unique.")

        known_ids = set(task_ids)
        for task in self.tasks:
            missing_ids = set(task.dependencies) - known_ids
            if missing_ids:
                raise ValueError(
                    f"Task '{task.id}' has unknown dependencies: "
                    f"{', '.join(sorted(missing_ids))}."
                )
            if task.id in task.dependencies:
                raise ValueError(f"Task '{task.id}' cannot depend on itself.")

        dependencies = {task.id: task.dependencies for task in self.tasks}
        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(task_id: str) -> None:
            if task_id in visiting:
                raise ValueError("Task dependencies contain a circular dependency.")
            if task_id in visited:
                return

            visiting.add(task_id)
            for dependency_id in dependencies[task_id]:
                visit(dependency_id)
            visiting.remove(task_id)
            visited.add(task_id)

        for task_id in task_ids:
            visit(task_id)
        return self


class ExecutionLog(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timestamp: str
    task_id: str
    attempt: int = Field(default=0, ge=0)
    decision_summary: str
    selected_action: str
    observation: str
    next_step: str
    outcome: str
