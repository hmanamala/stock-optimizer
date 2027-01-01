import os
import sys
import re
import json
import copy
import base64
import hashlib
import time
from collections import Counter
from js import XMLHttpRequest
import subprocess
from math import gcd
from datetime import datetime

import streamlit as st
import pandas as pd

# Always resolves to the directory where foam_optimizer.py lives (Downloads, Box, Desktop, etc.)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(SCRIPT_DIR, "per_projects_config.json")
FILE_PREFIX = "per_project_"

# Official Purdue Boilermaker Gold (#CFB991) Palette
PURDUE_GOLD = "#CFB991"
PURDUE_GOLD_BRIGHT = "#CFB991"
PURDUE_GOLD_LOGO = "#CFB991"
PURDUE_GOLD_DIM = "#8E6F3E"
BG_DARK = "#0D0D0D"
BG_PANEL = "#161616"
BG_CARD = "#1C1C1C"
BORDER_COL = "#2D2D2D"

# Distinct, high-legibility pastel palette for color-coding parts on sheet layouts
# Each entry: (hex_fill, hex_border, pdf_rgb_fill)
PART_COLOR_PALETTE = [
    ("#8AB4F8", "#2B5B9E", (0.541, 0.706, 0.973)),  # Soft Cornflower Blue
    ("#98E698", "#2D7A2D", (0.596, 0.902, 0.596)),  # Soft Mint Green
    ("#F7E3A1", "#8A6D1B", (0.969, 0.890, 0.631)),  # Soft Boilermaker Gold / Cream
    ("#E6857B", "#8C2D24", (0.902, 0.522, 0.482)),  # Soft Coral Red
    ("#C5A3FF", "#5B32A8", (0.773, 0.639, 1.000)),  # Soft Lavender Purple
    ("#88E2E2", "#1F7A7A", (0.533, 0.886, 0.886)),  # Soft Teal / Cyan
    ("#FBC28E", "#94531A", (0.984, 0.761, 0.557)),  # Soft Warm Peach
    ("#F4A6C1", "#8C2D52", (0.957, 0.651, 0.757)),  # Soft Rose Pink
]


# ==============================================================================
# VECTOR SVG HELPERS
# ==============================================================================
def svg_clean_text(val):
    """Sanitizes any text string for safe inline SVG rendering without entity issues."""
    s = str(val)
    s = s.replace("&", "+").replace("<", "(").replace(">", ")")
    return s


def svg_to_data_uri(svg_str):
    """Encodes an SVG string into a clean base64 data URI."""
    b64 = base64.b64encode(svg_str.strip().encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


def get_per_logo_img_tag(width=118, height=36, color=PURDUE_GOLD):
    """Pure vector SVG recreation of the split-stencil PER logo in #CFB991 Boilermaker Gold."""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 310 100" width="{width}" height="{height}" style="display:block;">'
        f'<g fill="{color}">'
        f'<path d="M 10,12 H 84 Q 98,12 98,26 V 32 H 10 Z" />'
        f'<path d="M 10,42 H 98 V 48 Q 98,64 82,64 H 32 V 90 H 10 Z" />'
        f'<rect x="114" y="12" width="86" height="20" />'
        f'<path d="M 114,42 H 200 V 60 H 136 V 71 H 200 V 90 H 114 Z" />'
        f'<path d="M 216,12 H 290 Q 304,12 304,26 V 32 H 216 Z" />'
        f'<path d="M 216,42 H 304 V 48 Q 304,63 288,63 H 274 L 304,90 H 276 L 248,63 H 238 V 90 H 216 Z" />'
        f'</g></svg>'
    )


def get_per_favicon_uri():
    """Square vector icon in #CFB991 Boilermaker Gold for the Chrome browser tab."""
    raw_svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="8 8 296 296">'
        f'<g fill="{PURDUE_GOLD}" transform="translate(0, 105)">'
        f'<path d="M 12,12 H 84 Q 98,12 98,26 V 32 H 12 Z" />'
        f'<path d="M 12,42 H 98 V 48 Q 98,64 82,64 H 34 V 90 H 12 Z" />'
        f'<rect x="114" y="12" width="84" height="20" />'
        f'<path d="M 114,42 H 198 V 60 H 136 V 71 H 198 V 90 H 114 Z" />'
        f'<path d="M 214,12 H 286 Q 300,12 300,26 V 32 H 214 Z" />'
        f'<path d="M 214,42 H 300 V 48 Q 300,63 284,63 H 270 L 300,90 H 272 L 244,63 H 236 V 90 H 214 Z" />'
        f'</g></svg>'
    )
    return svg_to_data_uri(raw_svg)


# ==============================================================================
# HELPER FUNCTIONS & FILE PERSISTENCE
# ==============================================================================
def clean_filename_slug(name_str, fallback="Batch_CutPlan"):
    """Converts a user Batch Name or Part Name into a clean, OS-safe filename slug."""
    if not name_str or not str(name_str).strip():
        return fallback
    s = re.sub(r'[<>:"/\\|?*]+', "", str(name_str).strip())
    s = re.sub(r"\s+", "_", s)
    return s[:60] or fallback


def sort_inventory_naturally(inventory_list):
    """Sorts inventory sheets naturally by ID (e.g., ID1, ID2, ..., ID10, ID10-R1)."""
    def sort_key(sheet):
        m = re.match(r"^([A-Za-z]+)(\d+)(?:-R(\d+))?$", str(sheet.get("id", "")))
        if m:
            prefix, num, rem_num = m.group(1), int(m.group(2)), int(m.group(3) or 0)
            return (0, prefix, num, rem_num, "")
        return (1, "", 0, 0, str(sheet.get("id", "")))

    return sorted(inventory_list, key=sort_key)


def to_tape_fraction(val):
    """Converts a decimal inch value to nearest 1/16" shop tape-measure fraction string."""
    if val <= 0:
        return '0"'
    whole = int(val)
    rem = abs(val - whole)
    sixteenths = int(round(rem * 16))
    if sixteenths == 16:
        whole += 1
        sixteenths = 0
    if sixteenths == 0:
        return f'{whole}"'
    g = gcd(sixteenths, 16)
    num = sixteenths // g
    den = 16 // g
    if whole > 0:
        return f'{whole}-{num}/{den}"'
    return f'{num}/{den}"'


def fmt_dim(val):
    """Returns a compact combined fraction + decimal string, e.g. '43-1/2\" (43.50\")' or '48\"'."""
    frac = to_tape_fraction(val)
    if abs(val - round(val)) < 1e-4:
        return f'{int(round(val))}"'
    return f'{frac} ({val:.2f}")'


def fmt_edge_num(val):
    """Compact number for inside-edge labeling (e.g. 48\" or 43.5\" or 23.75\")."""
    if abs(val - round(val)) < 1e-4:
        return f'{int(round(val))}"'
    s = f"{val:.3f}".rstrip("0").rstrip(".")
    return f'{s}"'


def infer_cut_mode(cut_seq_str):
    """Infers the exact guillotine cut mode from a saved cut_seq string (for legacy committed batches)."""
    s = str(cut_seq_str)
    if "0 Cuts Needed" in s:
        return "EXACT"
    if "Width already matches" in s:
        return "LENGTH_ONLY"
    if "Length already matches" in s:
        return "WIDTH_ONLY"
    if "Width First" in s or "Rip-Cut First" in s:
        return "WIDTH_FIRST"
    return "LENGTH_FIRST"


def project_to_filename(project_label):
    clean = re.sub(r"[^A-Za-z0-9_\-]", "_", project_label.strip())
    return os.path.join(SCRIPT_DIR, f"{FILE_PREFIX}{clean}.json")


# GitHub storage: the JSON files live in a private data repo
def cache():
    return st.session_state.setdefault("_gh", {})

def guest():
    return not json.load(open("gh.json"))["token"]

def gh(method, path, body=None, raw=False):
    cfg = json.load(open("gh.json"))
    x = XMLHttpRequest.new()
    url = f"https://api.github.com/repos/{cfg['repo']}/contents" + (f"/{path}" if path else "")
    if cfg["token"]:
        x.open(method, url + (f"?t={time.time()}" if method == "GET" else ""), False)
        x.setRequestHeader("Authorization", "Bearer " + cfg["token"])
        x.setRequestHeader("Accept", "application/vnd.github.raw+json" if raw else "application/vnd.github+json")
    else:
        # guests read the public files directly (no token, no API rate limit)
        x.open("GET", f"https://raw.githubusercontent.com/{cfg['repo']}/HEAD/{path}", False)
    x.send(json.dumps(body) if body else None)
    return x.status, x.responseText

def stop(msg):
    st.error(msg)
    st.stop()

def seen():
    return st.session_state.setdefault("_seen", {})

def read(path):
    if path in cache() and time.time() - seen().get(path, 0) < 30:
        return json.loads(cache()[path][1])
    code, text = gh("GET", path, raw=True)
    if code == 404:
        return None
    if code != 200:
        stop(f"Cannot read {path} from GitHub (error {code}). Nothing was changed.")
    raw = text.encode()
    cache()[path] = (hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest(), text)
    seen()[path] = time.time()
    return json.loads(text)

def write(path, data):
    sha, old = cache().get(path, (None, None))
    if old is not None and json.loads(old) == data:
        return
    if guest():
        stop("Guest view: sign in to save changes. Nothing was saved.")
    text = json.dumps(data, indent=4)
    body = {"message": f"Stock Optimizer: update {path}", "content": base64.b64encode(text.encode()).decode()}
    if sha:
        body["sha"] = sha
    code, res = gh("PUT", path, body)
    if code not in (200, 201):
        cache().pop(path, None)
        stop(f"NOT SAVED (GitHub error {code}). A teammate may have just changed this. Reload the page and redo your change.")
    cache()[path] = (json.loads(res)["content"]["sha"], text)
    seen()[path] = time.time()

def discover_projects():
    at, code, res = st.session_state.get("_list", (0, 200, "[]"))
    if not guest() and time.time() - at > 30:
        code, res = gh("GET", "")
        st.session_state["_list"] = (time.time(), code, res)
    if code != 200:
        stop(f"Cannot open the data repo (error {code}).")
    cfg = read("per_projects_config.json") or {}
    projects = cfg.get("projects", [])
    for f in json.loads(res):
        n = f["name"]
        if n.startswith(FILE_PREFIX) and n.endswith(".json") and n[len(FILE_PREFIX):-5] not in projects:
            projects.append(n[len(FILE_PREFIX):-5])
    if not projects:
        stop("No data found. If the data repo is private, sign in.")
    active = cfg.get("active_project")
    return projects, active if active in projects else projects[0]

def save_projects_config(projects, active_project):
    if guest():
        return
    write("per_projects_config.json", {"active_project": active_project, "projects": projects})

def load_project_db(name):
    d = read(os.path.basename(project_to_filename(name)))
    if d is None:
        stop(f"Data file for {name} is missing from the data repo.")
    for x in d.setdefault("inventory", []):
        x["material"] = x.get("material") or "Foam"
        for k in ("damaged", "high_density", "prepreg"):
            x.setdefault(k, False)
    for r in d.setdefault("part_history", []):
        for k, v in (("material", "Foam"), ("committed_by", ""), ("comment", ""), ("batch_name", "")):
            r.setdefault(k, v)
    d["project_name"] = name
    for k, v in (("drafts", []), ("last_operator_name", ""), ("settings", {"kerf": 0.25})):
        d.setdefault(k, v)
    return d

def save_project_db(name, data):
    write(os.path.basename(project_to_filename(name)), data)


# ==============================================================================
# IN-PLACE SHEET ID SWAP ENGINE (PRESERVES EXACT CUT LAYOUT & ORIENTATIONS)
# ==============================================================================
def get_pulled_sheets_in_plan(plan):
    """
    Identifies every distinct starting sheet pulled from inventory in `plan` (as opposed to
    intermediate remnants created mid-plan) and tracks all cut steps descending from each pulled sheet.
    """
    pulled_list = []
    pulled_map = {}
    remnant_to_pulled = {}

    for step_idx, c in enumerate(plan.get("executed_cuts_chronological", [])):
        bs = c["before_sheet"]
        bs_id = bs["id"]

        if bs_id in remnant_to_pulled:
            origin_id = remnant_to_pulled.pop(bs_id)
        else:
            origin_id = bs_id
            if origin_id not in pulled_map:
                entry = {
                    "pulled_id": origin_id,
                    "initial_sheet": copy.deepcopy(bs),
                    "cut_indices": [],
                    "part_layers": []
                }
                pulled_list.append(entry)
                pulled_map[origin_id] = entry

        pulled_map[origin_id]["cut_indices"].append(step_idx)
        pulled_map[origin_id]["part_layers"].append(f"{c['part_name']} (L{c['layer_num']})")

        for rem in c.get("cut_result", {}).get("remnant_objects", []):
            remnant_to_pulled[rem["id"]] = origin_id

    return pulled_list


def find_compatible_replacement_sheets(plan, target_pulled_id, inventory_list):
    """
    Returns all sheets in `inventory_list` that can replace `target_pulled_id` in `plan`
    without changing the cut plan layout:
      - Must not already be used in `plan`
      - Must match `material`, `thickness`, and `prepreg` status
      - Must have `length >= initial_sheet["length"]` and `width >= initial_sheet["width"]`
        (prioritizing exact dimension matches first, undamaged sheets first).
    """
    pulled_entries = get_pulled_sheets_in_plan(plan)
    target_entry = next((e for e in pulled_entries if e["pulled_id"] == target_pulled_id), None)
    if not target_entry:
        return []

    used_pulled_ids = {e["pulled_id"] for e in pulled_entries}
    used_root_ids = {pid.split("-R")[0] for pid in used_pulled_ids}
    init_s = target_entry["initial_sheet"]
    req_mat = str(init_s.get("material", plan.get("material", "Foam"))).lower()
    req_t = float(init_s["thickness"])
    req_l = float(init_s["length"])
    req_w = float(init_s["width"])
    req_pp = bool(init_s.get("prepreg", False))
    is_foam = (req_mat == "foam")

    candidates = []
    for s in inventory_list:
        sid = s["id"]
        if sid in used_pulled_ids or sid.split("-R")[0] in used_root_ids:
            continue
        if str(s.get("material", "Foam")).lower() != req_mat:
            continue
        if abs(float(s["thickness"]) - req_t) > 1e-4:
            continue
        if is_foam and bool(s.get("prepreg", False)) != req_pp:
            continue

        sl, sw = float(s["length"]), float(s["width"])
        # Check if replacement sheet can accommodate the starting sheet's orientation directly
        if sl >= req_l - 1e-4 and sw >= req_w - 1e-4:
            exact_size = (abs(sl - req_l) < 1e-3 and abs(sw - req_w) < 1e-3)
            candidates.append({
                "sheet": copy.deepcopy(s),
                "exact_size": exact_size,
                " transpose": False,
                "area_diff": round((sl * sw) - (req_l * req_w), 3)
            })
        elif sl >= req_w - 1e-4 and sw >= req_l - 1e-4:
            exact_size = (abs(sl - req_w) < 1e-3 and abs(sw - req_l) < 1e-3)
            sheet_copy = copy.deepcopy(s)
            sheet_copy["length"], sheet_copy["width"] = sw, sl
            candidates.append({
                "sheet": sheet_copy,
                "exact_size": exact_size,
                "transpose": True,
                "area_diff": round((sl * sw) - (req_l * req_w), 3)
            })

    # Sort: 1) Undamaged first, 2) Exact size match first, 3) Smallest area difference, 4) Natural ID
    candidates.sort(
        key=lambda c: (
            1 if c["sheet"].get("damaged", False) else 0,
            0 if c["exact_size"] else 1,
            c["area_diff"],
            c["sheet"]["id"]
        )
    )
    return candidates


def execute_locked_cut_on_sheet(sheet, cut_l, cut_w, rotated, cut_mode, kerf, existing_ids):
    """
    Executes a single guillotine cut on `sheet` using the EXACT locked `(cut_l, cut_w, rotated, cut_mode)`
    from the existing cut plan so the layout and cut sequence never change when swapping a sheet ID.
    """
    sl, sw = float(sheet["length"]), float(sheet["width"])
    need_l_cut = (sl - cut_l) > 1e-4
    need_w_cut = (sw - cut_w) > 1e-4
    num_cuts = (1 if need_l_cut else 0) + (1 if need_w_cut else 0)

    rem_l = max(0.0, round(sl - cut_l - kerf, 5)) if need_l_cut else 0.0
    rem_w = max(0.0, round(sw - cut_w - kerf, 5)) if need_w_cut else 0.0

    cut_l_frac = to_tape_fraction(cut_l)
    cut_w_frac = to_tape_fraction(cut_w)

    if not need_l_cut and not need_w_cut:
        chosen_rems = []
        actual_mode = "EXACT"
        cut_seq = f'0 Cuts Needed! Sheet is already exact size: {cut_l:.3f}" ({cut_l_frac}) x {cut_w:.3f}" ({cut_w_frac}).'
    elif need_l_cut and not need_w_cut:
        chosen_rems = [(rem_l, sw)] if rem_l > 0 else []
        actual_mode = "LENGTH_ONLY"
        cut_seq = (
            f'1 Cut Only (Width already matches {sw:.3f}"): '
            f'Panel Saw Cut @ Length = {cut_l:.3f}" [{cut_l_frac}] (kerf {kerf}") -> yields {cut_l:.3f}" x {cut_w:.3f}"'
        )
    elif need_w_cut and not need_l_cut:
        chosen_rems = [(sl, rem_w)] if rem_w > 0 else []
        actual_mode = "WIDTH_ONLY"
        cut_seq = (
            f'1 Cut Only (Length already matches {sl:.3f}"): '
            f'Panel Saw Cut @ Width = {cut_w:.3f}" [{cut_w_frac}] (kerf {kerf}") -> yields {cut_l:.3f}" x {cut_w:.3f}"'
        )
    elif cut_mode == "WIDTH_FIRST":
        r1 = (sl, rem_w) if rem_w > 0 else None
        r2 = (rem_l, cut_w) if rem_l > 0 else None
        chosen_rems = [r for r in [r1, r2] if r is not None and r[0] > 0 and r[1] > 0]
        actual_mode = "WIDTH_FIRST"
        cut_seq = (
            f'2 Cuts (Width First): 1) Cut @ Width = {cut_w:.3f}" [{cut_w_frac}] (kerf {kerf}") -> '
            f'2) Cut strip @ Length = {cut_l:.3f}" [{cut_l_frac}] -> yields {cut_l:.3f}" x {cut_w:.3f}"'
        )
    else:
        r1 = (rem_l, sw) if rem_l > 0 else None
        r2 = (cut_l, rem_w) if rem_w > 0 else None
        chosen_rems = [r for r in [r1, r2] if r is not None and r[0] > 0 and r[1] > 0]
        actual_mode = "LENGTH_FIRST"
        cut_seq = (
            f'2 Cuts (Length First): 1) Cut @ Length = {cut_l:.3f}" [{cut_l_frac}] (kerf {kerf}") -> '
            f'2) Cut strip @ Width = {cut_w:.3f}" [{cut_w_frac}] -> yields {cut_l:.3f}" x {cut_w:.3f}"'
        )

    chosen_rems.sort(key=lambda r: r[0] * r[1], reverse=True)
    remnant_dicts = []
    exact_id = sheet["id"]
    root_id = exact_id.split("-R")[0]

    for idx, (rl, rw) in enumerate(chosen_rems):
        if idx == 0:
            new_id = exact_id
        else:
            suffix = 1
            while f"{root_id}-R{suffix}" in existing_ids:
                suffix += 1
            new_id = f"{root_id}-R{suffix}"
            existing_ids.add(new_id)

        remnant_dicts.append({
            "id": new_id,
            "material": sheet.get("material", "Foam"),
            "length": round(rl, 4),
            "width": round(rw, 4),
            "thickness": float(sheet["thickness"]),
            "high_density": bool(sheet.get("high_density", False)),
            "prepreg": bool(sheet.get("prepreg", False)),
            "damaged": bool(sheet.get("damaged", False))
        })

    return {
        "cut_l": cut_l,
        "cut_w": cut_w,
        "rotated": rotated,
        "num_cuts": num_cuts,
        "cut_mode": actual_mode,
        "remnants_dims": chosen_rems,
        "cut_seq": cut_seq,
        "remnant_objects": remnant_dicts
    }


def swap_sheet_id_in_plan(plan, old_pulled_id, new_sheet_obj, all_inventory_ids, project_name):
    """
    Replaces `old_pulled_id` with `new_sheet_obj` inside `plan` while keeping the exact same
    cut sequence, piece positions, and orientations.
    """
    updated_plan = copy.deepcopy(plan)
    kerf = float(updated_plan.get("kerf", 0.25))
    pulled_entries = get_pulled_sheets_in_plan(updated_plan)
    target_entry = next((e for e in pulled_entries if e["pulled_id"] == old_pulled_id), None)
    if not target_entry:
        return None, f"Sheet '{old_pulled_id}' was not found in this cut plan."

    target_indices = set(target_entry["cut_indices"])
    existing_ids = set(all_inventory_ids)
    for c in updated_plan["executed_cuts_chronological"]:
        existing_ids.add(c["before_sheet"]["id"])
        for r in c["cut_result"].get("remnant_objects", []):
            existing_ids.add(r["id"])

    new_base_id = new_sheet_obj["id"]
    sub_pool = {new_base_id: copy.deepcopy(new_sheet_obj)}
    id_map = {old_pulled_id: new_base_id}

    for idx, c in enumerate(updated_plan["executed_cuts_chronological"]):
        if idx not in target_indices:
            continue

        old_bs_id = c["before_sheet"]["id"]
        mapped_id = id_map.get(old_bs_id)
        if not mapped_id or mapped_id not in sub_pool:
            return None, f"Could not map sub-cut on '{old_bs_id}' onto replacement sheet '{new_base_id}'."

        cur_sheet = sub_pool.pop(mapped_id)
        old_res = c["cut_result"]
        cut_l = float(old_res["cut_l"])
        cut_w = float(old_res["cut_w"])
        rotated = bool(old_res.get("rotated", False))
        cut_mode = old_res.get("cut_mode") or infer_cut_mode(old_res.get("cut_seq", ""))

        if float(cur_sheet["length"]) < cut_l - 1e-4 or float(cur_sheet["width"]) < cut_w - 1e-4:
            return None, (
                f"Replacement sheet '{new_base_id}' ({cur_sheet['length']}\"x{cur_sheet['width']}\") "
                f"is too small for step #{idx+1} ({cut_l}\"x{cut_w}\")."
            )

        new_res = execute_locked_cut_on_sheet(
            cur_sheet, cut_l, cut_w, rotated, cut_mode, kerf, existing_ids
        )

        old_rems = old_res.get("remnant_objects", [])
        new_rems = new_res.get("remnant_objects", [])
        for r_i, old_r in enumerate(old_rems):
            if r_i < len(new_rems):
                id_map[old_r["id"]] = new_rems[r_i]["id"]
        for nr in new_rems:
            sub_pool[nr["id"]] = copy.deepcopy(nr)

        c["before_sheet"] = copy.deepcopy(cur_sheet)
        c["cut_result"] = new_res

    # Sync updated sheet IDs and remnant objects into `parts_summary`
    for p_idx, part_sum in enumerate(updated_plan["parts_summary"]):
        pname = part_sum["part_name"]
        for lyr in part_sum["layers"]:
            l_num = lyr["layer_num"]
            matching_cut = next(
                (
                    c for c in updated_plan["executed_cuts_chronological"]
                    if c.get("part_idx", p_idx) == p_idx and c["part_name"] == pname and c["layer_num"] == l_num
                ),
                None
            )
            if matching_cut is None:
                matching_cut = next(
                    (
                        c for c in updated_plan["executed_cuts_chronological"]
                        if c["part_name"] == pname and c["layer_num"] == l_num
                    ),
                    None
                )
            if matching_cut is not None:
                bs = matching_cut["before_sheet"]
                res = matching_cut["cut_result"]
                lyr["source_id"] = bs["id"]
                lyr["material"] = bs.get("material", part_sum.get("material", "Foam"))
                lyr["before_length"] = bs["length"]
                lyr["before_width"] = bs["width"]
                lyr["before_thickness"] = bs["thickness"]
                lyr["high_density"] = bool(bs.get("high_density", False))
                lyr["prepreg"] = bool(bs.get("prepreg", False))
                lyr["damaged"] = bool(bs.get("damaged", False))
                lyr["rotated"] = bool(res.get("rotated", False))
                lyr["num_cuts"] = res.get("num_cuts", 2)
                lyr["cut_mode"] = res.get("cut_mode", "LENGTH_FIRST")
                lyr["cut_seq"] = res.get("cut_seq", "")
                lyr["remnants"] = copy.deepcopy(res.get("remnant_objects", []))

    used_dmg = sorted(list({
        c["before_sheet"]["id"]
        for c in updated_plan["executed_cuts_chronological"]
        if c["before_sheet"].get("damaged", False)
    }))
    updated_plan["used_damaged_ids"] = used_dmg
    updated_plan["formatted_text"] = format_batch_plan_text(updated_plan, project_name, [])
    return updated_plan, None


