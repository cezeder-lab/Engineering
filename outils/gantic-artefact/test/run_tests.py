"""Headless checks of the Gantic artifact build against a fake claude.ai runtime.

Usage: python3 test/run_tests.py   (serves ../dist on a local port)
Prints one line per test and writes test/capture.png.
"""
import json
import pathlib
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
STUB = (ROOT / "test" / "stub_runtime.js").read_text()
PORT = 8765
URL = f"http://127.0.0.1:{PORT}/index.html"
WAIT_WRITES_S = 2.5  # debounce (0.8 s) + stub write latency, with margin

results = []
console_errors = []


def record(name, ok, proof):
    results.append((name, ok, proof))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {proof}", flush=True)


def new_page(browser, cfg):
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    ctx.add_init_script(f"window.__STUB_CFG = {json.dumps(cfg)};\n" + STUB)
    page = ctx.new_page()
    label = cfg.get("mode", "ok")
    page.on("console", lambda m: m.type == "error" and console_errors.append(f"[{label}] {m.text}"))
    page.on("pageerror", lambda e: console_errors.append(f"[{label}] pageerror {e}"))
    return ctx, page


def stubdb(page):
    return page.evaluate("JSON.parse(localStorage.getItem('__stubdb') || '{}')")


def db_log(page):
    return page.evaluate("window.__dbLog")


def wait_app(page, text):
    page.wait_for_selector(f"text={text}", timeout=15000)


