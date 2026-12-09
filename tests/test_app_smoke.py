"""Headless smoke test of the whole Streamlit UI:  python tests/test_app_smoke.py"""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def run(sample):
    at = AppTest.from_file(APP, default_timeout=90)
    at.run()
    assert not at.exception, at.exception          # landing page
    at.button(key="lp_" + sample).click().run()
    assert not at.exception, at.exception          # full dashboard
    assert len(at.tabs) == 7
    return at


if __name__ == "__main__":
    for s in ("bank", "app"):
        at = run(s)
        print("OK dashboard renders for sample:", s, "| tabs:", len(at.tabs))
    at = run("bank")
    at.number_input(key="budget_Travel").set_value(5000).run()
    at.number_input(key="budget_total").set_value(40000).run()
    assert not at.exception, at.exception
    print("OK budgets accepted; alert banners:", sum('class="alert' in str(m.value) for m in at.markdown))
