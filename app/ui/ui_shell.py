"""Persistent Session Card + grouped sidebar nav for the "Warm Editorial
Workspace" UI redesign trial (2026-12-14). Preview only, built on the
ui/warm-editorial-workspace branch -- not yet committed to main.

Replaces the pattern (repeated separately on Practicum Logbook, Create
Training Scenario, Reported Blockers / Unassigned Submissions, and Training
Simulator) of asking "Your name" + "Your role" on every single page. Instead,
the sidebar carries ONE compact identity card: a name, a human-readable role
(mapped to the backend's existing role strings -- nothing in the schema or
role-check constraint changes), and the EN|SW language toggle. Every page
reads the same `st.session_state["session_user_id"]` instead of keeping its
own separate `*_id` slot.

This is additive, not a backend change: `get_or_create_teacher()` is the same
function every page already called, just called from one place now.
"""
from __future__ import annotations

import streamlit as st

from app.storage.plan_store import get_or_create_teacher

# Human-readable label -> backend role string. Order here is the order shown
# in the selectbox. "Trainer / Admin" covers both "trainer" and the
# trainer-facing "admin" pages loosely -- picking it resolves to "trainer",
# which is what Create Training Scenario needs; a mentor who also needs the
# Unassigned Submissions/Reported Blockers queues picks "Mentor / Lecturer".
ROLE_LABELS: list[tuple[str, str]] = [
    ("TTC Trainee", "ttc_trainee"),
    ("Mentor / Lecturer", "mentor"),
    ("Trainer / Admin", "trainer"),
]
_ROLE_BY_LABEL = dict(ROLE_LABELS)
_LABEL_BY_ROLE = {v: k for k, v in ROLE_LABELS}


def render_session_card(cursor_factory, t) -> tuple[str | None, str | None, str | None]:
    """Renders the Session Card at the top of the sidebar.

    `cursor_factory` is the app's `_cursor` context-manager factory (passed
    in rather than imported, to avoid a circular import with
    streamlit_app.py). `t` is the app's `_t(key, en_text)` translator.

    Returns (user_id, backend_role, display_name) -- each None until a name
    has been entered and saved at least once this session.
    """
    with st.container(key="card_session", border=True):
        st.markdown(f"**{t('session.title', 'Session')}**")
        name = st.text_input(
            t("session.your_name", "Your name"),
            value=st.session_state.get("session_name", ""),
            key="session_name_input",
        )
        current_role = st.session_state.get("session_role", "ttc_trainee")
        role_label = st.selectbox(
            t("session.your_role", "Your role"),
            [label for label, _ in ROLE_LABELS],
            index=[r for _, r in ROLE_LABELS].index(current_role)
            if current_role in _LABEL_BY_ROLE else 0,
            key="session_role_input",
        )
        if st.button(t("session.save", "Save"), key="session_save_btn",
                     use_container_width=True) and name.strip():
            with cursor_factory() as cur:
                uid = get_or_create_teacher(cur, name, role=_ROLE_BY_LABEL[role_label])
            st.session_state["session_user_id"] = uid
            st.session_state["session_name"] = name.strip()
            st.session_state["session_role"] = _ROLE_BY_LABEL[role_label]

        if st.session_state.get("session_user_id"):
            st.caption(
                t("session.active_as", "Active as {name} · {role}").format(
                    name=st.session_state["session_name"],
                    role=role_label,
                )
            )

        lang_choice = st.segmented_control(
            t("lang.toggle_label", "Language"), ["EN", "SW"],
            default="SW" if st.session_state.get("ui_language") == "sw" else "EN",
            key="session_lang_toggle",
        )
        new_language = "sw" if lang_choice == "SW" else "en"
        if new_language != st.session_state.get("ui_language"):
            st.session_state["ui_language"] = new_language
            st.rerun()

    return (
        st.session_state.get("session_user_id"),
        st.session_state.get("session_role"),
        st.session_state.get("session_name"),
    )


def render_grouped_nav(home_key: str, learn_items, facilitate_items, t, active_nav: str) -> None:
    """Renders the two labelled nav groups (LEARN & PRACTICE / FACILITATE &
    MANAGE) below the Session Card. Each item is (i18n_key, en_label, tab_id),
    same shape _MAIN_NAV_ITEMS / _SECONDARY_NAV_ITEMS already used."""
    if st.button(
        t("nav.home", "Home"), key="nav_btn_Home", use_container_width=True,
        type="primary" if active_nav == home_key else "secondary",
    ):
        st.session_state["active_nav"] = home_key
        st.rerun()

    st.caption(t("nav.group_learn", "LEARN & PRACTICE"))
    for key, en_label, tab in learn_items:
        if st.button(
            t(key, en_label), key=f"nav_btn_{tab}", use_container_width=True,
            type="primary" if active_nav == tab else "secondary",
        ):
            st.session_state["active_nav"] = tab
            st.rerun()

    st.divider()
    st.caption(t("nav.group_facilitate", "FACILITATE & MANAGE"))
    with st.container(border=True):
        for key, en_label, tab in facilitate_items:
            if st.button(
                t(key, en_label), key=f"nav_btn_{tab}", use_container_width=True,
                type="primary" if active_nav == tab else "secondary",
            ):
                st.session_state["active_nav"] = tab
                st.rerun()
