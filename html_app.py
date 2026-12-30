"""Shows the offline HTML dashboard (docs/) as a public page. Made-up data only."""
import re
from pathlib import Path

import streamlit as st

DOCS = Path(__file__).parent / "docs"
st.set_page_config(page_title="BODS Job Dashboard", page_icon="📊", layout="wide")
st.html("<style>.stMainBlockContainer{padding:2.5rem 0 0}</style>")
page = (DOCS / "index.html").read_text(encoding="utf-8")
# Put the data files inside the page, because the frame cannot load them from disk
page = re.sub(r'<script src="(\w+\.js)"[^>]*></script>',
              lambda m: "<script>" + (DOCS / m[1]).read_text(encoding="utf-8") + "</script>", page)
st.iframe(page, height=1000)
