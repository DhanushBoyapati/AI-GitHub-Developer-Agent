"""Entry point of the app. Start it with:  streamlit run main.py

Streamlit re-runs this whole file every time you click or type in the browser.
All the real work lives in app/ui/chat.py; this file only calls it.
"""
from app.ui.chat import render

render()
