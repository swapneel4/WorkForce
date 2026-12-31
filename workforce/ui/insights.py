from collections import Counter

import altair as alt
import pandas as pd
import streamlit as st

from workforce.ui.components import heading


def dashboard_heading(title, subtitle):
    with st.container(key='dashboard-banner'):
        heading(title, subtitle)


def dashboard_link(label, page, icon, key):
    st.button(label, key=key, icon=icon, width='stretch', on_click=st.session_state.update, args=({'page': page},))


def counts_by(rows, field, label, metric, options):
    counts = Counter(row[field] for row in rows)
    return [{label: option, metric: counts[option]} for option in options]


def chart_style(plot):
    return (plot.configure_view(stroke=None)
            .configure_axis(labelFont='Inter', titleFont='Inter', labelColor='#415b78', titleColor='#415b78',
                            labelFontSize=11, domain=False, tickSize=0, gridColor='#e0e9f5', labelPadding=8)
            .properties(background='transparent'))


def bars(rows, label, metric, *, key, order, colors=None, selectable=False, currency=False):
    if not any(row[metric] for row in rows):
        st.info('No matching activity to chart.')
        return None
    axis = alt.Axis(tickCount=5, format='~s' if currency else 'd', tickMinStep=1)
    if currency:
        axis.labelExpr = "'₹' + datum.label"
    plot = alt.Chart(pd.DataFrame(rows)).mark_bar(color='#2769c8', cornerRadiusEnd=6, size=22,
                                                 cursor='pointer' if selectable else 'default').encode(
        x=alt.X(metric, type='quantitative', title=None, axis=axis),
        y=alt.Y(label, type='nominal', sort=order, title=None, axis=alt.Axis(labelLimit=168)),
        tooltip=[alt.Tooltip(label, type='nominal'),
                 alt.Tooltip(metric, type='quantitative', format=',.2f' if currency else ',d')],
    ).properties(height=max(210, 29 * len(rows)))
    if colors:
        plot = plot.encode(color=alt.Color(label, type='nominal', legend=None, scale=alt.Scale(
            domain=list(colors), range=list(colors.values()))))
    if not selectable:
        st.altair_chart(chart_style(plot), key=key, width='stretch', theme=None)
        return None
    pick = alt.selection_point(name='pick', fields=[label], toggle=False, clear='dblclick', empty=True)
    plot = plot.add_params(pick).encode(opacity=alt.condition(pick, alt.value(1), alt.value(.28)))
    state = st.altair_chart(chart_style(plot), key=key, width='stretch', theme=None,
                            on_select='rerun', selection_mode='pick')
    selection = state.selection.get('pick', [])
    return selection[0].get(label) if selection else None


def trend(rows, label, metric, *, key, percentage=False):
    if not rows:
        st.info('No matching activity to chart.')
        return
    order = [row[label] for row in rows]
    plot = alt.Chart(pd.DataFrame(rows)).encode(
        x=alt.X(label, type='ordinal', sort=order, title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y(metric, type='quantitative', title=None,
                scale=alt.Scale(domain=[0, 100]) if percentage else alt.Scale(zero=True),
                axis=alt.Axis(tickCount=5, labelExpr="datum.label + '%'" if percentage else "'₹' + datum.label",
                              format='d' if percentage else '~s')),
        tooltip=[alt.Tooltip(label, type='ordinal'), alt.Tooltip(metric, type='quantitative', format=',.1f')],
    )
    fill = alt.Gradient(gradient='linear', x1=0, x2=0, y1=1, y2=0, stops=[
        alt.GradientStop(offset=0, color='#eaf3ff'), alt.GradientStop(offset=1, color='#a2caf9'),
    ])
    areas = plot.mark_area(interpolate='monotone', color=fill, opacity=.75)
    line = plot.mark_line(interpolate='monotone', color='#1765c5', strokeWidth=3,
                          point=alt.OverlayMarkDef(filled=True, color='#1765c5', size=58))
    st.altair_chart(chart_style((areas + line).properties(height=210)), key=key, width='stretch', theme=None)