# ==============================================================================
# WHOLE-SHEET 2D GUILLOTINE LAYOUT RECONSTRUCTION ENGINE (FOR WEB & PDF)
# ==============================================================================
def build_sheet_layouts_from_plan(plan):
    """
    Reconstructs the exact 2D physical layout of every Parent Sheet pulled in `plan`.
    Coordinate Convention (matching shop reference diagrams):
      - Horizontal X-axis = Sheet Width (`W`, typically 48")
      - Vertical Y-axis   = Sheet Length (`L`, typically 96")
    """
    kerf = float(plan.get("kerf", 0.25))

    part_color_map = {}
    for idx, p in enumerate(plan.get("parts_summary", [])):
        pname = p.get("part_name", f"Part_{idx+1}")
        if pname not in part_color_map:
            part_color_map[pname] = idx % len(PART_COLOR_PALETTE)

    sheets_order = []
    sheets_map = {}
    active_subrects = {}

    for step_num, c in enumerate(plan.get("executed_cuts_chronological", []), start=1):
        bs = c.get("before_sheet", {})
        bs_id = str(bs.get("id", f"Sheet_{step_num}"))
        sl = float(bs.get("length", 96.0))
        sw = float(bs.get("width", 48.0))

        if bs_id in active_subrects:
            sub = active_subrects.pop(bs_id)
            root_key = sub["root_key"]
            rx, ry = sub["x"], sub["y"]
            r_sw, r_sl = sub["w"], sub["l"]
        else:
            root_key = bs_id
            if root_key in sheets_map:
                suffix = 2
                while f"{bs_id} (#{suffix})" in sheets_map:
                    suffix += 1
                root_key = f"{bs_id} (#{suffix})"

            rx, ry = 0.0, 0.0
            r_sw, r_sl = sw, sl
            sheets_order.append(root_key)
            sheets_map[root_key] = {
                "sheet_id": bs_id,
                "display_id": root_key,
                "material": bs.get("material", plan.get("material", "Foam")),
                "root_w": sw,
                "root_l": sl,
                "thickness": float(bs.get("thickness", 1.0)),
                "high_density": bool(bs.get("high_density", False)),
                "prepreg": bool(bs.get("prepreg", False)),
                "damaged": bool(bs.get("damaged", False)),
                "pieces": [],
                "cut_lines": [],
                "final_remnants": {}
            }

        res = c.get("cut_result", {})
        rot = bool(res.get("rotated", False))
        default_l = float(c.get("req_w" if rot else "req_l", 10.0))
        default_w = float(c.get("req_l" if rot else "req_w", 10.0))
        cut_l = float(res.get("cut_l", default_l))
        cut_w = float(res.get("cut_w", default_w))
        mode = res.get("cut_mode") or infer_cut_mode(res.get("cut_seq", ""))
        pname = str(c.get("part_name", "Part"))
        c_idx = part_color_map.get(pname, 0)
        tot_lyrs = int(c.get("total_layers_in_part", 1))
        l_num = int(c.get("layer_num", 1))
        pos_str = "BOT" if l_num == 1 else ("TOP" if l_num == tot_lyrs else "MID")

        sheets_map[root_key]["pieces"].append({
            "step_num": step_num,
            "part_name": pname,
            "layer_num": l_num,
            "total_layers": tot_lyrs,
            "pos_str": pos_str,
            "thickness": float(c.get("thickness", bs.get("thickness", 1.0))),
            "x": rx,
            "y": ry,
            "w": cut_w,
            "l": cut_l,
            "rotated": rot,
            "color_idx": c_idx
        })

        if bs_id in sheets_map[root_key]["final_remnants"]:
            del sheets_map[root_key]["final_remnants"][bs_id]

        need_l_cut = (r_sl - cut_l) > 1e-4
        need_w_cut = (r_sw - cut_w) > 1e-4
        rem_l = max(0.0, round(r_sl - cut_l - kerf, 5)) if need_l_cut else 0.0
        rem_w = max(0.0, round(r_sw - cut_w - kerf, 5)) if need_w_cut else 0.0

        candidate_subrects = []
        if mode == "EXACT" or (not need_l_cut and not need_w_cut):
            pass
        elif mode == "LENGTH_ONLY" or (need_l_cut and not need_w_cut):
            sheets_map[root_key]["cut_lines"].append({
                "x1": rx, "y1": ry + cut_l, "x2": rx + r_sw, "y2": ry + cut_l,
                "kerf": kerf, "order": 1, "orientation": "H", "fence_dim": cut_l
            })
            if rem_l > 0:
                candidate_subrects.append({
                    "l": rem_l, "w": r_sw, "x": rx, "y": ry + cut_l + kerf
                })
        elif mode == "WIDTH_ONLY" or (need_w_cut and not need_l_cut):
            sheets_map[root_key]["cut_lines"].append({
                "x1": rx + cut_w, "y1": ry, "x2": rx + cut_w, "y2": ry + r_sl,
                "kerf": kerf, "order": 1, "orientation": "V", "fence_dim": cut_w
            })
            if rem_w > 0:
                candidate_subrects.append({
                    "l": r_sl, "w": rem_w, "x": rx + cut_w + kerf, "y": ry
                })
        elif mode == "WIDTH_FIRST":
            sheets_map[root_key]["cut_lines"].append({
                "x1": rx + cut_w, "y1": ry, "x2": rx + cut_w, "y2": ry + r_sl,
                "kerf": kerf, "order": 1, "orientation": "V", "fence_dim": cut_w
            })
            sheets_map[root_key]["cut_lines"].append({
                "x1": rx, "y1": ry + cut_l, "x2": rx + cut_w, "y2": ry + cut_l,
                "kerf": kerf, "order": 2, "orientation": "H", "fence_dim": cut_l
            })
            if rem_w > 0:
                candidate_subrects.append({
                    "l": r_sl, "w": rem_w, "x": rx + cut_w + kerf, "y": ry
                })
            if rem_l > 0:
                candidate_subrects.append({
                    "l": rem_l, "w": cut_w, "x": rx, "y": ry + cut_l + kerf
                })
        else:  # LENGTH_FIRST
            sheets_map[root_key]["cut_lines"].append({
                "x1": rx, "y1": ry + cut_l, "x2": rx + r_sw, "y2": ry + cut_l,
                "kerf": kerf, "order": 1, "orientation": "H", "fence_dim": cut_l
            })
            sheets_map[root_key]["cut_lines"].append({
                "x1": rx + cut_w, "y1": ry, "x2": rx + cut_w, "y2": ry + cut_l,
                "kerf": kerf, "order": 2, "orientation": "V", "fence_dim": cut_w
            })
            if rem_l > 0:
                candidate_subrects.append({
                    "l": rem_l, "w": r_sw, "x": rx, "y": ry + cut_l + kerf
                })
            if rem_w > 0:
                candidate_subrects.append({
                    "l": cut_l, "w": rem_w, "x": rx + cut_w + kerf, "y": ry
                })

        candidate_subrects.sort(key=lambda sr: sr["l"] * sr["w"], reverse=True)
        rem_objs = res.get("remnant_objects", [])
        used_cand_indices = set()

        for rem_obj in rem_objs:
            rl = float(rem_obj["length"])
            rw = float(rem_obj["width"])
            matched_cand = None
            for c_i, cand in enumerate(candidate_subrects):
                if c_i in used_cand_indices:
                    continue
                if abs(cand["l"] - rl) < 1e-2 and abs(cand["w"] - rw) < 1e-2:
                    matched_cand = cand
                    used_cand_indices.add(c_i)
                    break
            if matched_cand is None:
                for c_i, cand in enumerate(candidate_subrects):
                    if c_i not in used_cand_indices:
                        matched_cand = cand
                        used_cand_indices.add(c_i)
                        break

            if matched_cand is not None:
                rem_id = rem_obj["id"]
                sub_entry = {
                    "id": rem_id,
                    "root_key": root_key,
                    "x": matched_cand["x"],
                    "y": matched_cand["y"],
                    "w": rw,
                    "l": rl
                }
                active_subrects[rem_id] = sub_entry
                sheets_map[root_key]["final_remnants"][rem_id] = sub_entry

    layouts = []
    for rk in sheets_order:
        s_data = sheets_map[rk]
        s_data["remnants_list"] = list(s_data["final_remnants"].values())
        layouts.append(s_data)
    return layouts


# ==============================================================================
# RETROACTIVE BATCH GROUPING & INVENTORY REVERSAL ENGINE
# ==============================================================================
def restore_cuts_to_inventory(inventory_list, cuts_chronological):
    """
    Mathematically reverses a list of executed cuts and restores the parent sheets to their
    exact pre-cut dimensions in `inventory_list`.
    """
    inv_map = {s["id"]: copy.deepcopy(s) for s in inventory_list}

    key = lambda x: (x["id"], round(float(x["length"]), 3), round(float(x["width"]), 3))
    made = Counter(key(r) for c in cuts_chronological for r in c["cut_result"].get("remnant_objects", []))
    used = Counter(key(c["before_sheet"]) for c in cuts_chronological)
    left = set(made - used)
    ids = {x["id"] for x in inventory_list}
    bad = {k[0] for k in left - {key(x) for x in inventory_list}}
    bad |= {k[0] for k in used - made if k[0] in ids - {x[0] for x in left}}
    if bad:
        names = {r.get("batch_name") or r.get("timestamp", "") for r in st.session_state.db_data["part_history"]
                 for l in r["layers"] if l["source_id"] in bad}
        st.error(f"Blocked: {', '.join(sorted(bad))} changed after this cut (later batch or manual edit). "
                 f"Batches that cut from these: {', '.join(sorted(names))}. Nothing was changed.")
        st.stop()

    born_secondary_ids = set()
    touched_ids = set()
    max_before_by_id = {}

    for c in cuts_chronological:
        bs = c["before_sheet"]
        bs_id = bs["id"]
        touched_ids.add(bs_id)
        area = float(bs["length"]) * float(bs["width"])
        if bs_id not in max_before_by_id or area > (
            float(max_before_by_id[bs_id]["length"]) * float(max_before_by_id[bs_id]["width"])
        ):
            max_before_by_id[bs_id] = copy.deepcopy(bs)

        for rem in c.get("cut_result", {}).get("remnant_objects", []):
            r_id = rem["id"]
            touched_ids.add(r_id)
            if r_id != bs_id:
                born_secondary_ids.add(r_id)

    for tid in touched_ids:
        if tid in inv_map:
            del inv_map[tid]

    for bs_id, bs_snap in max_before_by_id.items():
        if bs_id not in born_secondary_ids:
            inv_map[bs_id] = bs_snap

    return sort_inventory_naturally(list(inv_map.values()))


def build_plan_from_part_records(part_records, project_name, batch_name=""):
    """
    Reconstructs a complete batch (or single-part) cut plan dictionary from saved `part_history` records.
    """
    if not part_records:
        return None

    first_rec = part_records[0]
    mat_name = first_rec.get("material", "Foam")
    kerf = float(first_rec.get("kerf", 0.25))
    use_prepreg = bool(first_rec.get("use_prepreg", False))
    resolved_bname = batch_name or first_rec.get("batch_name") or ""

    raw_cuts = []
    for p_idx, rec in enumerate(part_records):
        tot_lyrs = len(rec.get("layers", []))
        for lyr in rec.get("layers", []):
            rot = bool(lyr.get("rotated", False))
            cut_l = rec["req_w"] if rot else rec["req_l"]
            cut_w = rec["req_l"] if rot else rec["req_w"]
            c_mode = lyr.get("cut_mode") or infer_cut_mode(lyr.get("cut_seq", ""))
            raw_cuts.append({
                "part_idx": p_idx,
                "part_name": rec["part_name"],
                "layer_num": lyr["layer_num"],
                "total_layers_in_part": tot_lyrs,
                "thickness": lyr["thickness"],
                "req_l": rec["req_l"],
                "req_w": rec["req_w"],
                "part_area": rec["req_l"] * rec["req_w"],
                "before_area": float(lyr["before_length"]) * float(lyr["before_width"]),
                "before_sheet": {
                    "id": lyr["source_id"],
                    "material": lyr.get("material", mat_name),
                    "length": float(lyr["before_length"]),
                    "width": float(lyr["before_width"]),
                    "thickness": float(lyr["before_thickness"]),
                    "high_density": bool(lyr.get("high_density", False)),
                    "prepreg": bool(lyr.get("prepreg", False)),
                    "damaged": bool(lyr.get("damaged", False))
                },
                "cut_result": {
                    "cut_l": cut_l,
                    "cut_w": cut_w,
                    "rotated": rot,
                    "num_cuts": lyr.get("num_cuts", 2),
                    "cut_mode": c_mode,
                    "cut_seq": lyr.get("cut_seq", ""),
                    "remnant_objects": copy.deepcopy(lyr.get("remnants", []))
                }
            })

    raw_cuts.sort(
        key=lambda c: (
            round(c["part_area"], 4),
            round(c["thickness"], 4),
            round(c["before_area"], 4),
            -c["part_idx"],
            -c["layer_num"]
        ),
        reverse=True
    )

    for i in range(len(raw_cuts)):
        for j in range(i + 1, len(raw_cuts)):
            ca, cb = raw_cuts[i], raw_cuts[j]
            cb_rems = {r["id"] for r in cb["cut_result"]["remnant_objects"]}
            if (
                ca["before_sheet"]["id"] in cb_rems
                and ca["before_sheet"]["id"] != cb["before_sheet"]["id"]
            ) or (
                ca["before_sheet"]["id"] == cb["before_sheet"]["id"]
                and cb["before_area"] > ca["before_area"] + 1e-4
            ):
                raw_cuts[i], raw_cuts[j] = raw_cuts[j], raw_cuts[i]

    used_dmg = sorted(list({
        c["before_sheet"]["id"] for c in raw_cuts if c["before_sheet"].get("damaged", False)
    }))

    plan = {
        "batch_name": resolved_bname,
        "material": mat_name,
        "kerf": kerf,
        "use_prepreg": use_prepreg,
        "timestamp": first_rec.get("timestamp", ""),
        "committed_by": first_rec.get("committed_by", ""),
        "comment": first_rec.get("comment", ""),
        "parts_summary": copy.deepcopy(part_records),
        "executed_cuts_chronological": raw_cuts,
        "used_damaged_ids": used_dmg
    }
    plan["formatted_text"] = format_batch_plan_text(plan, project_name, [])
    return plan


def group_part_history_into_batches(part_history, project_name):
    """
    Groups flat `db['part_history']` records into Committed Batches based on shared `batch_id` or `timestamp`.
    """
    batches_map = {}
    batch_order = []

    for orig_idx, rec in enumerate(part_history):
        b_key = rec.get("batch_id") or rec.get("timestamp") or f"single_{orig_idx}"
        if b_key not in batches_map:
            batches_map[b_key] = {
                "batch_key": b_key,
                "batch_name": rec.get("batch_name", "").strip(),
                "timestamp": rec.get("timestamp", ""),
                "material": rec.get("material", "Foam"),
                "kerf": rec.get("kerf", 0.25),
                "use_prepreg": rec.get("use_prepreg", False),
                "committed_by": rec.get("committed_by", ""),
                "comment": rec.get("comment", ""),
                "part_records": [],
                "orig_indices": []
            }
            batch_order.append(b_key)
        if not batches_map[b_key]["batch_name"] and rec.get("batch_name", "").strip():
            batches_map[b_key]["batch_name"] = rec.get("batch_name", "").strip()
        batches_map[b_key]["part_records"].append(rec)
        batches_map[b_key]["orig_indices"].append(orig_idx)

    grouped_list = []
    for b_num, b_key in enumerate(batch_order, start=1):
        b_obj = batches_map[b_key]
        b_obj["batch_num"] = b_num
        if not b_obj["batch_name"]:
            b_obj["batch_name"] = f"Batch_{b_num}"
        b_obj["batch_plan"] = build_plan_from_part_records(
            b_obj["part_records"], project_name, batch_name=b_obj["batch_name"]
        )
        grouped_list.append(b_obj)

    return list(reversed(grouped_list))


# ==============================================================================
# ZERO-DEPENDENCY NATIVE PDF VECTOR GENERATOR (WHOLE-SHEET NESTED LAYOUT)
# ==============================================================================
def pdf_draw_dim_horizontal(pdf, x1, x2, y_line_top, label_txt, text_above=True, rgb=(0.1, 0.1, 0.1), size=8.0, min_x=None):
    """Standalone & method helper for horizontal dimension callouts in PDF."""
    pdf.line(x1, y_line_top, x2, y_line_top, stroke_rgb=rgb, line_w=0.9)
    pdf.line(x1, y_line_top - 3.0, x1, y_line_top + 3.0, stroke_rgb=rgb, line_w=1.0)
    pdf.line(x2, y_line_top - 3.0, x2, y_line_top + 3.0, stroke_rgb=rgb, line_w=1.0)
    ty = (y_line_top - 3.5) if text_above else (y_line_top + size + 2.5)
    pdf.text_centered((x1 + x2) / 2.0, ty, label_txt, size=size, font="F2", rgb=rgb, min_x=min_x)


def pdf_draw_dim_vertical(pdf, x_line, y1_top, y2_top, label_txt, text_left=True, rgb=(0.1, 0.1, 0.1), size=8.0):
    """Standalone & method helper for vertical dimension callouts in PDF."""
    pdf.line(x_line, y1_top, x_line, y2_top, stroke_rgb=rgb, line_w=0.9)
    pdf.line(x_line - 3.0, y1_top, x_line + 3.0, y1_top, stroke_rgb=rgb, line_w=1.0)
    pdf.line(x_line - 3.0, y2_top, x_line + 3.0, y2_top, stroke_rgb=rgb, line_w=1.0)
    tx = (x_line - 6.5) if text_left else (x_line + 6.5)
    pdf.text_vertical_centered(tx, (y1_top + y2_top) / 2.0, label_txt, size=size, font="F2", rgb=rgb)


def pdf_draw_labeled_piece_box(
    pdf, rx, ry, rw, rh, w_in, l_in, title_line1, title_line2="",
    fill_rgb=(0.9, 0.9, 0.9), stroke_rgb=(0.1, 0.1, 0.1), text_rgb=(0.05, 0.05, 0.05), is_remnant=False
):
    """
    Draws a cut part layer or remnant rectangle in the exact style of the shop reference layout.
    """
    pdf.rect(rx, ry, rw, rh, fill_rgb=fill_rgb, stroke_rgb=stroke_rgb, line_w=1.1 if not is_remnant else 0.8)

    w_lbl = fmt_edge_num(w_in)
    l_lbl = fmt_edge_num(l_in)
    dim_rgb = (0.35, 0.35, 0.35) if is_remnant else (0.08, 0.08, 0.08)

    if rw >= 22 and rh >= 12:
        top_fs = 7.8 if (rw >= 46 and rh >= 24) else 6.5
        pdf.text_centered(
            rx + rw / 2.0, ry + top_fs + 2.0, w_lbl,
            size=top_fs, font="F2", rgb=dim_rgb, min_x=rx + 2, max_x=rx + rw - 2
        )

    if rh >= 22 and rw >= 12:
        left_fs = 7.8 if (rh >= 46 and rw >= 24) else 6.5
        cy_dim = ry + rh / 2.0
        pdf.text_vertical_centered(rx + left_fs * 0.75 + 2.0, cy_dim, l_lbl, size=left_fs, font="F2", rgb=dim_rgb)

    pad_l = 13.0 if rw >= 30 else 4.0
    pad_t = 12.0 if rh >= 28 else 2.0
    in_x = rx + pad_l
    in_y = ry + pad_t
    in_w = max(rw - pad_l - 3.0, 4.0)
    in_h = max(rh - pad_t - 3.0, 4.0)
    cx = in_x + in_w / 2.0
    cy = in_y + in_h / 2.0

    if rw < 18 or rh < 11:
        return

    rotate_center = (in_h > in_w * 1.35) and (in_w < 82)

    if rotate_center:
        max_len = max(len(title_line1), len(title_line2), 1)
        fs = min(8.8, max(5.8, (in_h - 6.0) / (max_len * 0.55)))
        if title_line2 and in_w >= 22:
            pdf.text_vertical_centered(cx - fs * 0.65, cy, title_line1, size=fs, font="F2", rgb=text_rgb)
            pdf.text_vertical_centered(cx + fs * 0.65, cy, title_line2, size=max(5.5, fs - 0.8), font="F1", rgb=text_rgb)
        else:
            combined = f"{title_line1} ({title_line2})" if (title_line2 and len(title_line1) + len(title_line2) + 3 <= in_h / 4.2) else title_line1
            pdf.text_vertical_centered(cx, cy, combined, size=fs, font="F2", rgb=text_rgb)
    else:
        max_len = max(len(title_line1), len(title_line2), 1)
        fs = min(8.8, max(5.8, (in_w - 6.0) / (max_len * 0.55)))
        if title_line2 and in_h >= 20:
            pdf.text_centered(cx, cy - 1.5, title_line1, size=fs, font="F2", rgb=text_rgb, min_x=in_x, max_x=in_x + in_w)
            pdf.text_centered(cx, cy + fs + 0.5, title_line2, size=max(5.5, fs - 0.8), font="F1", rgb=text_rgb, min_x=in_x, max_x=in_x + in_w)
        else:
            combined = f"{title_line1} {title_line2}".strip() if (title_line2 and len(title_line1) + len(title_line2) + 1 <= in_w / 4.2) else title_line1
            pdf.text_centered(cx, cy + fs * 0.35, combined, size=fs, font="F2", rgb=text_rgb, min_x=in_x, max_x=in_x + in_w)


