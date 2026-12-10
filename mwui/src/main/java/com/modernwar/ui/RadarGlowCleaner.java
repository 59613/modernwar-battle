package com.modernwar.ui;

import com.atsuishio.superbwarfare.block.entity.FuMO25BlockEntity;
import net.minecraft.server.level.ServerChunkCache;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.effect.MobEffectInstance;
import net.minecraft.world.effect.MobEffects;
import net.minecraft.world.level.ChunkPos;
import net.minecraft.world.level.chunk.LevelChunk;
import net.minecraft.world.scores.Team;
import net.minecraftforge.event.TickEvent;
import net.minecraftforge.event.entity.living.MobEffectEvent;
import net.minecraftforge.eventbus.api.Event;
import net.minecraftforge.eventbus.api.SubscribeEvent;
import net.minecraftforge.fml.common.Mod;

import java.util.UUID;

/**
 * 雷达自身高亮清理。
 *
 * <p><b>本体的问题：</b>{@code FuMO25BlockEntity.setGlowEffect()} 在「警戒模式」下
 * 给 {@code GLOW_RANGE}（实测 = 64）格内<b>所有</b> LivingEntity 上 110 tick 的
 * {@code glowing}，代码里没有任何 owner / 阵营过滤 —— 所以开雷达的人自己和队友
 * 也会被描边。这是本体实现，纯数据包完全无解（{@code effect clear} 会连别的效果
 * 一起清，也分不清来源）。
 *
 * <p><b>双重补偿（都不碰本体）：</b>
 * <ol>
 *   <li><b>即时拦截</b>：监听 {@link MobEffectEvent.Applicable}（带
 *       {@code @HasResult}），当 glowing 要加到一个「身边有自己的警戒雷达」的玩家身上时
 *       直接 {@code setResult(DENY)} —— 效果根本不会上身，没有闪烁。</li>
 *   <li><b>兜底清扫</b>：每 20 tick 扫一遍已经在 glowing 的玩家，同样条件下剥掉，
 *       用来处理「先被点亮、后切警戒模式」以及其它时序漏洞。</li>
 * </ol>
 *
 * <p>敌方雷达点亮你属于合理战术，<b>不清</b> —— 判定依据是雷达的
 * {@code getOwnerUUID()} 与玩家是否同阵营。
 */
@Mod.EventBusSubscriber(modid = Modernwarui.MODID)
public final class RadarGlowCleaner {

    private static final int GLOW_RANGE = 64;
    private static final int INTERVAL = 20;

    private RadarGlowCleaner() {
    }

    // ── 1) 即时拦截 ──

    @SubscribeEvent
    public static void onEffectApplicable(MobEffectEvent.Applicable event) {
        if (!(event.getEntity() instanceof ServerPlayer p)) {
            return;
        }
        MobEffectInstance inst = event.getEffectInstance();
        if (inst == null || !inst.getEffect().equals(MobEffects.GLOWING)) {
            return;
        }
        if (glowingByOwnRadar(p)) {
            event.setResult(Event.Result.DENY);
        }
    }

    // ── 2) 兜底清扫 ──

    @SubscribeEvent
    public static void onServerTick(TickEvent.ServerTickEvent event) {
        if (event.phase != TickEvent.Phase.END) {
            return;
        }
        var server = event.getServer();
        if (server.getTickCount() % INTERVAL != 0) {
            return;
        }
        for (ServerPlayer p : server.getPlayerList().getPlayers()) {
            if (!p.hasEffect(MobEffects.GLOWING)) {
                continue;
            }
            if (glowingByOwnRadar(p)) {
                // 只剥 glowing 这一层，其它药水效果原样保留。
                p.removeEffect(MobEffects.GLOWING);
            }
        }
    }

