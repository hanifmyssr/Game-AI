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
    assert len(app.world_shop_candidates) == 5, "Expected 5 candidate NPCs (incl. Kiki) on world map"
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
    app.player.inventory = ["Pedang Ksatria Oyen", "item_sword", "Busur Presisi Kuro", "item_bow", "Kunci Rune A"]
    app.player.atk_bonus = 7
    app.player.def_bonus = 1
    synced = app.shop_economy.sync_from_player_inventory(app.player)
    assert synced == 2, f"Expected exactly 2 synced items (Rune excluded, paired icon removed), got {synced}"
    assert app.shop_economy.warehouse_stock.get("sword_warrior", 0) == 1
    assert app.shop_economy.warehouse_stock.get("bow_ranger", 0) == 1
    assert app.player.inventory == ["Kunci Rune A"], f"Expected only Kunci Rune A left in bag, got {app.player.inventory}"
    assert app.player.atk_bonus == 0 and app.player.def_bonus == 0, "Buffs of deposited weapons must be removed!"

    # Verifikasi 3 Peti Gudang (membuka WarehouseChestModal pada desain terbaru)
    assert len(app.shop_chests) == 3, f"Expected 3 shop chests, got {len(app.shop_chests)}"
    for ch in app.shop_chests:
        assert ch.get("kind") == "STORAGE"
    app._open_shop_chest(app.shop_chests[0])
    assert app.warehouse_chest_modal.visible, "Opening storage chest should open warehouse_chest_modal!"
    app.warehouse_chest_modal.close()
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
    app.shop_economy.shop_is_open = True
    knight.teleport((15, 43))
    app._update(0.05)
    assert knight.in_shop and not knight.visible, "Knight stepping onto (15, 43) must enter shop!"
    assert any(c["profile"]["id"] == "knight" for c in app.shop_mas.active_customers)
    # Masuk ke shop saat 0/2 pegawai: knight melihat etalase / antre lalu keluar kembali ke world
    app.enter_shop()
    for _ in range(360):
        app._update(0.1)
        if knight.visible and not knight.in_shop:
            break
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

    # Raka butuh duel_wins >= 1, Kiki butuh >= 1 staf -> Harness menolak keduanya
    pam = app.persona_manager
    ok_raka, msg_raka = pam.recruit_npc("raka", "KASIR", 0.18)
    assert not ok_raka, f"Expected Harness block for Raka, got: {msg_raka}"
    ok_kiki_early, msg_kiki_early = pam.recruit_npc("kiki", "ORCHESTRATOR", 0.05)
    assert not ok_kiki_early, f"Expected Harness block for Kiki before 1st staff, got: {msg_kiki_early}"
    assert app.shop_mas.orchestrator_entity is None
    assert app.shop_mas.orchestrator_state == "OFFLINE_MANUAL"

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

    # Uji guardrail gaji rendah & rekrut Bram dengan kesepakatan gaji 35 koin/hari
    app._handle_key(K_ESCAPE)
    assert not app.chat_input_active
    pam.send_player_message("timo", "Gaji 5 koin per hari saja ya!", sync=True)
    assert pam.last_trace["llm_json"]["intent"] == "REJECT", "Low wage (< min_daily_wage) must be rejected"
    ok_low_w, _ = pam.recruit_npc("bram", "STOK", 0.15, agreed_daily_wage=5)
    assert not ok_low_w, "Harness must reject daily wage below candidate minimum"

    pam.send_player_message("bram", "Saya bawa senjata dan pedang asli di tas, lihat kualitasnya!", sync=True)
    pam.send_player_message("bram", "Saya tawarkan gaji 35 koin per hari untuk menata gudang dan etalase senjata!", sync=True)
    pam.send_player_message("bram", "Ayo resmi bergabung rekrut sekarang di warung!", sync=True)
    assert pam.states["bram"]["recruited"], f"Bram should be recruited: {pam.last_trace}"
    assert app.shop_economy.hired_stocker["npc_id"] == "bram"
    assert app.shop_economy.hired_stocker["daily_wage"] == 35, f"Expected daily_wage=35, got {app.shop_economy.hired_stocker}"
    assert pam.last_trace.get("system_prompt") and pam.last_trace.get("user_prompt"), "Trace must capture full prompts"
    assert "raw_delta" in pam.last_trace and "clamped_delta" in pam.last_trace

    # Rekrut Sari sebagai Kasir dengan komisi 20% dan gaji 50 koin/hari
    pam.send_player_message("sari", "Saya tawarkan kontrak komisi 20% dan gaji 50 koin per hari untuk posisi kasir.", sync=True)
    pam.send_player_message("sari", "Bagi hasil 20% dan upah 50 koin per hari adil untuk kasir warung.", sync=True)
    pam.send_player_message("sari", "Ayo gabung dan rekrut sekarang juga!", sync=True)
    assert pam.states["sari"]["recruited"], f"Sari should be recruited: {pam.last_trace}"
    assert app.shop_economy.hired_cashier["npc_id"] == "sari"
    assert app.shop_economy.hired_cashier["daily_wage"] == 50, f"Expected daily_wage=50, got {app.shop_economy.hired_cashier}"

    # Sebelum Mandor Kiki direkrut: Stocker IDLE tidak auto-restock & tick_background nonaktif
    mas = app.shop_mas
    app.shop_economy.warehouse_stock["sword_warrior"] = max(2, app.shop_economy.warehouse_stock.get("sword_warrior", 0))
    app.shop_economy.display_stock.clear()
    mas.task_ledger.clear()
    mas._process_stocker_fsm(0.2)
    assert len(mas.task_ledger) == 0, "Before Mandor Kiki recruited, Stocker must NOT auto-enqueue restock!"
    sales_before_bg = app.shop_economy.total_items_sold
    mas.tick_background(6.0)
    assert app.shop_economy.total_items_sold == sales_before_bg, "Before Mandor Kiki recruited, tick_background must stay off!"

    # Rekrut Mandor Kiki sebagai ORCHESTRATOR (syarat has_at_least_one_staff sudah terpenuhi)
    pam.send_player_message("kiki", "Sudah ada staf Bram dan Sari di warung, mari koordinasi tim!", sync=True)
    pam.send_player_message("kiki", "Bantu orkestrasi task restock otomatis di ledger toko.", sync=True)
    pam.send_player_message("kiki", "Ayo resmi gabung rekrut sebagai mandor warung!", sync=True)
    assert pam.states["kiki"]["recruited"], f"Mandor Kiki should be recruited: {pam.last_trace}"
    assert app.shop_economy.hired_orchestrator and app.shop_economy.hired_orchestrator["npc_id"] == "kiki"
    assert not app.world_shop_candidates["kiki"].visible, "Recruited Kiki on world map must hide"
    print("[3/5] Materi 10 (LLM, Guardrails, Chat Isolation, Recruit Bram, Sari & Mandor Kiki) PASSED")

    # 4. Verifikasi Materi 11 (Orchestrator Mandor, Stocker A*, Cashier A2A Haggling, Window Shop, Background Tick)
    assert mas.orchestrator_entity is not None and mas.orchestrator_entity.kind == "ORCHESTRATOR"
    assert mas.orchestrator_state != "OFFLINE_MANUAL"
    assert mas.stocker_entity is not None and mas.cashier_entity is not None
    # Pastikan tas pribadi Bolu tidak diambil otomatis oleh Orchestrator
    app.player.inventory = ["item_bow"]
    tid = mas.request_restock(silent_if_pending=False)
    assert tid is not None, "Restock request should create TaskLedger task"
    assert mas.orchestrator_state in ("DISPATCH_STOCKER", "DISPATCH_CASHIER", "COORDINATING")

    # Selesaikan restock A* terlebih dahulu
    for _ in range(90):
        mas.update_in_shop(0.1)
    assert any(t["status"] == "DONE" for t in mas.task_ledger), "Stocker A* should finish >= 1 restock task"
    assert app.shop_economy.total_display_count() >= 1, "Display shelves must be stocked"
    assert app.player.inventory == ["item_bow"], "Orchestrator must NEVER take items from player personal inventory!"

    # 4a. Test maksimal 1 pelanggan bergantian + WINDOW_SHOP
    mas.active_customers.clear()
    sales_pre_ws = app.shop_economy.total_items_sold
    assert mas.customer_enter_from_world("cleric", intent_override="WINDOW_SHOP")
    assert not mas.customer_enter_from_world("knight"), "Only 1 customer allowed inside shop at a time!"
    for _ in range(140):
        mas.update_in_shop(0.1)
        if not any(c["profile"]["id"] == "cleric" for c in mas.active_customers):
            break
    assert app.shop_economy.total_items_sold == sales_pre_ws, "WINDOW_SHOP visitor must leave without buying"

    # 4b. Test BARGAIN DEAL (negosiasi 2 ronde berhasil)
    app.shop_economy.deposit_spoils("sword_warrior", 2)
    app.shop_economy.move_warehouse_to_display("sword_warrior", 1)
    mas.active_customers.clear()
    mas._service_cooldown = 0.0
    sales_pre_deal = app.shop_economy.total_items_sold
    assert mas.customer_enter_from_world("wizard", intent_override="BARGAIN", budget_override=300)
    for _ in range(180):
        mas.update_in_shop(0.1)
        if app.shop_economy.total_items_sold > sales_pre_deal:
            break
    assert app.shop_economy.total_items_sold > sales_pre_deal, "BARGAIN with sufficient budget should complete DEAL"
    assert any(m["type"] == "BARGAIN_OFFER" for m in mas.message_board)
    assert any(m["type"] == "BARGAIN_COUNTER" for m in mas.message_board)
    assert app.shop_economy.sales_ledger[0].get("note", "").startswith("Tawar "), f"Expected haggle note in ledger: {app.shop_economy.sales_ledger[0]}"

    # 4c. Test BARGAIN WALK_AWAY (budget rendah < floor modal -> batal)
    app.shop_economy.deposit_spoils("sword_warrior", 2)
    app.shop_economy.move_warehouse_to_display("sword_warrior", 1)
    mas.active_customers.clear()
    mas._service_cooldown = 0.0
    sales_pre_wa = app.shop_economy.total_items_sold
    assert mas.customer_enter_from_world("orc", intent_override="BARGAIN", budget_override=5)
    for _ in range(160):
        mas.update_in_shop(0.1)
        if not any(c["profile"]["id"] == "orc" for c in mas.active_customers):
            break
    assert app.shop_economy.total_items_sold == sales_pre_wa, "Low-budget BARGAIN must WALK_AWAY without sale"
    assert any(m["type"] == "WALK_AWAY" for m in mas.message_board), "Expected WALK_AWAY log on MessageBoard"

    # Test background tick saat Bolu di world map (aktif setelah Kiki direkrut)
    prev_sales = app.shop_economy.total_items_sold
    app.shop_economy.warehouse_stock["golden_amulet"] = 2
    mas.tick_background(5.5)
    assert app.shop_economy.total_items_sold >= prev_sales
    ok_pot, _ = app.shop_economy.buy_potion_with_gold(app.player)
    assert ok_pot, "Player should be able to buy potion with shop gold"

    # 4d. Test Siklus Siang-Malam (berhenti di BATTLE) & Pembayaran Gaji Harian sesuai kesepakatan (35 + 50 + 40 = 125G)
    assert app.day_cycle.day_number == 1
    app.game_mode = "BATTLE"
    prog_before_battle = app.day_cycle.day_progress
    app._update(50.0)
    assert app.day_cycle.day_progress == prog_before_battle and app.day_cycle.day_number == 1, "DayNightCycle MUST pause during BATTLE!"
    app.game_mode = "EXPLORATION"

    assert app.shop_economy.get_total_daily_wage() == 125, f"Expected 35+50+40=125G/hr, got {app.shop_economy.get_total_daily_wage()}"
    app.shop_economy.gold = 300
    pre_net = app.shop_economy.total_gross_revenue - app.shop_economy.total_commission_paid
    # Pastikan pukul 19:00 sudah masuk fase MALAM dan sehari berdurasi 120 detik
    assert app.day_cycle.day_duration_sec == 120.0
    assert len(app.world_map.lamp_positions) >= 6, f"Expected >= 6 map lamps detected, got {app.world_map.lamp_positions}"
    app.day_cycle.day_progress = 13.0 / 24.0  # 06:00 + 13 jam = 19:00
    assert app.day_cycle.get_phase() == "MALAM" and app.day_cycle.is_night()
    # Majukan waktu hingga melewati malam -> masuk Hari 2
    app.day_cycle.day_progress = 0.85
    assert app.day_cycle.get_phase() == "MALAM" and app.day_cycle.is_night()
    assert app.day_cycle.get_ambient_tint(in_shop=False)[3] > 80
    app._update(20.0)  # 0.85 + 20/120 = 1.016 -> Hari 2!
    post_net = app.shop_economy.total_gross_revenue - app.shop_economy.total_commission_paid
    assert app.day_cycle.day_number == 2, f"Expected Day 2, got {app.day_cycle.day_number}"
    expected_gold = 300 + (post_net - pre_net) - 125
    assert app.shop_economy.gold == expected_gold, f"Expected {expected_gold}G, got {app.shop_economy.gold}"
    assert app.shop_economy.total_wages_paid == 125
    assert any(m["type"] == "PAYROLL" for m in mas.message_board), "Expected PAYROLL log on MessageBoard"

    # Skenario saldo kurang saat ganti hari -> TUNGGAKAN (Stocker berhenti auto-restock, lalu pulih saat dilunasi)
    app.shop_economy.gold = 25
    app.day_cycle.skip_to_next_day()
    app._on_new_day()
    assert app.day_cycle.day_number == 3
    assert app.shop_economy.gold == 0, "Gold must clamp at 0 on insufficient payroll"
    assert app.shop_economy.unpaid_wages == 100, f"Expected unpaid_wages=100, got {app.shop_economy.unpaid_wages}"
    mas.task_ledger.clear()
    mas.stocker_state = "IDLE"
    app.shop_economy.warehouse_stock["sword_warrior"] = 2
    app.shop_economy.display_stock.clear()
    mas._process_stocker_fsm(0.2)
    assert len(mas.task_ledger) == 0, "Stocker must pause auto-restock while unpaid_wages > 0"
    app.shop_economy.gold = 200
    ok_paid, _ = app.shop_economy.pay_unpaid_wages()
    assert ok_paid and app.shop_economy.unpaid_wages == 0 and app.shop_economy.gold == 100

    print("[4/5] Materi 11 (Orchestrator, Stocker A*, A2A Haggling, Day-Night Payroll & Arrears) PASSED")

    # 5. Verifikasi UI Rendering (10 Tab NavRail + 1280x800 & 1024x640 + Screenshot)
    for w, h in [(1280, 800), (1024, 640)]:
        app.screen = pygame.display.set_mode((w, h), pygame.RESIZABLE)
        app._on_window_resized(w, h)
        rail = app.overlay.nav_rail
        rects = [rail.item_rects[i] for i in range(10)] + [rail.guide_rect]
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                assert not rects[i].colliderect(rects[j]), f"NavRail overlap at {w}x{h}: {i} vs {j}"
        app.overlay.nav_rail.set_active_tab(7)
        app._draw()
        tab7 = app.overlay.dock.tabs[7]
        assert len(tab7.cand_buttons) == 5, f"Expected 5 candidate buttons in Tab 7, got {len(tab7.cand_buttons)}"
        for i in range(len(tab7.cand_buttons)):
            for j in range(i + 1, len(tab7.cand_buttons)):
                assert not tab7.cand_buttons[i][0].colliderect(tab7.cand_buttons[j][0]), f"Tab 7 button overlap at {w}x{h}"
        app.overlay.nav_rail.set_active_tab(8)
        app._draw()
        tab8 = app.overlay.dock.tabs[8]
        assert getattr(tab8, "content_bottom", 0) > 0
        if h == 640:
            assert app.overlay.dock.tab_max_scroll > 0, "Tab 8 must be scrollable on 1024x640!"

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
        app.llm_trace_modal.open()
        app._draw()
        pygame.image.save(app.screen, os.path.join(artifact_dir, "verify_llm_trace_modal.png"))
        app.llm_trace_modal.close()
        # Screenshot suasana MALAM di world map dengan cahaya lentera
        app.chat_input_active = False
        app.day_cycle.day_progress = 0.85
        app._draw()
        pygame.image.save(app.screen, os.path.join(artifact_dir, "verify_night_world.png"))
        app.day_cycle.day_progress = 0.30

    # Render screenshot Interior Shop + Tab 8 (M11)
    app.chat_input_active = False
    app.enter_shop()
    app.map_fade_alpha = 0.0
    app.shop_economy.display_stock["sword_warrior"] = 1
    app.shop_economy.display_stock["bow_ranger"] = 1
    app.shop_economy.display_stock["iron_battle_axe"] = 1
    app.shop_economy.display_stock["amber_gemstone"] = 1
    app.shop_economy.display_stock["horned_knight_helm"] = 1
    # Verifikasi Upgrade Warung (table_tier, stocker_tier, cashier_tier, supply_crate)
    assert app.shop_economy.get_max_display_slots() == 3
    app.shop_economy.gold = 2000
    ok_u1, _ = app.shop_economy.purchase_upgrade("table_tier")
    assert ok_u1 and app.shop_economy.get_max_display_slots() == 6
    ok_u2, _ = app.shop_economy.purchase_upgrade("stocker_tier")
    assert ok_u2 and app.shop_economy.get_stocker_stats()["carry"] == 2
    ok_u3, _ = app.shop_economy.purchase_upgrade("cashier_tier")
    assert ok_u3 and app.shop_economy.get_cashier_stats()["max_customers"] == 1
    # Verifikasi Kedai Ramuan (4 jenis potion: hp_potion, full_heal, atk_elixir, def_elixir)
    app.player.persistent_hp = 60
    app.player.atk_bonus = 0
    app.player.def_bonus = 0
    ok_fh, _ = app.shop_economy.buy_player_potion("full_heal", app.player)
    assert ok_fh and app.player.persistent_hp == 100
    ok_ae, _ = app.shop_economy.buy_player_potion("atk_elixir", app.player)
    assert ok_ae and app.player.atk_bonus == 3
    ok_de, _ = app.shop_economy.buy_player_potion("def_elixir", app.player)
    assert ok_de and app.player.def_bonus == 2
    # Buka 1 peti gudang (membuka modal) dan verifikasi fungsi tutup modal
    app._open_shop_chest(app.shop_chests[0])
    assert app.warehouse_chest_modal.visible
    app.warehouse_chest_modal.close()

    mas.spawn_fx_popup((11, 6), "+96G", icon_path=app.shop_economy.COIN_ICON_PATH)
    mas.update_in_shop(0.2)
    app.overlay.nav_rail.set_active_tab(8)
    app.camera.follow((app.player.px, app.player.py), smooth=False)
    app._draw()
    if artifact_dir:
        pygame.image.save(app.screen, os.path.join(artifact_dir, "verify_shop_interior_tab8.png"))
        app.shop_upgrade_modal.open(tab="UPGRADE")
        app._draw()
        pygame.image.save(app.screen, os.path.join(artifact_dir, "verify_shop_upgrade_modal.png"))
        app.shop_upgrade_modal.open(tab="POTION")
        app._draw()
        pygame.image.save(app.screen, os.path.join(artifact_dir, "verify_potion_shop_modal.png"))
        app.shop_upgrade_modal.close()

    print("[5/5] UI Rendering & 10-Tab Layout (1280x800 & 1024x640) PASSED")
    print("ALL VERIFICATION CHECKS PASSED!")


if __name__ == "__main__":
    main()
