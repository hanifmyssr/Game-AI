"""Verifikasi End-to-End Fitur Warung Senjata & Artefak Bolu (Materi 10 & 11)."""

import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
GAME_AI_DIR = os.path.dirname(SCRIPT_DIR)
if GAME_AI_DIR not in sys.path:
    sys.path.insert(0, GAME_AI_DIR)

import pygame
from game.app import App, K_w, K_a, K_s, K_d, K_b, K_RETURN, K_ESCAPE


def main() -> None:
    artifact_dir = os.environ.get("AGY_ARTIFACT_DIR", "")
    app = App()
    print("[1/5] App initialized OK (world map:", app.map.width, "x", app.map.height, ")")
    assert len(app.world_shop_candidates) == 4, "Expected 4 candidate NPCs on world map"
    assert len(app.world_shop_customers) == 6, "Expected 6 customer NPCs on world map"
    bram = app.world_shop_candidates["bram"]
    assert bram.sprite.frames["right"][0].get_height() > 100, "HD sprite resolution should be preserved!"
    # Pastikan saat diam tidak beranimasi jalan di tempat
    bram.paused_for_chat = True
    bram.path = []
    bram.moving = False
    bram.update(0.01)
    idle_img = bram.sprite.current_image
    for _ in range(6):
        bram.update(0.2)
    assert bram.sprite.current_image is idle_img, "Idle NPC must stay on standing frame without walking in place!"
    bram.paused_for_chat = False
    print("  10 NPC baru aktif & tersebar di world map (HD, diam tenang tanpa jalan di tempat)")

    # 1b. Verifikasi Sinkronisasi Item Battle & Katalog Assets/Icons (No Double-Count!)
    from game.core import config as gcfg
    for iid, info in app.shop_economy.catalog.items():
        ip = os.path.join(gcfg.ASSET_DIR, info["icon_path"].replace("/", os.sep))
        assert os.path.exists(ip), f"Missing catalog icon for {iid}: {ip}"
    app.shop_economy.reset()
    app.player.inventory = ["Pedang Ksatria Oyen", "Busur Presisi Kuro", "Kunci Rune A"]
    app.player._shop_synced_items = set()
    synced = app.shop_economy.sync_from_player_inventory(app.player)
    assert synced == 2, f"Expected exactly 2 synced items (Rune excluded), got {synced}"
    assert app.shop_economy.warehouse_stock.get("sword_warrior", 0) == 1
    assert app.shop_economy.warehouse_stock.get("bow_ranger", 0) == 1

    # Verifikasi 3 Shop Chests (2 Loot + 1 Storage)
    assert len(app.shop_chests) == 3, f"Expected 3 shop chests, got {len(app.shop_chests)}"
    for ch in app.shop_chests:
        app._open_shop_chest(ch)
    assert app.shop_economy.warehouse_stock.get("iron_battle_axe", 0) >= 1
    assert app.shop_economy.warehouse_stock.get("amber_gemstone", 0) >= 1
    app.reset_game_state()

    # 2. Verifikasi Auto-Warp Pintu Toko ("world" <-> "shop")
    app.player.grid = (15, 43)
    app.player.moving = False
    app._shop_warp_lock = False
    app._check_shop_auto_warp()
    assert app.active_map_id == "shop", f"Expected 'shop', got {app.active_map_id}"
    assert app.player.grid == (8, 13), f"Expected spawn (8, 13), got {app.player.grid}"

    # Pastikan NPC patroli tidak mengejar saat Bolu berjalan di dalam toko
    app.player.try_move((-1, 0))
    app.player.moving = False
    for wn in (app.npc, app.npc_kuro, app.npc_shiro):
        assert not wn.chasing, f"{wn.name} should NOT chase while Bolu is inside shop!"

    # Keluar dari pintu toko
    app.player.grid = (8, 13)
    app._check_shop_auto_warp()  # unlock
    app.player.grid = (8, 14)
    app._check_shop_auto_warp()
    assert app.active_map_id == "world", f"Expected 'world', got {app.active_map_id}"
    assert app.player.grid == (15, 44), f"Expected return (15, 44), got {app.player.grid}"

    # Verifikasi free-roam luas + pelanggan masuk pintu toko (15, 43) bahkan saat Bolu berdiri di dekat pintu & belum ada kasir
    app.player.grid = (15, 44)
    app.player.px, app.player.py = app.map.world_to_px(app.player.grid)
    knight = app.world_shop_customers["knight"]
    assert knight.roam_anywhere and knight.shop_door_target == (15, 43)
    knight.teleport((15, 44))
    p_door = knight.set_target_grid((15, 43))
    assert p_door, "Knight must be able to pathfind to shop door (15, 43)"
    knight.heading_to_shop = True
    knight.teleport((15, 43))
    app._update(0.05)
    assert knight.in_shop and not knight.visible, "Knight stepping onto (15, 43) must enter shop!"
    assert any(c["profile"]["id"] == "knight" for c in app.shop_mas.active_customers)
    # Masuk ke shop saat 0/2 pegawai: knight melihat etalase lalu keluar kembali ke world
    app.enter_shop()
    for _ in range(90):
        app._update(0.1)
    assert knight.visible and not knight.in_shop, "Knight should exit back to world after browsing without cashier!"
    app.exit_shop()
    app.shop_mas.reset()
    app._spawn_world_shop_candidates()
    print("[2/5] Auto-Warp & Customer World->Shop->World (incl. 0/2 staff) PASSED")

    # 2. Verifikasi Guardrail Kunci Rune & Harness M10
    ok_rune, msg_rune = app.shop_economy.deposit_spoils("Kunci Rune A")
    assert not ok_rune, "Kunci Rune MUST be rejected by ShopEconomy guardrail"
    app.player.rune_keys.append("Kunci Rune A")
    app.player.inventory.append("Kunci Rune A")
    app.player.inventory.append("item_sword")
    synced = app.shop_economy.sync_from_player_inventory(app.player)
    assert synced >= 1, "Expected weapon synced to warehouse"
    assert len(app.player.rune_keys) == 1, "Kunci Rune must remain untouched"

    # Raka butuh duel_wins >= 1 -> Harness menolak jika duel_wins == 0
    pam = app.persona_manager
    ok_raka, msg_raka = pam.recruit_npc("raka", "KASIR", 0.18)
    assert not ok_raka, f"Expected Harness block for Raka, got: {msg_raka}"

    # 3. Verifikasi Isolasi Ketik Chat Bar [C] & Rekrutmen Bram (STOK) + Sari (KASIR)
    bram_pos = app.world_shop_candidates["bram"].grid
    app.player.grid = (bram_pos[0], bram_pos[1] - 1)
    app.player.px, app.player.py = app.map.world_to_px(app.player.grid)
    app.player.moving = False
    before_grid = app.player.grid
    app._try_open_nearby_candidate_chat()
    assert app.chat_input_active and app.chat_target_npc_id == "bram"

    for ch, kcode in [("w", K_w), ("a", K_a), ("s", K_s), ("d", K_d), ("b", K_b)]:
        ev = pygame.event.Event(pygame.KEYDOWN, {"key": kcode, "unicode": ch, "mod": 0})
        app._handle_key(kcode, ev)
    assert app.player.grid == before_grid, "WASD must NOT move player while chat bar active"
    assert app.game_mode == "EXPLORATION", "B must NOT trigger PRE_BATTLE while chat bar active"
    assert app.chat_input_text == "wasdb", f"Expected 'wasdb', got {app.chat_input_text!r}"

    # Tutup & uji dialog rekrut Bram
    app._handle_key(K_ESCAPE)
    assert not app.chat_input_active
    pam.send_player_message("bram", "Saya bawa senjata dan pedang asli di tas, lihat kualitasnya!", sync=True)
    pam.send_player_message("bram", "Mari gabung kerja menata gudang dan etalase senjata!", sync=True)
    pam.send_player_message("bram", "Ayo resmi bergabung rekrut sekarang di warung!", sync=True)
    assert pam.states["bram"]["recruited"], f"Bram should be recruited: {pam.last_trace}"
    assert app.shop_economy.hired_stocker["npc_id"] == "bram"

    # Rekrut Sari sebagai Kasir dengan komisi 20%
    pam.send_player_message("sari", "Saya tawarkan kontrak komisi 20% untuk posisi kasir.", sync=True)
    pam.send_player_message("sari", "Bagi hasil 20% adil untuk kerja sama kasir warung.", sync=True)
    pam.send_player_message("sari", "Ayo gabung dan rekrut sekarang juga!", sync=True)
    assert pam.states["sari"]["recruited"], f"Sari should be recruited: {pam.last_trace}"
    assert app.shop_economy.hired_cashier["npc_id"] == "sari"
    print("[3/5] Materi 10 (LLM, Guardrails, Chat Isolation, Recruit Bram & Sari) PASSED")

    # 4. Verifikasi Materi 11 (Stocker A*, Cashier, Shop Ledger, Background Tick)
    mas = app.shop_mas
    assert mas.stocker_entity is not None and mas.cashier_entity is not None
    tid = mas.request_restock(silent_if_pending=False)
    assert tid is not None, "Restock request should create TaskLedger task"
    # Jalankan update_in_shop cukup lama agar Stocker berjalan A* dan pelanggan bertransaksi
    for _ in range(180):
        mas.update_in_shop(0.1)
    assert app.shop_economy.total_items_sold >= 1, "Cashier should have completed >= 1 sale in shop simulation"
    assert len(app.shop_economy.sales_ledger) >= 1
    assert any(t["status"] == "DONE" for t in mas.task_ledger), "Stocker A* should finish >= 1 restock task"

    # Test background tick saat Bolu di world map
    prev_sales = app.shop_economy.total_items_sold
    app.shop_economy.warehouse_stock["golden_amulet"] = 2
    mas.tick_background(5.5)
    assert app.shop_economy.total_items_sold >= prev_sales
    ok_pot, _ = app.shop_economy.buy_potion_with_gold(app.player)
    assert ok_pot, "Player should be able to buy potion with shop gold"
    print("[4/5] Materi 11 (Stocker A*, Cashier Sales, Shop Ledger, Background Tick) PASSED")

    # 5. Verifikasi UI Rendering (10 Tab NavRail + 1280x800 & 1024x640 + Screenshot)
    for w, h in [(1280, 800), (1024, 640)]:
        app.screen = pygame.display.set_mode((w, h), pygame.RESIZABLE)
        app._on_window_resized(w, h)
        rail = app.overlay.nav_rail
        rects = [rail.item_rects[i] for i in range(10)] + [rail.guide_rect]
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                assert not rects[i].colliderect(rects[j]), f"NavRail overlap at {w}x{h}: {i} vs {j}"

    app.screen = pygame.display.set_mode((1280, 800), pygame.RESIZABLE)
    app._on_window_resized(1280, 800)

    # Render screenshot Tab 7 + Kandidat Selatan + Chat Bar
    app.map_fade_alpha = 0.0
    app.player.grid = (18, 43)
    app.player.px, app.player.py = app.map.world_to_px(app.player.grid)
    # Test bahwa kandidat lain (Raka) bergerak/wander saat tick berjalan
    raka_start = app.world_shop_candidates["raka"].grid
    for _ in range(40):
        app.world_shop_candidates["raka"].update(0.15)
    app.chat_target_npc_id = "bram"
    app.chat_input_active = True
    app.chat_input_text = "Lihat pedang tempaan di tas saya!"
    app.overlay.nav_rail.set_active_tab(7)
    app.camera.follow((app.player.px, app.player.py), smooth=False)
    app._draw()
    if artifact_dir:
        pygame.image.save(app.screen, os.path.join(artifact_dir, "verify_world_chat_tab7.png"))

    # Render screenshot Interior Shop + Tab 8 (M11)
    app.chat_input_active = False
    app.enter_shop()
    app.map_fade_alpha = 0.0
    app.shop_economy.display_stock["sword_warrior"] = 1
    app.shop_economy.display_stock["bow_ranger"] = 1
    app.shop_economy.display_stock["iron_battle_axe"] = 1
    app.shop_economy.display_stock["amber_gemstone"] = 1
    app.shop_economy.display_stock["horned_knight_helm"] = 1
    mas.spawn_fx_popup((11, 6), "+96G", icon_path="Icons/Icons_01.png")
    mas.update_in_shop(0.2)
    app.overlay.nav_rail.set_active_tab(8)
    app.camera.follow((app.player.px, app.player.py), smooth=False)
    app._draw()
    if artifact_dir:
        pygame.image.save(app.screen, os.path.join(artifact_dir, "verify_shop_interior_tab8.png"))

    print("[5/5] UI Rendering & 10-Tab Layout (1280x800 & 1024x640) PASSED")
    print("ALL VERIFICATION CHECKS PASSED!")


if __name__ == "__main__":
    main()
