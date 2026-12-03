"""Play the whole demo in a real browser and take screenshots.

Start the app first (make dev), then run this with a Python that has Playwright:
    python scripts/rehearse.py
It resets session 3 before and after, so the demo is left ready to present.
"""
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screenshots"
URL = "http://localhost:5173"
RESET = urllib.request.Request(f"{URL}/api/participants/participant_01/reset", method="POST")
sys.stdout.reconfigure(encoding="utf-8")


def wait_for_server() -> None:
    for _ in range(60):
        try:
            urllib.request.urlopen(f"{URL}/api/participants", timeout=2)
            return
        except OSError:
            time.sleep(0.5)
    sys.exit("The app is not running. Start it with: make dev")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    wait_for_server()
    urllib.request.urlopen(RESET)
    problems: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: problems.append(f"CRASH {e}"))

        def shot(name: str, wait: float = 1.0) -> None:
            page.wait_for_timeout(int(wait * 1000))
            page.screenshot(path=str(OUT / f"{name}.png"))
            print("screenshot", name)

        page.goto(URL)
        page.wait_for_selector(".graphbox canvas")
        shot("1_participant_before", 5)
        page.get_by_role("button", name="How it works").click()
        page.wait_for_selector(".steps li")
        shot("2_how_before")
        page.get_by_role("button", name="Participant", exact=True).click()

        # Insights and the node drawer
        page.get_by_role("button", name="Show it").click()
        shot("3_loop", 4)
        page.get_by_role("button", name="Show everything").click()
        page.locator(".insight").first.get_by_role("button", name="See it").click()
        print("drawer opens with statements:", page.locator(".drawer .st").count() > 0)
        page.screenshot(path=str(OUT / "8_drawer.png"))
        page.locator(".drawer .dh button").click()

        # The wrong file must give a clear message, not a crash.
        page.set_input_files("input[type=file]", str(ROOT / "data/participant_01/session_02.md"))
        page.wait_for_selector(".run .error")
        print("wrong file message:", page.locator(".run .error").inner_text())
        page.get_by_role("button", name="Close").click()

        # The live step
        t = time.time()
        page.set_input_files("input[type=file]", str(ROOT / "data/participant_01/session_03.md"))
        page.wait_for_timeout(4000)
        shot("4_adding", 0)
        page.wait_for_selector(".diff", timeout=120_000)
        print(f"session 3 added in {time.time() - t:.0f} s")
        shot("5_participant_after", 5)
        page.get_by_role("button", name="How it works").click()
        page.wait_for_selector(".steps li")
        page.locator("summary", has_text="LO4").click()
        shot("6_how_after")
        page.get_by_role("button", name="Participant", exact=True).click()
        page.get_by_role("button", name="2D").click()
        shot("7_participant_2d", 5)
        page.get_by_role("button", name="Participant version (P3)").click()
        print("participant version notice:", page.locator(".draft").inner_text())
        page.get_by_role("button", name="Reset for rehearsal").click()
        page.wait_for_selector("button.add:not([disabled])")
        print("reset works:", page.get_by_role("button", name="Session 3").count() == 0)
        browser.close()
    print("browser errors:", problems or "none")


if __name__ == "__main__":
    main()
