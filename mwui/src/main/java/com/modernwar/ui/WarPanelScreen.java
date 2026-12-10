package com.modernwar.ui;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.components.Button;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.network.chat.Component;
import net.minecraft.world.scores.Objective;
import net.minecraft.world.scores.Score;
import net.minecraft.world.scores.Scoreboard;
import net.minecraft.world.scores.Team;

import java.util.ArrayList;
import java.util.List;

/**
 * 战局面板主界面。
 *
 * 两个页签：
 * <pre>
 *   常用：① 选边 → ② 布置基地 → ③ 开局 → ④ 战局中
 *   管理：布景 / 战局控制（单人测试与管理员才需要）
 * </pre>
 *
 * 布局模型：每个分组 = 一行标题（{@link #secH}）+ 若干行按钮（{@link #btnH}）。
 * <b>标题与按钮绝不能共用同一个 y</b>——之前就是这么写，导致按钮文字直接压在标题上。
 *
 * 尺寸全部在 {@link #init()} 里按窗口高度自适应：GUI 缩放拉到 4 时逻辑分辨率只有
 * 480x270，写死的 286 高度会直接溢出屏幕。
 *
 * 所有按钮最终只发 {@code /trigger mw_menu set N}，与数据包聊天栏版完全一致。
 */
public class WarPanelScreen extends Screen {

    /** 打开商店（不走 trigger）。 */
    private static final int T_SHOP = -100;
    /** 关闭。 */
    private static final int T_CLOSE = -1;

    public static final int TAB_MAIN = 0;
    public static final int TAB_ADMIN = 1;

    private static final int C_TITLE = 0xFFFFD700;
    /** 面板底色：约 69% 不透明，能透出后面的世界。 */
    private static final int C_BG = 0xB0101010;
    /** 外框稍微实一点，保证边界看得清。 */
    private static final int C_BORDER = 0xD86E6E6E;
    /** 全屏压暗：只到 38%，既压住背景又不至于一片黑。 */
    private static final int C_SCRIM = 0x60000000;
    private static final int C_SEC = 0xFFFFAA00;
    private static final int C_DIM = 0xFF9A9A9A;
    private static final int C_LINE = 0x40FFFFFF;

    // ── 以下为自适应后的实例尺寸 ──
    private int pad = 14;
    private int btnW = 180;
    private int btnH = 22;
    private int gap = 6;
    private int secH = 16;
    private int groupGap = 11;
    private int headerH = 64;

    private int tab = TAB_MAIN;
    /** 本局是否已经给服务端发过 /mw admin，避免来回切页重复发。 */
    private boolean adminSent = false;
    private final List<Integer> secY = new ArrayList<>();
    private final List<String> secTxt = new ArrayList<>();

    public WarPanelScreen() {
        this(TAB_MAIN);
    }

    public WarPanelScreen(int tab) {
        super(Component.literal("战局面板"));
        this.tab = tab;
    }

    // ── 几何 ──

    private int panelW() {
        return btnW * 2 + gap + pad * 2;
    }

    /** 内容区高度：按当前页签实际需要的行数算，不做硬编码。 */
    private int contentH() {
        if (this.tab == TAB_MAIN) {
            // 4 组：(标题+1行) ×3 + (标题+2行)
            return 3 * (secH + btnH + groupGap) + (secH + btnH + gap + btnH + groupGap);
        }
        return 2 * (secH + btnH + gap + btnH + groupGap);
    }

    private int closeH() {
        return btnH + groupGap;
    }

    private int panelH() {
        return headerH + contentH() + closeH() + pad;
    }

    private int panelLeft() {
        return Math.max(2, (this.width - panelW()) / 2);
    }

    private int panelTop() {
        return Math.max(2, (this.height - panelH()) / 2);
    }

    /** 按窗口高度收缩尺寸，保证任何 GUI 缩放都能完整显示。 */
    private void layout() {
        this.pad = 14;
        this.btnW = 180;
        this.btnH = 22;
        this.gap = 6;
        this.secH = 16;
        this.groupGap = 11;
        this.headerH = 64;
        // 窗口大就用更宽的按钮，别让面板缩在屏幕中间一小块
        this.btnW = Math.max(120, Math.min(210, this.width / 7));

        int avail = this.height - 8;
        int guard = 0;
        while (panelH() > avail && guard++ < 40) {
            if (this.btnH > 12) {
                this.btnH--;
            } else if (this.secH > 9) {
                this.secH--;
            } else if (this.groupGap > 2) {
                this.groupGap--;
            } else if (this.headerH > 34) {
                this.headerH--;
            } else if (this.pad > 4) {
                this.pad--;
            } else {
                break;
            }
        }
        // 太窄时收窄按钮，避免左右溢出
        int maxW = this.width - 8;
        while (panelW() > maxW && this.btnW > 70) {
            this.btnW -= 4;
        }
        while (panelW() > maxW && this.pad > 4) {
            this.pad--;
        }
    }

