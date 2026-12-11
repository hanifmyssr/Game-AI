"""Konverter Peta Interior Toko (assets/maps/shop_map.tmj) ke data/map_shop.json.

Otomatis memotong margin kosong (seperti kolom kiri kosong x=0..5 pada TMJ)
agar tidak ada area hitam di sisi kiri peta interior toko.

Cara pakai:
    python scratch/convert_shop_map.py
"""

import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
GAME_AI_DIR = os.path.dirname(SCRIPT_DIR)
TMJ_PATH = sys.argv[1] if len(sys.argv) > 1 else os.path.join(GAME_AI_DIR, "assets", "maps", "shop_map.tmj")
OUT_JSON = sys.argv[2] if len(sys.argv) > 2 else os.path.join(GAME_AI_DIR, "data", "map_shop.json")


def convert() -> None:
    if not os.path.exists(TMJ_PATH):
        print(f"Error: {TMJ_PATH} tidak ditemukan.")
        return

    base_dir = os.path.dirname(TMJ_PATH)
    with open(TMJ_PATH, "r", encoding="utf-8") as f:
        tmj = json.load(f)

    raw_w = int(tmj["width"])
    raw_h = int(tmj["height"])
    cs = int(tmj.get("tilewidth", 32))

    ts_list = []
    for ts in tmj.get("tilesets", []):
        fgid = int(ts["firstgid"])
        img_src = ts.get("image", "")
        cols = int(ts.get("columns", 1))
        tile_count = int(ts.get("tilecount", 1))
        abs_img = os.path.normpath(os.path.join(base_dir, img_src))
        norm_img = os.path.relpath(abs_img, os.path.join(GAME_AI_DIR, "assets")).replace("\\", "/")
        ts_list.append((fgid, fgid + tile_count - 1, cols, norm_img, ts.get("name", "")))
    ts_list.sort(key=lambda x: x[0])

    def get_tile(gid: int):
        clean = gid & 0x1FFFFFFF
        for fgid, lgid, cols, img, name in ts_list:
            if fgid <= clean <= lgid:
                lid = clean - fgid
                return img, lid % cols, lid // cols, name, lid
        return None

    # Hitung bounding box sel non-kosong agar kolom kosong (mis. x=0..5) terpotong rapi
    occupied_xs = []
    occupied_ys = []
    for l in tmj.get("layers", []):
        if l.get("type") != "tilelayer":
            continue
        for idx, gid in enumerate(l.get("data", [])):
            if gid != 0:
                occupied_xs.append(idx % raw_w)
                occupied_ys.append(idx // raw_w)

    min_x = min(occupied_xs) if occupied_xs else 0
    max_x = max(occupied_xs) if occupied_xs else (raw_w - 1)
    min_y = min(occupied_ys) if occupied_ys else 0
    max_y = max(occupied_ys) if occupied_ys else (raw_h - 1)

    w = max_x - min_x + 1
    h = max_y - min_y + 1

    layers_by_name = {
        l["name"].lower(): l for l in tmj.get("layers", []) if l.get("type") == "tilelayer"
    }

    ground = []
    decorations = []
    obstacles = []
    ordered_layers = []

    raw_door = (14, 14)
    door_exit = (raw_door[0] - min_x, raw_door[1] - min_y)
    floor_layer_data = layers_by_name.get("floor", {}).get("data", [])
    sample_floor_gid = floor_layer_data[13 * raw_w + 14] if len(floor_layer_data) > 13 * raw_w + 14 else 0

    for l in tmj.get("layers", []):
        if l.get("type") != "tilelayer":
            continue
        lname = l["name"].lower()
        data = list(l.get("data", []))
        if lname == "floor" and len(data) > raw_door[1] * raw_w + raw_door[0]:
            if data[raw_door[1] * raw_w + raw_door[0]] == 0 and sample_floor_gid:
                data[raw_door[1] * raw_w + raw_door[0]] = sample_floor_gid

        layer_tiles = []
        is_wall_or_furn = lname in ("wall", "wall2", "wall3", "furniture")
        for idx, gid in enumerate(data):
            if gid == 0:
                continue
            t = get_tile(gid)
            if not t:
                continue
            raw_gx = idx % raw_w
            raw_gy = idx // raw_w
            if not (min_x <= raw_gx <= max_x and min_y <= raw_gy <= max_y):
                continue
            gx = raw_gx - min_x
            gy = raw_gy - min_y
            img, ax, ay, _, _ = t
            entry = {"x": gx, "y": gy, "src": img, "atlas_x": ax, "atlas_y": ay}
            layer_tiles.append(entry)
            if lname in ("floor", "carpet"):
                ground.append(entry)
            elif is_wall_or_furn:
                obstacles.append(entry)
            else:
                decorations.append(entry)

        if layer_tiles:
            ordered_layers.append({"name": l["name"], "tiles": layer_tiles})

    floor_coords = {(g["x"], g["y"]) for g in ground}
    obs_coords = {(o["x"], o["y"]) for o in obstacles}
    for gy in range(h):
        for gx in range(w):
            if (gx, gy) not in floor_coords and (gx, gy) not in obs_coords:
                obstacles.append({"x": gx, "y": gy, "src": "", "atlas_x": 0, "atlas_y": 0})

    obstacles = [o for o in obstacles if (o["x"], o["y"]) != door_exit]

    def shift(pt):
        return [pt[0] - min_x, pt[1] - min_y]

    poi = {
        "exit_door": shift([14, 14]),
        "player_spawn": shift([14, 13]),
        "storage_point": shift([8, 4]),
        "cashier_spot": shift([17, 6]),
        "customer_queue": [shift([15, 7]), shift([14, 8]), shift([13, 9])],
        "display_shelves": [shift([11, 10]), shift([17, 10]), shift([16, 4])],
        "display_rack_slots": [
            shift([9, 9]), shift([9, 10]),
            shift([19, 9]), shift([19, 10]),
            shift([19, 4]), shift([19, 5]),
        ],
    }

    shop_doc = {
        "schema_version": 1,
        "name": "Warung_Senjata_Artefak_Bolu",
        "cell_size": cs,
        "grid": {"min_x": 0, "min_y": 0, "width": w, "height": h},
        "ground_asset": ts_list[0][3] if ts_list else "tilesets/shop_interior/InteriorTilesLITE.png",
        "layers": ordered_layers,
        "water": [],
        "ground": ground,
        "decorations": decorations,
        "obstacles": obstacles,
        "foliage": {"trees": [], "bushes": [], "flowers": []},
        "chickens": [],
        "spawns": {
            "player": {"grid_x": poi["player_spawn"][0], "grid_y": poi["player_spawn"][1]},
            "chests": [],
        },
        "shop_poi": poi,
    }

    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(shop_doc, f, indent=2)

    print(f"Berhasil mengonversi {TMJ_PATH} -> {OUT_JSON} (cropped offset=({min_x},{min_y}) -> {w}x{h}, cell={cs}px)")
    print(f"POI: {poi}")


if __name__ == "__main__":
    convert()