def main():
    server = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1", "--directory", str(DIST)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(0.8)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True)

            # ---------------- Tests 1, 2, 3, 6 (+ dialogs, downloads) ----------
            ctx, page = new_page(browser, {"mode": "ok"})
            page.goto(URL)
            wait_app(page, "My first project")
            time.sleep(WAIT_WRITES_S)
            db = stubdb(page)
            proj_keys = [k for k in db if k.startswith("projects/")]
            pid = proj_keys[0].split("/")[1] if len(proj_keys) == 1 else None
            ok1 = (
                set(db) == {"gantic/meta", "gantic/templates", f"projects/{pid}"}
                and db[f"projects/{pid}"]["project"]["name"] == "My first project"
                and len(db[f"projects/{pid}"]["tasks"]) == 9
                and db["gantic/meta"]["projectIds"] == [pid]
                and db["gantic/meta"]["version"] == 5
                and "projects" not in db["gantic/meta"]["settings"]
                and "tasks" not in db["gantic/meta"]["settings"]
                and isinstance(db["gantic/meta"]["updatedAt"], int)
            )
            record("1 empty db -> default project written", ok1,
                   f"docs={sorted(db)}; tasks={len(db.get(f'projects/{pid}', {}).get('tasks', []))}; "
                   f"meta.version={db.get('gantic/meta', {}).get('version')}; writes={len(db_log(page))}")

            # Test 2: edit the store directly, reload, the UI must show the db values.
            target_task = db[f"projects/{pid}"]["tasks"][1]["name"]
            page.evaluate(
                """([pid]) => {
                  const all = JSON.parse(localStorage.getItem('__stubdb'));
                  const d = all['projects/' + pid];
                  d.project.name = 'Renamed from DB';
                  d.tasks[1].name = 'Task edited in DB';
                  localStorage.setItem('__stubdb', JSON.stringify(all));
                }""",
                [pid],
            )
            page.reload()
            wait_app(page, "Renamed from DB")
            time.sleep(WAIT_WRITES_S)
            h1 = page.locator("h1").first.inner_text()
            task_input = page.locator("input[value='Task edited in DB']")
            reload_writes = db_log(page)
            ok2 = h1 == "Renamed from DB" and task_input.count() == 1 and reload_writes == []
            record("2 values edited in db are shown after reload", ok2,
                   f"toolbar title='{h1}'; task input found={task_input.count()} (was '{target_task}'); "
                   f"writes after reload={len(reload_writes)}")

            # Test 3: one UI burst (rename + progress change) -> one write of the project doc only.
            page.evaluate("window.__dbLog = []")
            handle = task_input.first.element_handle()
            handle.fill("Renamed in UI")
            handle.press("Enter")
            t_action = page.evaluate("Date.now()")
            progress = page.locator("div[data-row-task-id] input[type=number][max='100']").first
            progress.fill("40")
            time.sleep(WAIT_WRITES_S)
            log3 = db_log(page)
            db = stubdb(page)
            names = [t["name"] for t in db[f"projects/{pid}"]["tasks"]]
            delay_ms = (log3[0]["t"] - t_action) if log3 else None
            ok3 = (
                len(log3) == 1
                and log3[0]["op"] == "set"
                and log3[0]["path"] == f"projects/{pid}"
                and "Renamed in UI" in names
                and delay_ms is not None and delay_ms >= 700
            )
            record("3 UI edit -> single debounced write of that project doc", ok3,
                   f"writes={[(e['op'], e['path']) for e in log3]}; first write {delay_ms} ms after action; "
                   f"'Renamed in UI' in db={'Renamed in UI' in names}")

            # Prompt replacement: Save as template (askText).
            def open_project_menu(name):
                row = page.locator("div.group").filter(has=page.locator(f"span:text-is('{name}')")).first
                row.hover()
                row.locator("button", has_text="⋯").click()

            open_project_menu("Renamed from DB")
            page.get_by_role("button", name="Save as template").click()
            dlg = page.get_by_role("dialog")
            dlg.locator("input").fill("Tpl A")
            dlg.get_by_role("button", name="Save").click()
            time.sleep(WAIT_WRITES_S)
            tpls = stubdb(page).get("gantic/templates", {}).get("templates", [])
            record("extra: prompt -> in-app text dialog (Save as template)",
                   len(tpls) == 1 and tpls[0]["name"] == "Tpl A",
                   f"templates in db={[t['name'] for t in tpls]}")

            # Downloads capability: JSON export and PNG export.
            page.get_by_role("button", name="Export ▾").click()
            page.get_by_role("button", name="Export project (.json)").click()
            page.get_by_role("button", name="Export ▾").click()
            page.get_by_role("button", name="Export as PNG image").click()
            time.sleep(3)
            dl = page.evaluate("window.__dlLog")
            record("extra: downloads capability used for exports",
                   any(f.endswith(".gantic.json") for f in dl) and any(f.endswith(".png") for f in dl),
                   f"saved filenames={dl}")

            # Test 6: create a project, delete it through the in-app dialog.
            page.locator("button[title='New project']").click()
            page.locator("input[placeholder='New project']").fill("Temp project")
            page.get_by_role("button", name="Create").click()
            time.sleep(WAIT_WRITES_S)
            db = stubdb(page)
            temp_ids = [k for k in db if k.startswith("projects/") and db[k]["project"]["name"] == "Temp project"]
            created = len(temp_ids) == 1
            open_project_menu("Temp project")
            page.get_by_role("button", name="Delete", exact=True).click()
            dlg = page.get_by_role("dialog")
            dialog_text = dlg.inner_text()
            dlg.get_by_role("button", name="Cancel").click()
            time.sleep(0.3)
            still_there = page.locator("span:text-is('Temp project')").count() == 1
            page.evaluate("window.__dbLog = []")
            open_project_menu("Temp project")
            page.get_by_role("button", name="Delete", exact=True).click()
            page.get_by_role("dialog").get_by_role("button", name="Delete").click()
            time.sleep(WAIT_WRITES_S)
            db = stubdb(page)
            log6 = db_log(page)
            gone = temp_ids and temp_ids[0] not in db
            meta_ids = db["gantic/meta"]["projectIds"]
            ok6 = (created and 'Delete project "Temp project"?' in dialog_text and still_there and gone
                   and temp_ids[0].split("/")[1] not in meta_ids
                   and ("delete", temp_ids[0]) in [(e["op"], e["path"]) for e in log6])
            record("6 project deletion via in-app dialog removes projects/<id>", ok6,
                   f"created={created}; dialog shows '{dialog_text.splitlines()[0] if dialog_text else ''}'; "
                   f"cancel kept project={still_there}; writes={[(e['op'], e['path']) for e in log6]}; "
                   f"doc gone={bool(gone)}; meta.projectIds={meta_ids}")

            seed = stubdb(page)
            page.keyboard.press("Escape")
            page.mouse.move(120, 760)
            time.sleep(0.3)
            page.screenshot(path=str(ROOT / "test" / "capture.png"))
            ctx.close()

            # ---------------- Test 4: read failure -> read-only ----------------
            ctx, page = new_page(browser, {"mode": "failget", "seed": seed})
            page.goto(URL)
            page.wait_for_selector("[data-storage-banner='readonly']", timeout=15000)
            banner = page.locator("[data-storage-banner]").inner_text()
            before = stubdb(page)
            page.get_by_role("button", name="+ Add task").first.click()
            first_name = page.locator("div[data-row-task-id] input:not([type])").first
            first_name.fill("Should not be saved")
            first_name.press("Enter")
            time.sleep(WAIT_WRITES_S)
            after = stubdb(page)
            log4 = db_log(page)
            ok4 = "Could not load saved data" in banner and log4 == [] and before == after == seed
            record("4 failed read -> read-only banner, no writes", ok4,
                   f"banner='{banner}'; writes={len(log4)}; db unchanged={before == after == seed}")
            ctx.close()

            # ---------------- Extra: document over 250 KiB is not written ------
            ctx, page = new_page(browser, {"mode": "ok", "seed": seed})
            page.goto(URL)
            wait_app(page, "Renamed from DB")
            time.sleep(WAIT_WRITES_S)
            page.evaluate("window.__dbLog = []")
            page.locator("button[title='Open details']").first.dispatch_event("click")
            area = page.locator("textarea")
            area.fill("x" * 300_000)
            area.evaluate("el => el.blur()")
            time.sleep(WAIT_WRITES_S)
            toast = page.locator("div.fixed.inset-x-0.bottom-6").inner_text() if page.locator("div.fixed.inset-x-0.bottom-6").count() else ""
            log_big = db_log(page)
            proj_paths = [k for k in seed if k.startswith("projects/")]
            after_big = stubdb(page)
            ok_big = (not any(e["path"].startswith("projects/") for e in log_big) and "too large" in toast
                      and all(after_big[k] == seed[k] for k in proj_paths))
            record("extra: >250 KiB document not written, explicit toast", ok_big,
                   f"writes={[(e['op'], e['path']) for e in log_big]} (meta = details panel/selection state); "
                   f"project doc unchanged={all(after_big[k] == seed[k] for k in proj_paths)}; "
                   f"toast='{toast.splitlines()[0] if toast else ''}'")
            ctx.close()

            # ---------------- Test 5: use('db') -> null -> local mode -----------
            ctx, page = new_page(browser, {"mode": "nulldb"})
            page.goto(URL)
            page.wait_for_selector("[data-storage-banner='local-fallback']", timeout=15000)
            banner = page.locator("[data-storage-banner]").inner_text()
            wait_app(page, "My first project")
            page.get_by_role("button", name="+ Add task").first.click()
            time.sleep(0.5)
            local = page.evaluate("JSON.parse(localStorage.getItem('gantic-storage') || 'null')")
            n_tasks = len(local["state"]["tasks"]) if local else 0
            ok5 = "Local mode: data saved in this browser only" in banner and n_tasks == 10 and stubdb(page) == {}
            record("5 db capability null -> local mode, app works", ok5,
                   f"banner='{banner}'; tasks in localStorage after 'Add task'={n_tasks}; stub db docs={len(stubdb(page))}")
            ctx.close()

            browser.close()
    finally:
        server.terminate()

    record("7 no console errors on these paths", not console_errors,
           f"{len(console_errors)} error(s)" + (f": {console_errors[:5]}" if console_errors else ""))
    return 0 if all(ok for _, ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
