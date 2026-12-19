"""Ten visible incidents, with a keyboard-accessible button for each row."""

import re
from pathlib import Path

import streamlit as st


_ROWS = st.components.v2.component(
    "triagelens.incidents",
    html='<div id="rows"></div>',
    css=Path(__file__).with_name("rows.css").read_text(encoding="utf-8"),
    js="""
    export default function ({parentElement, data, setTriggerValue}) {
      const root = parentElement.querySelector('#rows');
      const active = root.querySelector('button:focus')?.dataset.id;
      root.replaceChildren();
      function cell(row, text, kind) {
        const el = document.createElement('span');
        el.className = kind;
        el.textContent = text;
        row.append(el);
        return el;
      }
      const header = document.createElement('div');
      header.className = 'line head';
      ['Rank','Incident',data.metric,'Grade','Alerts',''].forEach(t => cell(header,t,''));
      root.append(header);
      for (const item of data.rows) {
        const row = document.createElement('button');
        row.className = 'line';
        row.dataset.id = item.id;
        row.setAttribute('aria-pressed', item.id === data.selected);
        cell(row, item.rank, item.review ? 'rank review' : 'rank');
        const title = cell(row, 'INC-' + item.id, 'title');
        cell(title, item.category, 'category');
        const score = cell(row, item.score.toFixed(3), 'score');
        if (data.metric === 'Priority') {
          const bar = cell(score, '', 'bar');
          bar.style.setProperty('--value', (item.score * 100) + '%');
        }
        cell(row,item.grade,'grade ' + item.grade);
        cell(row,item.alerts,'alerts');
        cell(row,'›','arrow').setAttribute('aria-hidden','true');
        row.setAttribute('aria-label', item.description);
        row.onclick = () => setTriggerValue('pick', {id:item.id, open:root.clientWidth < 520});
        root.append(row);
        if (active === row.dataset.id) row.focus({preventScroll:true});
      }
    }
    """,
)


def incident_rows(frame, selected, org_id, method):
    rows = []
    for record in frame.to_dict("records"):
        incident = int(record["Incident"])
        category = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", str(record["Category"]))
        grade = str(record["Predicted grade"])
        rank = int(record["Position"])
        review = bool(record["In review set"])
        description = f"Rank {rank}, incident {incident}, {category}, grade {grade}"
        rows.append(dict(id=incident, rank=rank, category=category, grade=grade,
                         score=float(record["Priority score"]), review=review,
                         alerts=f"{int(record['Alerts']):,}",
                         description=description + (", in review set" if review else "")))
    result = _ROWS(
        key="incident-rows",
        data={"rows": rows, "selected": selected, "metric": "Priority" if method == "TriageLens" else "Rarity"},
        on_pick_change=lambda: None,
    )
    pick = result.pick
    if pick and pick["id"] in frame.Incident.values and (pick["open"] or pick["id"] != selected):
        st.session_state.selected_incident = (int(org_id), int(pick["id"]))
        if pick["open"]:
            st.session_state.page = "Investigation"
        st.rerun()
