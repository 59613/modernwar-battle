package com.modernwar.ui;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.network.chat.Component;
import net.minecraft.world.scores.Objective;
import net.minecraft.world.scores.Score;
import net.minecraft.world.scores.Scoreboard;
import net.minecraftforge.api.distmarker.Dist;
import net.minecraftforge.client.event.RenderGuiOverlayEvent;
import net.minecraftforge.client.gui.overlay.VanillaGuiOverlay;
import net.minecraftforge.eventbus.api.SubscribeEvent;
import net.minecraftforge.fml.common.Mod;

/**
 * 右侧自绘侧边栏 —— 版式照原版计分板：竖排、一行一项、名称靠左、数值靠右标红。
 *
 * <p>读 {@code mw_status} 那组分数自己排版。之所以不直接用原版，是因为原版只能
 * 显示「假玩家名 + 红数字」，做不到按队伍配色、做分隔、把时长格式化成 m:ss。
 *
 * <p>本类挂在 FORGE 总线上：既负责画，也负责把原版计分板整条取消掉。
 */
@Mod.EventBusSubscriber(modid = Modernwarui.MODID, value = Dist.CLIENT)
public final class WarHud {

    private static final int LINE = 10;
    private static final int HEAD = 12;
    private static final int PAD = 3;

    private static final int C_BG = 0x66000000;
    private static final int C_TITLE = 0xFFFFD166;
    private static final int C_RED = 0xFFFF7B72;
    private static final int C_BLUE = 0xFF79C0FF;
    private static final int C_DIM = 0xFF9A9A9A;
    private static final int C_VAL = 0xFFFF5555;
    private static final int C_GOLD = 0xFFFFC94D;
    private static final int C_GREEN = 0xFF8FD98F;

    private WarHud() {
    }

    /**
     * 取消原版侧边栏；面板/商店开着时顺带藏掉顶部 bossbar。
     *
     * <p>数据包那边仍然照常 {@code setdisplay sidebar mw_status} ——
     * 原版只有在 objective 被 display 之后才会把分数同步到客户端。
     */
    @SubscribeEvent
    public static void onRenderOverlayPre(RenderGuiOverlayEvent.Pre event) {
        Minecraft mc = Minecraft.getInstance();
        Screen s = mc.screen;

        if (VanillaGuiOverlay.SCOREBOARD.id().equals(event.getOverlay().id())) {
            if (mc.level == null) {
                return;
            }
            Objective shown = mc.level.getScoreboard().getDisplayObjective(Scoreboard.DISPLAY_SLOT_SIDEBAR);
            if (shown != null && "mw_status".equals(shown.getName())) {
                event.setCanceled(true);
            }
            return;
        }

        if (!VanillaGuiOverlay.BOSS_EVENT_PROGRESS.id().equals(event.getOverlay().id())) {
            return;
        }
        if (s instanceof WarPanelScreen || s instanceof ShopScreen) {
            event.setCanceled(true);
        }
    }

    /** 一条待绘制的行。 */
    private record Row(String label, int labelColor, String value, int valueColor, boolean bold) {
    }

