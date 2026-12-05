# -*- coding: utf-8 -*-
# Semantic checks for mcfunction content: catches the class of errors that are
# syntactically fine but rejected by Minecraft's command parser at load time.
import os, io, re

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.join(_HERE, 'mw', 'root')

# 1.20.1 legal particle ids (dumped from ParticleTypes.class constant pool)
PARTICLES = set((
    'campfire_cosy_smoke campfire_signal_smoke cherry_leaves cloud crit dust '
    'dust_color_transition electric_spark enchant enchanted_hit end_rod falling_dust flame glow '
    'glow_squid_ink heart item_snowball large_smoke note portal reverse_portal sculk_soul '
    'small_flame smoke snowflake soul soul_fire_flame totem_of_undying witch'
).split())

# registered only on the dedicated server -- absent on singleplayer / LAN
DEDICATED_ONLY = {'deop', 'op', 'ban', 'ban-ip', 'pardon', 'pardon-ip', 'whitelist'}


def run():
    sem = []
    for base, _, files in os.walk(_ROOT):
        for f in files:
            if not f.endswith('.mcfunction'):
                continue
            p = os.path.join(base, f)
            for i, line in enumerate(io.open(p, encoding='utf-8').read().split('\n'), 1):
                s0 = line.strip()
                if not s0 or s0.startswith('#'):
                    continue
                # a) illegal particle ids
                for m in re.finditer(r'particle\s+([a-z0-9_:]+)', s0):
                    pid = m.group(1)
                    if pid.startswith('minecraft:') and pid.split(':')[-1] not in PARTICLES:
                        sem.append((f, i, 'particle', pid))
                # b) data modify without a path before 'set value'
                if 'data modify storage' in s0 and ' set value ' in s0:
                    mid = s0.split('data modify storage', 1)[1]
                    if ' set value ' in mid:
                        before = mid.split(' set value ')[0].strip()
                        if before.count(' ') < 1:
                            sem.append((f, i, 'data-modify-no-path', s0[:90]))
                # c) forceload with 6 args
                if re.search(r'forceload (?:add|remove)\s+\S+\s+\S+\s+\S+\s+\S+\s+\S+\s+\S+', s0):
                    sem.append((f, i, 'forceload-6args', s0[:90]))
                # d) commands that do not exist on the integrated (LAN) server.
                #    They may be nested behind "run", so scan every command head.
                heads = [s0.split()[0]]
                for m in re.finditer(r'\brun\s+([a-z][a-z0-9_-]*)', s0):
                    heads.append(m.group(1))
                for h in heads:
                    if h in DEDICATED_ONLY:
                        sem.append((f, i, 'dedicated-only-cmd', h + ' :: ' + s0[:80]))
                        break
                # e) unexpanded Python format placeholders / namespace bugs.
                #    These blow up the WHOLE function at load time, which silently
                #    kills every feature wired through it (e.g. modernwar:tick).
                if '%' in s0:
                    sem.append((f, i, 'fmt-placeholder', s0[:90]))
                if re.search(r'\b(?:function|run\s+function)\s+0:', s0):
                    sem.append((f, i, 'ns-zero', s0[:90]))
    print('  semantic issues:', len(sem))
    for it in sem[:60]:
        print('   ', it)
    return sem


if __name__ == '__main__':
    run()
