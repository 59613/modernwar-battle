package com.modernwar.ui;

import net.minecraft.network.chat.Component;

/**
 * 点击 GUI 按钮后，把数据包重绘到聊天栏的那一整块文本挡掉。
 *
 * 背景：数据包处理完 trigger 后总要把当前页面重新 tellraw 到聊天栏。
 * 用聊天栏按钮时这是必要的，但从 GUI 点完再刷一遍就是纯噪音。
 *
 * 两类面板，各自的标题不同：
 *   战局面板： 「现代战争：战局系统」
 *   基地商店： 「基地商店 · 」
 * 分隔线共用（U+2500 一长串），这里只取 10 个做前缀匹配。
 *
 * 判定刻意保守：只有先看到对应标题、才进入屏蔽态；一旦进入，就一路吞到
 * <b>第二条</b>分隔线（面板收尾）。超时、行数超限都会自动解禁。
 * 内容页（玩法说明、管理面板、管理动作）根本不武装，保证玩家看得到。
 */
public final class PanelChatFilter {

    private static final String T_PANEL = "现代战争：战局系统";
    private static final String T_SHOP = "基地商店 · ";
    /** 面板分隔线：战局面板 21 个、商店页 17 个，取 10 个做公共前缀。 */
    private static final String SEPARATOR = "\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500";

    private static final long TIMEOUT_MS = 3000L;
    /** 等标题出现期间最多容忍多少条其它消息（「已兑换」「已回收」之类会插在前面）。 */
    private static final int ARM_BUDGET = 16;
    /** 屏蔽块的行数上限，防止万一卡在屏蔽态一直吞。 */
    private static final int MAX_DROP = 60;

    private static final int IDLE = 0;
    /** 刚点过按钮，正在等标题行。 */
    private static final int ARMED = 1;
    /** 已认定是面板，正往里吞。 */
    private static final int SUPPRESSING = 2;

    private static final int KIND_NONE = 0;
    private static final int KIND_PANEL = 1;
    private static final int KIND_SHOP = 2;

    private static int state = IDLE;
    private static int want = KIND_NONE;
    private static int armedSeen = 0;
    private static int separators = 0;
    private static int dropped = 0;
    private static long armedAt = 0L;

    private PanelChatFilter() {
    }

    /**
     * 按钮按下、发送命令之前调用。
     *
     * 内容页（玩法说明 11、管理面板 16、管理动作 3..10/12/15）不武装，
     * 因为那些正是玩家要逐行读的东西。
     */
    public static void arm(int trigger) {
        int kind = classify(trigger);
        if (kind == KIND_NONE) {
            reset();
            return;
        }
        state = ARMED;
        want = kind;
        armedSeen = 0;
        separators = 0;
        dropped = 0;
        armedAt = System.currentTimeMillis();
    }

    public static void reset() {
        state = IDLE;
        want = KIND_NONE;
        armedSeen = 0;
        separators = 0;
        dropped = 0;
        armedAt = 0L;
    }

    /**
     * GUI 主动打开某一类页面时调用（不经过用户点击聊天栏）。
     *
     * 与 {@link #arm(int)} 的区别：arm(16) 是不会武装的（聊天栏点进来时玩家
     * 正要读管理页内容），但 GUI 切页签时同样会触发一次管理页重绘，那次必须吞掉。
     */
    public static void armExplicit(boolean shopPage) {
        state = ARMED;
        want = shopPage ? KIND_SHOP : KIND_PANEL;
        armedSeen = 0;
        separators = 0;
        dropped = 0;
        armedAt = System.currentTimeMillis();
    }

    /**
     * 触发号 → 随后会重绘哪一种面板。
     *
     * 面板类：1 红方 / 2 蓝方 / 14 重领面板 / 21..29 布景·开局·投票
     * 商店类：38 回收背包 / 39 我的点数 / 40..54 页签 / 55 返回 / 1000+ 购买 / 2000+ 拆卖
     */
    private static int classify(int t) {
        if ((t >= 3 && t <= 12) || t == 15 || t == 16) {
            return KIND_NONE;
        }
        if (t == 38 || t == 39 || (t >= 40 && t <= 55) || t >= 1000) {
            return KIND_SHOP;
        }
        return KIND_PANEL;
    }

    /**
     * @return true 表示这条消息应当被丢弃
     */
    public static boolean shouldDrop(Component message) {
        if (state == IDLE) {
            return false;
        }
        if (System.currentTimeMillis() - armedAt > TIMEOUT_MS) {
            reset();
            return false;
        }

        String text = message.getString();

        if (state == ARMED) {
            if (matchesTitle(text)) {
                state = SUPPRESSING;
                separators = 0;
                dropped = 1;
                return true;
            }
            // 面板开头那行是一条空消息，丢掉它没有信息损失。
            if (text.trim().isEmpty()) {
                dropped++;
                return true;
            }
            if (++armedSeen > ARM_BUDGET) {
                reset();
            }
            return false;
        }

        // SUPPRESSING：一路吞到第二条分隔线（面板收尾）。
        if (text.contains(SEPARATOR)) {
            separators++;
            if (separators >= 2) {
                reset();
            }
        }
        if (++dropped > MAX_DROP) {
            reset();
        }
        return true;
    }

    private static boolean matchesTitle(String text) {
        if (want == KIND_PANEL) {
            return text.contains(T_PANEL);
        }
        if (want == KIND_SHOP) {
            return text.contains(T_SHOP);
        }
        return false;
    }
}
