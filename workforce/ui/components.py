import re
import sqlite3
from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from workforce.database.activity import describe_change


def rupees(paise, compact=False):
    amount = abs(paise) / 100
    sign = '−' if paise < 0 else ''
    if compact and amount >= 10_000_000:
        return f'{sign}₹{amount / 10_000_000:,.2f} Cr'
    if compact and amount >= 100_000:
        return f'{sign}₹{amount / 100_000:,.2f} L'
    places = 2 if paise % 100 else 0
    return f'{sign}₹{amount:,.{places}f}'


def heading(title, subtitle):
    with st.container(key='page-heading', gap='xxsmall'):
        st.title(title, anchor=False)
        st.caption(subtitle)


def cards(items):
    html = []
    for label, value, detail, icon in items:
        html.append(
            '<section class="wf-card">'
            f'<div class="wf-card-top"><span>{escape(label)}</span>'
            f'<span class="wf-card-icon" aria-hidden="true">{escape(icon)}</span></div>'
            f'<strong>{escape(str(value))}</strong><small>{escape(detail)}</small></section>'
        )
    st.html(f'<div class="wf-cards">{"".join(html)}</div>')


def table(rows, columns, empty='No records to display.', key=None):
    if not rows:
        st.info(empty)
        return
    display = [{label: row.get(field) for field, label in columns.items()} for row in rows]
    st.dataframe(pd.DataFrame(display), hide_index=True, width='stretch', row_height=40, key=key)


def csv_download(label, rows, filename, key=None):
    if rows:
        frame = pd.DataFrame(rows)
        for column in frame.select_dtypes(include=['object', 'string']).columns:
            frame[column] = frame[column].map(csv_cell)
        st.download_button(label, frame.to_csv(index=False).encode('utf-8-sig'), filename,
                           'text/csv', key=key, icon=':material/download:', on_click='ignore')


def csv_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


def chart(rows, x, y, color=None, kind='bar', order=None, percentage=False):
    if not rows:
        st.caption('No activity for this period yet.')
        return
    frame = pd.DataFrame(rows)
    plot = alt.Chart(frame)
    plot = (plot.mark_line(point=True, strokeWidth=2.8, color='#1965d3') if kind == 'line'
            else plot.mark_bar(color='#1965d3', cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=26))
    encoding = {
        'x': alt.X(f'{x}:N', sort=order, title=None,
                   axis=alt.Axis(labelAngle=0, labelLimit=96,
                                 labelExpr="length(datum.label) > 12 ? split(datum.label, ' ') : datum.label")),
        'y': alt.Y(f'{y}:Q', title=y, scale=alt.Scale(domain=[0, 100]) if percentage else alt.Scale(zero=True),
                   axis=alt.Axis(tickCount=5)),
        'tooltip': list(frame.columns),
    }
    if color == 'Status':
        encoding['color'] = alt.Color(f'{color}:N', title=None,
                                     scale=alt.Scale(domain=['Present', 'Remote', 'On leave', 'Absent'],
                                                     range=['#1965d3', '#76a9f0', '#d0a656', '#c86c72']),
                                     legend=alt.Legend(orient='bottom'))
    plot = (plot.encode(**encoding).properties(height=235, background='transparent')
            .configure_view(stroke=None)
            .configure_axis(labelFont='Inter', titleFont='Inter', labelColor='#50647f', titleColor='#50647f',
                            labelFontSize=11, domain=False, tickSize=0, gridColor='#e5edf7', labelPadding=8)
            .configure_legend(labelFont='Inter', labelColor='#50647f'))
    st.altair_chart(plot, width='stretch', theme=None)


def choose(label, records, display, key=None, selected=None, optional=False, placeholder=None):
    options = {record['id']: display(record) for record in records}
    if optional:
        options = {None: 'None', **options}
    ids = list(options)
    index = ids.index(selected) if selected in ids else (0 if ids and placeholder is None else None)
    return st.selectbox(label, ids, index=index, format_func=options.__getitem__, key=key,
                        placeholder=placeholder or 'Choose an option')


def active_employees(employees, include=None):
    return [employee for employee in employees if employee['status'] == 'Active' or employee['id'] == include]


def employee_label(employee):
    return f"{employee['name']} · WF-{employee['id']:04d}"


def cleaned(value, label):
    value = value.strip()
    if not value:
        raise ValueError(f'{label} is required.')
    return value


def email_address(value, required=False):
    value = value.strip()
    if (required or value) and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):
        raise ValueError('Enter a valid email address.')
    return value


def save(action, message, constraint_message='This record conflicts with an existing record.'):
    try:
        with describe_change(message):
            action()
    except ValueError as exc:
        st.error(str(exc))
    except sqlite3.IntegrityError:
        st.error(constraint_message)
    else:
        st.session_state['notice'] = message
        st.rerun()