    @Override
    protected void init() {
        ShopData.ensureLoaded();
        this.secY.clear();
        this.secTxt.clear();
        layout();

        int left = panelLeft();
        int content = panelTop() + headerH;

        // 页签（在 header 内，不入侵内容区）
        int tabY = panelTop() + headerH - 24;
        int tabW = Math.min(70, (panelW() - pad * 2 - gap) / 2);
        Button tb1 = Button.builder(Component.literal("常用"), b -> switchTab(TAB_MAIN))
                .bounds(left + pad, tabY, tabW, 18).build();
        tb1.active = (this.tab != TAB_MAIN);
        this.addRenderableWidget(tb1);

        Button tb2 = Button.builder(Component.literal("管理"), b -> switchTab(TAB_ADMIN))
                .bounds(left + pad + tabW + gap, tabY, tabW, 18).build();
        tb2.active = (this.tab != TAB_ADMIN);
        // 页签始终可见。客户端读不到 mw.admin 标签（原版不同步实体标签），
        // 关掉存档作弊后 OP 等级也是 0，所以客户端 **无法** 判断自己有没有管理权限；
        // 一律先显示，点进去再发 /mw admin 由服务端裁决（非房主会被拒，按钮点了没反应）。
        this.addRenderableWidget(tb2);

        if (this.tab == TAB_MAIN) {
            initMain(left + pad, content);
        } else {
            initAdmin(left + pad, content);
        }
    }

    private void initMain(int left, int y) {
        int l = left;
        int r = left + btnW + gap;

        y = group(left, y, "① 选边（随时可改）");
        add(l, y, "加入红方", 1, false);
        add(r, y, "加入蓝方", 2, false);
        y += btnH + groupGap;

        y = group(left, y, "② 布置基地（双方各设各的，不用告诉对方）");
        add(l, y, "设置我方水晶", 21, false);
        add(r, y, "生成据点", 24, false);
        y += btnH + groupGap;

        y = group(left, y, "③ 开局");
        add(l, y, "开始战局", 22);
        add(r, y, "重开一局（投票）", 26);
        y += btnH + groupGap;

        y = group(left, y, "④ 战局中");
        add(l, y, "基地商店", T_SHOP);
        add(r, y, "我的点数", 39);
        y += btnH + gap;
        add(l, y, "中止战局（投票）", 23);
        add(r, y, "玩法说明", 11);
        y += btnH + groupGap;

        add(left + (btnW + gap) / 2, y, "关闭", T_CLOSE);
    }

    private void initAdmin(int left, int y) {
        int l = left;
        int r = left + btnW + gap;

        y = group(left, y, "布景（会覆盖已有据点，单人测试用）");
        add(l, y, "一键布景", 25);
        add(r, y, "重置据点", 5);
        y += btnH + gap;
        add(l, y, "只设红方水晶", 7);
        add(r, y, "只设蓝方水晶", 8);
        y += btnH + groupGap;

        y = group(left, y, "战局控制");
        add(l, y, "清空全部据点", 10);
        add(r, y, "补一个据点", 12);
        y += btnH + gap;
        add(l, y, "战线闸门 开/关", 9);
        add(r, y, "诊断信息", 15);
        y += btnH + groupGap;

        add(left + (btnW + gap) / 2, y, "关闭", T_CLOSE);
    }

    /** 记录分组标题，返回标题下方可直接放按钮的 y。 */
    private int group(int left, int y, String label) {
        this.secY.add(y);
        this.secTxt.add(label);
        return y + secH;
    }

    private void switchTab(int t) {
        if (this.tab == t) {
            return;
        }
        this.tab = t;
        this.rebuildWidgets();
        // 管理页的按钮要服务端给 mw.admin 标签。以前只能发 trigger 16 让数据包
        // 走 menu/admin，会往聊天栏刷一整页文字；现在直接用服务端命令 /mw admin，
        // 只加标签，一个字都不打。
        //
        // 一局只发一次：每次从【常用】切回【管理】都发一条命令是多余的网络往返，
        // 而且玩家来回切页时聊天栏（开着命令回显的话）会被刷屏。
        if (t == TAB_ADMIN && !this.adminSent) {
            this.adminSent = true;
            Minecraft mc = Minecraft.getInstance();
            if (mc.player != null && mc.player.connection != null) {
                mc.player.connection.sendCommand("mw admin");
            }
        }
    }

    /** @param trigger 大于 0 发 trigger；{@link #T_CLOSE} 关闭；{@link #T_SHOP} 开商店 */
    private void add(int x, int y, String label, int trigger) {
        add(x, y, label, trigger, true);
    }

    /**
     * @param close 点完是否关掉面板。选边、设水晶、生成据点这类布景动作
     *              要连点好几下，关掉再按 J 重新打开是纯折磨，故传 false。
     */
    private void add(int x, int y, String label, int trigger, boolean close) {
        this.addRenderableWidget(Button.builder(Component.literal(label), b -> {
            if (trigger == T_CLOSE) {
                this.onClose();
            } else if (trigger == T_SHOP) {
                Minecraft.getInstance().setScreen(new ShopScreen(this.page));
            } else {
                act(trigger, close);
            }
        }).bounds(x, y, btnW, btnH).build());
    }

