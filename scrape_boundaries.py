import argparse, os, sys, asyncio, re, time
from pathlib import Path
from playwright.async_api import async_playwright, TimeoutError as PWTimeoutError

# Heuristics for the "Download" control on the page.
DOWNLOAD_SELECTORS = [
    'button.cbv-download-btn',               # Specific selector for this site
    'a[download]',                           # <a download>
    'button:has-text("Download")',
    'a:has-text("Download")',
    'button[title*="Download" i]',
    'a[title*="Download" i]',
    '[class*="download" i]',
]

VIEW_BUTTON_SELECTOR = ".cbv-view-btn"
COUNTRY_SELECT = "select.cbv-country-select"
ADMIN_SELECT = "select.cbv-admin-level-select"

# Default fallback admin levels to try if options aren't present
DEFAULT_ADMIN_LEVELS = ["ADM0"]  # Only download country-level boundaries

def sanitize_filename(s: str) -> str:
    return re.sub(r'[^A-Za-z0-9_.-]+', '_', s).strip('_')

async def click_first_that_exists(page, selectors, timeout=4000):
    for sel in selectors:
        try:
            el = page.locator(sel).first
            await el.wait_for(state="visible", timeout=timeout)
            await el.click()
            return True
        except PWTimeoutError:
            continue
        except Exception:
            continue
    return False

async def ensure_selected(page, select_css, value):
    sel = page.locator(select_css)
    await sel.wait_for(state="visible")
    await sel.select_option(value=value)

async def get_options(page, select_css):
    sel = page.locator(select_css)
    await sel.wait_for(state="visible")
    # Return list of dicts {value, label}
    options = await sel.evaluate("""(node) => {
        return Array.from(node.options).map(o => ({ value: o.value, label: o.label || o.textContent.trim() }));
    }""")
    # Drop placeholder-like empty values
    return [o for o in options if o.get("value")]

