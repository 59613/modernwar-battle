package com.modernwar.ui;

import com.mojang.blaze3d.platform.InputConstants;
import net.minecraft.client.KeyMapping;
import net.minecraftforge.api.distmarker.Dist;
import net.minecraftforge.client.event.RegisterKeyMappingsEvent;
import net.minecraftforge.eventbus.api.SubscribeEvent;
import net.minecraftforge.fml.common.Mod;
import org.lwjgl.glfw.GLFW;

/**
 * 按键绑定：默认 J 键打开战局面板。
 *
 * 之所以改成按键而不是「潜行右键某个物品」：
 *   数据包原来发一块 carrot_on_a_stick 当面板，占背包、会被丢、死亡会掉。
 *   现在面板完全由客户端界面提供，服务器不需要知道任何物品。
 *
 * 注册必须在 MOD 事件总线上（RegisterKeyMappingsEvent 是 IModBusEvent），
 * 所以这里显式写 bus = Bus.MOD，不能省。
 */
@Mod.EventBusSubscriber(modid = Modernwarui.MODID,
        value = Dist.CLIENT, bus = Mod.EventBusSubscriber.Bus.MOD)
public final class KeyBindings {

    public static final String CATEGORY = "key.categories.modernwarui";

    public static final KeyMapping OPEN_PANEL = new KeyMapping(
            "key.modernwarui.open_panel",
            InputConstants.Type.KEYSYM,
            GLFW.GLFW_KEY_J,
            CATEGORY);

    private KeyBindings() {
    }

    @SubscribeEvent
    public static void onRegister(RegisterKeyMappingsEvent event) {
        event.register(OPEN_PANEL);
    }
}