    /**
     * 玩家附近 {@link #GLOW_RANGE} 内是否存在一台「自己这边、且处于警戒模式」的雷达。
     *
     * <p>只认警戒模式（{@code FuncType.GLOW}）——普通/广域/制导模式本来就不发光，
     * 把它们的范围也算进来的话会误伤「队友雷达在旁边、我被别人点亮」的情况。
     */
    private static boolean glowingByOwnRadar(ServerPlayer p) {
        if (!(p.level() instanceof ServerLevel level)) {
            return false;
        }
        ServerChunkCache cache = level.getChunkSource();
        ChunkPos center = new ChunkPos(p.blockPosition());
        // 半径 64 格以内才可能命中，折算成区块就是 -4..4；多扫的那一圈（±5）
        // 整块都在 80 格以外，按 AABB 求交直接剪掉，121 个 chunk 降到 81 个。
        int radius = GLOW_RANGE >> 4;
        double limit = (double) GLOW_RANGE * GLOW_RANGE;
        int px = p.getBlockX(), pz = p.getBlockZ();
        for (int dx = -radius; dx <= radius; dx++) {
            for (int dz = -radius; dz <= radius; dz++) {
                // 区块方块范围 [minX, maxX] × [minZ, maxZ]，到玩家点最近距离的平方
                int cx = center.x + dx, cz = center.z + dz;
                int minX = cx << 4, maxX = minX + 15;
                int minZ = cz << 4, maxZ = minZ + 15;
                double ndx = px < minX ? (minX - px) : (px > maxX ? (px - maxX) : 0);
                double ndz = pz < minZ ? (minZ - pz) : (pz > maxZ ? (pz - maxZ) : 0);
                if (ndx * ndx + ndz * ndz > limit) {
                    continue;
                }
                LevelChunk chunk = cache.getChunkNow(cx, cz);
                if (chunk == null) {
                    continue;
                }
                // 空 chunk 直接跳过：基地里箱子/机器密集时一个 chunk 可能上百个
                // BlockEntity，逐个 instanceof 是这条路径真正的开销。
                if (chunk.getBlockEntities().isEmpty()) {
                    continue;
                }
                for (var be : chunk.getBlockEntities().values()) {
                    if (!(be instanceof FuMO25BlockEntity radar)) {
                        continue;
                    }
                    if (radar.getType() != FuMO25BlockEntity.FuncType.GLOW) {
                        continue;
                    }
                    if (be.getBlockPos().distSqr(p.blockPosition()) > limit) {
                        continue;
                    }
                    if (sameSide(radar.getOwnerUUID(), p)) {
                        return true;
                    }
                }
            }
        }
        return false;
    }

    /** 雷达主人与玩家是否同一阵营（自己的雷达直接算同阵营）。 */
    private static boolean sameSide(UUID owner, ServerPlayer p) {
        if (owner == null) {
            return false;
        }
        if (owner.equals(p.getUUID())) {
            return true;
        }
        Team mine = p.getTeam();
        if (mine == null) {
            return false;
        }
        ServerPlayer ownerPlayer = p.getServer().getPlayerList().getPlayer(owner);
        if (ownerPlayer != null) {
            Team other = ownerPlayer.getTeam();
            return other != null && other.getName().equals(mine.getName());
        }
        // 主人离线（或换维度走了）：在线表查不到，但可以用 profileCache 拿到他的
        // 名字，再按名字去计分板查队伍。旧版在这里直接 return true（判同阵营），
        // 后果是<b>敌人的雷达一旦主人离线就对我方完全失效</b> —— 极性写反了。
        // 注意：这里不能写成 cache == null ? Optional.empty() : cache.get(owner)。
        // 三元表达式会把 Optional<GameProfile> 上推成 Optional<Object>，
        // 于是 profile.get() 只剩 Object，getName() 直接编译不过。
        var cache = p.getServer().getProfileCache();
        if (cache != null) {
            var profile = cache.get(owner);
            if (profile.isPresent()) {
                Team other = p.getServer().getScoreboard().getPlayersTeam(profile.get().getName());
                if (other != null) {
                    return other.getName().equals(mine.getName());
                }
            }
        }
        // 真查不到才保守判敌方（= 不清发光）：宁可少清一个我方雷达，
        // 也不能让敌方雷达白给。
        return false;
    }
}
