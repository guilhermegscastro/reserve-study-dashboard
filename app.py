"""Reserve Study Dashboard (Streamlit).

Educational model, not a certified reserve study. Calculations live in
engine.py; shared UI in ui.py; one small file per page in views/.

Run:  streamlit run app.py
"""

import streamlit as st

import ui

st.set_page_config(page_title="Reserve Study Dashboard", page_icon=":material/apartment:", layout="wide")
ui.setup()

pages = {
    "Inputs": [
        st.Page("views/components.py", title="Components", icon=":material/table_view:", default=True),
    ],
    "Plans": [
        st.Page("views/baseline.py", title="Baseline", icon=":material/horizontal_rule:"),
        st.Page("views/cushion.py", title="Safety cushion", icon=":material/shield:"),
        st.Page("views/funding_goal.py", title="Funding goal", icon=":material/flag:"),
        st.Page("views/compare.py", title="Compare", icon=":material/compare_arrows:"),
    ],
    "About": [
        st.Page("views/notes.py", title="Notes", icon=":material/menu_book:"),
    ],
}
st.navigation(pages, position="top").run()