class SimplePDFCanvas:
    """
    Lightweight, zero-dependency pure-Python PDF 1.4 vector & typography builder.
    """
    def __init__(self):
        self.page_w = 612.0
        self.page_h = 792.0
        self.pages = []
        self.current_cmds = []

    def new_page(self):
        if self.current_cmds:
            self.pages.append("\n".join(self.current_cmds))
        self.current_cmds = []

    def _y(self, y_top):
        return round(self.page_h - float(y_top), 2)

    def _esc(self, text):
        replacements = {
            "—": "-", "–": "-", "•": "*", "▪": "*", "→": "->", "×": "x",
            "±": "+/-", "⚠️": "[!]", "🚨": "[!!]", "🚫": "[X]", "✅": "[OK]",
            "📋": "", "🏷️": "", "🔒": ""
        }
        s = str(text)
        for k, v in replacements.items():
            s = s.replace(k, v)
        s = s.encode("ascii", "ignore").decode("ascii")
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    def rect(self, x, y_top, w, h, fill_rgb=None, stroke_rgb=None, line_w=1.0):
        pdf_y = self._y(y_top + h)
        cmds = ["q", f"{line_w:.2f} w"]
        if fill_rgb and stroke_rgb:
            cmds.append(f"{fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg")
            cmds.append(f"{stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG")
            cmds.append(f"{x:.2f} {pdf_y:.2f} {w:.2f} {h:.2f} re B")
        elif fill_rgb:
            cmds.append(f"{fill_rgb[0]:.3f} {fill_rgb[1]:.3f} {fill_rgb[2]:.3f} rg")
            cmds.append(f"{x:.2f} {pdf_y:.2f} {w:.2f} {h:.2f} re f")
        elif stroke_rgb:
            cmds.append(f"{stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG")
            cmds.append(f"{x:.2f} {pdf_y:.2f} {w:.2f} {h:.2f} re S")
        cmds.append("Q")
        self.current_cmds.append(" ".join(cmds))

    def line(self, x1, y1_top, x2, y2_top, stroke_rgb=(0, 0, 0), line_w=1.0, dashed=False):
        py1, py2 = self._y(y1_top), self._y(y2_top)
        cmds = ["q", f"{line_w:.2f} w", f"{stroke_rgb[0]:.3f} {stroke_rgb[1]:.3f} {stroke_rgb[2]:.3f} RG"]
        if dashed:
            cmds.append("[3 2] 0 d")
        cmds.append(f"{x1:.2f} {py1:.2f} m {x2:.2f} {py2:.2f} l S Q")
        self.current_cmds.append(" ".join(cmds))

    def text(self, x, y_top, txt, size=10, font="F1", rgb=(0, 0, 0)):
        py = self._y(y_top)
        esc_t = self._esc(txt)
        cmd = (
            f"q BT /{font} {size:.1f} Tf "
            f"{rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} rg "
            f"1 0 0 1 {x:.2f} {py:.2f} Tm ({esc_t}) Tj ET Q"
        )
        self.current_cmds.append(cmd)

    def text_centered(self, cx, y_top, txt, size=10, font="F1", rgb=(0, 0, 0), min_x=None, max_x=None):
        est_w = len(str(txt)) * size * 0.52
        x = cx - (est_w / 2.0)
        if min_x is not None:
            x = max(x, min_x)
        if max_x is not None:
            x = min(x, max_x - est_w)
        self.text(x, y_top, txt, size=size, font=font, rgb=rgb)

    def text_vertical_centered(self, cx, cy_top, txt, size=10, font="F1", rgb=(0, 0, 0)):
        est_w = len(str(txt)) * size * 0.52
        y_start_top = cy_top + (est_w / 2.0)
        py = self._y(y_start_top)
        px = cx + (size * 0.34)
        esc_t = self._esc(txt)
        cmd = (
            f"q BT /{font} {size:.1f} Tf "
            f"{rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} rg "
            f"0 1 -1 0 {px:.2f} {py:.2f} Tm ({esc_t}) Tj ET Q"
        )
        self.current_cmds.append(cmd)

    def dim_horizontal(self, x1, x2, y_line_top, label_txt, text_above=True, rgb=(0.1, 0.1, 0.1), size=8.0, min_x=None):
        pdf_draw_dim_horizontal(self, x1, x2, y_line_top, label_txt, text_above=text_above, rgb=rgb, size=size, min_x=min_x)

    def dim_vertical(self, x_line, y1_top, y2_top, label_txt, text_left=True, rgb=(0.1, 0.1, 0.1), size=8.0):
        pdf_draw_dim_vertical(self, x_line, y1_top, y2_top, label_txt, text_left=text_left, rgb=rgb, size=size)

    def draw_labeled_piece_box(
        self, rx, ry, rw, rh, w_in, l_in, title_line1, title_line2="",
        fill_rgb=(0.9, 0.9, 0.9), stroke_rgb=(0.1, 0.1, 0.1), text_rgb=(0.05, 0.05, 0.05), is_remnant=False
    ):
        pdf_draw_labeled_piece_box(
            self, rx, ry, rw, rh, w_in, l_in, title_line1, title_line2=title_line2,
            fill_rgb=fill_rgb, stroke_rgb=stroke_rgb, text_rgb=text_rgb, is_remnant=is_remnant
        )

    def build_bytes(self):
        if self.current_cmds:
            self.pages.append("\n".join(self.current_cmds))
            self.current_cmds = []

        if not self.pages:
            self.new_page()
            self.pages.append("")

        objects = []

        def add_obj(body_bytes):
            obj_id = len(objects) + 1
            objects.append(body_bytes)
            return obj_id

        add_obj(b"")  # 1: Catalog
        add_obj(b"")  # 2: Pages
        f1_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        f2_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        f3_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold /Encoding /WinAnsiEncoding >>")

        page_ids = []
        for p_content in self.pages:
            stream_bytes = p_content.encode("latin-1", errors="ignore")
            c_id = add_obj(
                f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1") +
                stream_bytes +
                b"\nendstream"
            )
            p_dict = (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 {f1_id} 0 R /F2 {f2_id} 0 R /F3 {f3_id} 0 R >> >> "
                f"/Contents {c_id} 0 R >>"
            ).encode("latin-1")
            p_id = add_obj(p_dict)
            page_ids.append(p_id)

        kids_str = " ".join([f"{pid} 0 R" for pid in page_ids])
        objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
        objects[1] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("latin-1")

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for idx, body in enumerate(objects, start=1):
            offsets.append(len(out))
            out.extend(f"{idx} 0 obj\n".encode("latin-1"))
            out.extend(body)
            out.extend(b"\nendobj\n")

        xref_pos = len(out)
        out.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
        out.extend(b"0000000000 65535 f \n")
        for off in offsets:
            out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

        out.extend(
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
        )
        return bytes(out)


def generate_cut_plan_pdf_bytes(plan, project_name, title_override=None):
    """
    Generates a Whole-Sheet Nested Cut Plan PDF (matching the side-by-side column layout).
    """
    pdf = SimplePDFCanvas()
    gold_rgb = (0.812, 0.725, 0.569)     # #CFB991 Boilermaker Gold
    dark_rgb = (0.08, 0.08, 0.08)        # #141414
    border_rgb = (0.68, 0.68, 0.68)
    red_rgb = (0.82, 0.14, 0.14)
    green_rgb = (0.08, 0.45, 0.18)
    blue_rgb = (0.10, 0.36, 0.72)

    mat_name = plan.get("material", "Foam")
    kerf = float(plan.get("kerf", 0.25))
    ts_str = plan.get("timestamp") or datetime.now().strftime("%Y-%m-%d %H:%M")
    op_by = plan.get("committed_by", "")
    op_comm = plan.get("comment", "")
    b_name = plan.get("batch_name", "").strip()

    sheet_layouts = build_sheet_layouts_from_plan(plan)

    def draw_page_header(subtitle):
        pdf.rect(24, 18, 564, 46, fill_rgb=dark_rgb, stroke_rgb=gold_rgb, line_w=1.5)
        pdf.rect(24, 18, 7, 46, fill_rgb=gold_rgb)
        main_hdr = title_override or (f"BATCH: {b_name}" if b_name else "SHEET CUT LAYOUT & SHOP TRAVELER")
        pdf.text(40, 35, f"PER  //  STOCK OPTIMIZER  —  {main_hdr}", size=11.2, font="F2", rgb=gold_rgb)
        pool_txt = (
            "PREPREG ONLY (Autoclave)" if (mat_name.lower() == "foam" and plan.get("use_prepreg"))
            else f"{mat_name} (Standard + High Density)"
        )
        by_txt = f"  |  By: {op_by}" if op_by else ""
        pdf.text(
            40, 48,
            f"Project: {project_name}  |  Pool: {pool_txt}  |  Blade Kerf Gap: {kerf:.3f}\" ({to_tape_fraction(kerf)})  |  Date: {ts_str}{by_txt}",
            size=8.0, font="F1", rgb=(0.92, 0.92, 0.92)
        )
        pdf.text(40, 59, subtitle, size=7.8, font="F2", rgb=gold_rgb)

    def draw_part_color_legend_and_pull_bar(y_start):
        y_cur = y_start
        pull_strs = [
            f"{sl_obj['sheet_id']} ({sl_obj['root_w']:g}\"x{sl_obj['root_l']:g}\"x{sl_obj['thickness']:g}\")"
            for sl_obj in sheet_layouts
        ]
        pdf.rect(24, y_cur, 564, 22, fill_rgb=(0.93, 0.97, 0.94), stroke_rgb=green_rgb, line_w=1.0)
        pdf.text(
            32, y_cur + 14.5,
            f"PULL {len(sheet_layouts)} SHEET(S) FROM RACK:   " + "   •   ".join(pull_strs)[:92],
            size=8.5, font="F2", rgb=green_rgb
        )
        y_cur += 27

        parts_list = plan.get("parts_summary", [])
        if parts_list:
            n_p = len(parts_list)
            rows_needed = (n_p + 3) // 4
            leg_h = 18 + rows_needed * 16
            pdf.rect(24, y_cur, 564, leg_h, fill_rgb=(0.97, 0.97, 0.97), stroke_rgb=border_rgb, line_w=0.8)
            pdf.text(32, y_cur + 12, "PART COLOR LEGEND (SAME COLOR = SAME PART):", size=7.8, font="F2", rgb=(0.2, 0.2, 0.2))
            for idx, p in enumerate(parts_list):
                col_i = idx % 4
                row_i = idx // 4
                sx = 32 + col_i * 138
                sy = y_cur + 17 + row_i * 15
                _, _, p_rgb = PART_COLOR_PALETTE[idx % len(PART_COLOR_PALETTE)]
                pdf.rect(sx, sy, 11, 10, fill_rgb=p_rgb, stroke_rgb=(0.15, 0.15, 0.15), line_w=0.7)
                lbl = f"{p['part_name']} ({p['req_l']:g}\"x{p['req_w']:g}\"x{p['stacked_h']:g}\" | {len(p['layers'])}L)"
                pdf.text(sx + 15, sy + 8.2, lbl[:24], size=7.5, font="F2", rgb=(0.1, 0.1, 0.1))
            y_cur += leg_h + 8

        if op_comm:
            pdf.rect(24, y_cur, 564, 18, fill_rgb=(1.0, 0.96, 0.86), stroke_rgb=gold_rgb, line_w=0.8)
            pdf.text(32, y_cur + 12.5, f"SHOP NOTE: {op_comm[:98]}", size=8.0, font="F2", rgb=(0.35, 0.24, 0.02))
            y_cur += 24

        return y_cur

    # ---------------- PAGES 1+: SIDE-BY-SIDE WHOLE-SHEET CUT LAYOUTS (2 SHEETS PER PAGE) ----------------
    sheets_per_page = 2
    total_sheets = len(sheet_layouts)

    for page_start in range(0, max(total_sheets, 1), sheets_per_page):
        pdf.new_page()
        page_sheets = sheet_layouts[page_start:page_start + sheets_per_page]
        draw_page_header(
            f"WHOLE-SHEET MARK & CUT LAYOUTS (SHEETS {page_start + 1}–{min(page_start + sheets_per_page, total_sheets)} OF {total_sheets}) — DRAW LINES WITH SHARPIE, THEN CUT ON PANEL SAW"
        )
        y_top = draw_part_color_legend_and_pull_bar(70) if page_start == 0 else 72

        col_w = 274.0
        col_gap = 16.0
        card_h = 768.0 - y_top

        for c_idx, s_lay in enumerate(page_sheets):
            cx_left = 24.0 + c_idx * (col_w + col_gap)
            cy_top = y_top

            pdf.rect(cx_left, cy_top, col_w, card_h, fill_rgb=(0.99, 0.99, 0.99), stroke_rgb=(0.55, 0.55, 0.55), line_w=1.1)
            pdf.rect(cx_left, cy_top, col_w, 26, fill_rgb=dark_rgb)

            grade_tag = " [PREPREG]" if s_lay["prepreg"] else (" [HIGH DENSITY]" if s_lay["high_density"] else "")
            pdf.text(
                cx_left + 8, cy_top + 11.5,
                f"PULL SHEET: {s_lay['display_id']}   ({s_lay['material']}{grade_tag})",
                size=9.2, font="F2", rgb=gold_rgb
            )
            pdf.text(
                cx_left + 8, cy_top + 22.0,
                f"Sheet Size: {fmt_dim(s_lay['root_w'])} W  x  {fmt_dim(s_lay['root_l'])} L  x  {fmt_dim(s_lay['thickness'])} Thick",
                size=7.8, font="F1", rgb=(0.9, 0.9, 0.9)
            )

            draw_pad_x = 18.0
            draw_pad_y = 38.0
            footer_space = 66.0
            avail_w = col_w - 2 * draw_pad_x - 14.0
            avail_h = card_h - draw_pad_y - footer_space - 14.0

            rw_in = max(s_lay["root_w"], 1.0)
            rl_in = max(s_lay["root_l"], 1.0)
            scale = min(avail_w / rw_in, avail_h / rl_in)

            sh_px_w = rw_in * scale
            sh_px_h = rl_in * scale
            sh_x = cx_left + (col_w - sh_px_w - 10.0) / 2.0
            sh_y = cy_top + draw_pad_y

            pdf.rect(sh_x, sh_y, sh_px_w, sh_px_h, fill_rgb=(1.0, 1.0, 1.0), stroke_rgb=(0.15, 0.15, 0.15), line_w=1.4)

            pdf_draw_dim_horizontal(
                pdf, sh_x, sh_x + sh_px_w, sh_y - 5.5,
                f"Sheet W: {fmt_edge_num(s_lay['root_w'])} ({to_tape_fraction(s_lay['root_w'])})",
                text_above=True, rgb=(0.2, 0.2, 0.2), size=7.5, min_x=cx_left + 4
            )
            pdf_draw_dim_vertical(
                pdf, sh_x + sh_px_w + 6.5, sh_y, sh_y + sh_px_h,
                f"Sheet L: {fmt_edge_num(s_lay['root_l'])} ({to_tape_fraction(s_lay['root_l'])})",
                text_left=False, rgb=(0.2, 0.2, 0.2), size=7.5
            )

            for rem in s_lay["remnants_list"]:
                rx_px = sh_x + rem["x"] * scale
                ry_px = sh_y + rem["y"] * scale
                rw_px = rem["w"] * scale
                rh_px = rem["l"] * scale
                pdf_draw_labeled_piece_box(
                    pdf, rx_px, ry_px, rw_px, rh_px,
                    w_in=rem["w"], l_in=rem["l"],
                    title_line1=f"Remnant {rem['id']}",
                    title_line2="SAVE OFFCUT",
                    fill_rgb=(0.92, 0.92, 0.92),
                    stroke_rgb=(0.55, 0.55, 0.55),
                    text_rgb=(0.35, 0.35, 0.35),
                    is_remnant=True
                )

            for pc in s_lay["pieces"]:
                px_x = sh_x + pc["x"] * scale
                px_y = sh_y + pc["y"] * scale
                px_w = pc["w"] * scale
                px_h = pc["l"] * scale
                _, _, fill_rgb = PART_COLOR_PALETTE[pc["color_idx"] % len(PART_COLOR_PALETTE)]

                lyr_badge = f"L{pc['layer_num']}/{pc['total_layers']} ({pc['pos_str']})"
                pdf_draw_labeled_piece_box(
                    pdf, px_x, px_y, px_w, px_h,
                    w_in=pc["w"], l_in=pc["l"],
                    title_line1=pc["part_name"],
                    title_line2=lyr_badge,
                    fill_rgb=fill_rgb,
                    stroke_rgb=(0.08, 0.08, 0.08),
                    text_rgb=(0.04, 0.04, 0.04),
                    is_remnant=False
                )

            for cl in s_lay["cut_lines"]:
                k_mid_x1 = sh_x + (cl["x1"] + (cl["kerf"] / 2.0 if cl["orientation"] == "V" else 0.0)) * scale
                k_mid_y1 = sh_y + (cl["y1"] + (cl["kerf"] / 2.0 if cl["orientation"] == "H" else 0.0)) * scale
                k_mid_x2 = sh_x + (cl["x2"] + (cl["kerf"] / 2.0 if cl["orientation"] == "V" else 0.0)) * scale
                k_mid_y2 = sh_y + (cl["y2"] + (cl["kerf"] / 2.0 if cl["orientation"] == "H" else 0.0)) * scale
                c_rgb = red_rgb if cl["order"] == 1 else blue_rgb
                pdf.line(k_mid_x1, k_mid_y1, k_mid_x2, k_mid_y2, stroke_rgb=c_rgb, line_w=1.2, dashed=True)

            fy = cy_top + card_h - footer_space + 4.0
            pdf.rect(cx_left + 6, fy, col_w - 12, footer_space - 10.0, fill_rgb=(0.96, 0.96, 0.96), stroke_rgb=border_rgb, line_w=0.7)
            pdf.text(
                cx_left + 12, fy + 11,
                f"SHARPIE LABELS TO WRITE ON {s_lay['sheet_id']} PIECES ({len(s_lay['pieces'])} Cut(s)):",
                size=7.4, font="F2", rgb=(0.1, 0.1, 0.1)
            )
            ly_f = fy + 22
            for pc in s_lay["pieces"][:3]:
                pdf.text(
                    cx_left + 12, ly_f,
                    f"• \"{pc['part_name']} — L{pc['layer_num']}/{pc['total_layers']} ({pc['pos_str']})\"  [{fmt_edge_num(pc['w'])} x {fmt_edge_num(pc['l'])}]",
                    size=7.0, font="F3", rgb=(0.05, 0.05, 0.05)
                )
                ly_f += 10.0
            if len(s_lay["pieces"]) > 3:
                pdf.text(cx_left + 12, ly_f, f"• (+ {len(s_lay['pieces']) - 3} more piece(s) labeled in diagram above)", size=6.8, font="F1", rgb=(0.3, 0.3, 0.3))
                ly_f += 9.5
            if s_lay["remnants_list"]:
                rem_summary = ", ".join([f"{r['id']} ({fmt_edge_num(r['w'])}x{fmt_edge_num(r['l'])})" for r in s_lay["remnants_list"]])
                pdf.text(cx_left + 12, fy + footer_space - 14.5, f"Save Offcut(s): {rem_summary[:48]}", size=7.0, font="F2", rgb=blue_rgb)

    # ---------------- FINAL PAGE: LAMINATE STACKING & CAM GLUE-LINE GUIDE ----------------
    pdf.new_page()
    draw_page_header("PART LAMINATE BONDING STACKUP (BOTTOM -> TOP) & CAM GLUE-LINE REFERENCE")
    y = 74

    pdf.text(24, y + 10, " EPOXY BONDING STACKUP ORDER (LAYER 1 IS ON THE BOTTOM / CNC BED) & CAM GLUE LINES:", size=9.5, font="F2", rgb=(0.1, 0.1, 0.1))
    y += 18

    for p_idx, p in enumerate(plan.get("parts_summary", []), start=1):
        n_lyrs = len(p["layers"])
        box_h = 46 + n_lyrs * 15 + (16 if p["glue_lines"] else 0)
        if y + box_h > 760:
            pdf.new_page()
            draw_page_header("PART LAMINATE BONDING STACKUP (CONTINUED)")
            y = 74

        _, _, p_rgb = PART_COLOR_PALETTE[(p_idx - 1) % len(PART_COLOR_PALETTE)]
        pdf.rect(24, y, 564, box_h, fill_rgb=(0.97, 0.97, 0.97), stroke_rgb=border_rgb, line_w=1.0)
        pdf.rect(24, y, 564, 22, fill_rgb=dark_rgb)
        pdf.rect(32, y + 5, 12, 12, fill_rgb=p_rgb, stroke_rgb=(1, 1, 1), line_w=0.8)
        pdf.text(
            50, y + 15,
            f"PART #{p_idx}: {p['part_name']}   |   Cut Footprint: {fmt_dim(p['req_l'])} L x {fmt_dim(p['req_w'])} W   |   Bonded Z: {p['stacked_h']:.3f}\" (Target Z: {p['req_h']:.3f}\")",
            size=9.0, font="F2", rgb=gold_rgb
        )

        ly = y + 35
        for l in p["layers"]:
            role = "BOTTOM / CNC BASE" if l["layer_num"] == 1 else ("TOP LAYER" if l["layer_num"] == n_lyrs else "MIDDLE LAYER")
            hd_str = " [HIGH DENSITY!]" if l.get("high_density") else ""
            pp_str = " [PREPREG]" if l.get("prepreg") else ""
            pdf.text(
                34, ly,
                f"[   ] Layer {l['layer_num']} of {n_lyrs} ({role:<17}): {fmt_dim(l['thickness'])} thick  |  Z: {l['z_bottom']:.3f}\" -> {l['z_top']:.3f}\"  |  From Sheet {l['source_id']}{hd_str}{pp_str}",
                size=8.3, font="F3", rgb=(0.1, 0.1, 0.1)
            )
            ly += 15

        if p["glue_lines"]:
            gl_str = ",  ".join([f"Z = {g:.3f}\" (Avoid {g-0.03:.3f}\"–{g+0.03:.3f}\")" for g in p["glue_lines"]])
            pdf.text(34, ly + 2, f"[X] CAM GLUE-LINE STEPDOWN AVOIDANCE:  {gl_str}", size=8.3, font="F2", rgb=red_rgb)

        y += box_h + 10

    return pdf.build_bytes()


# ==============================================================================
# CORE 3D MULTI-MATERIAL OPTIMIZATION & PANEL-SAW GUILLOTINE ENGINE
# ==============================================================================
def can_fit_2d(sheet, req_l, req_w):
    sl, sw = sheet["length"], sheet["width"]
    return (sl >= req_l - 1e-6 and sw >= req_w - 1e-6) or (sl >= req_w - 1e-6 and sw >= req_l - 1e-6)


def simulate_guillotine_cut(sheet, req_l, req_w, kerf, existing_ids, upcoming_reqs=None):
    """
    Simulates an edge-to-edge Panel Saw Guillotine Cut of `(req_l, req_w)` from `sheet`.
    """
    sl, sw = sheet["length"], sheet["width"]
    orientations = []
    if sl >= req_l - 1e-6 and sw >= req_w - 1e-6:
        orientations.append((req_l, req_w, False))
    if sl >= req_w - 1e-6 and sw >= req_l - 1e-6 and abs(req_l - req_w) > 1e-6:
        orientations.append((req_w, req_l, True))

    best_option = None
    upcoming_reqs = upcoming_reqs or []

    def count_upcoming_fits(rems_list):
        if not upcoming_reqs or not rems_list:
            return 0
        fits = 0
        for u_req in upcoming_reqs:
            ul, uw = u_req["req_l"], u_req["req_w"]
            for (rl, rw) in rems_list:
                if (rl >= ul - 1e-4 and rw >= uw - 1e-4) or (rl >= uw - 1e-4 and rw >= ul - 1e-4):
                    fits += 1
                    break
        return fits

    for cut_l, cut_w, rotated in orientations:
        need_l_cut = (sl - cut_l) > 1e-4
        need_w_cut = (sw - cut_w) > 1e-4
        num_cuts = (1 if need_l_cut else 0) + (1 if need_w_cut else 0)

        rem_l = max(0.0, round(sl - cut_l - kerf, 5)) if need_l_cut else 0.0
        rem_w = max(0.0, round(sw - cut_w - kerf, 5)) if need_w_cut else 0.0

        rem_a1 = (rem_l, sw) if rem_l > 0 else None
        rem_a2 = (cut_l, rem_w) if rem_w > 0 else None
        list_a = [r for r in [rem_a1, rem_a2] if r is not None and r[0] > 0 and r[1] > 0]
        max_area_a = max([r[0] * r[1] for r in list_a], default=0.0)
        fits_a = count_upcoming_fits(list_a)

        rem_b1 = (sl, rem_w) if rem_w > 0 else None
        rem_b2 = (rem_l, cut_w) if rem_l > 0 else None
        list_b = [r for r in [rem_b1, rem_b2] if r is not None and r[0] > 0 and r[1] > 0]
        max_area_b = max([r[0] * r[1] for r in list_b], default=0.0)
        fits_b = count_upcoming_fits(list_b)

        cut_l_frac = to_tape_fraction(cut_l)
        cut_w_frac = to_tape_fraction(cut_w)

        cut_mode = "NONE"
        if not need_l_cut and not need_w_cut:
            chosen_rems = []
            cut_mode = "EXACT"
            cut_seq = f'0 Cuts Needed! Sheet is already exact size: {cut_l:.3f}" ({cut_l_frac}) x {cut_w:.3f}" ({cut_w_frac}).'
            upcoming_fit_score = 0
        elif need_l_cut and not need_w_cut:
            chosen_rems = list_a
            cut_mode = "LENGTH_ONLY"
            cut_seq = (
                f'1 Cut Only (Width already matches {sw:.3f}"): '
                f'Panel Saw Cut @ Length = {cut_l:.3f}" [{cut_l_frac}] (kerf {kerf}") -> yields {cut_l:.3f}" x {cut_w:.3f}"'
            )
            upcoming_fit_score = fits_a
        elif need_w_cut and not need_l_cut:
            chosen_rems = list_b
            cut_mode = "WIDTH_ONLY"
            cut_seq = (
                f'1 Cut Only (Length already matches {sl:.3f}"): '
                f'Panel Saw Cut @ Width = {cut_w:.3f}" [{cut_w_frac}] (kerf {kerf}") -> yields {cut_l:.3f}" x {cut_w:.3f}"'
            )
            upcoming_fit_score = fits_b
        elif (fits_a, max_area_a) >= (fits_b, max_area_b):
            chosen_rems = list_a
            cut_mode = "LENGTH_FIRST"
            cut_seq = (
                f'2 Cuts (Length First): 1) Cut @ Length = {cut_l:.3f}" [{cut_l_frac}] (kerf {kerf}") -> '
                f'2) Cut strip @ Width = {cut_w:.3f}" [{cut_w_frac}] -> yields {cut_l:.3f}" x {cut_w:.3f}"'
            )
            upcoming_fit_score = fits_a
        else:
            chosen_rems = list_b
            cut_mode = "WIDTH_FIRST"
            cut_seq = (
                f'2 Cuts (Width First): 1) Cut @ Width = {cut_w:.3f}" [{cut_w_frac}] (kerf {kerf}") -> '
                f'2) Cut strip @ Length = {cut_l:.3f}" [{cut_l_frac}] -> yields {cut_l:.3f}" x {cut_w:.3f}"'
            )
            upcoming_fit_score = fits_b

        chosen_rems.sort(key=lambda r: r[0] * r[1], reverse=True)
        largest_single = chosen_rems[0][0] * chosen_rems[0][1] if chosen_rems else 0.0

        score = (-num_cuts, upcoming_fit_score, largest_single)
        if best_option is None or score > best_option["score"]:
            best_option = {
                "cut_l": cut_l,
                "cut_w": cut_w,
                "rotated": rotated,
                "num_cuts": num_cuts,
                "cut_mode": cut_mode,
                "remnants_dims": chosen_rems,
                "cut_seq": cut_seq,
                "largest_single": largest_single,
                "score": score
            }

    remnant_dicts = []
    exact_id = sheet["id"]
    root_id = exact_id.split("-R")[0]
    for idx, (rl, rw) in enumerate(best_option["remnants_dims"]):
        if idx == 0:
            new_id = exact_id
        else:
            suffix = 1
            while f"{root_id}-R{suffix}" in existing_ids:
                suffix += 1
            new_id = f"{root_id}-R{suffix}"
            existing_ids.add(new_id)

        remnant_dicts.append({
            "id": new_id,
            "material": sheet.get("material", "Foam"),
            "length": round(rl, 4),
            "width": round(rw, 4),
            "thickness": sheet["thickness"],
            "high_density": sheet.get("high_density", False),
            "prepreg": sheet.get("prepreg", False),
            "damaged": bool(sheet.get("damaged", False))
        })

    best_option["remnant_objects"] = remnant_dicts
    return best_option


