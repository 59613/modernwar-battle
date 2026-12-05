package com.modernwar.ui;

import net.minecraftforge.fml.common.Mod;

/**
 * 卓越前线 · 战局面板 GUI（附属模组）
 *
 * 纯附属：不修改卓越前线（superbwarfare）本体，也不修改现代化战局的数据内容。
 * 它做三件事：
 *   1) 按 J 键（可在按键设置里改）打开一个真正的 GUI 战局面板，不再需要手持物品；
 *   2) 基地商店做成带图标与价格的 GUI，左键买、右键回收；
 *   3) 把「现代化战局」数据包整棵 data 树打包进模组 jar，玩家不用再单独装数据包。
 *
 * 所有按钮发出的命令与数据包聊天栏版完全一致（/trigger mw_menu set N）。
 */
@Mod(Modernwarui.MODID)
public class Modernwarui {

    public static final String MODID = "modernwarui";

    public Modernwarui() {
        // 事件监听由各类上的 @Mod.EventBusSubscriber 注册。
    }
}