async def main():
    ap = argparse.ArgumentParser(description="Auto-download country boundaries for all countries and ADM levels.")
    ap.add_argument("--url", required=True, help="Page URL with the selects and buttons.")
    ap.add_argument("--outdir", default="downloads", help="Directory to save downloads.")
    ap.add_argument("--headful", action="store_true", help="Run with a visible browser window.")
    ap.add_argument("--country-filter", help="Regex to limit countries by label or ISO (e.g. '^US|^CA$').")
    ap.add_argument("--skip-existing", action="store_true", help="Skip if file with same name already exists.")
    args = ap.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    async with async_playwright() as p:
        browser = await (p.chromium.launch(headless=not args.headful))
        ctx = await browser.new_context(accept_downloads=True)
        page = await ctx.new_page()
        
        # Set zoom to 70% to prevent footer ads from blocking buttons
        await page.goto(args.url, wait_until="domcontentloaded")
        await page.evaluate("document.body.style.zoom = '0.7'")

        # Wait for the country select to be populated with actual options
        # (not just the placeholder "Select a country")
        await page.wait_for_function(f"""
            () => {{
                const select = document.querySelector('{COUNTRY_SELECT}');
                if (!select) return false;
                const options = Array.from(select.options).filter(o => o.value);
                return options.length > 0;
            }}
        """, timeout=30000)

        # Grab all countries
        countries = await get_options(page, COUNTRY_SELECT)
        # Optionally filter
        if args.country_filter:
            rx = re.compile(args.country_filter, re.I)
            countries = [c for c in countries if rx.search(c["label"]) or rx.search(c["value"])]

        # Grab admin options if present; else use defaults
        try:
            admin_levels = [o["value"] for o in await get_options(page, ADMIN_SELECT)]
            if not admin_levels:
                admin_levels = DEFAULT_ADMIN_LEVELS
        except PWTimeoutError:
            admin_levels = DEFAULT_ADMIN_LEVELS

        print(f"Found {len(countries)} countries; admin levels to try: {admin_levels}", flush=True)

        total, ok, fail = 0, 0, 0

        for ci, country in enumerate(countries, 1):
            iso = country["value"].strip()
            label = country["label"].strip() or iso

            # Select country once per country loop
            try:
                await ensure_selected(page, COUNTRY_SELECT, iso)
            except Exception as e:
                print(f"[{ci}/{len(countries)}] {iso}: failed to select country: {e}", flush=True)
                fail += len(admin_levels)
                continue

            # Small debounce for any JS population that happens after changing country
            await page.wait_for_timeout(300)

            # Re-read admin-levels (some sites update available levels per country)
            try:
                current_levels = [o["value"] for o in await get_options(page, ADMIN_SELECT)]
                if not current_levels:
                    current_levels = admin_levels
            except PWTimeoutError:
                current_levels = admin_levels

            for adm in current_levels:
                total += 1
                fname_base = sanitize_filename(f"{iso}_{adm}")
                if args.skip_existing and any(Path(outdir).glob(fname_base + ".*")):
                    print(f"  - {iso} {adm}: skip (exists)")
                    ok += 1
                    continue

                try:
                    # Pick admin level
                    print(f"  - {iso} {adm}: selecting admin level...", flush=True)
                    await ensure_selected(page, ADMIN_SELECT, adm)

                    # Click "View Boundary" to apply selection
                    print(f"  - {iso} {adm}: clicking 'View Boundary' button...", flush=True)
                    try:
                        view_btn = page.locator(VIEW_BUTTON_SELECTOR).first
                        await view_btn.wait_for(state="visible", timeout=5000)
                        await view_btn.click()
                    except Exception as e:
                        print(f"  - {iso} {adm}: View button issue: {e}", flush=True)
                        # If missing, proceed—some pages auto-refresh
                        pass

                    # Wait for the download button to become visible
                    # (appears after the boundary is loaded on the map)
                    print(f"  - {iso} {adm}: waiting for download button to appear...", flush=True)
                    download_btn = page.locator(DOWNLOAD_SELECTORS[0]).first
                    await download_btn.wait_for(state="visible", timeout=20000)
                    print(f"  - {iso} {adm}: download button is visible!", flush=True)

                    # Click the download button to open the modal
                    print(f"  - {iso} {adm}: clicking download button to open modal...", flush=True)
                    await download_btn.click()

                    # Wait for the modal to appear and select full resolution
                    print(f"  - {iso} {adm}: waiting for resolution modal...", flush=True)
                    full_res_option = page.locator('label.cbv-resolution-option').filter(has_text="Full Resolution").first
                    await full_res_option.wait_for(state="visible", timeout=5000)
                    print(f"  - {iso} {adm}: selecting full resolution...", flush=True)
                    await full_res_option.click()

                    # Small delay after selecting resolution
                    await page.wait_for_timeout(300)

                    # Now click the actual download button in the modal
                    print(f"  - {iso} {adm}: clicking modal download button...", flush=True)
                    modal_download_btn = page.locator('button.cbv-modal-download').first
                    async with page.expect_download(timeout=15000) as dl_info:
                        await modal_download_btn.click()
                    download = await dl_info.value
                    suggested = download.suggested_filename or (fname_base + ".bin")
                    suffix = Path(suggested).suffix or ".bin"
                    save_path = outdir / f"{fname_base}{suffix}"
                    await download.save_as(str(save_path))
                    print(f"  ✓ {iso} {adm}: saved -> {save_path.name}")
                    ok += 1

                    # Close the modal by clicking Cancel or pressing Escape
                    print(f"  - {iso} {adm}: closing modal...", flush=True)
                    try:
                        # Try to press Escape to close the modal
                        await page.keyboard.press('Escape')
                        # Wait for modal to close
                        await page.wait_for_timeout(500)
                    except Exception:
                        # If that fails, try clicking the cancel button
                        try:
                            cancel_btn = page.locator('button.cbv-modal-cancel').first
                            await cancel_btn.click()
                            await page.wait_for_timeout(500)
                        except Exception:
                            pass

                    # Gentle pacing to be kind to the server
                    await page.wait_for_timeout(300)

                except PWTimeoutError:
                    print(f"  ✗ {iso} {adm}: timeout (view/download)", flush=True)
                    fail += 1
                except Exception as e:
                    print(f"  ✗ {iso} {adm}: {e}", flush=True)
                    fail += 1

        print(f"\nDone. Success: {ok}/{total} | Failed: {fail}")

        await ctx.close()
        await browser.close()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(130)
