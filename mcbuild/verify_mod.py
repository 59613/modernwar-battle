# -*- coding: utf-8 -*-
import os, io, json, re, zipfile, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, 'mw', 'root')
def _dp_ver():
    p = os.path.join(os.path.dirname(HERE), 'versions.properties')
    for line in io.open(p, encoding='utf-8'):
        line = line.strip()
        if line.startswith('datapack'):
            return line.split('=', 1)[1].strip()
    raise SystemExit('versions.properties: missing datapack=')


DP_VER = _dp_ver()
jar = os.path.join(HERE, '现代战争战局_modernwar-%s.jar' % DP_VER)

print('=== 1. jar contents ===')
with zipfile.ZipFile(jar) as z:
    names = z.namelist()
    bad = 0
    for n in names:
        info = z.getinfo(n)
        if info.file_size == 0:
            print('  EMPTY FILE:', n)
            bad += 1
    print('  files:', len(names), 'empty:', bad)

print('=== 2. JSON parse ===')
jbad = []
for base, _, files in os.walk(ROOT):
    for f in files:
        if not f.endswith('.json'):
            continue
        p = os.path.join(base, f)
        try:
            json.loads(io.open(p, encoding='utf-8').read())
        except Exception as e:
            jbad.append((p, str(e)))
print('  json files checked, bad:', len(jbad))
for b in jbad:
    print('   ', b)

print('=== 3. mcfunction syntax sanity ===')
issues = []
for base, _, files in os.walk(ROOT):
    for f in files:
        if not f.endswith('.mcfunction'):
            continue
        p = os.path.join(base, f)
        for i, line in enumerate(io.open(p, encoding='utf-8').read().split('\n'), 1):
            s = line.strip()
            if not s or s.startswith('#'):
                continue
            # bracket balance
            if s.count('{') != s.count('}'):
                issues.append((f, i, 'brace', s[:80]))
            if s.count('[') != s.count(']'):
                issues.append((f, i, 'bracket', s[:80]))
            if s.count('"') % 2 != 0:
                issues.append((f, i, 'quote', s[:80]))
print('  issues:', len(issues))
for it in issues[:40]:
    print('   ', it)

print('=== 4. function references ===')
defined = set()
for base, _, files in os.walk(os.path.join(ROOT, 'data', 'modernwar', 'functions')):
    for f in files:
        if f.endswith('.mcfunction'):
            rel = os.path.relpath(os.path.join(base, f),
                                  os.path.join(ROOT, 'data', 'modernwar', 'functions'))
            defined.add(rel.replace('\\', '/')[:-len('.mcfunction')])
refs = set()
pat = re.compile(r'function\s+modernwar:([a-z0-9_/]+)')
for base, _, files in os.walk(ROOT):
    for f in files:
        if not f.endswith('.mcfunction'):
            continue
        txt = io.open(os.path.join(base, f), encoding='utf-8').read()
        for m in pat.finditer(txt):
            refs.add(m.group(1))
missing = sorted(refs - defined)
unused = sorted(defined - refs)
print('  defined:', len(defined), 'referenced:', len(refs))
print('  MISSING:', missing)
print('  never referenced (ok for entry points):', unused)

print('=== 5. command head whitelist ===')
OK_HEADS = set('''execute scoreboard summon kill tag fill setblock tellraw particle
team gamerule gamemode clear effect xp give tp spawnpoint title playsound bossbar
difficulty function data say spreadplayers trigger loot
item advancement recipe sbw superbwarfare'''.split())
badcmd = []
for base, _, files in os.walk(ROOT):
    for f in files:
        if not f.endswith('.mcfunction'):
            continue
        for i, line in enumerate(io.open(os.path.join(base, f), encoding='utf-8').read().split('\n'), 1):
            s = line.strip()
            if not s or s.startswith('#'):
                continue
            head = s.split()[0]
            if head not in OK_HEADS:
                badcmd.append((f, i, s[:100]))
print('  bad commands:', len(badcmd))
for b in badcmd[:40]:
    print('   ', b)

print('=== 6. mods.toml ===')
try:
    import tomllib
    raw = io.open(os.path.join(ROOT, 'META-INF', 'mods.toml'), 'rb').read()
    t = tomllib.loads(raw.decode('utf-8'))
    print('  parsed ok; modLoader=', t.get('modLoader'), 'mods=', len(t.get('mods', [])))
    print('  modId=', t['mods'][0]['modId'], 'version=', t['mods'][0]['version'])
except Exception as e:
    print('  TOML ERROR:', e)