def can_execute_draft_on_pool(draft, pool_dict):
    sim_map = {k: copy.deepcopy(v) for k, v in pool_dict.items()}
    plan = draft["plan_data"]

    for step_num, c in enumerate(plan["executed_cuts_chronological"], start=1):
        req_sheet_id = c["before_sheet"]["id"]
        if req_sheet_id not in sim_map:
            return False, f"Sheet '{req_sheet_id}' (needed for Op #{step_num}) was consumed or deleted."

        live_sheet = sim_map[req_sheet_id]
        exp_l, exp_w = c["before_sheet"]["length"], c["before_sheet"]["width"]

        if live_sheet["length"] < exp_l - 1e-4 or live_sheet["width"] < exp_w - 1e-4:
            return False, (
                f"Sheet '{req_sheet_id}' shrunk to {live_sheet['length']}\"x{live_sheet['width']}\" "
                f"(Draft expected {exp_l}\"x{exp_w}\")."
            )
        if live_sheet.get("damaged", False) and not c["before_sheet"].get("damaged", False):
            return False, f"Sheet '{req_sheet_id}' was marked as DAMAGED after this draft was saved."

        del sim_map[req_sheet_id]
        for rem in c["cut_result"]["remnant_objects"]:
            sim_map[rem["id"]] = copy.deepcopy(rem)

    return True, sim_map


def validate_all_drafts(db_data):
    running_map = {s["id"]: copy.deepcopy(s) for s in db_data["inventory"]}
    newly_invalidated = []

    for d in db_data["drafts"]:
        was_valid = d.get("is_valid", True)
        ok, result = can_execute_draft_on_pool(d, running_map)
        if ok:
            d["is_valid"] = True
            d["invalid_reason"] = ""
            running_map = result
        else:
            d["is_valid"] = False
            d["invalid_reason"] = result
            if was_valid:
                newly_invalidated.append(f"{d['draft_id']} ({d['name']}): {result}")

    return newly_invalidated


def get_projected_inventory_after_valid_drafts(db_data, exclude_draft_id=None):
    running_map = {s["id"]: copy.deepcopy(s) for s in db_data["inventory"]}
    reserved_sheet_ids = set()

    for d in db_data["drafts"]:
        if d["draft_id"] == exclude_draft_id:
            continue
        if d.get("is_valid", True):
            ok, next_map = can_execute_draft_on_pool(d, running_map)
            if ok:
                for c in d["plan_data"]["executed_cuts_chronological"]:
                    reserved_sheet_ids.add(c["before_sheet"]["id"].split("-R")[0])
                running_map = next_map

    return list(running_map.values()), reserved_sheet_ids


def get_thickness_candidates_for_part(avail_thicknesses, req_h, allow_over):
    valid_combos = []
    max_layers = 16

    def dfs(idx, current_combo, current_sum):
        if abs(current_sum - req_h) <= 1e-4:
            valid_combos.append((list(current_combo), round(current_sum, 4)))
            return
        if current_sum > req_h + 1e-4:
            if allow_over:
                valid_combos.append((list(current_combo), round(current_sum, 4)))
            return
        if len(current_combo) >= max_layers or idx >= len(avail_thicknesses):
            return

        t = avail_thicknesses[idx]
        current_combo.append(t)
        dfs(idx, current_combo, current_sum + t)
        current_combo.pop()
        dfs(idx + 1, current_combo, current_sum)

    dfs(0, [], 0.0)
    valid_combos.sort(key=lambda item: (round(item[1] - req_h, 4), len(item[0])))
    return valid_combos


