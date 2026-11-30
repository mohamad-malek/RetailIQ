"""Shared filter widgets with a reliable reset.

Each filter group has a "generation" number that is part of its widget keys.
Resetting increments it, which creates fresh widgets at their defaults and
avoids conflicts between widget defaults and Session State.
"""

import streamlit as st


def _generation_key(scope):

    return f"{scope}_filter_generation"


def widget_key(scope, name):

    generation = st.session_state.setdefault(_generation_key(scope), 0)

    return f"{scope}_{name}_{generation}"


def _reset(scope):

    st.session_state[_generation_key(scope)] += 1


def reset_button(scope, changed):

    st.button(
        "Reset filters",
        icon=":material/restart_alt:",
        on_click=_reset,
        args=(scope,),
        disabled=not changed,
        width="stretch",
        key=f"{scope}_reset",
    )


def range_inputs(container, scope, name, label, step, number_format=None):
    """Optional minimum and maximum inputs; returns (minimum, maximum)."""

    low_box, high_box = container.columns(2)
    bounds = []

    for box, edge, word in [(low_box, "min", "min"), (high_box, "max", "max")]:
        bounds.append(
            box.number_input(
                f"{label} {word}",
                min_value=type(step)(0),
                value=None,
                step=step,
                format=number_format,
                placeholder="Any",
                key=widget_key(scope, f"{name}_{edge}"),
                persist_state="session",
            )
        )

    return tuple(bounds)
