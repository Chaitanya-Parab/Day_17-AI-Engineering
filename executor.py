"""Safe, local-only simulated task execution and dependency management."""

from dataclasses import dataclass
from datetime import datetime, timezone

from models import ExecutionLog, Plan, Task, TaskStatus

MAX_ATTEMPTS_PER_TASK = 3
MAX_EXECUTION_STEPS = 30


@dataclass(frozen=True)
class ExecutionResult:
    steps: int
    stop_reason: str


def refresh_blocked_tasks(plan: Plan) -> None:
    """Keep waiting tasks visibly blocked until all prerequisites are complete."""
    tasks_by_id = {task.id: task for task in plan.tasks}
    for task in plan.tasks:
        if task.status not in (TaskStatus.PENDING, TaskStatus.BLOCKED):
            continue
        if all(
            tasks_by_id[dependency_id].status == TaskStatus.COMPLETED
            for dependency_id in task.dependencies
        ):
            task.status = TaskStatus.PENDING
        else:
            task.status = TaskStatus.BLOCKED


def can_start_task(plan: Plan, task_id: str) -> bool:
    """Return whether the task can start without bypassing a dependency."""
    tasks_by_id = {task.id: task for task in plan.tasks}
    task = tasks_by_id.get(task_id)
    if task is None or task.status not in (TaskStatus.PENDING, TaskStatus.BLOCKED):
        return False
    if task.attempts >= MAX_ATTEMPTS_PER_TASK:
        return False
    return all(
        tasks_by_id[dependency_id].status == TaskStatus.COMPLETED
        for dependency_id in task.dependencies
    )


def _append_log(
    logs: list[ExecutionLog],
    task: Task,
    decision: str,
    action: str,
    observation: str,
    next_step: str,
    outcome: str,
) -> None:
    logs.append(
        ExecutionLog(
            timestamp=datetime.now(timezone.utc).isoformat(),
            task_id=task.id,
            attempt=task.attempts,
            decision_summary=decision,
            selected_action=action,
            observation=observation,
            next_step=next_step,
            outcome=outcome,
        )
    )


def _simulate_local_output(task: Task) -> str:
    """Produce a local recommendation; never runs generated code or writes files."""
    return (
        f"Suggested result for: {task.title}\n\n"
        f"Focus: {task.description}\n"
        f"Expected deliverable: {task.expected_output}\n\n"
        "This is a simulated planning note only. Review it and adapt it yourself; "
        "PlanPilot did not contact services or change any files or accounts."
    )


def _run_one_task(task: Task, logs: list[ExecutionLog]) -> None:
    if task.requires_approval and not task.approval_granted:
        task.status = TaskStatus.AWAITING_APPROVAL
        _append_log(
            logs,
            task,
            "This task is marked for human approval before local simulation.",
            "Pause and request approval",
            "No simulated work was started.",
            "Approve or reject this task in the dashboard.",
            "approval_required",
        )
        return

    task.attempts += 1
    task.status = TaskStatus.IN_PROGRESS
    _append_log(
        logs,
        task,
        "Prerequisites are complete and the task is within its attempt limit.",
        "Generate a local simulated recommendation",
        "The task is running locally; no external action is available.",
        "Record the simulated output and continue with newly ready tasks.",
        "started",
    )
    task.output = _simulate_local_output(task)
    task.status = TaskStatus.COMPLETED
    _append_log(
        logs,
        task,
        "The local simulation produced a text recommendation.",
        "Store the result in the current session",
        task.output,
        "Continue with the next dependency-ready task.",
        "completed",
    )


def run_plan(
    plan: Plan,
    logs: list[ExecutionLog],
    max_steps: int = MAX_EXECUTION_STEPS,
    selected_task_id: str | None = None,
) -> ExecutionResult:
    """Run ready tasks until a stop condition is reached."""
    if max_steps < 1:
        raise ValueError("max_steps must be at least 1.")

    steps = 0
    refresh_blocked_tasks(plan)

    if selected_task_id is not None:
        selected = next(
            (task for task in plan.tasks if task.id == selected_task_id), None
        )
        if selected is None:
            raise ValueError(f"Unknown task ID: {selected_task_id}")
        if not can_start_task(plan, selected_task_id):
            return ExecutionResult(
                steps=0,
                stop_reason="The selected task is not ready; complete its dependencies first.",
            )
        _run_one_task(selected, logs)
        steps = 1
        refresh_blocked_tasks(plan)
        if selected.status == TaskStatus.AWAITING_APPROVAL:
            return ExecutionResult(steps, "Execution paused for human approval.")
        if selected.status == TaskStatus.FAILED and selected.critical:
            return ExecutionResult(steps, "Execution stopped after a critical failure.")
        return ExecutionResult(steps, "Selected task processed.")

    while steps < max_steps:
        refresh_blocked_tasks(plan)
        if all(task.status == TaskStatus.COMPLETED for task in plan.tasks):
            return ExecutionResult(steps, "All tasks are completed.")

        awaiting = next(
            (task for task in plan.tasks if task.status == TaskStatus.AWAITING_APPROVAL),
            None,
        )
        if awaiting is not None:
            return ExecutionResult(steps, "Execution paused for human approval.")

        exhausted_critical = next(
            (
                task
                for task in plan.tasks
                if task.critical
                and task.status == TaskStatus.FAILED
                and task.attempts >= MAX_ATTEMPTS_PER_TASK
            ),
            None,
        )
        if exhausted_critical is not None:
            return ExecutionResult(steps, "Execution stopped after a critical failure.")

        ready_task = next(
            (
                task
                for task in plan.tasks
                if can_start_task(plan, task.id)
            ),
            None,
        )
        if ready_task is None:
            return ExecutionResult(
                steps, "No runnable tasks remain; review blocked, rejected, or failed tasks."
            )

        _run_one_task(ready_task, logs)
        steps += 1
        if ready_task.status == TaskStatus.AWAITING_APPROVAL:
            return ExecutionResult(steps, "Execution paused for human approval.")

    if all(task.status == TaskStatus.COMPLETED for task in plan.tasks):
        return ExecutionResult(steps, "All tasks are completed.")
    return ExecutionResult(steps, "Maximum execution steps reached.")


def approve_task(plan: Plan, task_id: str, logs: list[ExecutionLog]) -> None:
    task = _get_awaiting_task(plan, task_id)
    task.approval_granted = True
    task.status = TaskStatus.PENDING
    _append_log(
        logs,
        task,
        "The user approved this local simulated task.",
        "Record local approval",
        "Approval only enables the application's text-only simulation.",
        "The task may now be simulated when selected or when dependencies are ready.",
        "approved",
    )
    refresh_blocked_tasks(plan)


def reject_task(plan: Plan, task_id: str, logs: list[ExecutionLog]) -> None:
    task = _get_awaiting_task(plan, task_id)
    task.status = TaskStatus.REJECTED
    _append_log(
        logs,
        task,
        "The user rejected this local simulated task.",
        "Record rejection",
        "No simulated work was started.",
        "Tasks depending on this task remain blocked.",
        "rejected",
    )
    refresh_blocked_tasks(plan)


def _get_awaiting_task(plan: Plan, task_id: str) -> Task:
    task = next((item for item in plan.tasks if item.id == task_id), None)
    if task is None:
        raise ValueError(f"Unknown task ID: {task_id}")
    if task.status != TaskStatus.AWAITING_APPROVAL:
        raise ValueError(f"Task '{task_id}' is not awaiting approval.")
    return task
