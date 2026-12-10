package com.modernwar.ui;

import net.minecraft.client.Minecraft;
import net.minecraftforge.api.distmarker.Dist;
import net.minecraftforge.event.TickEvent;
import net.minecraftforge.eventbus.api.SubscribeEvent;
import net.minecraftforge.fml.common.Mod;

/**
 * 客户端事件：按 J（默认）打开战局面板 GUI —— 不需要任何物品。
 */
@Mod.EventBusSubscriber(modid = Modernwarui.MODID, value = Dist.CLIENT)
public final class PanelClientEvents {

    private PanelClientEvents() {
    }

    @SubscribeEvent
    public static void onClientTick(TickEvent.ClientTickEvent event) {
        if (event.phase != TickEvent.Phase.END) {
            return;
        }
        Minecraft mc = Minecraft.getInstance();
        if (mc.player == null || mc.screen != null) {
            // 界面开着时不响应，否则 Esc 关掉会立刻又弹出来。
            while (KeyBindings.OPEN_PANEL.consumeClick()) {
                // drain
            }
            return;
        }
        boolean pressed = false;
        while (KeyBindings.OPEN_PANEL.consumeClick()) {
            pressed = true;
        }
        if (pressed) {
            mc.setScreen(new WarPanelScreen());
        }
    }
}
