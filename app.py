"""PlanPilot AI: a beginner-friendly, local-only task planning dashboard."""

import json
import os
from html import escape
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from executor import (
    MAX_ATTEMPTS_PER_TASK,
    MAX_EXECUTION_STEPS,
    approve_task,
    can_start_task,
    reject_task,
    run_plan,
)
from models import ExecutionLog, Plan, TaskStatus
from planner import create_plan

load_dotenv()


def _api_key() -> str:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if key:
        return key
    if Path(".streamlit/secrets.toml").is_file():
        return str(st.secrets.get("GEMINI_API_KEY", "")).strip()
    return ""


def _initialize_state() -> None:
    defaults = {
        "active_plan": None,
        "execution_logs": [],
        "plan_history": [],
        "execution_history": [],
        "selected_task_id": "",
        "goal_input": "",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _select_task(task_id: str) -> None:
    selected_key = f"select_{task_id}"
    if st.session_state[selected_key]:
        for task in st.session_state.active_plan.tasks:
            if task.id != task_id:
                st.session_state[f"select_{task.id}"] = False
        st.session_state.selected_task_id = task_id
    elif st.session_state.selected_task_id == task_id:
        st.session_state.selected_task_id = ""


def _archive_active_plan() -> None:
    plan = st.session_state.active_plan
    if plan is None:
        return
    st.session_state.execution_history.append(
        {
            "plan": plan.model_dump(mode="json"),
            "execution_log": [
                log.model_dump(mode="json")
                for log in st.session_state.execution_logs
            ],
        }
    )


def _record_logs(logs: list[ExecutionLog], start_index: int) -> None:
    for log in logs[start_index:]:
        st.session_state.execution_history.append(log.model_dump(mode="json"))


def _report_json() -> str:
    plan = st.session_state.active_plan
    report = {
        "active_plan": plan.model_dump(mode="json") if plan else None,
        "active_execution_log": [
            log.model_dump(mode="json") for log in st.session_state.execution_logs
        ],
        "plan_history": st.session_state.plan_history,
        "execution_history": st.session_state.execution_history,
    }
    return json.dumps(report, indent=2, ensure_ascii=False)


def _status_label(status: TaskStatus) -> str:
    return status.value.replace("_", " ").title()


def _run(selected_task_id: str | None = None) -> None:
    plan = st.session_state.active_plan
    if plan is None:
        return
    logs = st.session_state.execution_logs
    start_index = len(logs)
    result = run_plan(
        plan,
        logs,
        max_steps=1 if selected_task_id else MAX_EXECUTION_STEPS,
        selected_task_id=selected_task_id,
    )
    _record_logs(logs, start_index)
    st.session_state.last_stop_reason = result.stop_reason
    st.session_state.last_steps = result.steps


st.set_page_config(
    page_title="PlanPilot AI",
    page_icon="🧭",
    layout="wide",
    initial_sidebar_state="collapsed",
)
_initialize_state()

st.markdown(
    """
    <style>
    :root {
        --ink: #17233c;
        --muted: #64748b;
        --line: #e5eaf2;
        --blue: #3158d4;
        --surface: #ffffff;
    }
    .stApp {
        background:
            radial-gradient(ellipse at 10% 0%, rgba(218, 228, 255, .62), transparent 34rem),
            #f5f7fb;
        color: var(--ink);
    }
    [data-testid="stHeader"] { background: transparent; }
    .block-container { max-width: 1080px; padding: 2.3rem 2rem 3rem; }
    .hero {
        position: relative; overflow: hidden; display: flex; align-items: center;
        justify-content: space-between; gap: 1.5rem;
        padding: 1.55rem 2.4rem; border-radius: 24px; color: white;
        background: linear-gradient(118deg, #14294e 0%, #24458d 52%, #5678dc 100%);
        box-shadow: 0 18px 48px rgba(34, 62, 126, .18);
        margin-bottom: 2rem;
    }
    .hero:after {
        content: ""; position: absolute; width: 260px; height: 260px;
        right: 12%; top: -175px; border: 1px solid rgba(255,255,255,.16);
        border-radius: 50%; box-shadow: 0 0 0 34px rgba(255,255,255,.035),
        0 0 0 70px rgba(255,255,255,.025);
    }
    .hero-copy { position: relative; z-index: 1; }
    .hero-kicker {
        display: inline-block; margin-bottom: .4rem; color: #cbd8ff;
        font-size: .73rem; font-weight: 750; letter-spacing: .16em;
    }
    .hero .hero-copy h1 { margin: 0 !important; padding: 0; font-size: clamp(2rem, 4vw, 2.8rem); line-height: 1.1; letter-spacing: -.04em; }
    .hero .hero-copy p { margin: .5rem 0 0 !important; color: #e5ebff; font-size: 1.03rem; }
    .hero-mark {
        position: relative; z-index: 1; flex: 0 0 auto; display: grid;
        place-items: center; width: 74px; height: 74px; border-radius: 22px;
        border: 1px solid rgba(255,255,255,.24); background: rgba(255,255,255,.12);
        font-size: 2.2rem; backdrop-filter: blur(6px);
    }
    h2, h3 { color: var(--ink); letter-spacing: -.025em; }
    [data-testid="stTextArea"] label { color: var(--ink); font-weight: 650; }
    [data-testid="stTextArea"] textarea {
        border: 1px solid #dfe5ef; border-radius: 14px; background: #fff;
        box-shadow: 0 3px 12px rgba(25, 45, 80, .035);
        transition: border-color .16s ease, box-shadow .16s ease;
    }
    [data-testid="stTextArea"] textarea:focus {
        border-color: #7d96eb; box-shadow: 0 0 0 3px rgba(49, 88, 212, .12);
    }
    .stButton > button, .stDownloadButton > button {
        min-height: 2.75rem; border-radius: 11px; font-weight: 650;
        transition: transform .15s ease, box-shadow .15s ease, border-color .15s ease;
    }
    .stButton > button:hover, .stDownloadButton > button:hover {
        transform: translateY(-1px); box-shadow: 0 7px 18px rgba(36, 58, 103, .12);
        border-color: #aab8d2;
    }
    .stButton > button[kind="primary"] {
        border: 0; color: white;
        background: linear-gradient(110deg, #3158d4, #5276e3);
        box-shadow: 0 7px 16px rgba(49, 88, 212, .18);
    }
    div[data-testid="stMetric"] {
        padding: 1rem 1.15rem; border: 1px solid var(--line); border-radius: 15px;
        background: var(--surface); box-shadow: 0 5px 16px rgba(35, 53, 89, .04);
    }
    [data-testid="stMetricLabel"] { color: var(--muted); font-weight: 600; }
    [data-testid="stMetricValue"] { color: var(--ink); font-weight: 750; }
    [data-testid="stProgressBar"] > div { background: #e3e9f8; border-radius: 99px; }
    [data-testid="stProgressBar"] > div > div { background: linear-gradient(90deg, #3158d4, #7a91eb); border-radius: 99px; }
    div[data-testid="stVerticalBlockBorderWrapper"] {
        border-color: var(--line); border-radius: 16px; background: #fff;
        box-shadow: 0 5px 18px rgba(35, 53, 89, .045);
        transition: border-color .16s ease, box-shadow .16s ease;
    }
    div[data-testid="stVerticalBlockBorderWrapper"]:hover {
        border-color: #cbd5ea; box-shadow: 0 9px 24px rgba(35, 53, 89, .075);
    }
    .task-description { color: #4b5c75; line-height: 1.55; margin: -.25rem 0 .65rem; }
    .task-meta { display: flex; flex-wrap: wrap; gap: .45rem; margin: .2rem 0 .3rem; }
    .meta-chip {
        display: inline-block; padding: .3rem .6rem; border-radius: 8px;
        background: #f3f6fb; color: #52627b; font-size: .78rem;
    }
    .meta-chip strong { color: #34445e; }
    .status-pill {
        display: inline-block; padding: .35rem .65rem; border-radius: 999px;
        font-size: .74rem; font-weight: 700; white-space: nowrap;
    }
    .status-pending, .status-blocked { background: #f1f4f9; color: #59677d; }
    .status-completed { background: #e8f7ef; color: #177245; }
    .status-in_progress { background: #eaf0ff; color: #3158bf; }
    .status-failed, .status-rejected { background: #fff0ef; color: #b33a32; }
    .status-awaiting_approval { background: #fff5df; color: #916412; }
    [data-testid="stAlert"] { border-radius: 13px; }
    [data-testid="stExpander"] { border-color: var(--line); border-radius: 12px; background: #fff; }
    .empty-state {
        padding: 1.15rem 1.25rem; border: 1px solid var(--line); border-radius: 14px;
        background: rgba(255,255,255,.82); height: 100%;
    }
    .empty-number { color: #4567d5; font-size: .75rem; font-weight: 750; letter-spacing: .12em; }
    .empty-title { color: var(--ink); font-weight: 700; margin: .35rem 0; }
    .empty-copy { color: var(--muted); font-size: .88rem; line-height: 1.5; }
    .safety-note { color: #718096; font-size: .82rem; text-align: center; margin-top: 2rem; }
    @media (max-width: 640px) {
        .block-container { padding: 1.25rem 1rem 2rem; }
        .hero { padding: 1.6rem 1.35rem; border-radius: 19px; }
        .hero-mark { width: 54px; height: 54px; border-radius: 16px; font-size: 1.7rem; }
        .hero p { font-size: .92rem; }
    }
    </style>
    <div class="hero">
      <div class="hero-copy">
        <span class="hero-kicker">YOUR AI PLANNING COPILOT</span>
        <h1>Plan big. Start small.</h1>
        <p>Turn your goal into clear steps, with dependencies and safe local simulations.</p>
      </div>
      <div class="hero-mark" aria-hidden="true">🧭</div>
    </div>
    """,
    unsafe_allow_html=True,
)

st.markdown("### 01 &nbsp; Tell us what you want to achieve", unsafe_allow_html=True)
st.caption("Start with a goal. PlanPilot will break it into manageable, connected steps.")
goal = st.text_area(
    "What would you like to accomplish?",
    key="goal_input",
    height=120,
    placeholder="For example: Create a four-week plan to prepare for the TCS NQT...",
)
api_key = _api_key()
generate_col, key_note = st.columns([1.25, 3.75], vertical_alignment="center")
with generate_col:
    generate_clicked = st.button(
        "✦  Generate my plan",
        type="primary",
        disabled=not goal.strip() or not api_key,
        use_container_width=True,
    )
with key_note:
    if not api_key:
        st.info("Add GEMINI_API_KEY to a .env file or .streamlit/secrets.toml to generate a plan.")
if generate_clicked:
    with st.spinner("Breaking your goal into manageable tasks..."):
        try:
            generated_plan = create_plan(goal, api_key)
        except (RuntimeError, ValueError) as exc:
            st.error(f"Could not generate the plan: {exc}")
        else:
            if st.session_state.active_plan:
                for old_task in st.session_state.active_plan.tasks:
                    st.session_state.pop(f"select_{old_task.id}", None)
            _archive_active_plan()
            st.session_state.active_plan = generated_plan
            st.session_state.execution_logs = []
            st.session_state.plan_history.append(
                generated_plan.model_dump(mode="json")
            )
            st.session_state.selected_task_id = ""
            st.session_state.pop("last_stop_reason", None)
            st.rerun()

plan: Plan | None = st.session_state.active_plan

if plan is not None:
    st.divider()
    st.markdown("### 02 &nbsp; Your roadmap", unsafe_allow_html=True)
    st.caption(f"Goal: {escape(plan.goal)}")
    completed = sum(task.status == TaskStatus.COMPLETED for task in plan.tasks)
    progress = completed / len(plan.tasks)
    st.progress(progress, text=f"{completed} of {len(plan.tasks)} tasks completed ({progress:.0%})")

    counts = {
        TaskStatus.COMPLETED: completed,
        TaskStatus.PENDING: sum(task.status == TaskStatus.PENDING for task in plan.tasks),
        TaskStatus.FAILED: sum(task.status == TaskStatus.FAILED for task in plan.tasks),
        TaskStatus.BLOCKED: sum(task.status == TaskStatus.BLOCKED for task in plan.tasks),
    }
    metric_cols = st.columns(4)
    for column, status, label in zip(
        metric_cols,
        (TaskStatus.COMPLETED, TaskStatus.PENDING, TaskStatus.FAILED, TaskStatus.BLOCKED),
        ("Completed", "Pending", "Failed", "Blocked"),
    ):
        column.metric(label, counts[status])
    other_count = sum(
        task.status in (TaskStatus.AWAITING_APPROVAL, TaskStatus.REJECTED)
        for task in plan.tasks
    )
    if other_count:
        st.caption(
            f"Also: {sum(t.status == TaskStatus.AWAITING_APPROVAL for t in plan.tasks)} "
            f"awaiting approval · {sum(t.status == TaskStatus.REJECTED for t in plan.tasks)} rejected"
        )

    selected_task_id = st.session_state.selected_task_id
    for index, task in enumerate(plan.tasks, start=1):
        dependencies = ", ".join(task.dependencies) if task.dependencies else "None"
        is_ready = can_start_task(plan, task.id)
        with st.container(border=True):
            columns = st.columns([0.35, 4.2, 1.15], vertical_alignment="top")
            with columns[0]:
                st.checkbox(
                    f"Select task {task.id}",
                    key=f"select_{task.id}",
                    label_visibility="collapsed",
                    disabled=task.status in (
                        TaskStatus.IN_PROGRESS,
                        TaskStatus.AWAITING_APPROVAL,
                        TaskStatus.REJECTED,
                    ),
                    on_change=_select_task,
                    args=(task.id,),
                )
            with columns[1]:
                st.markdown(f"#### {index:02d} &nbsp; {escape(task.title)}", unsafe_allow_html=True)
                st.markdown(
                    f"<div class='task-description'>{escape(task.description)}</div>",
                    unsafe_allow_html=True,
                )
                st.markdown(
                    "<div class='task-meta'>"
                    f"<span class='meta-chip'><strong>Depends on</strong> &nbsp; {escape(dependencies)}</span>"
                    f"<span class='meta-chip'><strong>Output</strong> &nbsp; {escape(task.expected_output)}</span>"
                    "</div>",
                    unsafe_allow_html=True,
                )
                if task.output:
                    with st.expander("View simulated output"):
                        st.text(task.output)
                if task.status == TaskStatus.AWAITING_APPROVAL:
                    approve_col, reject_col = st.columns(2)
                    log_start = len(st.session_state.execution_logs)
                    if approve_col.button("Approve local simulation", key=f"approve_{task.id}"):
                        approve_task(plan, task.id, st.session_state.execution_logs)
                        _record_logs(st.session_state.execution_logs, log_start)
                        st.rerun()
                    if reject_col.button("Reject", key=f"reject_{task.id}"):
                        reject_task(plan, task.id, st.session_state.execution_logs)
                        _record_logs(st.session_state.execution_logs, log_start)
                        st.rerun()
            with columns[2]:
                st.markdown(
                    f"<span class='status-pill status-{task.status.value}'>"
                    f"{escape(_status_label(task.status))}</span>",
                    unsafe_allow_html=True,
                )
                if task.attempts:
                    st.caption(f"{task.attempts}/{MAX_ATTEMPTS_PER_TASK} attempts")
                if task.requires_approval:
                    st.caption("Human approval")
                if task.critical:
                    st.caption("Critical")
                if task.status not in (
                    TaskStatus.COMPLETED,
                    TaskStatus.REJECTED,
                    TaskStatus.AWAITING_APPROVAL,
                ):
                    st.caption("Ready to run" if is_ready else "Waiting on dependencies")

    run_col, run_all_col, reset_col = st.columns([1.5, 1.5, 1])
    with run_col:
        selected = st.session_state.selected_task_id
        selected_ready = bool(selected) and can_start_task(plan, selected)
        if st.button(
            "▶ Run selected task",
            disabled=not selected_ready,
            use_container_width=True,
        ):
            _run(selected)
            st.rerun()
    with run_all_col:
        if st.button(
            "▶ Run ready tasks",
            type="primary",
            disabled=all(task.status == TaskStatus.COMPLETED for task in plan.tasks),
            use_container_width=True,
        ):
            _run()
            st.rerun()
    with reset_col:
        if st.button("Reset plan", use_container_width=True):
            _archive_active_plan()
            for old_task in plan.tasks:
                st.session_state.pop(f"select_{old_task.id}", None)
            st.session_state.active_plan = None
            st.session_state.execution_logs = []
            st.session_state.selected_task_id = ""
            st.session_state.pop("last_stop_reason", None)
            st.rerun()

    if "last_stop_reason" in st.session_state:
        st.info(
            f"Execution stopped after {st.session_state.last_steps} step(s): "
            f"{st.session_state.last_stop_reason}"
        )

    st.divider()
    st.markdown("### 03 &nbsp; Agent activity", unsafe_allow_html=True)
    st.caption("A transparent record of each decision, action, observation, and next step.")
    if st.session_state.execution_logs:
        for entry in reversed(st.session_state.execution_logs):
            with st.expander(
                f"{entry.timestamp[:19].replace('T', ' ')} · "
                f"{entry.task_id} · {entry.outcome.replace('_', ' ').title()}"
            ):
                st.text(f"Decision: {entry.decision_summary}")
                st.text(f"Selected action: {entry.selected_action}")
                st.text(f"Observation: {entry.observation}")
                st.text(f"Next step: {entry.next_step}")
    else:
        st.caption("No execution activity yet. Choose a ready task to start a local simulation.")

    st.download_button(
        "↓  Download plan & execution report",
        data=_report_json(),
        file_name="planpilot_report.json",
        mime="application/json",
        use_container_width=False,
    )
else:
    step_cols = st.columns(3)
    onboarding = (
        ("01", "Describe", "Write your goal in plain language. No special prompt format needed."),
        ("02", "Break it down", "Gemini turns it into actionable tasks and maps dependencies."),
        ("03", "Make progress", "Run safe local simulations and track each completed step."),
    )
    for column, (number, title, copy) in zip(step_cols, onboarding):
        with column:
            st.markdown(
                f"<div class='empty-state'><div class='empty-number'>{number} &nbsp; / &nbsp; HOW IT WORKS</div>"
                f"<div class='empty-title'>{title}</div><div class='empty-copy'>{copy}</div></div>",
                unsafe_allow_html=True,
            )

st.markdown(
    "<div class='safety-note'>Private by design · Text-only local simulations · "
    "No messages, generated code execution, or external account changes</div>",
    unsafe_allow_html=True,
)