    static void render(GuiGraphics g, int screenW, int screenH) {
        Minecraft mc = Minecraft.getInstance();
        if (mc.level == null || mc.player == null) {
            return;
        }
        if (mc.options.hideGui) {
            return;
        }
        if (mc.screen instanceof WarPanelScreen || mc.screen instanceof ShopScreen) {
            return;
        }
        // 原版侧边栏当前展示的不是 mw_status 就说明这一局没在跑（或者是别的
        // 模组换的侧边栏），此时不该画我们的面板 —— 否则单人存档里会凭一堆 0
        // 冒出一个「红方据点 0」的假战局 HUD。
        Objective shown = mc.level.getScoreboard().getDisplayObjective(Scoreboard.DISPLAY_SLOT_SIDEBAR);
        if (shown == null || !"mw_status".equals(shown.getName())) {
            return;
        }

        Map<String, Integer> v = read(mc);
        if (v == null) {
            return;
        }
        int rPts = v.getOrDefault("红方点数", 0);
        int bPts = v.getOrDefault("蓝方点数", 0);
        int rPos = v.getOrDefault("红方据点", 0);
        int bPos = v.getOrDefault("蓝方据点", 0);
        int rPpl = v.getOrDefault("红方人数", 0);
        int bPpl = v.getOrDefault("蓝方人数", 0);
        int rBty = v.getOrDefault("红方悬赏", 0);
        int bBty = v.getOrDefault("蓝方悬赏", 0);
        int prot = v.getOrDefault("水晶无敌", 0);
        int elapsed = v.getOrDefault("本局时长", 0);

        boolean started = elapsed > 0
                || !(rPts == 0 && bPts == 0 && rPos == 0 && bPos == 0 && prot == 0);

        List<Row> rows = new ArrayList<>();
        if (started) {
            rows.add(new Row("本局时长", C_DIM, elapsed > 0 ? fmt(elapsed) : "--:--", C_VAL, false));
            rows.add(null);
            rows.add(new Row("红方据点", C_RED, String.valueOf(rPos), C_VAL, false));
            rows.add(new Row("水晶无敌", C_DIM, prot > 0 ? fmt(prot) : "可打",
                    prot > 0 ? C_GOLD : C_GREEN, prot <= 0));
            rows.add(new Row("蓝方据点", C_BLUE, String.valueOf(bPos), C_VAL, false));
            rows.add(new Row("红方点数", C_RED, String.valueOf(rPts), C_VAL, false));
            rows.add(new Row("蓝方点数", C_BLUE, String.valueOf(bPts), C_VAL, false));
            rows.add(new Row("红方人数", C_DIM, String.valueOf(rPpl), C_VAL, false));
            rows.add(new Row("蓝方人数", C_DIM, String.valueOf(bPpl), C_VAL, false));
            rows.add(new Row("红方悬赏", C_RED, String.valueOf(rBty), rBty > 0 ? C_GOLD : C_DIM, false));
            rows.add(new Row("蓝方悬赏", C_BLUE, String.valueOf(bBty), bBty > 0 ? C_GOLD : C_DIM, false));
        } else {
            rows.add(new Row("本局时长", C_DIM, "--:--", C_DIM, false));
        }

        int innerW = 0;
        for (Row r : rows) {
            if (r == null) {
                continue;
            }
            innerW = Math.max(innerW, mc.font.width(r.label()) + 10 + mc.font.width(r.value()));
        }
        innerW = Math.max(innerW, mc.font.width("战 线"));
        innerW = Math.min(Math.max(innerW, 76), 132);

        int w = innerW + PAD * 2;
        int h = HEAD + rows.size() * LINE + PAD;

        int right = screenW - 4;
        int x = right - w;
        int y = Math.max(6, screenH / 8);

        g.fill(x, y, x + w, y + h, C_BG);
        g.drawCenteredString(mc.font, Component.literal("战 线"), x + w / 2, y + 2, C_TITLE);

        int lx = x + PAD;
        int rx = x + w - PAD;
        int cy = y + HEAD;
        for (Row r : rows) {
            if (r == null) {
                g.fill(lx, cy + LINE / 2, rx, cy + LINE / 2 + 1, 0x40FFFFFF);
                cy += LINE;
                continue;
            }
            g.drawString(mc.font, Component.literal(r.label()), lx, cy, r.labelColor(), false);
            int vw = mc.font.width(r.value());
            g.drawString(mc.font, Component.literal(r.value()), rx - vw, cy,
                    r.valueColor(), r.bold());
            cy += LINE;
        }
    }

    /** 读 mw_status 的全部假玩家分数。objective 不存在时返回 null。 */
    private static Map<String, Integer> read(Minecraft mc) {
        Scoreboard sb = mc.level.getScoreboard();
        Objective obj = sb.getObjective("mw_status");
        if (obj == null) {
            return null;
        }
        Map<String, Integer> m = new HashMap<>();
        for (Score sc : sb.getPlayerScores(obj)) {
            m.put(sc.getOwner(), sc.getScore());
        }
        return m;
    }

    /** 秒 → m:ss（超过一小时变 h:mm:ss）。 */
    private static String fmt(int sec) {
        if (sec < 0) {
            sec = 0;
        }
        int h = sec / 3600;
        int m = (sec % 3600) / 60;
        int s = sec % 60;
        if (h > 0) {
            return String.format("%d:%02d:%02d", h, m, s);
        }
        return String.format("%d:%02d", m, s);
    }
}