    /** 记住商店上次的页，从商店回来时接着那一页。 */
    private static int page = 1;

    public static void rememberPage(int p) {
        page = p;
    }

    private void act(int trigger, boolean close) {
        Minecraft mc = Minecraft.getInstance();
        if (mc.player != null && mc.player.connection != null) {
            mc.player.connection.sendCommand("trigger mw_menu set " + trigger);
        }
        if (close) {
            this.onClose();
        }
    }

    @Override
    public void render(GuiGraphics g, int mouseX, int mouseY, float partialTick) {
        // 半透明面板：先用很轻的一层压暗代替原版那层几乎不透明的黑
        g.fill(0, 0, this.width, this.height, C_SCRIM);

        int pw = panelW();
        int ph = panelH();
        int left = panelLeft();
        int top = panelTop();

        g.fill(left, top, left + pw, top + ph, C_BG);
        g.hLine(left, left + pw, top, C_BORDER);
        g.hLine(left, left + pw, top + ph, C_BORDER);
        g.vLine(left, top, top + ph, C_BORDER);
        g.vLine(left + pw, top, top + ph, C_BORDER);
        // 页签与内容之间的分隔线
        g.hLine(left + 6, left + pw - 6, top + headerH - 3, C_LINE);

        g.drawCenteredString(this.font, Component.literal("战 局 面 板"),
                left + pw / 2, top + 6, C_TITLE);
        drawStatus(g, left + pw / 2, top + 21);

        for (int i = 0; i < this.secY.size(); i++) {
            g.drawString(this.font, Component.literal(this.secTxt.get(i)),
                    left + pad, this.secY.get(i), C_SEC);
        }

        super.render(g, mouseX, mouseY, partialTick);
    }

    private void drawStatus(GuiGraphics g, int cx, int y) {
        Minecraft mc = Minecraft.getInstance();
        String team = "未选边";
        int teamColor = C_DIM;
        if (mc.player != null) {
            Team t = mc.player.getTeam();
            if (t != null) {
                if ("red".equals(t.getName())) {
                    team = "红方";
                    teamColor = 0xFFFF6B6B;
                } else if ("blue".equals(t.getName())) {
                    team = "蓝方";
                    teamColor = 0xFF6B9BFF;
                } else {
                    team = t.getName();
                }
            }
        }

        int prot = score(mc, "水晶无敌");
        String s1 = "我方" + team;
        String s2 = "  红 " + score(mc, "红方点数") + "点/" + score(mc, "红方据点") + "据点";
        String s3 = "  蓝 " + score(mc, "蓝方点数") + "点/" + score(mc, "蓝方据点") + "据点";
        String s4 = prot > 0 ? "  无敌 " + prot + "s" : "";

        int total = this.font.width(s1) + this.font.width(s2) + this.font.width(s3)
                + this.font.width(s4);
        // 面板太窄时退化成只显示点数，避免文字糊出边框
        if (total > panelW() - pad * 2) {
            s2 = "  红 " + score(mc, "红方点数") + "点";
            s3 = "  蓝 " + score(mc, "蓝方点数") + "点";
            total = this.font.width(s1) + this.font.width(s2) + this.font.width(s3)
                    + this.font.width(s4);
        }
        int x = cx - total / 2;
        g.drawString(this.font, Component.literal(s1), x, y, teamColor);
        x += this.font.width(s1);
        g.drawString(this.font, Component.literal(s2), x, y, 0xFFFF9B9B);
        x += this.font.width(s2);
        g.drawString(this.font, Component.literal(s3), x, y, 0xFF9BB8FF);
        x += this.font.width(s3);
        if (prot > 0) {
            g.drawString(this.font, Component.literal(s4), x, y, C_TITLE);
        }
    }

    /**
     * 只读取分数，没有这个假玩家就返回 0。
     *
     * <p>不能用 {@code getOrCreatePlayerScore(name, obj)} —— 那是<b>写</b>操作，
     * 会往客户端记分板里凭空建出「红方点数 = 0」这样的条目。副作用是
     * 没开局时面板一渲染就出现一排 0，且这些假条目会被后续同步逻辑当真。
     */
    private static int score(Minecraft mc, String name) {
        if (mc.level == null) {
            return 0;
        }
        Scoreboard sb = mc.level.getScoreboard();
        Objective obj = sb.getObjective("mw_status");
        if (obj == null) {
            return 0;
        }
        for (Score sc : sb.getPlayerScores(obj)) {
            if (sc.getOwner().equals(name)) {
                return sc.getScore();
            }
        }
        return 0;
    }

    @Override
    public boolean keyPressed(int keyCode, int scanCode, int modifiers) {
        if (KeyBindings.OPEN_PANEL.matches(keyCode, scanCode)) {
            this.onClose();
            return true;
        }
        return super.keyPressed(keyCode, scanCode, modifiers);
    }

    @Override
    public boolean isPauseScreen() {
        return false;
    }
}