print('=== 7. item id existence (superbwarfare) ===')
# collect ids referenced in functions + recipes, check against known list
known = set('''steel_ingot lead_ingot tungsten_ingot silver_ingot cemented_carbide_ingot
copper_plate steel_plate engineering_plastic cell battery small_battery_pack medium_battery_pack
large_battery_pack rifle_ammo handgun_ammo shotgun_ammo sniper_ammo heavy_ammo
small_shell_ap small_shell_he small_shell_gs small_shell_aa medium_shell_ap medium_shell_he
medium_shell_gs large_shell_ap large_shell_he medium_rocket_ap medium_anti_ground_missile
large_aerial_bomb common_material_pack rare_material_pack epic_material_pack legendary_material_pack
tactical_terminal container handgun_ammo_box rifle_ammo_box coal_powder iron_powder
data_chip_substrate ancient_cpu empty_perk motor large_motor track wheel laser_unit
light_armament_module medium_armament_module heavy_armament_module cannon_core repair_tool crowbar
armor_plate medical_kit vehicle_key mortar_shell rpg_rocket_tbg small_rocket javelin_missile
tow_missile flying_flare_ammo vehicle_smoke_ammo m18_smoke_grenade parachute
thermal_imaging_goggles iff dog_tag ammo_box shortcut_pack seeker missile_engine
high_energy_explosives primer fusee grain mortar_barrel mortar_base_plate mortar_bipod
artillery_indicator firing_parameters monitor detonator defuser military_shovel steel_pipe drone
electric_baton t_baton knife skin_spray vehicle_damage_analyzer transcript vehicle_reset_kit
glock_17 steel_block handsome_goggles small_container lucky_container vehicle_deployer
blueprint_research_table reforging_table charging_station vehicle_assembling_table
sandbag biogas_generator senpai javelin aa_12 ac_130h air_sheep ak_12 ammo_perk_data_chip annihilator ap_bullet aqua_bullet backpack_linked_magazine barbed_wire beast_bullet bl_132 blade_bullet blu_43_mine bocek boost_research_module bradley brain_storm c4_bomb cast_no_shadows catapult_controller catapult_shuttle claymore_mine common_blueprint_data_chip cupid_arrow damage_perk_data_chip desperado devotion directional_research_module dragon_teeth eager_edge edd effective_research_module enlargement_research_module epic_blueprint_data_chip extra_large_anti_ground_missile fair_means fh_77bw field_doctor firefly fourth_times_charm functional_perk_data_chip ge_helmet_m_35 gutshot_straight he_bullet head_seeker heal_clip high_impact_reserves hk_416 homemade_shotgun hpj_11 hunting_rifle igla_9k38 incendiary_bullet insidious jhp_bullet ju_87 k_98 kill_clip killing_tally kirov kv_16 large_anti_air_missile large_anti_ground_missile large_shell_cm large_shell_gs large_shell_wp laser_tower lav_150 lav_ad legendary_blueprint_data_chip longer_wire lunge_mine m_2_hb m_60 m_79 m_98b magnificent_howl medium_aerial_bomb medium_anti_air_missile medium_rocket_cm medium_rocket_he medium_shell_aa mi_28 micro_missile minigun mk_14 mk_42 mle_1934 monster_hunter mortar_deployer mortar_shell_smoke mortar_shell_wp mosin_nagant ntw_20 one_two_punch phase_penetrating_bullet phosphorus_flame_bullet poisonous_bullet potion_mortar_shell powerful_cooler prism_tank ptkm_1r qbz_191 qbz_95 ql_1031 rare_blueprint_data_chip regeneration rgo_grenade riot_bullet rpk ru_chest_6b43 ru_helmet_6b47 secondary_cataclysm sentinel shotgun_ammo_box silver_bullet sks small_aerial_bomb sniper_ammo_box sodayo_pick_up sodayo_pick_up_hmg sodayo_pick_up_rocket sodayo_pick_up_tow subsistence super_star_shooter superb_blueprint_data_chip superb_material_pack svd target_deployer target_lock taser tiny_speedboat tm_62 tom_6 tow_bar towline trachelium turbo_charger type_63 us_chest_iotv us_helmet_pasgt vector virtual_blueprint_data_chip virtual_material_pack volt_overload vorpal_weapon waveforce_tower wheel_chair yx_100 glock_18 m_1911 mp_443 marlin mp_5 ak_47 m_4 m_870 rpg awm grenade_40mm hand_grenade rpg_rocket_standard truck speedboat mortar tow lav_25 bmp_2 ah_6 plz_05 t_90a m_1a_2 ztz_99a a_10a fumo_25 jump_pad superb_item_interface'''.split())
used = set()
for base, _, files in os.walk(ROOT):
    for f in files:
        p = os.path.join(base, f)
        txt = io.open(p, encoding='utf-8').read()
        for m in re.finditer(r'superbwarfare:([a-z0-9_]+)', txt):
            used.add(m.group(1))
unknown = sorted(used - known)
print('  superbwarfare ids used:', len(used))
print('  UNKNOWN (not in vetted list):', unknown)
print('=== 8. semantic checks (parser-level) ===')
_sem = os.path.join(HERE, 'verify_sem.py')
if os.path.exists(_sem):
    import importlib.util
    _spec = importlib.util.spec_from_file_location('verify_sem', _sem)
    _mod = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(_mod)
    _mod._ROOT = ROOT
    _found = _mod.run()
else:
    print('  verify_sem.py not found')

print('DONE')
