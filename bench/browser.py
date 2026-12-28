"""Exercise the dashboard against a temporary local server, including trace download."""

import argparse
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from aislepilot.planner import label
from aislepilot.simulation import audit


def check_planner(page, port):
    """Exercise the UI against a recorded failure, without CI model inference."""
    url = f"http://127.0.0.1:{port}/planner"
    page.goto(url)
    expect(page.locator("#statusLine")).to_contain_text("Start Planner.cmd")
    expect(page.locator("#go")).to_be_disabled()
    folder = Path("results/planner")
    row = json.loads((folder / "traces.jsonl").read_text().splitlines()[0])
    meta = json.loads((folder / "manifest.json").read_text(encoding="utf8"))
    q = row["query"]
    names = [f["name"] for f in meta["games"][str(row["game"])]["files"]]

    def replay(route):
        body = route.request.post_data_json
        if body.get("list"):
            return route.fulfill(json={"files": names})
        assert all(q[k] == body[k] for k in q)
        decision = label(row["primary"], row["runs"]["loop"]["observations"])
        route.fulfill(json={**row, "system": meta["system"], "rule_from_loop_evidence": decision})

    page.route("**/api", replay)
    page.goto(url)
    for key, value in zip(("a", "b", "start", "radius"), [*q["ids"], q["start"], q["radius"]]):
        page.locator("#" + key).fill(str(value))
    page.locator("#go").click()
    expect(page.locator("#rows tr")).to_have_count(5)
    expect(page.locator("#guard")).to_contain_text("审查拦截")
    expect(page.locator("#readout")).to_contain_text("时差需要复核")
    page.locator("#result summary").first.click()
    for width in (1280, 390):
        page.set_viewport_size({"width": width, "height": 920})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
    page.unroute("**/api", replay)


def check_field(page, source):
    page.set_viewport_size({"width": 1400, "height": 940})
    page.goto(source)
    el = page.locator
    el("#dualOpen").click()
    el("#dualToy").click()
    expect(el("#dualMessage")).to_contain_text("稳定但相反 1")
    expect(el("#dualNote")).to_contain_text("3 种窗口裁剪")
    el("#dualRadius").fill("0.4")
    el("#dualForm button").click()
    expect(el("#dualMessage")).to_contain_text("零时差分歧 0")
    el("#dual .close").click()
    el(".toy").click()
    expect(el("#status")).to_have_text("时差敏感")
    el("#probe").select_option("1")
    expect(el("#dist")).to_have_text("0.7071 m")
    el("#skew").fill("0")
    el("#settings button").click()
    expect(el("#status")).to_have_text("全域命中")
    el("#play").click()
    el("#closest").click()
    expect(el("#dist")).to_have_text("0.0000 m")
    el("#files").set_input_files(
        {"name": "invalid.csv", "mimeType": "text/csv", "buffer": b"time,id,x,y\n0,A,,1"}
    )
    el("#submitFiles").click()
    expect(el("#error")).to_contain_text("invalid.csv")
    el("#files").set_input_files(
        {
            "name": "fleet.csv",
            "mimeType": "text/csv",
            "buffer": b"ms,bot,x,y\n0,A,0,0\n100,A,0,0\n0,B,1000,0\n100,B,1000,0",
        }
    )
    el("#timeUnit").select_option("ms")
    el("#lengthUnit").select_option("mm")
    el("#ctime").fill("ms")
    el("#cid").fill("bot")
    el("#submitFiles").click()
    expect(el("#status")).to_have_text("全域未达")
    expect(el("#dist")).to_have_text("1.0000 m")
    with page.expect_download() as ready:
        el("#export").click()
    report = json.loads(ready.value.path().read_bytes())
    assert report["pairs"][0]["probes"][0]["min"] == 1
    assert len(report["meta"]["files"][0]["sha256"]) == 64
    el("#gap").fill("0.01")
    el("#settings button").click()
    expect(el("#status")).to_have_text("无交集")
    expect(el("#play")).to_be_disabled()
    for width in (1280, 1024, 768, 390, 360):
        page.set_viewport_size({"width": width, "height": 920})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width