def analyze_upward_z_suggestions(db_data, parts_list, batch_material, use_prepreg, exclude_draft_id=None):
    projected_inv, _ = get_projected_inventory_after_valid_drafts(db_data, exclude_draft_id=exclude_draft_id)
    is_foam = (batch_material.lower() == "foam")

    pool = [
        s for s in projected_inv
        if s.get("material", "Foam").lower() == batch_material.lower()
        and (not is_foam or bool(s.get("prepreg")) == bool(use_prepreg))
        and not s.get("damaged", False)
    ]
    if not pool:
        pool = [
            s for s in db_data["inventory"]
            if s.get("material", "Foam").lower() == batch_material.lower()
            and (not is_foam or bool(s.get("prepreg")) == bool(use_prepreg))
        ]

    part_advisories = []

    for p_idx, part in enumerate(parts_list):
        req_l, req_w, req_h = part["length"], part["width"], part["height"]
        usable = [s for s in pool if can_fit_2d(s, req_l, req_w)]
        if not usable:
            continue

        thickness_counts = {}
        for s in usable:
            t = round(s["thickness"], 4)
            n_fit = max(
                int(s["length"] // req_l) * int(s["width"] // req_w),
                int(s["length"] // req_w) * int(s["width"] // req_l),
                1
            )
            thickness_counts[t] = thickness_counts.get(t, 0) + n_fit

        avail_t = sorted(thickness_counts.keys(), reverse=True)
        all_upward = []
        max_layers = 12

        def dfs_up(idx, combo, cur_sum):
            if cur_sum >= req_h - 1e-4:
                if cur_sum <= req_h + 2.5 + 1e-4:
                    all_upward.append((list(combo), round(cur_sum, 4)))
                return
            if len(combo) >= max_layers or idx >= len(avail_t):
                return

            t = avail_t[idx]
            used_of_t = sum(1 for x in combo if abs(x - t) < 1e-4)
            if used_of_t < thickness_counts[t]:
                combo.append(t)
                dfs_up(idx, combo, cur_sum + t)
                combo.pop()
            dfs_up(idx + 1, combo, cur_sum)

        dfs_up(0, [], 0.0)
        if not all_upward:
            continue

        exact_matches = [c for c in all_upward if abs(c[1] - req_h) <= 1e-4]
        exact_matches.sort(key=lambda x: len(x[0]))
        best_exact = exact_matches[0] if exact_matches else None

        by_height = {}
        for combo, tot_h in all_upward:
            if tot_h < req_h - 1e-4:
                continue
            if tot_h not in by_height or len(combo) < len(by_height[tot_h]):
                by_height[tot_h] = combo

        upward_options = []
        for tot_h in sorted(by_height.keys()):
            if tot_h <= req_h + 1e-4:
                continue
            combo = by_height[tot_h]
            delta_z = round(tot_h - req_h, 4)
            n_layers = len(combo)

            if best_exact is None:
                if not upward_options or n_layers < upward_options[-1]["n_layers"]:
                    upward_options.append({
                        "new_h": tot_h,
                        "delta_z": delta_z,
                        "n_layers": n_layers,
                        "combo": combo,
                        "reason": f'Exact {req_h:.3f}" not possible -> Increase by +{delta_z:.3f}" ({n_layers} layer{"s" if n_layers > 1 else ""})'
                    })
            else:
                exact_layers = len(best_exact[0])
                if n_layers < exact_layers and delta_z <= 1.75:
                    if not any(opt["n_layers"] <= n_layers for opt in upward_options):
                        saved_layers = exact_layers - n_layers
                        upward_options.append({
                            "new_h": tot_h,
                            "delta_z": delta_z,
                            "n_layers": n_layers,
                            "combo": combo,
                            "reason": f"Saves {saved_layers} layer(s) & glue line(s)! Drops from {exact_layers} -> {n_layers} layer(s)"
                        })

        if upward_options:
            part_advisories.append({
                "part_idx": p_idx,
                "part_name": part["name"],
                "orig_h": req_h,
                "best_exact": best_exact,
                "upward_options": upward_options[:4]
            })

    return part_advisories


def try_global_2d_nesting(parts_list, chosen_combos, initial_pool, kerf, existing_ids):
    work_pool = [copy.deepcopy(s) for s in initial_pool]
    all_layer_requests = []

    for p_idx, part in enumerate(parts_list):
        combo, _ = chosen_combos[p_idx]
        sorted_t = sorted(combo, reverse=True)
        for l_num, thk in enumerate(sorted_t, start=1):
            all_layer_requests.append({
                "part_idx": p_idx,
                "part_name": part["name"],
                "req_l": part["length"],
                "req_w": part["width"],
                "layer_num": l_num,
                "total_layers_in_part": len(sorted_t),
                "thickness": thk,
                "area": part["length"] * part["width"]
            })

    all_layer_requests.sort(key=lambda r: (r["area"], r["thickness"]), reverse=True)

    executed_cuts = []
    for req_i, req in enumerate(all_layer_requests):
        candidates = [
            s for s in work_pool
            if abs(s["thickness"] - req["thickness"]) < 1e-4
            and can_fit_2d(s, req["req_l"], req["req_w"])
        ]
        if not candidates:
            return None

        def sheet_fit_priority(s):
            is_damaged_penalty = 1 if s.get("damaged", False) else 0
            exact_edge = (
                abs(s["length"] - req["req_l"]) < 1e-4 or
                abs(s["width"] - req["req_w"]) < 1e-4 or
                abs(s["length"] - req["req_w"]) < 1e-4 or
                abs(s["width"] - req["req_l"]) < 1e-4
            )
            return (is_damaged_penalty, s["length"] * s["width"], 0 if exact_edge else 1)

        candidates.sort(key=sheet_fit_priority)
        chosen_sheet = candidates[0]

        before_sheet_snapshot = copy.deepcopy(chosen_sheet)
        work_pool.remove(chosen_sheet)

        same_t_upcoming = [
            r for r in all_layer_requests[req_i + 1:]
            if abs(r["thickness"] - req["thickness"]) < 1e-4
        ]
        cut_res = simulate_guillotine_cut(
            chosen_sheet, req["req_l"], req["req_w"], kerf, existing_ids, upcoming_reqs=same_t_upcoming
        )
        for rem_obj in cut_res["remnant_objects"]:
            work_pool.append(rem_obj)

        executed_cuts.append({
            "part_idx": req["part_idx"],
            "part_name": req["part_name"],
            "layer_num": req["layer_num"],
            "total_layers_in_part": req["total_layers_in_part"],
            "thickness": req["thickness"],
            "req_l": req["req_l"],
            "req_w": req["req_w"],
            "before_sheet": before_sheet_snapshot,
            "cut_result": cut_res
        })

    parts_summary = []
    for p_idx, part in enumerate(parts_list):
        combo, total_h = chosen_combos[p_idx]
        p_cuts = [c for c in executed_cuts if c["part_idx"] == p_idx]
        p_cuts.sort(key=lambda c: c["layer_num"])

        z_cur = 0.0
        layers_detail = []
        glue_lines = []
        for idx, c in enumerate(p_cuts):
            z_bot = round(z_cur, 4)
            z_top = round(z_cur + c["thickness"], 4)
            if idx < len(p_cuts) - 1:
                glue_lines.append(z_top)
            layers_detail.append({
                "layer_num": c["layer_num"],
                "thickness": c["thickness"],
                "z_bottom": z_bot,
                "z_top": z_top,
                "source_id": c["before_sheet"]["id"],
                "material": c["before_sheet"].get("material", "Foam"),
                "before_length": c["before_sheet"]["length"],
                "before_width": c["before_sheet"]["width"],
                "before_thickness": c["before_sheet"]["thickness"],
                "high_density": c["before_sheet"].get("high_density", False),
                "prepreg": c["before_sheet"].get("prepreg", False),
                "damaged": c["before_sheet"].get("damaged", False),
                "rotated": c["cut_result"]["rotated"],
                "num_cuts": c["cut_result"]["num_cuts"],
                "cut_mode": c["cut_result"]["cut_mode"],
                "cut_seq": c["cut_result"]["cut_seq"],
                "remnants": c["cut_result"]["remnant_objects"]
            })
            z_cur = z_top

        parts_summary.append({
            "part_name": part["name"],
            "material": part.get("material", "Foam"),
            "req_l": part["length"],
            "req_w": part["width"],
            "req_h": part["height"],
            "stacked_h": total_h,
            "layers": layers_detail,
            "glue_lines": glue_lines
        })

    return {
        "parts_summary": parts_summary,
        "executed_cuts_chronological": executed_cuts,
        "remaining_pool": work_pool
    }


def solve_with_pool(parts_list, batch_material, kerf, use_prepreg, allow_over, sim_inv, existing_ids, project_name):
    part_candidates = {}
    for p_idx, part in enumerate(parts_list):
        usable_for_part = [s for s in sim_inv if can_fit_2d(s, part["length"], part["width"])]
        if not usable_for_part:
            return None, f"Part '{part['name']}' ({part['length']}\" x {part['width']}\") is larger than any available '{batch_material}' sheet in Project '{project_name}'."
        avail_t = sorted(list({round(s["thickness"], 4) for s in usable_for_part}), reverse=True)
        combos = get_thickness_candidates_for_part(avail_t, part["height"], allow_over)
        if not combos:
            return None, (
                f"Could not find an exact '{batch_material}' thickness stackup to reach Z={part['height']}\" for part '{part['name']}'.\n"
                f"Check the Smart Z-Height Increase Advisor above or enable 'Auto-Allow Over-Thickness Stack' in ⚙️ Saw & Offsets."
            )
        part_candidates[p_idx] = combos

    n_parts = len(parts_list)
    chosen_combos = [None] * n_parts
    best_solution = None

    tries = [0]

    def assign_and_nest(p_idx):
        nonlocal best_solution
        if tries[0] >= 300:
            return
        if p_idx == n_parts:
            tries[0] += 1
            candidate_sol = try_global_2d_nesting(parts_list, chosen_combos, sim_inv, kerf, existing_ids.copy())
            if candidate_sol is not None:
                dmg_count = sum(1 for c in candidate_sol["executed_cuts_chronological"] if c["before_sheet"].get("damaged", False))
                over_z = sum(p["stacked_h"] - p["req_h"] for p in candidate_sol["parts_summary"])
                total_layers = sum(len(p["layers"]) for p in candidate_sol["parts_summary"])
                sol_rank = (dmg_count, round(over_z, 4), total_layers)
                candidate_sol["sol_rank"] = sol_rank

                if best_solution is None or sol_rank < best_solution["sol_rank"]:
                    best_solution = candidate_sol
            return

        for combo, total_h in part_candidates[p_idx][:8]:
            chosen_combos[p_idx] = (combo, total_h)
            assign_and_nest(p_idx + 1)
            if best_solution is not None and best_solution["sol_rank"][0] == 0:
                return

    assign_and_nest(0)
    if best_solution is None:
        return None, f"Not enough total '{batch_material}' sheet area in Project '{project_name}' to cut all parts in this batch simultaneously."

    best_solution["material"] = batch_material
    best_solution["use_prepreg"] = use_prepreg
    best_solution["kerf"] = kerf
    return best_solution, None


def solve_two_pass_damage(db_data, parts_list, batch_material, kerf, use_prepreg, allow_over, source_inventory, project_name):
    is_foam = (batch_material.lower() == "foam")

    def belongs_to_target_pool(s):
        if s.get("material", "Foam").lower() != batch_material.lower():
            return False
        if is_foam and bool(s.get("prepreg")) != bool(use_prepreg):
            return False
        return True

    full_pool = [copy.deepcopy(s) for s in source_inventory if belongs_to_target_pool(s)]
    if not full_pool:
        return None, (
            f"No sheets available in Project '{project_name}' for Material = '{batch_material}'" +
            (f" ({'Prepreg' if use_prepreg else 'Non-Prepreg'})." if is_foam else ".")
        )

    healthy_pool = [copy.deepcopy(s) for s in full_pool if not bool(s.get("damaged", False))]
    all_existing_ids = {s["id"] for s in db_data["inventory"]} | {s["id"] for s in source_inventory}

    if healthy_pool:
        res_healthy, _ = solve_with_pool(parts_list, batch_material, kerf, use_prepreg, allow_over, healthy_pool, all_existing_ids, project_name)
        if res_healthy is not None:
            untouched_other = [copy.deepcopy(s) for s in source_inventory if not belongs_to_target_pool(s)]
            untouched_damaged = [copy.deepcopy(s) for s in full_pool if bool(s.get("damaged", False))]
            res_healthy["new_inventory"] = untouched_other + untouched_damaged + res_healthy["remaining_pool"]
            res_healthy["used_damaged_ids"] = []
            return res_healthy, None

    res_fallback, err_msg = solve_with_pool(parts_list, batch_material, kerf, use_prepreg, allow_over, full_pool, all_existing_ids, project_name)
    if res_fallback is not None:
        untouched_other = [copy.deepcopy(s) for s in source_inventory if not belongs_to_target_pool(s)]
        res_fallback["new_inventory"] = untouched_other + res_fallback["remaining_pool"]
        used_dmg = sorted(list({
            c["before_sheet"]["id"]
            for c in res_fallback["executed_cuts_chronological"]
            if c["before_sheet"].get("damaged", False)
        }))
        res_fallback["used_damaged_ids"] = used_dmg
        return res_fallback, None

    return None, err_msg


def apply_plan_directly_to_live_inventory(live_inventory, plan):
    sim_map = {s["id"]: copy.deepcopy(s) for s in live_inventory}
    for c in plan["executed_cuts_chronological"]:
        sid = c["before_sheet"]["id"]
        if sid not in sim_map:
            return False, None
        live_s = sim_map[sid]
        if live_s["length"] < c["before_sheet"]["length"] - 1e-4 or live_s["width"] < c["before_sheet"]["width"] - 1e-4:
            return False, None
        del sim_map[sid]
        for rem in c["cut_result"]["remnant_objects"]:
            if rem["id"] in sim_map:
                return False, None
            sim_map[rem["id"]] = copy.deepcopy(rem)
    return True, sort_inventory_naturally(list(sim_map.values()))


def solve_batch_cut_plan(db_data, parts_list, batch_material, kerf, use_prepreg, allow_over, project_name, active_draft_id=None):
    projected_inv, _ = get_projected_inventory_after_valid_drafts(db_data, exclude_draft_id=active_draft_id)
    has_other_drafts = any(d.get("is_valid", True) and d["draft_id"] != active_draft_id for d in db_data["drafts"])

    if has_other_drafts:
        res_proj, _ = solve_two_pass_damage(db_data, parts_list, batch_material, kerf, use_prepreg, allow_over, projected_inv, project_name)
        if res_proj is not None:
            ok_direct, direct_inv = apply_plan_directly_to_live_inventory(db_data["inventory"], res_proj)
            res_proj["respects_all_drafts"] = True
            res_proj["requires_draft_committed_first"] = not ok_direct
            res_proj["new_inventory"] = direct_inv if ok_direct else res_proj["new_inventory"]
            return res_proj, None

    res_raw, err_msg = solve_two_pass_damage(db_data, parts_list, batch_material, kerf, use_prepreg, allow_over, db_data["inventory"], project_name)
    if res_raw is not None:
        res_raw["respects_all_drafts"] = not has_other_drafts
        res_raw["requires_draft_committed_first"] = False
        return res_raw, None

    return None, err_msg


def format_batch_plan_text(plan, project_name, drafts, active_draft_id=None):
    lines = []
    mat_name = plan.get("material", "Foam")
    b_name = plan.get("batch_name", "").strip()
    b_hdr = f" — BATCH: {b_name}" if b_name else ""
    lines.append("================================================================================")
    lines.append(f"  SHEET LAYOUT & SHOP TRAVELER [PROJECT: {project_name}]{b_hdr} — MATERIAL: {mat_name.upper()}")
    lines.append("================================================================================")

    sheet_layouts = build_sheet_layouts_from_plan(plan)
    pull_ids = [s["sheet_id"] for s in sheet_layouts]

    lines.append(f"SHOP RACK PULL LIST — Pull & Mark Sheet ID(s): {', '.join(pull_ids)}")
    if b_name:
        lines.append(f"Batch Name     : {b_name}")
    lines.append(f"Panel Saw Kerf : {plan['kerf']:.3f}\" ({to_tape_fraction(plan['kerf'])})")

    for s_lay in sheet_layouts:
        lines.append(
            f"\n[SHEET {s_lay['display_id']}]  Size: {fmt_dim(s_lay['root_w'])} W x {fmt_dim(s_lay['root_l'])} L x {fmt_dim(s_lay['thickness'])} T"
        )
        for pc in s_lay["pieces"]:
            lines.append(
                f"   • Cut & Label: \"{pc['part_name']} — Layer {pc['layer_num']}/{pc['total_layers']} ({pc['pos_str']})\"  |  "
                f"Piece Size: {fmt_dim(pc['w'])} Horiz x {fmt_dim(pc['l'])} Vert  [at X={pc['x']:g}\", Y={pc['y']:g}\"]"
            )
        for rem in s_lay["remnants_list"]:
            lines.append(
                f"   • Save Offcut \"{rem['id']}\":  {fmt_dim(rem['w'])} Horiz x {fmt_dim(rem['l'])} Vert"
            )

    lines.append("\n================================================================================")
    lines.append("  PART LAMINATE STACKING & CAM GLUE-LINE SUMMARY (BOTTOM -> TOP)")
    lines.append("================================================================================")
    for idx, p in enumerate(plan["parts_summary"], start=1):
        lines.append(
            f"\n>>> PART {idx}: {p['part_name']}  |  Footprint: {fmt_dim(p['req_l'])} x {fmt_dim(p['req_w'])}  |  Stacked Z: {p['stacked_h']:.3f}\""
        )
        if p["glue_lines"]:
            gl_str = ", ".join([f"Z = {g:.3f}\"" for g in p["glue_lines"]])
            lines.append(f"    CAM GLUE-LINE Z HEIGHTS (Avoid ±0.030\"): {gl_str}")
        for l in p["layers"]:
            role = "BOTTOM" if l["layer_num"] == 1 else ("TOP" if l["layer_num"] == len(p["layers"]) else "MID")
            lines.append(
                f"      • Layer {l['layer_num']} ({role}): {fmt_dim(l['thickness'])} thick [Z: {l['z_bottom']:.3f}\" -> {l['z_top']:.3f}\"] from {l['source_id']}"
            )

    return "\n".join(lines)


# ==============================================================================
# NATIVE INLINE SVG DIAGRAM GENERATORS (ZERO BROKEN IMAGES, ZERO IFRAMES)
# ==============================================================================
def display_all_sheets_layout_svg(plan):
    """
    Renders all pulled sheets in `plan` side-by-side using a direct single-line inline <svg>
    inside st.markdown (immune to broken <img> icons and Markdown code-block indentation).
    """
    sheet_layouts = build_sheet_layouts_from_plan(plan)
    if not sheet_layouts:
        return

    parts_list = plan.get("parts_summary", [])
    n_sheets = len(sheet_layouts)

    col_w = 275
    col_gap = 22
    pad_left = 20
    pad_top = 86
    svg_w = max(920, pad_left * 2 + n_sheets * col_w + max(0, n_sheets - 1) * col_gap)
    svg_h = 620

    kerf_txt = svg_clean_text(f'{plan["kerf"]:.3f}" ({to_tape_fraction(plan["kerf"])})')
    legend_svg = (
        f'<text x="{pad_left}" y="24" fill="{PURDUE_GOLD}" font-family="Segoe UI, Arial, sans-serif" font-size="14" font-weight="bold">'
        f'WHOLE-SHEET MARK + CUT LAYOUT ({n_sheets} PULLED SHEET{"S" if n_sheets > 1 else ""}) — BLADE KERF GAP = {kerf_txt}</text>'
    )
    lx_cursor = pad_left
    ly_cursor = 36
    for idx, p in enumerate(parts_list):
        hex_fill, hex_border, _ = PART_COLOR_PALETTE[idx % len(PART_COLOR_PALETTE)]
        raw_lbl = svg_clean_text(f"{p['part_name']} ({p['req_l']:g}\"×{p['req_w']:g}\"×{p['stacked_h']:g}\" | {len(p['layers'])}L)")
        box_w = max(145, len(raw_lbl) * 7.2 + 28)
        if lx_cursor + box_w > svg_w - 20 and lx_cursor > pad_left:
            lx_cursor = pad_left
            ly_cursor += 24
        legend_svg += (
            f'<rect x="{lx_cursor}" y="{ly_cursor}" width="16" height="16" rx="3" fill="{hex_fill}" stroke="{hex_border}" stroke-width="1.5"/>'
            f'<text x="{lx_cursor + 22}" y="{ly_cursor + 12.5}" fill="#F2F2F2" font-family="Consolas, monospace" font-size="12" font-weight="bold">{raw_lbl}</text>'
        )
        lx_cursor += box_w + 14

    legend_svg += (
        f'<rect x="{lx_cursor}" y="{ly_cursor}" width="16" height="16" rx="3" fill="#EAEAEA" stroke="#888888" stroke-width="1.5"/>'
        f'<text x="{lx_cursor + 22}" y="{ly_cursor + 12.5}" fill="#B0B0B0" font-family="Consolas, monospace" font-size="12">Leftover Remnant</text>'
    )

    sheets_svg = ""
    max_sheet_draw_w = col_w - 34
    max_sheet_draw_h = svg_h - pad_top - 48

    for s_idx, s_lay in enumerate(sheet_layouts):
        cx = pad_left + s_idx * (col_w + col_gap)
        cy = pad_top

        rw_in = max(s_lay["root_w"], 1.0)
        rl_in = max(s_lay["root_l"], 1.0)
        scale = min(max_sheet_draw_w / rw_in, max_sheet_draw_h / rl_in)

        sh_w = rw_in * scale
        sh_h = rl_in * scale
        sx = cx + (col_w - sh_w - 14) / 2.0
        sy = cy + 34

        grade_badge = " [PREPREG]" if s_lay["prepreg"] else (" [HIGH-DENS]" if s_lay["high_density"] else "")
        hdr_txt = svg_clean_text(f'SHEET {s_lay["display_id"]} ({s_lay["root_w"]:g}"W × {s_lay["root_l"]:g}"L × {s_lay["thickness"]:g}"T){grade_badge}')
        sheets_svg += (
            f'<rect x="{cx}" y="{cy - 8}" width="{col_w}" height="{svg_h - cy + 2}" rx="6" fill="#161616" stroke="#2D2D2D" stroke-width="1.2"/>'
            f'<rect x="{cx}" y="{cy - 8}" width="{col_w}" height="28" rx="6" fill="#221E15" stroke="{PURDUE_GOLD_DIM}" stroke-width="1"/>'
            f'<text x="{cx + col_w/2}" y="{cy + 10}" fill="{PURDUE_GOLD}" font-family="Segoe UI, Arial, sans-serif" font-size="12.5" font-weight="bold" text-anchor="middle">'
            f'{hdr_txt}</text>'
        )

        sheets_svg += f'<rect x="{sx}" y="{sy}" width="{sh_w}" height="{sh_h}" fill="#FFFFFF" stroke="#222222" stroke-width="2"/>'

        w_outer_lbl = svg_clean_text(f'Sheet W: {fmt_edge_num(s_lay["root_w"])} ({to_tape_fraction(s_lay["root_w"])})')
        l_outer_lbl = svg_clean_text(f'Sheet L: {fmt_edge_num(s_lay["root_l"])} ({to_tape_fraction(s_lay["root_l"])})')
        sheets_svg += (
            f'<text x="{sx + sh_w/2}" y="{sy + sh_h + 15}" fill="{PURDUE_GOLD}" font-family="Consolas, monospace" font-size="11.5" font-weight="bold" text-anchor="middle">'
            f'{w_outer_lbl}</text>'
            f'<text x="{sx + sh_w + 12}" y="{sy + sh_h/2}" fill="{PURDUE_GOLD}" font-family="Consolas, monospace" font-size="11.5" font-weight="bold" text-anchor="middle" transform="rotate(-90 {sx + sh_w + 12} {sy + sh_h/2})">'
            f'{l_outer_lbl}</text>'
        )

        def svg_piece_box(rx_px, ry_px, rw_px, rh_px, w_val, l_val, line1, line2, fill_hex, stroke_hex, txt_hex, is_rem=False):
            sw_val = "1.2" if is_rem else "1.6"
            out = f'<rect x="{rx_px:.2f}" y="{ry_px:.2f}" width="{rw_px:.2f}" height="{rh_px:.2f}" fill="{fill_hex}" stroke="{stroke_hex}" stroke-width="{sw_val}"/>'
            w_str = svg_clean_text(fmt_edge_num(w_val))
            l_str = svg_clean_text(fmt_edge_num(l_val))
            esc_l1 = svg_clean_text(line1)
            esc_l2 = svg_clean_text(line2)
            dim_col = "#555555" if is_rem else "#111111"

            if rw_px >= 24 and rh_px >= 14:
                t_fs = 11.0 if (rw_px >= 50 and rh_px >= 28) else 9.0
                out += f'<text x="{rx_px + rw_px/2:.2f}" y="{ry_px + t_fs + 2:.2f}" fill="{dim_col}" font-family="Consolas, monospace" font-size="{t_fs}" font-weight="bold" text-anchor="middle">{w_str}</text>'

            if rh_px >= 24 and rw_px >= 14:
                l_fs = 11.0 if (rh_px >= 50 and rw_px >= 28) else 9.0
                lx_p = rx_px + l_fs * 0.8 + 2.0
                ly_p = ry_px + rh_px / 2.0
                out += f'<text x="{lx_p:.2f}" y="{ly_p:.2f}" fill="{dim_col}" font-family="Consolas, monospace" font-size="{l_fs}" font-weight="bold" text-anchor="middle" transform="rotate(-90 {lx_p:.2f} {ly_p:.2f})">{l_str}</text>'

            if rw_px < 20 or rh_px < 13:
                return out

            pad_l = 15.0 if rw_px >= 34 else 4.0
            pad_t = 14.0 if rh_px >= 30 else 3.0
            in_w = max(rw_px - pad_l - 3.0, 4.0)
            in_h = max(rh_px - pad_t - 3.0, 4.0)
            mid_x = rx_px + pad_l + in_w / 2.0
            mid_y = ry_px + pad_t + in_h / 2.0

            rot_center = (in_h > in_w * 1.35) and (in_w < 92)
            max_chars = max(len(esc_l1), len(esc_l2), 1)
            if rot_center:
                fs = min(12.0, max(8.0, (in_h - 6.0) / (max_chars * 0.58)))
                if esc_l2 and in_w >= 26:
                    x1 = mid_x - fs * 0.55
                    x2 = mid_x + fs * 0.65
                    out += f'<text x="{x1:.2f}" y="{mid_y:.2f}" fill="{txt_hex}" font-family="Segoe UI, Arial, sans-serif" font-size="{fs:.1f}" font-weight="bold" text-anchor="middle" transform="rotate(-90 {x1:.2f} {mid_y:.2f})">{esc_l1}</text>'
                    out += f'<text x="{x2:.2f}" y="{mid_y:.2f}" fill="{txt_hex}" font-family="Consolas, monospace" font-size="{max(7.5, fs-1.2):.1f}" font-weight="bold" text-anchor="middle" transform="rotate(-90 {x2:.2f} {mid_y:.2f})">{esc_l2}</text>'
                else:
                    out += f'<text x="{mid_x:.2f}" y="{mid_y:.2f}" fill="{txt_hex}" font-family="Segoe UI, Arial, sans-serif" font-size="{fs:.1f}" font-weight="bold" text-anchor="middle" transform="rotate(-90 {mid_x:.2f} {mid_y:.2f})">{esc_l1}</text>'
            else:
                fs = min(12.0, max(8.0, (in_w - 6.0) / (max_chars * 0.58)))
                if esc_l2 and in_h >= 24:
                    out += f'<text x="{mid_x:.2f}" y="{mid_y - 2:.2f}" fill="{txt_hex}" font-family="Segoe UI, Arial, sans-serif" font-size="{fs:.1f}" font-weight="bold" text-anchor="middle">{esc_l1}</text>'
                    out += f'<text x="{mid_x:.2f}" y="{mid_y + fs:.2f}" fill="{txt_hex}" font-family="Consolas, monospace" font-size="{max(7.5, fs-1.2):.1f}" font-weight="bold" text-anchor="middle">{esc_l2}</text>'
                else:
                    out += f'<text x="{mid_x:.2f}" y="{mid_y + fs*0.35:.2f}" fill="{txt_hex}" font-family="Segoe UI, Arial, sans-serif" font-size="{fs:.1f}" font-weight="bold" text-anchor="middle">{esc_l1}</text>'
            return out

        for rem in s_lay["remnants_list"]:
            sheets_svg += svg_piece_box(
                sx + rem["x"] * scale, sy + rem["y"] * scale,
                rem["w"] * scale, rem["l"] * scale,
                rem["w"], rem["l"],
                f"Remnant {rem['id']}", "OFFCUT",
                "#EAEAEA", "#777777", "#444444", is_rem=True
            )

        for pc in s_lay["pieces"]:
            hex_fill, hex_border, _ = PART_COLOR_PALETTE[pc["color_idx"] % len(PART_COLOR_PALETTE)]
            sheets_svg += svg_piece_box(
                sx + pc["x"] * scale, sy + pc["y"] * scale,
                pc["w"] * scale, pc["l"] * scale,
                pc["w"], pc["l"],
                pc["part_name"], f"L{pc['layer_num']}/{pc['total_layers']} ({pc['pos_str']})",
                hex_fill, hex_border, "#0A0A0A", is_rem=False
            )

        for cl in s_lay["cut_lines"]:
            kx1 = sx + (cl["x1"] + (cl["kerf"] / 2.0 if cl["orientation"] == "V" else 0.0)) * scale
            ky1 = sy + (cl["y1"] + (cl["kerf"] / 2.0 if cl["orientation"] == "H" else 0.0)) * scale
            kx2 = sx + (cl["x2"] + (cl["kerf"] / 2.0 if cl["orientation"] == "V" else 0.0)) * scale
            ky2 = sy + (cl["y2"] + (cl["kerf"] / 2.0 if cl["orientation"] == "H" else 0.0)) * scale
            l_col = "#D93025" if cl["order"] == 1 else "#1A73E8"
            sheets_svg += f'<line x1="{kx1:.2f}" y1="{ky1:.2f}" x2="{kx2:.2f}" y2="{ky2:.2f}" stroke="{l_col}" stroke-width="1.5" stroke-dasharray="4,3"/>'

    inline_html = (
        f'<div style="overflow-x:auto; background:#111111; border:1px solid #2D2D2D; border-radius:8px; padding:8px;">'
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w} {svg_h}" width="{svg_w}" height="{svg_h}" style="background:#111111; display:block;">'
        f'<rect width="{svg_w}" height="{svg_h}" rx="8" fill="#111111"/>'
        f'{legend_svg}{sheets_svg}</svg></div>'
    ).replace("\n", "").replace("\r", "")
    st.markdown(inline_html, unsafe_allow_html=True)


def display_stackup_svg(rec):
    svg_w, svg_h = 880, 360
    pad_top, pad_bot = 48, 44
    usable_h = svg_h - pad_top - pad_bot
    total_z = max(rec["stacked_h"], rec["req_h"], 0.001)
    scale_y = usable_h / total_z

    block_left = 140
    block_right = 540
    block_w = block_right - block_left

    layer_shades = ["#262118", "#1E2622", "#221E29", "#292218", "#1B2428"]
    rects_svg = ""
    for i, lyr in enumerate(rec["layers"]):
        y_bot = svg_h - pad_bot - (lyr["z_bottom"] * scale_y)
        y_top = svg_h - pad_bot - (lyr["z_top"] * scale_y)
        lh = max(y_bot - y_top, 2.0)

        if lyr.get("damaged"):
            fill_col = "#421518"
        elif lyr.get("high_density"):
            fill_col = "#382B14"
        elif lyr.get("prepreg"):
            fill_col = "#2A1B3D"
        else:
            fill_col = layer_shades[i % len(layer_shades)]

        hd_str = " [HIGH DENSITY]" if lyr.get("high_density") else ""
        pp_str = " [PREPREG]" if lyr.get("prepreg") else ""
        ymid = (y_bot + y_top) / 2 + 4
        lyr_txt = svg_clean_text(f'LAYER {lyr["layer_num"]}: {lyr["thickness"]:.3f}" thick | From {lyr["source_id"]} ({lyr["before_length"]}"×{lyr["before_width"]}"){hd_str}{pp_str}')

        rects_svg += f'<rect x="{block_left}" y="{y_top}" width="{block_w}" height="{lh}" fill="{fill_col}" stroke="{PURDUE_GOLD}" stroke-width="2"/>'
        rects_svg += (
            f'<text x="{(block_left + block_right)/2}" y="{ymid}" fill="#FFFFFF" font-family="Consolas, monospace" font-size="12" font-weight="bold" text-anchor="middle">'
            f'{lyr_txt}</text>'
        )
        rects_svg += f'<text x="{block_left - 12}" y="{y_bot + 4}" fill="#9E9E9E" font-family="Consolas, monospace" font-size="11" text-anchor="end">Z = {lyr["z_bottom"]:.3f}"</text>'

    y_very_top = svg_h - pad_bot - (rec["stacked_h"] * scale_y)
    rects_svg += f'<text x="{block_left - 12}" y="{y_very_top + 4}" fill="{PURDUE_GOLD}" font-family="Consolas, monospace" font-size="12" font-weight="bold" text-anchor="end">Z = {rec["stacked_h"]:.3f}"</text>'

    glue_svg = ""
    for gl_z in rec["glue_lines"]:
        y_gl = svg_h - pad_bot - (gl_z * scale_y)
        glue_svg += f'<line x1="{block_left - 10}" y1="{y_gl}" x2="{block_right + 16}" y2="{y_gl}" stroke="#F85149" stroke-width="2.5" stroke-dasharray="6,4"/>'
        glue_svg += (
            f'<text x="{block_right + 22}" y="{y_gl + 4}" fill="#FF7B72" font-family="Consolas, monospace" font-size="12" font-weight="bold">'
            f'GLUE @ Z={gl_z:.3f}" (Avoid {gl_z-0.03:.3f}"–{gl_z+0.03:.3f}")</text>'
        )

    targ_svg = ""
    if rec["stacked_h"] > rec["req_h"] + 1e-4:
        y_targ = svg_h - pad_bot - (rec["req_h"] * scale_y)
        targ_svg += f'<line x1="{block_left}" y1="{y_targ}" x2="{block_right + 16}" y2="{y_targ}" stroke="#3FB950" stroke-width="2" stroke-dasharray="4,4"/>'
        targ_svg += (
            f'<text x="{block_right + 22}" y="{y_targ + 4}" fill="#3FB950" font-family="Consolas, monospace" font-size="12" font-weight="bold">'
            f'Target Top Z={rec["req_h"]:.3f}" (Face off +{rec["stacked_h"]-rec["req_h"]:.3f}")</text>'
        )

    y_bed = svg_h - pad_bot
    mat_lbl = rec.get("material", "Foam")
    top_title = svg_clean_text(f'LAMINATE STACKUP: {rec["part_name"]} [{mat_lbl}] — Footprint: {rec["req_l"]}" × {rec["req_w"]}" | Stacked Z: {rec["stacked_h"]:.3f}" (Target Z: {rec["req_h"]:.3f}")')

    inline_html = (
        f'<div style="background:#111111; border:1px solid #2D2D2D; border-radius:8px; padding:6px;">'
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {svg_w} {svg_h}" width="100%" height="360" style="background:#111111; display:block;">'
        f'<rect width="{svg_w}" height="{svg_h}" rx="8" fill="#111111"/>'
        f'<text x="20" y="28" fill="{PURDUE_GOLD}" font-family="Segoe UI, Arial, sans-serif" font-size="14" font-weight="bold">'
        f'{top_title}</text>'
        f'{rects_svg}{glue_svg}{targ_svg}'
        f'<line x1="{block_left - 30}" y1="{y_bed}" x2="{block_right + 30}" y2="{y_bed}" stroke="{PURDUE_GOLD_DIM}" stroke-width="3.5"/>'
        f'<text x="{(block_left + block_right)/2}" y="{y_bed + 22}" fill="{PURDUE_GOLD}" font-family="Consolas, monospace" font-size="12" font-weight="bold" text-anchor="middle">'
        f'CNC SPOILBOARD / DATUM Z = 0.000" (Bottom of Layer 1)</text></svg></div>'
    ).replace("\n", "").replace("\r", "")
    st.markdown(inline_html, unsafe_allow_html=True)


# ==============================================================================
# HELP & WORKFLOW DOCUMENTATION RENDERER (USED IN MODAL & DEDICATED VIEW)
# ==============================================================================
def render_help_documentation():
    st.markdown("### 📖 PER Stock Optimizer — Complete User & Shop Workflow Guide")
    st.caption("Designed for Purdue Electric Racing composite tooling, Rohacell/Airex core sizing, and CNC machining workflows.")

    ht1, ht2, ht3, ht4, ht5 = st.tabs([
        "🚀 1. Shop Workflow",
        "🧠 2. Optimization & Rules",
        "📋 3. Drafts & Sheet Swapping",
        "📐 4. CAM & Panel Saw Guide",
        "📁 5. Projects, Undo/Edit & FAQ"
    ])

    with ht1:
        st.markdown("""
        #### End-to-End Manufacturing Workflow (Step-by-Step)
        1. **Select Your Active Project (`PER27`):**
           - In the top navigation bar under **📁 Project**, verify you are in the right project (e.g., `PER27`). Each project has its own 100% isolated inventory, drafts, and part history.
        2. **Configure Saw Kerf & Optional CNC Stock Offsets (Top Navbar):**
           - Click **⚙️ Kerf & Offsets** in the top navigation bar.
           - **Panel Saw Blade Kerf** defaults to `0.250" (1/4")` and is subtracted from the sheet on every cut pass.
           - **CNC Roughing Offsets (`+X/Y` and `+Z`)** let you type your exact CAD part dimensions while automatically adding roughing/facing stock to the cut size.
        3. **Name Your Batch & Queue Target Stock(s) in `⚡ Cut Planner`:**
           - Enter a **🏷️ Batch Name** (e.g., `FW_Main_Plane_Batch`) so your exported PDFs and history logs are clearly titled.
           - Enter the **Part Name** (e.g., `FW_Main_Plane_L`), **Material** (`Foam`, `MDF`, etc.), and **Length (X), Width (Y), Height (Z)** in inches.
        4. **Generate Whole-Sheet Layout & Swap Sheet IDs If Needed:**
           - Click **⚡ Generate Whole-Sheet Cut Layout Preview**.
           - If you walk out to the shop rack and **can't find a sheet** or see that a sheet is **damaged**, open **`🔄 Swap a Sheet ID In-Place (Keep Exact Cut Layout)`** right above the diagram, pick any compatible replacement sheet ID, optionally check **`⚠️ Mark replaced sheet as Damaged (Avoid)`**, and click **`🔄 Swap Sheet ID Now`**—your cut layout stays 100% identical with the new Sheet ID!
        5. **Export PDF Package & Commit:**
           - Click **📕 Download PDF** to print or take the layout to the shop floor, mark all cuts and labels with a Sharpie at once, and cut on the panel saw!
        """)

    with ht2:
        st.markdown("""
        #### How the 3D Optimization & Material Rules Engine Works
        * **3D Laminate Stacking (Thickest on Bottom):**
          - When your target stock height $Z$ is thicker than a single sheet, the optimizer finds the thickness combination that reaches $Z$ using the **fewest layers** (minimizing glue lines and saw passes) and **minimal over-thickness waste**.
          - Layers are automatically sorted **thickest on the bottom (`Layer 1`) $\\rightarrow$ thinnest on top (`Layer N`)** for maximum stability on the CNC spoilboard.
        * **Panel-Saw-Valid Multi-Part Sheet Nesting:**
          - When you queue multiple parts in a batch, the solver pools all required layers across every part and nests them onto shared sheets using strictly edge-to-edge **Guillotine Panel Saw Cuts**, packing compatible pieces into side-by-side rows and columns.
        * **Prepreg (Autoclave) Strict Isolation:**
          - Prepreg foam (`ID1`, `ID40`, etc.) goes into the autoclave and **must never be bonded with standard foam**.
        * **High-Density Foam Mixing & Alerts:**
          - High-density foam (`ID1`, `ID24`–`ID31`, `ID39`) *can* be mixed with standard foam during optimization, and is flagged with **`⚠️ [HIGH DENSITY]`** on the sheet header and CAM stackup.
        """)

    with ht3:
        st.markdown("""
        #### In-Place Sheet ID Swapping & Saved Drafts
        * **🔄 How In-Place Sheet Swapping Works (Without Changing the Cut Plan):**
          - Available in **`⚡ Cut Planner`**, **`📋 Saved Drafts`**, and **`📐 Part History`**.
          - When you swap `ID6` $\\rightarrow$ `ID12`, the app keeps the **exact same cut layout, piece positions, and saw orientations**, simply transferring those cuts onto `ID12` (and updating remnant IDs to `ID12`, `ID12-R1`, etc.).
          - If you swap a sheet inside an **already Committed Batch** in **`📐 Part History`**, it automatically puts the old sheet back into live inventory, deducts the cuts from the new sheet in live inventory, and updates your Batch PDF!
        """)

    with ht4:
        st.markdown("""
        #### Reading the Whole-Sheet Layout & CAM Stepdown Guide
        * **Whole-Sheet Layout Conventions:**
          - Each pulled sheet is drawn with its **Width (`W`, typically `48"`) running Horizontally** and its **Length (`L`, typically `96"`) running Vertically**.
          - Inside every piece and leftover remnant:
            - The number at the **top inside edge** is that piece's **Horizontal Width**.
            - The vertical number along the **left inside edge** is that piece's **Vertical Length**.
            - The center label shows **`Part Name`** + **`L#/# (BOT/MID/TOP)`**.
          - **Red Dashed Line** = 1st Through-Cut on the panel saw; **Blue Dashed Line** = 2nd Cross-Cut on the strip.
        """)

    with ht5:
        st.markdown("""
        #### How to Undo, Delete, Swap, or Edit a Committed Batch (`📐 Part History`)
        * **🔄 Swap a Sheet ID in a Committed Batch:**
          - Click **`🔄 Swap Sheet ID`** on any committed batch to replace a missing/damaged sheet ID with another sheet of the same dimensions without altering the cut layout.
        * **✏️ Edit a Committed Batch in Planner (Uncommit & Modify):**
          - Click **`✏️ Edit Batch in Planner`** to reverse all cuts from that batch (restoring sheets to inventory) and load all of its parts back into **`⚡ Cut Planner`**.
        * **↩️ Undo or Delete a Committed Batch:**
          - Click **`↩️ Undo / Delete Batch`** to either restore all cut sheets back into inventory or delete the history log only.
        """)


@st.dialog("📖 PER Stock Optimizer — Help & Workflow Guide", width="large")
def open_help_modal():
    render_help_documentation()


# ==============================================================================
# STREAMLIT UI CONFIGURATION & FULL-WIDTH TOP NAVBAR CSS (#CFB991 GOLD)
# ==============================================================================
st.set_page_config(
    page_title="Stock Optimizer",
    page_icon=get_per_favicon_uri(),
    layout="wide",
    initial_sidebar_state="collapsed"
)

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter+Tight:wght@300;400;500;600&display=swap');
.stApp {{background:{BG_DARK};color:#F2F2F2}}
.stApp, .stApp p, .stApp button, .stApp input, .stApp label {{font-family:'Inter Tight',Arial,sans-serif}}
.stApp h1,.stApp h2,.stApp h3,.stApp h4,.stApp h5 {{font-weight:500;letter-spacing:-.035em}}
header[data-testid="stHeader"] {{background:{BG_DARK};border-bottom:1px solid {BORDER_COL}}}
.eyebrow {{color:#9E9E9E;font-size:.9rem;margin-top:2rem}}
.hero {{font-size:clamp(2.4rem,5vw,4rem);font-weight:500;letter-spacing:-.05em;line-height:1.05;margin:.6rem 0 1rem}}
.lead {{color:#9E9E9E;font-size:1.1rem;max-width:36rem;margin-bottom:1.5rem}}
.section {{font-size:2rem;font-weight:500;letter-spacing:-.035em;margin:4rem 0 1rem}}
.frame {{margin-top:2rem;border:1px solid {BORDER_COL};border-radius:16px;min-height:420px;display:flex;align-items:center;justify-content:center;background:radial-gradient(circle at 50% 30%,#1C1C1C,#0D0D0D 70%)}}
header[data-testid="stHeader"] {{height:4.75rem;min-height:4.75rem}}
header a, header [data-testid*="TopNav"] * {{font-size:1.12rem!important}}
header img, [data-testid="stHeaderLogo"], [data-testid="stLogo"] {{height:2.4rem!important}}
.stApp button p {{white-space:nowrap}}
@media (max-width:640px) {{
  .block-container {{padding-left:.8rem!important;padding-right:.8rem!important}}
  .stApp button[data-testid*="BaseButton"], [data-testid="stPopover"] button {{padding:.25rem .7rem}}
  .stApp button p {{font-size:.8rem;white-space:normal}}
  [data-testid="stPopover"] button p {{white-space:nowrap}}
  .frame {{min-height:220px}}
  .section {{margin-top:2rem}}
}}
[data-testid="stPageLink"] a {{border-top:1px solid {BORDER_COL};border-radius:0;padding:1.1rem .2rem}}
.block-container {{max-width:1280px!important;padding:4.5rem clamp(1rem,3vw,3rem) 5rem!important}}
.stApp button[data-testid*="BaseButton"], [data-testid="stPopover"] button {{border-radius:999px;min-height:42px}}
.stApp button[data-testid*="primary"] {{background:{PURDUE_GOLD};border-color:{PURDUE_GOLD}}}
.stApp button[data-testid*="primary"] * {{color:#000}}
[data-testid="stVerticalBlockBorderWrapper"] {{border-color:{BORDER_COL};border-radius:16px}}
[data-testid="stMetric"] {{border-top:1px solid {BORDER_COL};padding:1rem 0}}
[data-testid="stMetricValue"] {{font-weight:300;font-size:2.4rem;color:{PURDUE_GOLD}}}
.per-brand-bar {{display:flex;align-items:center;gap:14px;height:42px}}
.per-divider {{width:1px;height:28px;background:{BORDER_COL}}}
.per-title {{font-size:1.1rem;font-weight:600;white-space:nowrap}}
.navbar-rule {{height:1px;background:{BORDER_COL};margin:4px 0 24px}}
</style>
""", unsafe_allow_html=True)


# ==============================================================================
# SESSION STATE INITIALIZATION & PROJECT ISOLATION
# ==============================================================================
projects_list, initial_active_proj = discover_projects()

if "available_projects" not in st.session_state:
    st.session_state.available_projects = projects_list
if "current_project" not in st.session_state:
    st.session_state.current_project = initial_active_proj
_path = os.path.basename(project_to_filename(st.session_state.current_project))
_old = cache().get(_path, (None,))[0]
st.session_state.db_data = load_project_db(st.session_state.current_project)
validate_all_drafts(st.session_state.db_data)
if _old and cache()[_path][0] != _old:
    st.session_state.undo_stack = []
    st.toast("Loaded a teammate's latest changes.")

grouped_batches = group_part_history_into_batches(
    st.session_state.db_data["part_history"], st.session_state.current_project
)

if "active_view" not in st.session_state:
    st.session_state.active_view = "planner"
if "batch_queue" not in st.session_state:
    st.session_state.batch_queue = []
if "current_batch_name" not in st.session_state:
    st.session_state.current_batch_name = f"Batch_{len(grouped_batches) + 1}"
if "pending_plan" not in st.session_state:
    st.session_state.pending_plan = None
if "active_draft_id" not in st.session_state:
    st.session_state.active_draft_id = None
if "undo_stack" not in st.session_state:
    st.session_state.undo_stack = []
if "margin_xy" not in st.session_state:
    st.session_state.margin_xy = 0.0
if "margin_z" not in st.session_state:
    st.session_state.margin_z = 0.0
if "allow_over" not in st.session_state:
    st.session_state.allow_over = True
if "z_advisor_enabled" not in st.session_state:
    st.session_state.z_advisor_enabled = True


def switch_project(new_proj):
    """Flushes memory of the previous project and loads ONLY `new_proj`."""
    st.session_state.current_project = new_proj
    save_projects_config(st.session_state.available_projects, new_proj)
    st.session_state.db_data = load_project_db(new_proj)
    validate_all_drafts(st.session_state.db_data)
    new_batches = group_part_history_into_batches(st.session_state.db_data["part_history"], new_proj)
    st.session_state.batch_queue = []
    st.session_state.current_batch_name = f"Batch_{len(new_batches) + 1}"
    st.session_state.pending_plan = None
    st.session_state.active_draft_id = None
    st.session_state.undo_stack = []


@st.fragment(run_every=20)
def watch_github():
    if guest():
        return
    path = os.path.basename(project_to_filename(st.session_state.current_project))
    if time.time() - seen().get(path, 0) < 18:
        return
    code, text = gh("GET", path, raw=True)
    if code == 200 and path in cache():
        changed = text != cache()[path][1]
        seen()[path] = 0 if changed else time.time()
        if changed:
            st.rerun()


watch_github()

def make_page(key, title):
    def run():
        st.session_state.active_view = key
    return st.Page(run, title=title, url_path=key, default=key == "home")


PAGES = {k: make_page(k, t) for k, t in [("home", "Home"), ("planner", "Cut Planner"), ("drafts", "Saved Drafts"),
         ("inventory", "Sheet Inventory"), ("history", "Part History"), ("help", "Workflow Guide")]}
st.logo(get_per_logo_img_tag(310, 100), size="large")
pg = st.navigation({"": [PAGES[k] for k in ("home", "inventory", "history", "help")],
                    "Plan": [PAGES["planner"], PAGES["drafts"]]}, position="top")
if "restored" not in st.session_state:
    # after a refresh, reopen the page named in the address (#history, #inventory ...)
    st.session_state.restored = True
    wanted = json.load(open("gh.json")).get("page")
    if wanted in PAGES:
        st.session_state.goto = wanted
if st.session_state.get("goto"):
    st.switch_page(PAGES[st.session_state.pop("goto")])
pg.run()
st.html(f'<script>setTimeout(()=>history.replaceState(history.state,"",(window.siteBase||location.pathname)+"#{st.session_state.active_view}"),300)</script><!--{time.time()}-->', unsafe_allow_javascript=True)

# ==============================================================================
# TOP WEBSITE NAVIGATION BAR (POPOUT MENUS FOR VIEWS, PROJECT, SETTINGS & HELP)
# ==============================================================================
db = st.session_state.db_data
n_sheets = len(db["inventory"])
n_drafts = len(db["drafts"])
n_batches = len(grouped_batches)
kerf_val = float(db["settings"].get("kerf", 0.25))

view_titles = {
    "planner": "⚡ Cut Planner",
    "inventory": f"📦 Sheet Inventory ({n_sheets})",
    "drafts": f"📋 Saved Drafts ({n_drafts})",
    "history": f"📐 Part History ({n_batches} Batches)",
    "help": "📖 Help & Workflow Guide"
}
current_view_label = view_titles.get(st.session_state.active_view, "⚡ Cut Planner")

nav_c3 = nav_c4 = nav_c5 = st.container(horizontal=True, horizontal_alignment="right", gap="small")

# 3. Popout Menu: Isolated Project Selector & Undo
with nav_c3:
    with st.popover(f"📁 Project: {st.session_state.current_project}", width="content"):
        st.markdown(f"<span style='color:{PURDUE_GOLD}; font-size:0.78rem; font-weight:700;'>SWITCH ISOLATED PROJECT</span>", unsafe_allow_html=True)
        selected_proj = st.selectbox(
            "Active Project",
            options=st.session_state.available_projects,
            index=st.session_state.available_projects.index(st.session_state.current_project),
            label_visibility="collapsed"
        )
        if selected_proj != st.session_state.current_project:
            switch_project(selected_proj)
            st.rerun()

        st.divider()
        st.markdown(f"<span style='color:{PURDUE_GOLD}; font-size:0.78rem; font-weight:700;'>CREATE NEW PROJECT</span>", unsafe_allow_html=True)
        new_proj_name = st.text_input("New Project Name", value="PER28", label_visibility="collapsed")
        if st.button("➕ Create & Switch", width="stretch", type="primary"):
            clean_name = new_proj_name.strip()
            if not clean_name:
                st.error("Enter a valid Project Name.")
            elif clean_name in st.session_state.available_projects:
                st.warning(f"Project '{clean_name}' already exists.")
            else:
                new_payload = {
                    "project_name": clean_name,
                    "inventory": [],
                    "part_history": [],
                    "drafts": [],
                    "last_operator_name": db.get("last_operator_name", ""),
                    "settings": {"kerf": kerf_val}
                }
                save_project_db(clean_name, new_payload)
                # the new project also gets its own carbon file (same carbon rolls and shop rules)
                cf = lambda n: os.path.basename(project_to_filename(n)).replace(FILE_PREFIX, "carbon_project_")
                if read(cf(clean_name)) is None:
                    old = read(cf(st.session_state.current_project)) or {}
                    write(cf(clean_name), {"__format": "carbon-cut-plan/1", "project": clean_name, "parts": {}, "plans": {}, "offcuts": {},
                                           "stock": old.get("stock", {}), "config": old.get("config", {})})
                st.session_state.available_projects.append(clean_name)
                switch_project(clean_name)
                st.rerun()

        if st.session_state.undo_stack:
            st.divider()
            if st.button("↩️ Undo Last Action", width="stretch"):
                snap = st.session_state.undo_stack.pop()
                st.session_state.db_data = snap
                validate_all_drafts(st.session_state.db_data)
                save_project_db(st.session_state.current_project, st.session_state.db_data)
                st.toast("Reverted last action!", icon="↩️")
                st.rerun()

        st.caption(f"🔒 File: `per_project_{st.session_state.current_project}.json`")

# 4. Popout Menu: Saw Kerf & CAM Offsets
with nav_c4:
    with st.popover(f'⚙️ Kerf: {kerf_val:.3f}" ({to_tape_fraction(kerf_val)}) | Offsets', width="content"):
        st.markdown(f"<span style='color:{PURDUE_GOLD}; font-size:0.78rem; font-weight:700;'>SAW & CAM PARAMETERS</span>", unsafe_allow_html=True)
        new_kerf = st.number_input("Panel Saw Blade Kerf (in)", min_value=0.0, max_value=2.0, value=kerf_val, step=0.0625, format="%.4f", disabled=guest())
        if abs(new_kerf - kerf_val) > 1e-5:
            db["settings"]["kerf"] = new_kerf
            save_project_db(st.session_state.current_project, db)
            st.rerun()

        st.session_state.margin_xy = st.number_input("CNC +X/Y Margin per side (in)", min_value=0.0, value=st.session_state.margin_xy, step=0.125, format="%.3f")
        st.session_state.margin_z = st.number_input("CNC +Z Total Margin (in)", min_value=0.0, value=st.session_state.margin_z, step=0.125, format="%.3f")
        st.session_state.allow_over = st.checkbox("Auto-Allow Over-Thickness Stack", value=st.session_state.allow_over)
        st.session_state.z_advisor_enabled = st.checkbox("💡 Enable Z-Height Increase Advisor", value=st.session_state.z_advisor_enabled)

# 5. Top-Right Help & Workflow Guide Button
with nav_c5:
    if st.button("❓ Help & Workflow", width="content"):
        open_help_modal()

if guest():
    st.caption("Guest view: browse and preview freely. Sign in to save or commit.")
st.markdown('<div class="navbar-rule"></div>', unsafe_allow_html=True)


def get_known_materials():
    mats = {"Foam", "MDF", "Tooling Board", "Plywood"}
    for s in db["inventory"]:
        if s.get("material"):
            mats.add(s["material"])
    return sorted(list(mats), key=lambda x: (0 if x == "Foam" else (1 if x == "MDF" else 2), x))


# ==============================================================================
# VIEW 1: ⚡ CUT PLANNER
# ==============================================================================
HEADS = {"planner": "Queue parts, preview the cuts, then save or commit.",
         "drafts": "Saved plans and the sheets they reserve.",
         "inventory": "Every sheet and offcut on the rack.",
         "history": "Committed batches, cut layouts and glue lines.",
         "help": "How the shop workflow and solver work."}
view = st.session_state.active_view
if view in HEADS:
    t = PAGES[view].title
    st.markdown(f'<div class="eyebrow">Home / {t}</div><div class="hero">{t}</div><div class="lead">{HEADS[view]}</div><div class="navbar-rule"></div>', unsafe_allow_html=True)

if view == "home":
    left, right = st.columns([1.15, 1], gap="large")
    with left:
        st.markdown(f'<div class="eyebrow">Purdue Electric Racing · {st.session_state.current_project}</div><div class="hero">Stock and laminate optimizer.</div><div class="lead">Nest composite tooling stock onto shared sheets, plan panel saw cuts and keep every offcut on record.</div>', unsafe_allow_html=True)
        b1, b2 = st.columns(2)
        if b1.button("New cut plan", type="primary", width="stretch"):
            st.switch_page(PAGES["planner"])
        if b2.button("View inventory", width="stretch"):
            st.switch_page(PAGES["inventory"])
        for c, (label, value) in zip(st.columns(3), [("Sheets in stock", n_sheets), ("Committed batches", n_batches), ("Saved drafts", n_drafts)]):
            c.metric(label, value)
    with right:
        st.markdown(f'<div class="frame">{get_per_logo_img_tag("80%", 140)}</div>', unsafe_allow_html=True)
    st.markdown('<div class="section">Workspace</div>', unsafe_allow_html=True)
    for key, text in HEADS.items():
        st.page_link(PAGES[key], label=f"**{PAGES[key].title}** · {text} →")

elif view == "planner":
    with st.container(border=True):
        if st.session_state.active_draft_id:
            st.info(
                f"✏️ **Editing Saved Draft `{st.session_state.active_draft_id}` (`{st.session_state.current_batch_name}`)** — "
                f"Modify parts below, re-generate preview, and click **💾 Update Draft {st.session_state.active_draft_id}** or **✅ Commit Cut Plan**."
            )

        bn_col1, bn_col2 = st.columns([2.2, 2.8])
        with bn_col1:
            st.markdown(f"##### 1. Name Your Batch & Add Target Part Stock(s) (`{st.session_state.current_project}`)")
            st.caption("Your exported Cut Plan PDF and committed batch history will be named after the **Batch Name**.")
        with bn_col2:
            entered_batch_name = st.text_input(
                "🏷️ Batch Name (Used for PDF Filename & Batch History)",
                value=st.session_state.current_batch_name,
                placeholder="e.g., FW_Main_Plane_Batch"
            )
            if entered_batch_name.strip() != st.session_state.current_batch_name:
                st.session_state.current_batch_name = entered_batch_name.strip() or f"Batch_{n_batches + 1}"
                if st.session_state.pending_plan is not None:
                    st.session_state.pending_plan["batch_name"] = st.session_state.current_batch_name
                    st.session_state.pending_plan["formatted_text"] = format_batch_plan_text(
                        st.session_state.pending_plan, st.session_state.current_project, db["drafts"], st.session_state.active_draft_id
                    )

        c1, c2, c3, c4, c5, c6 = st.columns([1.3, 1.8, 1.2, 1.2, 1.2, 1.1])

        with c1:
            part_mat = st.selectbox("Material", options=get_known_materials(), key="in_mat")
        with c2:
            default_pname = f"Part_Stock_{len(st.session_state.batch_queue) + 1}" if st.session_state.batch_queue else "FW_Main_Plane_L"
            part_name = st.text_input("Part / Stock Name", value=default_pname)
        with c3:
            part_l = st.number_input("Length X (in)", min_value=0.1, value=48.0, step=1.0, format="%.3f")
        with c4:
            part_w = st.number_input("Width Y (in)", min_value=0.1, value=18.0, step=1.0, format="%.3f")
        with c5:
            part_h = st.number_input("Height Z (in)", min_value=0.05, value=3.75, step=0.25, format="%.3f")
        with c6:
            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
            if st.button("➕ Add Part", type="primary", width="stretch"):
                final_l = round(part_l + 2.0 * st.session_state.margin_xy, 4)
                final_w = round(part_w + 2.0 * st.session_state.margin_xy, 4)
                final_h = round(part_h + st.session_state.margin_z, 4)
                if st.session_state.batch_queue and st.session_state.batch_queue[0]["material"].lower() != part_mat.lower():
                    for item in st.session_state.batch_queue:
                        item["material"] = part_mat
                st.session_state.batch_queue.append({
                    "name": part_name.strip() or "Unnamed_Part",
                    "material": part_mat,
                    "length": final_l,
                    "width": final_w,
                    "height": final_h
                })
                st.rerun()

        if st.session_state.batch_queue:
            st.caption("💡 **Interactive Batch Queue:** Edit any part's Name, Length, Width, or Height directly in the table below, or check **Remove?** and click **🔄 Apply Queue Edits**.")
            q_df = pd.DataFrame([
                {
                    "Remove?": False,
                    "Part / Stock Name": p["name"],
                    "Material": p["material"],
                    "Cut Length X (in)": float(p["length"]),
                    "Cut Width Y (in)": float(p["width"]),
                    "Target Height Z (in)": float(p["height"])
                }
                for p in st.session_state.batch_queue
            ])
            edited_q_df = st.data_editor(
                q_df,
                width="stretch",
                hide_index=True,
                disabled=["Material"],
                key="planner_queue_editor"
            )

            qc1, qc2, qc3 = st.columns([2.4, 1.5, 1.3])
            with qc1:
                batch_mat_active = st.session_state.batch_queue[0]["material"]
                if batch_mat_active.lower() == "foam":
                    prepreg_mode = st.radio(
                        "Autoclave / Prepreg Cure Check:",
                        options=["Non-Prepreg (Standard + High Density)", "PREPREG ONLY (Autoclave Cure)"],
                        horizontal=True
                    )
                    use_prepreg_flag = prepreg_mode.startswith("PREPREG")
                else:
                    use_prepreg_flag = False
            with qc2:
                if st.button("🔄 Apply Queue Edits / Remove Checked", width="stretch"):
                    updated_q = []
                    for _, r in edited_q_df.iterrows():
                        if bool(r.get("Remove?", False)):
                            continue
                        raw_l = r.get("Cut Length X (in)", 10.0)
                        raw_w = r.get("Cut Width Y (in)", 10.0)
                        raw_h = r.get("Target Height Z (in)", 1.0)
                        val_l = 10.0 if pd.isna(raw_l) else float(raw_l)
                        val_w = 10.0 if pd.isna(raw_w) else float(raw_w)
                        val_h = 1.0 if pd.isna(raw_h) else float(raw_h)
                        updated_q.append({
                            "name": str(r.get("Part / Stock Name") or "").strip() or "Unnamed_Part",
                            "material": str(r.get("Material") or "Foam"),
                            "length": max(0.1, round(val_l, 4)),
                            "width": max(0.1, round(val_w, 4)),
                            "height": max(0.05, round(val_h, 4))
                        })
                    st.session_state.batch_queue = updated_q
                    st.session_state.pending_plan = None
                    st.toast("Queue updated! Click Generate below to refresh the cut plan.", icon="🔄")
                    st.rerun()
            with qc3:
                if st.button("🗑️ Clear Entire Queue", width="stretch"):
                    st.session_state.batch_queue = []
                    st.session_state.pending_plan = None
                    st.session_state.active_draft_id = None
                    st.rerun()

            if st.session_state.z_advisor_enabled and st.session_state.batch_queue:
                advisories = analyze_upward_z_suggestions(
                    db, st.session_state.batch_queue, batch_mat_active, use_prepreg_flag, exclude_draft_id=st.session_state.active_draft_id
                )
                if advisories:
                    with st.expander("💡 Smart Z-Height Stackup Advisor — Upward Z Increases Available (Fewer Layers / Glue Lines!)", expanded=True):
                        for adv in advisories:
                            p_i = adv["part_idx"]
                            if adv["best_exact"] is not None:
                                ex_c, ex_h = adv["best_exact"]
                                ex_s = " + ".join([f'{t}"' for t in ex_c])
                                st.markdown(
                                    f"**Part `{adv['part_name']}`** (Current Z = `{adv['orig_h']:.3f}\"` requires **{len(ex_c)} layers**: `[{ex_s}]`):"
                                )
                            else:
                                st.markdown(
                                    f"⚠️ **Part `{adv['part_name']}`**: Exact Z = `{adv['orig_h']:.3f}\"` is **not possible** with current sheet thicknesses. Pick an upward Z increase:"
                                )
                            opt_cols = st.columns(len(adv["upward_options"]))
                            for o_idx, opt in enumerate(adv["upward_options"]):
                                c_str = " + ".join([f'{t}"' for t in opt["combo"]])
                                with opt_cols[o_idx]:
                                    if st.button(
                                        f'⬆️ Set Z = {opt["new_h"]:.3f}" (+{opt["delta_z"]:.3f}")\n[{c_str}] ({opt["n_layers"]} Lyr)',
                                        key=f"zadv_{p_i}_{o_idx}",
                                        width="stretch"
                                    ):
                                        st.session_state.batch_queue[p_i]["height"] = opt["new_h"]
                                        st.toast(f"Updated {adv['part_name']} Z-height to {opt['new_h']:.3f}\"!", icon="💡")
                                        st.rerun()

            if st.button(f"⚡ Generate Whole-Sheet Cut Layout Preview for '{st.session_state.current_batch_name}'", type="primary", width="stretch"):
                plan, err = solve_batch_cut_plan(
                    db_data=db,
                    parts_list=st.session_state.batch_queue,
                    batch_material=batch_mat_active,
                    kerf=kerf_val,
                    use_prepreg=use_prepreg_flag,
                    allow_over=st.session_state.allow_over,
                    project_name=st.session_state.current_project,
                    active_draft_id=st.session_state.active_draft_id
                )
                if err:
                    st.session_state.pending_plan = None
                    st.error(f"❌ Cut Plan Failed: {err}")
                else:
                    plan["batch_name"] = st.session_state.current_batch_name
                    plan["formatted_text"] = format_batch_plan_text(
                        plan, st.session_state.current_project, db["drafts"], st.session_state.active_draft_id
                    )
                    st.session_state.pending_plan = plan
                    st.toast("Whole-sheet cut layout generated! Inspect or Export PDF below.", icon="⚡")

    if st.session_state.pending_plan is not None:
        plan = st.session_state.pending_plan
        plan["batch_name"] = st.session_state.current_batch_name
        batch_slug = clean_filename_slug(st.session_state.current_batch_name, fallback=f"Batch_{n_batches + 1}")
        pdf_bytes = generate_cut_plan_pdf_bytes(
            plan,
            st.session_state.current_project,
            title_override=f"BATCH CUT LAYOUT: {st.session_state.current_batch_name}"
        )

        ac1, ac2, ac3, ac4 = st.columns([1.3, 1.4, 1.5, 1.1])

        with ac1:
            save_draft_lbl = f"💾 Update Draft {st.session_state.active_draft_id}" if st.session_state.active_draft_id else "💾 Lock & Save as Draft"
            with st.popover(save_draft_lbl, width="stretch"):
                d_name = st.text_input("Draft / Batch Name", value=st.session_state.current_batch_name)
                if st.button("Save Draft & Reserve Sheets", type="primary", width="stretch"):
                    next_num = 1
                    existing_d_ids = {d["draft_id"] for d in db["drafts"]}
                    while f"D{next_num}" in existing_d_ids:
                        next_num += 1
                    saved_id = st.session_state.active_draft_id or f"D{next_num}"
                    final_dname = d_name.strip() or st.session_state.current_batch_name
                    st.session_state.current_batch_name = final_dname
                    plan["batch_name"] = final_dname
                    new_draft = {
                        "draft_id": saved_id,
                        "name": final_dname,
                        "batch_name": final_dname,
                        "material": plan.get("material", "Foam"),
                        "timestamp": datetime.now().strftime("%m-%d %H:%M"),
                        "parts_list": copy.deepcopy(st.session_state.batch_queue),
                        "kerf": plan["kerf"],
                        "use_prepreg": plan["use_prepreg"],
                        "allow_over": st.session_state.allow_over,
                        "plan_data": copy.deepcopy(plan),
                        "is_valid": True,
                        "invalid_reason": ""
                    }
                    db["drafts"] = [d for d in db["drafts"] if d["draft_id"] != saved_id] + [new_draft]
                    validate_all_drafts(db)
                    save_project_db(st.session_state.current_project, db)
                    st.toast(f"Saved Draft {saved_id} ('{final_dname}') and reserved sheets!", icon="💾")
                    st.rerun()

        with ac2:
            with st.popover("✅ Commit Cut Plan (+ Note)", width="stretch"):
                st.markdown(f"**Confirm Commit to `{st.session_state.current_project}`**")
                commit_bname = st.text_input("🏷️ Batch Name", value=st.session_state.current_batch_name)
                op_name = st.text_input("Committed By / Operator Name (Optional)", value=db.get("last_operator_name", ""))
                op_comm = st.text_area("Commit Comment / Shop Notes (Optional)", placeholder="e.g., Slight ding on corner of ID6, used West System epoxy...")
                if st.button("✅ Confirm & Deduct Inventory", type="primary", width="stretch"):
                    ok_direct, direct_inv = apply_plan_directly_to_live_inventory(db["inventory"], plan)
                    if not ok_direct:
                        st.error("This plan uses remnants from an uncommitted Draft. Commit that draft first or re-generate.")
                    else:
                        st.session_state.undo_stack.append(copy.deepcopy(db))
                        if op_name.strip():
                            db["last_operator_name"] = op_name.strip()
                        db["inventory"] = direct_inv
                        if st.session_state.active_draft_id:
                            db["drafts"] = [d for d in db["drafts"] if d["draft_id"] != st.session_state.active_draft_id]
                            st.session_state.active_draft_id = None

                        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        final_bname = commit_bname.strip() or st.session_state.current_batch_name or f"Batch_{n_batches + 1}"
                        for p_sum in plan["parts_summary"]:
                            db["part_history"].append({
                                "part_name": p_sum["part_name"],
                                "batch_name": final_bname,
                                "project": st.session_state.current_project,
                                "material": p_sum.get("material", plan.get("material", "Foam")),
                                "timestamp": ts,
                                "batch_id": ts,
                                "committed_by": op_name.strip(),
                                "comment": op_comm.strip(),
                                "req_l": p_sum["req_l"],
                                "req_w": p_sum["req_w"],
                                "req_h": p_sum["req_h"],
                                "stacked_h": p_sum["stacked_h"],
                                "kerf": plan["kerf"],
                                "use_prepreg": plan["use_prepreg"],
                                "layers": copy.deepcopy(p_sum["layers"]),
                                "glue_lines": copy.deepcopy(p_sum["glue_lines"])
                            })
                        invalidated = validate_all_drafts(db)
                        save_project_db(st.session_state.current_project, db)
                        st.session_state.batch_queue = []
                        st.session_state.pending_plan = None
                        st.session_state.current_batch_name = f"Batch_{n_batches + 2}"
                        if invalidated:
                            st.warning("Note: Committing this plan invalidated saved draft(s): " + "; ".join(invalidated))
                        st.toast(f"Committed Batch '{final_bname}' & Saved!", icon="✅")
                        st.rerun()

        with ac3:
            st.download_button(
                f"📕 Download '{batch_slug}.pdf'",
                data=pdf_bytes,
                file_name=f"{batch_slug}.pdf",
                mime="application/pdf",
                type="primary",
                width="stretch"
            )

        with ac4:
            st.download_button(
                "📄 Export Raw .TXT",
                data=plan.get("formatted_text", ""),
                file_name=f"{batch_slug}.txt",
                mime="text/plain",
                width="stretch"
            )

        # ---- IN-PLACE SHEET ID SWAPPER (KEEP EXACT CUT PLAN LAYOUT) ----
        pulled_entries = get_pulled_sheets_in_plan(plan)
        if pulled_entries:
            with st.expander("🔄 Can't Find a Sheet or Found Damage? Swap a Sheet ID In-Place (Keeps Exact Cut Plan Layout)", expanded=False):
                st.caption(
                    "Select any sheet pulled in this plan and replace it with another sheet of matching (or larger) dimensions "
                    "**without re-running the optimizer or changing your cut layout**."
                )
                sw_c1, sw_c2, sw_c3 = st.columns([2.2, 2.6, 1.4])
                pulled_labels = [
                    f"{e['pulled_id']} ({e['initial_sheet']['width']:g}\"W × {e['initial_sheet']['length']:g}\"L × {e['initial_sheet']['thickness']:g}\"T) — Used for: {', '.join(e['part_layers'])}"
                    for e in pulled_entries
                ]
                with sw_c1:
                    sel_old_lbl = st.selectbox("1. Sheet to Replace in Plan:", options=pulled_labels, key="planner_swap_old")
                    old_entry = pulled_entries[pulled_labels.index(sel_old_lbl)]
                    old_pid = old_entry["pulled_id"]

                proj_inv, _ = get_projected_inventory_after_valid_drafts(db, exclude_draft_id=st.session_state.active_draft_id)
                compat_cands = find_compatible_replacement_sheets(plan, old_pid, proj_inv)
                if not compat_cands:
                    compat_cands = find_compatible_replacement_sheets(plan, old_pid, db["inventory"])

                with sw_c2:
                    if compat_cands:
                        cand_labels = [
                            f"{c['sheet']['id']} ({c['sheet']['width']:g}\"W × {c['sheet']['length']:g}\"L × {c['sheet']['thickness']:g}\"T) — "
                            f"{'✅ EXACT SIZE MATCH' if c['exact_size'] else '📐 LARGER SHEET'}"
                            f"{' [HIGH-DENS]' if c['sheet'].get('high_density') else ''}"
                            f"{' [⚠️ DAMAGED]' if c['sheet'].get('damaged') else ''}"
                            for c in compat_cands
                        ]
                        sel_new_lbl = st.selectbox("2. Replacement Sheet from Inventory:", options=cand_labels, key="planner_swap_new")
                        chosen_cand = compat_cands[cand_labels.index(sel_new_lbl)]
                    else:
                        st.warning(f"No other compatible `{old_entry['initial_sheet']['thickness']:g}\"` thick sheets available in inventory.")
                        chosen_cand = None

                mark_dmg_flag = st.checkbox(
                    f"⚠️ Also mark replaced sheet `{old_pid}` as **Damaged (Avoid)** in Sheet Inventory",
                    value=False,
                    key="planner_swap_dmg"
                )

                with sw_c3:
                    st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                    if st.button(
                        "🔄 Swap Sheet ID Now",
                        type="primary",
                        width="stretch",
                        disabled=(chosen_cand is None),
                        key="btn_planner_swap"
                    ):
                        all_inv_ids = {s["id"] for s in db["inventory"]}
                        swapped_plan, swap_err = swap_sheet_id_in_plan(
                            plan, old_pid, chosen_cand["sheet"], all_inv_ids, st.session_state.current_project
                        )
                        if swap_err:
                            st.error(swap_err)
                        else:
                            if mark_dmg_flag:
                                for s in db["inventory"]:
                                    if s["id"] == old_pid:
                                        s["damaged"] = True
                                save_project_db(st.session_state.current_project, db)
                            st.session_state.pending_plan = swapped_plan
                            st.toast(f"Swapped {old_pid} → {chosen_cand['sheet']['id']} (Cut layout unchanged)!", icon="🔄")
                            st.rerun()

        _lay = build_sheet_layouts_from_plan(plan)
        _tot = sum(x["root_w"] * x["root_l"] * x["thickness"] for x in _lay) or 1
        _used = sum(p["w"] * p["l"] * x["thickness"] for x in _lay for p in x["pieces"]) / _tot
        _kept = sum(r["w"] * r["l"] * x["thickness"] for x in _lay for r in x["remnants_list"]) / _tot
        _stats = [("Sheets pulled", len(_lay)), ("Into parts", f"{_used:.0%}"), ("Kept as offcuts", f"{_kept:.0%}"), ("Lost to kerf", f"{max(0, 1 - _used - _kept):.0%}")]
        for _c, (_n, _v) in zip(st.columns(4), _stats):
            _c.metric(_n, _v)

        sub1, sub2, sub3 = st.tabs([
            "🗺️ 1. Whole-Sheet Mark & Cut Layouts (Color-Coded by Part)",
            "📚 2. 3D Layer Stackup & CAM Glue-Lines",
            "📄 3. Pull Checklist & Text Summary"
        ])

        with sub1:
            unique_sheets = []
            for c in plan["executed_cuts_chronological"]:
                sid = c["before_sheet"]["id"].split("-R")[0]
                if sid not in unique_sheets:
                    unique_sheets.append(sid)
            st.success(
                f"📋 **PULL & MARK SHEET ID(s) (`{st.session_state.current_batch_name}`):** `{', '.join(unique_sheets)}`  —  "
                f"Mark all pieces on each sheet with a Sharpie using the layout below, then cut along the Red (1st) and Blue (2nd) kerf lines."
            )
            if plan.get("used_damaged_ids"):
                st.error(f"🚨 **LAST-RESORT WARNING:** Forced to use DAMAGED sheet(s): `{', '.join(plan['used_damaged_ids'])}`")
            display_all_sheets_layout_svg(plan)

        with sub2:
            parts_sum = plan["parts_summary"]
            part_options = [
                f"Part #{i+1}: {p['part_name']} ({p['req_l']}\"×{p['req_w']}\" | Stacked Z={p['stacked_h']:.3f}\" | {len(p['layers'])} Layers)"
                for i, p in enumerate(parts_sum)
            ]
            chosen_part_lbl = st.selectbox("Select Part to Inspect 3D Layer Stackup & Glue Lines:", options=part_options)
            p_idx = part_options.index(chosen_part_lbl)
            display_stackup_svg(parts_sum[p_idx])

        with sub3:
            st.code(plan.get("formatted_text", ""), language="yaml")


# ==============================================================================
# VIEW 2: 📦 SHEET INVENTORY
# ==============================================================================
elif st.session_state.active_view == "inventory":
    st.caption("Edit cells directly in the table below (Dimensions, High Density, Prepreg, or Damaged/Avoid) and click **💾 Save Table Edits**.")

    fc1, fc2, fc3 = st.columns([1.5, 1.8, 2.5])
    with fc1:
        mat_filt = st.selectbox("Filter by Material", options=["All Materials"] + get_known_materials())
    with fc2:
        stat_filt = st.selectbox(
            "Filter by Status",
            options=["All Sheets", "OK (Available Only)", "Prepreg (Autoclave)", "High Density", "Remnants (-R)", "Damaged Only"]
        )
    with fc3:
        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        with st.popover("➕ Add New Sheet to Inventory", width="stretch"):
            existing_ids = {s["id"] for s in db["inventory"]}
            n_id = len(db["inventory"]) + 1
            while f"ID{n_id}" in existing_ids:
                n_id += 1
            ns_id = st.text_input("Sheet ID", value=f"ID{n_id}")
            ns_mat = st.text_input("Material (e.g., Foam, MDF)", value="Foam")
            ns_l = st.number_input("Length X (in)", min_value=0.1, value=96.0, step=1.0)
            ns_w = st.number_input("Width Y (in)", min_value=0.1, value=48.0, step=1.0)
            ns_t = st.number_input("Thickness Z (in)", min_value=0.05, value=1.0, step=0.25)
            ns_hd = st.checkbox("High Density Grade")
            ns_pp = st.checkbox("Prepreg (Autoclave Only)")
            ns_dmg = st.checkbox("Damaged (Avoid unless last resort)")
            if st.button("➕ Save New Sheet", type="primary", width="stretch"):
                if any(s["id"] == ns_id.strip() for s in db["inventory"]):
                    st.error(f"Sheet ID '{ns_id}' already exists.")
                else:
                    db["inventory"].append({
                        "id": ns_id.strip(),
                        "material": ns_mat.strip() or "Foam",
                        "length": round(ns_l, 4),
                        "width": round(ns_w, 4),
                        "thickness": round(ns_t, 4),
                        "high_density": ns_hd,
                        "prepreg": ns_pp,
                        "damaged": ns_dmg
                    })
                    db["inventory"] = sort_inventory_naturally(db["inventory"])
                    validate_all_drafts(db)
                    save_project_db(st.session_state.current_project, db)
                    st.rerun()

    _, reserved_roots = get_projected_inventory_after_valid_drafts(db)

    filtered_inv = []
    for s in db["inventory"]:
        if mat_filt != "All Materials" and s.get("material", "Foam").lower() != mat_filt.lower():
            continue
        if stat_filt == "OK (Available Only)" and s.get("damaged"):
            continue
        if stat_filt == "Prepreg (Autoclave)" and not s.get("prepreg"):
            continue
        if stat_filt == "High Density" and not s.get("high_density"):
            continue
        if stat_filt == "Remnants (-R)" and "-R" not in s["id"]:
            continue
        if stat_filt == "Damaged Only" and not s.get("damaged"):
            continue

        root_id = s["id"].split("-R")[0]
        res_label = "🔒 Reserved in Draft" if root_id in reserved_roots else "Available"
        filtered_inv.append({
            "Delete?": False,
            "ID": s["id"],
            "Material": s.get("material", "Foam"),
            "Length (in)": float(s["length"]),
            "Width (in)": float(s["width"]),
            "Thickness (in)": float(s["thickness"]),
            "High Density": bool(s.get("high_density", False)),
            "Prepreg": bool(s.get("prepreg", False)),
            "Damaged (Avoid)": bool(s.get("damaged", False)),
            "Draft Status": res_label
        })

    if filtered_inv:
        inv_df = pd.DataFrame(filtered_inv)
        edited_df = st.data_editor(
            inv_df,
            width="stretch",
            hide_index=True,
            disabled=["ID", "Draft Status"],
            height=520
        )

        bc1, bc2 = st.columns([2, 2])
        with bc1:
            if st.button("💾 Save Table Edits & Delete Checked Rows", type="primary", width="stretch"):
                st.session_state.undo_stack.append(copy.deepcopy(db))
                edits_by_id = {row["ID"]: row for _, row in edited_df.iterrows()}
                new_inv_list = []
                for orig_s in db["inventory"]:
                    sid = orig_s["id"]
                    if sid in edits_by_id:
                        r = edits_by_id[sid]
                        if bool(r.get("Delete?", False)):
                            continue
                        orig_s["material"] = str(r.get("Material") or "Foam").strip() or "Foam"
                        orig_s["length"] = round(float(r.get("Length (in)", orig_s["length"])), 4)
                        orig_s["width"] = round(float(r.get("Width (in)", orig_s["width"])), 4)
                        orig_s["thickness"] = round(float(r.get("Thickness (in)", orig_s["thickness"])), 4)
                        orig_s["high_density"] = bool(r.get("High Density", False))
                        orig_s["prepreg"] = bool(r.get("Prepreg", False))
                        orig_s["damaged"] = bool(r.get("Damaged (Avoid)", False))
                    new_inv_list.append(orig_s)
                db["inventory"] = sort_inventory_naturally(new_inv_list)
                invalidated = validate_all_drafts(db)
                save_project_db(st.session_state.current_project, db)
                if invalidated:
                    st.warning("Inventory changes invalidated draft(s): " + "; ".join(invalidated))
                st.toast("Inventory updated and saved!", icon="💾")
                st.rerun()
    else:
        st.info("No sheets match the current filter in this project.")


# ==============================================================================
# VIEW 3: 📋 SAVED DRAFTS MANAGER (EDIT, SWAP SHEET, COMMIT, RE-OPTIMIZE & DELETE)
# ==============================================================================
elif st.session_state.active_view == "drafts":
    st.caption(
        "Valid drafts virtually lock and reserve their assigned sheets. You can **Export PDF**, **Swap a Sheet ID**, "
        "**Edit in Planner**, **Quick-Edit Draft Name & Parts**, **Commit Directly**, or **Delete** any draft below."
    )

    if not db["drafts"]:
        st.info("No saved drafts in this project yet. Generate a Cut Plan Preview and click **💾 Lock & Save as Draft**.")
    else:
        for d_idx, d in enumerate(db["drafts"]):
            status_badge = "🟢 VALID (Stock Reserved)" if d.get("is_valid", True) else f"🔴 INVALID ({d.get('invalid_reason', 'Needs Re-Optimization')})"
            part_names = ", ".join([p["name"] for p in d["parts_list"]])
            sheets_used = sorted(list({c["before_sheet"]["id"].split("-R")[0] for c in d["plan_data"]["executed_cuts_chronological"]}))
            d["plan_data"]["batch_name"] = d.get("batch_name") or d.get("name", d["draft_id"])
            draft_pdf_bytes = generate_cut_plan_pdf_bytes(
                d["plan_data"],
                st.session_state.current_project,
                title_override=f"BATCH DRAFT: {d['name']}"
            )
            clean_dname = clean_filename_slug(d["name"], fallback=d["draft_id"])

            with st.container(border=True):
                dc1, dc2, dc3, dc4, dc5, dc6 = st.columns([2.6, 1.15, 1.15, 1.15, 1.1, 0.85])
                with dc1:
                    st.markdown(f"**{d['draft_id']}: {d['name']}**  |  `{d.get('material','Foam')}`  |  {status_badge}")
                    st.caption(f"Saved: {d.get('timestamp','')}  •  Parts: `{part_names}`  •  Reserved Sheets: `{', '.join(sheets_used)}`")
                with dc2:
                    st.download_button(
                        "📕 Export PDF",
                        data=draft_pdf_bytes,
                        file_name=f"{clean_dname}.pdf",
                        mime="application/pdf",
                        type="primary",
                        width="stretch",
                        key=f"dl_draft_{d['draft_id']}"
                    )
                with dc3:
                    if st.button("✏️ Edit in Planner", key=f"ld_{d['draft_id']}", width="stretch"):
                        st.session_state.batch_queue = copy.deepcopy(d["parts_list"])
                        st.session_state.current_batch_name = d.get("batch_name") or d.get("name", d["draft_id"])
                        st.session_state.active_draft_id = d["draft_id"]
                        st.session_state.pending_plan = copy.deepcopy(d["plan_data"]) if d.get("is_valid", True) else None
                        st.session_state.goto = "planner"
                        st.rerun()
                with dc4:
                    with st.popover("✅ Commit Draft", width="stretch"):
                        st.markdown(f"**Commit `{d['draft_id']}: {d['name']}`**")
                        dc_bname = st.text_input("🏷️ Batch Name", value=d.get("batch_name") or d["name"], key=f"dc_bn_{d['draft_id']}")
                        dc_op = st.text_input("Operator Name", value=db.get("last_operator_name", ""), key=f"dc_op_{d['draft_id']}")
                        dc_comm = st.text_area("Shop Note", key=f"dc_cm_{d['draft_id']}")
                        if st.button("✅ Confirm Commit", key=f"dc_btn_{d['draft_id']}", type="primary", width="stretch"):
                            ok_direct, direct_inv = apply_plan_directly_to_live_inventory(db["inventory"], d["plan_data"])
                            if not ok_direct:
                                st.error("Draft is invalid or uses sheets from an uncommitted draft. Click '🔄 Re-Optimize' first.")
                            else:
                                st.session_state.undo_stack.append(copy.deepcopy(db))
                                if dc_op.strip():
                                    db["last_operator_name"] = dc_op.strip()
                                db["inventory"] = direct_inv
                                ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                                final_bname = dc_bname.strip() or d["name"]
                                for p_sum in d["plan_data"]["parts_summary"]:
                                    db["part_history"].append({
                                        "part_name": p_sum["part_name"],
                                        "batch_name": final_bname,
                                        "project": st.session_state.current_project,
                                        "material": p_sum.get("material", d.get("material", "Foam")),
                                        "timestamp": ts,
                                        "batch_id": ts,
                                        "committed_by": dc_op.strip(),
                                        "comment": dc_comm.strip(),
                                        "req_l": p_sum["req_l"],
                                        "req_w": p_sum["req_w"],
                                        "req_h": p_sum["req_h"],
                                        "stacked_h": p_sum["stacked_h"],
                                        "kerf": d["kerf"],
                                        "use_prepreg": d["use_prepreg"],
                                        "layers": copy.deepcopy(p_sum["layers"]),
                                        "glue_lines": copy.deepcopy(p_sum["glue_lines"])
                                    })
                                db["drafts"] = [x for x in db["drafts"] if x["draft_id"] != d["draft_id"]]
                                validate_all_drafts(db)
                                save_project_db(st.session_state.current_project, db)
                                st.toast(f"Committed Draft {d['draft_id']} as Batch '{final_bname}'!", icon="✅")
                                st.rerun()
                with dc5:
                    if st.button("🔄 Re-Optimize", key=f"re_{d['draft_id']}", width="stretch"):
                        new_plan, err = solve_batch_cut_plan(
                            db_data=db,
                            parts_list=d["parts_list"],
                            batch_material=d.get("material", "Foam"),
                            kerf=d["kerf"],
                            use_prepreg=d["use_prepreg"],
                            allow_over=d.get("allow_over", True),
                            project_name=st.session_state.current_project,
                            active_draft_id=d["draft_id"]
                        )
                        if err:
                            st.error(f"Could not re-optimize {d['draft_id']}: {err}")
                        else:
                            new_plan["batch_name"] = d.get("batch_name") or d.get("name", d["draft_id"])
                            new_plan["formatted_text"] = format_batch_plan_text(new_plan, st.session_state.current_project, db["drafts"], d["draft_id"])
                            d["plan_data"] = new_plan
                            d["is_valid"] = True
                            d["invalid_reason"] = ""
                            validate_all_drafts(db)
                            save_project_db(st.session_state.current_project, db)
                            st.toast(f"Draft {d['draft_id']} freshly re-optimized!", icon="🔄")
                            st.rerun()
                with dc6:
                    if st.button("🗑️ Delete", key=f"del_{d['draft_id']}", width="stretch"):
                        st.session_state.undo_stack.append(copy.deepcopy(db))
                        db["drafts"] = [x for x in db["drafts"] if x["draft_id"] != d["draft_id"]]
                        if st.session_state.active_draft_id == d["draft_id"]:
                            st.session_state.active_draft_id = None
                        validate_all_drafts(db)
                        save_project_db(st.session_state.current_project, db)
                        st.toast(f"Deleted Draft {d['draft_id']} and released reserved stock.", icon="🗑️")
                        st.rerun()

                with st.expander(f"👁️ Preview Whole-Sheet Layout, Swap Sheet ID & Quick-Edit Draft `{d['draft_id']}`"):
                    # In-Place Sheet Swapper for Draft
                    d_pulled = get_pulled_sheets_in_plan(d["plan_data"])
                    if d_pulled:
                        st.markdown("##### 🔄 Swap a Sheet ID in This Draft (Keeps Exact Cut Layout)")
                        dsw1, dsw2, dsw3 = st.columns([2.2, 2.6, 1.4])
                        d_plabels = [
                            f"{e['pulled_id']} ({e['initial_sheet']['width']:g}\"W × {e['initial_sheet']['length']:g}\"L × {e['initial_sheet']['thickness']:g}\"T)"
                            for e in d_pulled
                        ]
                        with dsw1:
                            d_old_lbl = st.selectbox("Sheet to Replace:", options=d_plabels, key=f"dswap_old_{d['draft_id']}")
                            d_old_pid = d_pulled[d_plabels.index(d_old_lbl)]["pulled_id"]
                        d_proj_inv, _ = get_projected_inventory_after_valid_drafts(db, exclude_draft_id=d["draft_id"])
                        d_cands = find_compatible_replacement_sheets(d["plan_data"], d_old_pid, d_proj_inv)
                        with dsw2:
                            if d_cands:
                                d_clabels = [
                                    f"{c['sheet']['id']} ({c['sheet']['width']:g}\"W × {c['sheet']['length']:g}\"L × {c['sheet']['thickness']:g}\"T) — {'✅ EXACT MATCH' if c['exact_size'] else '📐 LARGER'}"
                                    for c in d_cands
                                ]
                                d_new_lbl = st.selectbox("Replacement Sheet:", options=d_clabels, key=f"dswap_new_{d['draft_id']}")
                                d_chosen_cand = d_cands[d_clabels.index(d_new_lbl)]
                            else:
                                st.warning("No other compatible sheets available.")
                                d_chosen_cand = None
                        with dsw3:
                            st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                            if st.button("🔄 Swap Sheet", key=f"btn_dswap_{d['draft_id']}", type="primary", width="stretch", disabled=(d_chosen_cand is None)):
                                all_inv_ids = {s["id"] for s in db["inventory"]}
                                swapped_dplan, sw_err = swap_sheet_id_in_plan(
                                    d["plan_data"], d_old_pid, d_chosen_cand["sheet"], all_inv_ids, st.session_state.current_project
                                )
                                if sw_err:
                                    st.error(sw_err)
                                else:
                                    d["plan_data"] = swapped_dplan
                                    validate_all_drafts(db)
                                    save_project_db(st.session_state.current_project, db)
                                    st.toast(f"Swapped {d_old_pid} → {d_chosen_cand['sheet']['id']} in Draft {d['draft_id']}!", icon="🔄")
                                    st.rerun()

                    display_all_sheets_layout_svg(d["plan_data"])
                    st.divider()
                    ed_dname = st.text_input("Draft / Batch Name:", value=d["name"], key=f"ed_dn_{d['draft_id']}")
                    dp_df = pd.DataFrame([
                        {
                            "Remove?": False,
                            "Part Name": p["name"],
                            "Length X (in)": float(p["length"]),
                            "Width Y (in)": float(p["width"]),
                            "Height Z (in)": float(p["height"])
                        }
                        for p in d["parts_list"]
                    ])
                    edited_dp = st.data_editor(dp_df, width="stretch", hide_index=True, num_rows="dynamic", key=f"ed_dp_{d['draft_id']}")
                    if st.button(f"💾 Save Edits & Re-Optimize Draft {d['draft_id']}", key=f"sv_dp_{d['draft_id']}", type="primary", width="stretch"):
                        new_plist = []
                        for _, r in edited_dp.iterrows():
                            if bool(r.get("Remove?", False)):
                                continue
                            pname = str(r.get("Part Name") or "").strip()
                            if not pname:
                                continue
                            raw_l = r.get("Length X (in)", 10.0)
                            raw_w = r.get("Width Y (in)", 10.0)
                            raw_h = r.get("Height Z (in)", 1.0)
                            new_plist.append({
                                "name": pname,
                                "material": d.get("material", "Foam"),
                                "length": max(0.1, round(10.0 if pd.isna(raw_l) else float(raw_l), 4)),
                                "width": max(0.1, round(10.0 if pd.isna(raw_w) else float(raw_w), 4)),
                                "height": max(0.05, round(1.0 if pd.isna(raw_h) else float(raw_h), 4))
                            })
                        if not new_plist:
                            st.error("A draft must have at least one part.")
                        else:
                            new_plan, err = solve_batch_cut_plan(
                                db_data=db,
                                parts_list=new_plist,
                                batch_material=d.get("material", "Foam"),
                                kerf=d["kerf"],
                                use_prepreg=d["use_prepreg"],
                                allow_over=d.get("allow_over", True),
                                project_name=st.session_state.current_project,
                                active_draft_id=d["draft_id"]
                            )
                            if err:
                                st.error(f"Re-optimization failed with new dimensions: {err}")
                            else:
                                final_dn = ed_dname.strip() or d["draft_id"]
                                d["name"] = final_dn
                                d["batch_name"] = final_dn
                                d["parts_list"] = new_plist
                                new_plan["batch_name"] = final_dn
                                new_plan["formatted_text"] = format_batch_plan_text(new_plan, st.session_state.current_project, db["drafts"], d["draft_id"])
                                d["plan_data"] = new_plan
                                d["is_valid"] = True
                                d["invalid_reason"] = ""
                                validate_all_drafts(db)
                                save_project_db(st.session_state.current_project, db)
                                st.toast(f"Updated & re-optimized Draft {d['draft_id']}!", icon="💾")
                                st.rerun()


# ==============================================================================
# VIEW 4: 📐 BATCH-CENTRIC PART HISTORY & INDIVIDUAL PART CAM EXPLORER
# ==============================================================================
elif st.session_state.active_view == "history":
    st.caption(
        "Select any committed **Batch** below to view its **Whole-Sheet Mark & Cut Layout**, **Swap a Sheet ID**, "
        "**Export PDF**, **Edit Batch in Planner (Uncommit)**, **Undo/Delete Batch**, or inspect individual parts."
    )

    if not grouped_batches:
        st.info("No committed batches in this project yet.")
    else:
        batch_labels = []
        for b in grouped_batches:
            p_names = ", ".join([p["part_name"] for p in b["part_records"]])
            n_cuts = len(b["batch_plan"]["executed_cuts_chronological"])
            batch_labels.append(
                f"Batch #{b['batch_num']}: {b['batch_name']} ({b['timestamp']})  —  {len(b['part_records'])} Part(s): [{p_names}]  ({n_cuts} Saw Cuts)"
            )

        with st.container(border=True):
            bc1, bc2, bc3, bc4, bc5 = st.columns([2.6, 1.25, 1.25, 1.3, 1.15])
            with bc1:
                selected_batch_lbl = st.selectbox(
                    "📦 1. Select Committed Batch:",
                    options=batch_labels,
                    key="hist_batch_sel"
                )
                b_idx = batch_labels.index(selected_batch_lbl)
                active_batch = grouped_batches[b_idx]
                batch_plan = active_batch["batch_plan"]
                b_slug = clean_filename_slug(active_batch["batch_name"], fallback=f"Batch_{active_batch['batch_num']}")

            with bc2:
                st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                batch_pdf_bytes = generate_cut_plan_pdf_bytes(
                    batch_plan,
                    st.session_state.current_project,
                    title_override=f"BATCH CUT LAYOUT: {active_batch['batch_name']}"
                )
                st.download_button(
                    f"📕 Export '{b_slug}.pdf'",
                    data=batch_pdf_bytes,
                    file_name=f"{b_slug}.pdf",
                    mime="application/pdf",
                    type="primary",
                    width="stretch",
                    key=f"dl_batch_pdf_{active_batch['batch_num']}"
                )

            with bc3:
                st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                with st.popover("🔄 Swap Sheet ID", width="stretch"):
                    st.markdown(f"**Swap a Sheet ID in `{active_batch['batch_name']}`**")
                    st.caption("Restores the old sheet to inventory and applies the exact same cuts to the replacement sheet.")
                    b_pulled = get_pulled_sheets_in_plan(batch_plan)
                    if b_pulled:
                        b_plabels = [
                            f"{e['pulled_id']} ({e['initial_sheet']['width']:g}\"W × {e['initial_sheet']['length']:g}\"L × {e['initial_sheet']['thickness']:g}\"T)"
                            for e in b_pulled
                        ]
                        b_old_lbl = st.selectbox("Sheet to Replace:", options=b_plabels, key=f"bswap_old_{active_batch['batch_num']}")
                        b_old_entry = b_pulled[b_plabels.index(b_old_lbl)]
                        b_old_pid = b_old_entry["pulled_id"]

                        b_cands = find_compatible_replacement_sheets(batch_plan, b_old_pid, db["inventory"])
                        if b_cands:
                            b_clabels = [
                                f"{c['sheet']['id']} ({c['sheet']['width']:g}\"W × {c['sheet']['length']:g}\"L × {c['sheet']['thickness']:g}\"T) — {'✅ EXACT MATCH' if c['exact_size'] else '📐 LARGER'}"
                                for c in b_cands
                            ]
                            b_new_lbl = st.selectbox("Replacement Sheet:", options=b_clabels, key=f"bswap_new_{active_batch['batch_num']}")
                            b_chosen_cand = b_cands[b_clabels.index(b_new_lbl)]
                        else:
                            st.warning("No other compatible sheets available in live inventory.")
                            b_chosen_cand = None

                        b_mark_dmg = st.checkbox(
                            f"⚠️ Mark `{b_old_pid}` as Damaged (Avoid)",
                            value=False,
                            key=f"bswap_dmg_{active_batch['batch_num']}"
                        )

                        if st.button(
                            "🔄 Confirm Sheet Swap",
                            key=f"btn_bswap_{active_batch['batch_num']}",
                            type="primary",
                            width="stretch",
                            disabled=(b_chosen_cand is None)
                        ):
                            st.session_state.undo_stack.append(copy.deepcopy(db))
                            # 1. Restore old sheet's cuts back to inventory
                            old_cuts = [batch_plan["executed_cuts_chronological"][i] for i in b_old_entry["cut_indices"]]
                            restored_inv = restore_cuts_to_inventory(db["inventory"], old_cuts)
                            if b_mark_dmg:
                                for s in restored_inv:
                                    if s["id"] == b_old_pid:
                                        s["damaged"] = True

                            # 2. Swap sheet in batch_plan
                            all_inv_ids = {s["id"] for s in restored_inv}
                            swapped_bplan, sw_err = swap_sheet_id_in_plan(
                                batch_plan, b_old_pid, b_chosen_cand["sheet"], all_inv_ids, st.session_state.current_project
                            )
                            if sw_err:
                                st.error(sw_err)
                            else:
                                # 3. Apply the new sheet's cuts to restored_inv
                                new_pulled_entries = get_pulled_sheets_in_plan(swapped_bplan)
                                new_entry = next((e for e in new_pulled_entries if e["pulled_id"] == b_chosen_cand["sheet"]["id"]), None)
                                new_cuts_only = [swapped_bplan["executed_cuts_chronological"][i] for i in new_entry["cut_indices"]] if new_entry else []
                                ok_apply, final_inv = apply_plan_directly_to_live_inventory(
                                    restored_inv, {"executed_cuts_chronological": new_cuts_only}
                                )
                                if not ok_apply:
                                    st.error("Failed to deduct replacement sheet from live inventory.")
                                else:
                                    db["inventory"] = final_inv
                                    for idx_in_b, orig_hist_idx in enumerate(active_batch["orig_indices"]):
                                        db["part_history"][orig_hist_idx]["layers"] = copy.deepcopy(
                                            swapped_bplan["parts_summary"][idx_in_b]["layers"]
                                        )
                                    validate_all_drafts(db)
                                    save_project_db(st.session_state.current_project, db)
                                    st.toast(f"Swapped {b_old_pid} → {b_chosen_cand['sheet']['id']} in '{active_batch['batch_name']}'!", icon="🔄")
                                    st.rerun()

            with bc4:
                st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                if st.button(
                    "✏️ Edit Batch in Planner",
                    key=f"uncommit_edit_{active_batch['batch_num']}",
                    width="stretch",
                    help="Restores this batch's sheets to inventory and loads all of its parts back into the Cut Planner so you can edit and re-commit."
                ):
                    st.session_state.undo_stack.append(copy.deepcopy(db))
                    db["inventory"] = restore_cuts_to_inventory(
                        db["inventory"], batch_plan["executed_cuts_chronological"]
                    )
                    reloaded_queue = [
                        {
                            "name": p["part_name"],
                            "material": p.get("material", active_batch["material"]),
                            "length": float(p["req_l"]),
                            "width": float(p["req_w"]),
                            "height": float(p["req_h"])
                        }
                        for p in active_batch["part_records"]
                    ]
                    orig_set = set(active_batch["orig_indices"])
                    db["part_history"] = [
                        rec for idx, rec in enumerate(db["part_history"]) if idx not in orig_set
                    ]
                    validate_all_drafts(db)
                    save_project_db(st.session_state.current_project, db)

                    st.session_state.batch_queue = reloaded_queue
                    st.session_state.current_batch_name = active_batch["batch_name"]
                    st.session_state.pending_plan = None
                    st.session_state.active_draft_id = None
                    st.session_state.goto = "planner"
                    st.toast(
                        f"Uncommitted '{active_batch['batch_name']}', restored sheets to inventory, and loaded parts into Cut Planner!",
                        icon="✏️"
                    )
                    st.rerun()

            with bc5:
                st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                with st.popover("↩️ Undo / Delete", width="stretch"):
                    st.markdown(f"**Undo or Delete `{active_batch['batch_name']}`**")
                    st.caption("Choose whether to restore the cut sheets back to their original pre-batch sizes in inventory, or delete the history log only.")
                    if st.button(
                        "↩️ Undo Batch & Restore Sheets to Inventory",
                        key=f"undo_restore_{active_batch['batch_num']}",
                        type="primary",
                        width="stretch"
                    ):
                        st.session_state.undo_stack.append(copy.deepcopy(db))
                        db["inventory"] = restore_cuts_to_inventory(
                            db["inventory"], batch_plan["executed_cuts_chronological"]
                        )
                        orig_set = set(active_batch["orig_indices"])
                        db["part_history"] = [
                            rec for idx, rec in enumerate(db["part_history"]) if idx not in orig_set
                        ]
                        validate_all_drafts(db)
                        save_project_db(st.session_state.current_project, db)
                        st.toast(f"Undid '{active_batch['batch_name']}' and restored parent sheets to inventory!", icon="↩️")
                        st.rerun()

                    if st.button(
                        "🗑️ Delete History Record Only (Keep Inventory)",
                        key=f"del_only_{active_batch['batch_num']}",
                        width="stretch"
                    ):
                        st.session_state.undo_stack.append(copy.deepcopy(db))
                        orig_set = set(active_batch["orig_indices"])
                        db["part_history"] = [
                            rec for idx, rec in enumerate(db["part_history"]) if idx not in orig_set
                        ]
                        save_project_db(st.session_state.current_project, db)
                        st.toast(f"Deleted '{active_batch['batch_name']}' from history (inventory kept as-is).", icon="🗑️")
                        st.rerun()

            unique_batch_sheets = []
            for c in batch_plan["executed_cuts_chronological"]:
                sid = c["before_sheet"]["id"].split("-R")[0]
                if sid not in unique_batch_sheets:
                    unique_batch_sheets.append(sid)

            st.markdown(
                f"**Batch Summary (`{active_batch['batch_name']}`):**   "
                f"Material: `{active_batch['material']}`  |  "
                f"Parts: `{len(active_batch['part_records'])}`  |  "
                f"Total Pieces Cut: `{len(batch_plan['executed_cuts_chronological'])}`  |  "
                f"Root Sheets Pulled: `{', '.join(unique_batch_sheets)}`  |  "
                f"Committed: `{active_batch['timestamp']}` by **{active_batch.get('committed_by') or '—'}**"
            )

            ed_c1, ed_c2, ed_c3 = st.columns([1.8, 2.6, 1.2])
            with ed_c1:
                edited_bname = st.text_input(
                    "🏷️ Edit Batch Name (Renames PDF Export):",
                    value=active_batch["batch_name"],
                    key=f"bname_in_{active_batch['batch_num']}"
                )
            with ed_c2:
                edited_bcomm = st.text_input(
                    "💬 Edit Batch Commit Comment / Shop Note:",
                    value=active_batch.get("comment", ""),
                    key=f"bcomm_in_{active_batch['batch_num']}"
                )
            with ed_c3:
                st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                if st.button("💾 Save Batch Name & Note", key=f"save_bmeta_{active_batch['batch_num']}", width="stretch"):
                    final_bname = edited_bname.strip() or f"Batch_{active_batch['batch_num']}"
                    for o_idx in active_batch["orig_indices"]:
                        db["part_history"][o_idx]["batch_name"] = final_bname
                        db["part_history"][o_idx]["comment"] = edited_bcomm.strip()
                    save_project_db(st.session_state.current_project, db)
                    st.toast(f"Updated Batch Name to '{final_bname}'!", icon="💾")
                    st.rerun()

        mode_tab_batch, mode_tab_part = st.tabs([
            f"🗺️ A. Whole-Sheet Mark & Cut Layouts ({active_batch['batch_name']})",
            f"🧩 B. Inspect, Export or Undo Individual Part in '{active_batch['batch_name']}'"
        ])

        with mode_tab_batch:
            st.success(f"📋 **RACK PULL CHECKLIST FOR `{active_batch['batch_name']}` — Pull Sheet ID(s):** `{', '.join(unique_batch_sheets)}`")
            display_all_sheets_layout_svg(batch_plan)

            batch_parts_df = pd.DataFrame([
                {
                    "Part #": f"Part {i+1}",
                    "Part Name": p["part_name"],
                    "Material": p.get("material", "Foam"),
                    "Cut Footprint (L × W)": f'{fmt_dim(p["req_l"])} L × {fmt_dim(p["req_w"])} W',
                    "Target Z": f'{p["req_h"]:.3f}"',
                    "Bonded Stack Z": f'{p["stacked_h"]:.3f}" ({len(p["layers"])} Layers)',
                    "Sheets Used": ", ".join([l["source_id"] for l in p["layers"]]),
                    "CAM Glue Lines": ", ".join([f'Z={g:.3f}"' for g in p["glue_lines"]]) if p["glue_lines"] else "None (1 Layer)"
                }
                for i, p in enumerate(active_batch["part_records"])
            ])
            st.dataframe(batch_parts_df, width="stretch", hide_index=True)

        with mode_tab_part:
            part_recs = active_batch["part_records"]
            part_choices = [
                f"Part #{i+1} of {len(part_recs)}: {p['part_name']}  —  {fmt_dim(p['req_l'])} × {fmt_dim(p['req_w'])} × {p['stacked_h']:.3f}\" Stacked Z ({len(p['layers'])} Layers)"
                for i, p in enumerate(part_recs)
            ]

            with st.container(border=True):
                pc1, pc2, pc3 = st.columns([3.2, 1.5, 1.4])
                with pc1:
                    chosen_part_str = st.selectbox(
                        f"🧩 Select Individual Part in '{active_batch['batch_name']}':",
                        options=part_choices,
                        key=f"part_sel_{active_batch['batch_num']}"
                    )
                    p_sel_idx = part_choices.index(chosen_part_str)
                    single_rec = part_recs[p_sel_idx]
                    single_orig_idx = active_batch["orig_indices"][p_sel_idx]
                    single_part_plan = build_plan_from_part_records(
                        [single_rec], st.session_state.current_project, batch_name=active_batch["batch_name"]
                    )
                    clean_pname = clean_filename_slug(single_rec["part_name"], fallback=f"Part_{p_sel_idx+1}")
                    single_file_slug = f"{b_slug}_{clean_pname}"

                with pc2:
                    st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                    single_pdf_bytes = generate_cut_plan_pdf_bytes(
                        single_part_plan,
                        st.session_state.current_project,
                        title_override=f"{active_batch['batch_name']} — PART: {single_rec['part_name']}"
                    )
                    st.download_button(
                        f"📕 Export '{single_file_slug}.pdf'",
                        data=single_pdf_bytes,
                        file_name=f"{single_file_slug}.pdf",
                        mime="application/pdf",
                        type="primary",
                        width="stretch",
                        key=f"dl_single_pdf_{active_batch['batch_num']}_{p_sel_idx}"
                    )

                with pc3:
                    st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
                    if st.button(
                        "↩️ Undo / Remove Part",
                        key=f"undo_part_{active_batch['batch_num']}_{p_sel_idx}",
                        width="stretch",
                        help="Restores just this single part's foam layers back to inventory and removes this part from the committed batch."
                    ):
                        st.session_state.undo_stack.append(copy.deepcopy(db))
                        db["inventory"] = restore_cuts_to_inventory(
                            db["inventory"], single_part_plan["executed_cuts_chronological"]
                        )
                        del db["part_history"][single_orig_idx]
                        validate_all_drafts(db)
                        save_project_db(st.session_state.current_project, db)
                        st.toast(f"Removed '{single_rec['part_name']}' and restored its sheets to inventory!", icon="↩️")
                        st.rerun()

            p_tab1, p_tab2, p_tab3 = st.tabs([
                "📐 1. 3D CAM Layer Stackup & Glue-Line Stepdown Diagram",
                "🗺️ 2. Sheet Cut Layout (This Part's Layers Only)",
                "📋 3. Layer Origin Table"
            ])

            with p_tab1:
                display_stackup_svg(single_rec)
                if single_rec["glue_lines"]:
                    st.warning(
                        "🚫 **CAM STEPDOWN AVOIDANCE ZONES (Keep roughing/finishing axial stepdowns ±0.030\" away from glue joints):**\n" +
                        "\n".join([
                            f"- **Glue Bond #{i+1}:** `Z = {gl:.3f}\"`  ➔  **AVOID Z RANGE** `[{gl-0.030:.3f}\" to {gl+0.030:.3f}\"]` "
                            f"*(Safe stepdown: step to `{gl+0.040:.3f}\"`, then step directly to `{gl-0.040:.3f}\"`)*"
                            for i, gl in enumerate(single_rec["glue_lines"])
                        ])
                    )
                else:
                    st.success("✅ Single-layer block — zero internal glue lines to avoid in CAM!")

            with p_tab2:
                display_all_sheets_layout_svg(single_part_plan)

            with p_tab3:
                lyr_rows = []
                for lyr in single_rec["layers"]:
                    rem_str = ", ".join([f"{r['id']} ({r['length']}\"×{r['width']}\")" for r in lyr.get("remnants", [])]) or "None (Consumed)"
                    lyr_rows.append({
                        "Layer #": f"Layer {lyr['layer_num']} ({'BOTTOM' if lyr['layer_num']==1 else ('TOP' if lyr['layer_num']==len(single_rec['layers']) else 'MID')})",
                        "Thickness": f'{lyr["thickness"]:.3f}" ({to_tape_fraction(lyr["thickness"])})',
                        "Z-Elevation Range": f'Z: {lyr["z_bottom"]:.3f}" → {lyr["z_top"]:.3f}"',
                        "Source Sheet ID": lyr["source_id"],
                        "Sheet Size BEFORE Cut": f'{lyr["before_length"]}" L × {lyr["before_width"]}" W × {lyr["before_thickness"]}" T',
                        "High Density": "⚠️ YES" if lyr.get("high_density") else "No",
                        "Saw Procedure": lyr["cut_seq"],
                        "Remnants Created": rem_str
                    })
                st.dataframe(pd.DataFrame(lyr_rows), width="stretch", hide_index=True)


# ==============================================================================
# VIEW 5: 📖 HELP & WORKFLOW GUIDE (DEDICATED FULL-PAGE DOCUMENTATION)
# ==============================================================================
elif st.session_state.active_view == "help":
    with st.container(border=True):
        render_help_documentation()