def exercise(port, screenshot, model, twin_screenshot=None):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_BIN"))
        page = browser.new_page(viewport={"width": 1440, "height": 1040}, locale="en-US")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(f"http://127.0.0.1:{port}/")
        el = page.locator
        expect(el("#diagnosis")).to_contain_text("T28")
        expect(el("#router")).to_contain_text("Qwen3" if model else "Commands")
        el("#recover").click()
        expect(el("#recovery")).to_contain_text("from 15 to 5 ticks", timeout=15000)
        el("#recovery summary").click()
        expect(el("#recovery tbody tr")).to_have_count(10)
        el("#recovery summary").click()
        page.evaluate("window.scrollTo({top:0,behavior:'instant'})")
        if screenshot:
            page.screenshot(path=screenshot, full_page=True)
        el("#play").click()
        expect(el("#tick")).not_to_contain_text("012")
        el("#play").click()
        el("#markers button").first.click()
        expect(el("#tick")).to_contain_text("012")
        el(".chips button").first.click()
        expect(el("#answer")).to_contain_text("11 → 8", timeout=20000)
        el("#answer button").click()
        expect(el("#incident")).to_contain_text("R2 paused")
        with page.expect_download() as download:
            el("#export").click()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "trace.json"
            download.value.save_as(path)
            data = json.loads(path.read_text())
            assert data["summary"]["points"] == 8
            assert audit(data) == 125
        el("#undo").click()
        expect(el("#incident")).not_to_contain_text("R2 paused")
        el("#request").fill("封闭 G1 10 步")
        el("#ask button").click()
        expect(el("#answer")).to_contain_text("G1", timeout=20000)
        for index in (2, 3):
            el(".chips button").nth(index).click()
            expect(el("#answer")).to_contain_text("Deadline", timeout=20000)
        el("#order").select_option("J03")
        expect(el("#diagnosis")).to_contain_text("T26")
        el("#policy").select_option("nearest")
        expect(el("#reason")).to_contain_text("fixed policy")
        el("#mode").select_option("clear")
        expect(el("#incident")).to_be_empty()
        el("#reset").click()
        expect(el("#tick")).to_contain_text("000")
        el("#next").click()
        expect(el("#tick")).not_to_contain_text("000")
        for width in (1280, 1024, 768, 390, 360):
            page.set_viewport_size({"width": width, "height": 920})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        for source in (
            f"http://127.0.0.1:{port}/twins",
            Path("docs/simulation-lab.html").resolve().as_uri(),
        ):
            page.set_viewport_size({"width": 1400, "height": 1070})
            page.goto(source)
            expect(el("#tick")).to_contain_text("T31")
            expect(el("#leftScore")).to_contain_text("9 pts")
            expect(el("#rightScore")).to_contain_text("15 pts")
            if twin_screenshot and source.startswith("file:"):
                page.screenshot(path=twin_screenshot, full_page=True)
            el("#history").click()
            expect(el("#leftScore")).to_contain_text("12 pts")
            expect(el("#rightScore")).to_contain_text("12 pts")
            el("#jump").click()
            el("#probe").click()
            expect(el("#prompt")).to_contain_text("higher")
            el("#again").click()
            expect(el("#probe")).to_be_enabled()
            el("#cases").select_option("4")
            expect(el("#eyebrow")).to_contain_text("20672")
            el("#probe").click()
            el("#probe").click()
            expect(el("#prompt")).to_contain_text("Abstain")
            el("#lang").click()
            expect(el("#prompt")).to_contain_text("仍有分歧")
            if source.startswith("http:"):
                el("#cases").select_option("5")
                expect(el("#eyebrow")).to_contain_text("SEED 8")
                el("#seed").fill("31")
                el("#end").select_option("125")
                el("#custom button").click()
                expect(el("#eyebrow")).to_contain_text("SEED 31")
            for width in (1280, 768, 390, 360):
                page.set_viewport_size({"width": width, "height": 920})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        check_field(page, f"http://127.0.0.1:{port}/field")
        check_field(page, Path("docs/twin-lab.html").resolve().as_uri())
        check_planner(page, port)
        assert not errors, errors
        browser.close()
        print("Replay, branch, undo, download, questions, diagnosis and 5 viewport checks passed.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshot")
    parser.add_argument("--twin-screenshot")
    parser.add_argument("--model")
    args = parser.parse_args()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    command = [sys.executable, "-m", "aislepilot", "serve", "--port", str(port)]
    if args.model:
        command += ["--model", args.model]
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL)
    try:
        for _ in range(1200):
            if process.poll() is not None:
                raise RuntimeError("Dashboard exited")
            with socket.socket() as probe:
                probe.settimeout(0.1)
                if probe.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.1)
        else:
            raise TimeoutError("Server failed to start")
        exercise(port, args.screenshot, args.model, args.twin_screenshot)
    finally:
        process.terminate()
        process.wait(timeout=10)


if __name__ == "__main__":
    main()
