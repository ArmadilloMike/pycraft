package {{ group_id }}.item;

import {{ group_id }}.{{ class_name }};
import net.minecraft.core.registries.Registries;
import net.minecraft.network.chat.Component;
import net.minecraft.world.item.*;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredItem;
import net.neoforged.neoforge.registries.DeferredRegister;
import net.minecraft.tags.BlockTags;
import net.minecraft.world.item.crafting.Ingredient;
import net.neoforged.neoforge.common.SimpleTier;

import java.util.List;

public class ModItems {
    // Create the register for items
    public static final DeferredRegister.Items ITEMS =
        DeferredRegister.createItems({{ class_name }}.MODID);

{% set seen = namespace(materials=[], food_props=[]) %}
{% for item in items %}
    {% if item.__class__.__name__ == 'NeoforgeItem' %}
        {% if item.food_properties is not none and item.food_properties not in seen.food_props %}
    {{ item.food_properties.gen_food_properties_line(item.item_id) }}
            {% set seen.food_props = seen.food_props + [item.food_properties] %}
        {% endif %}
    {% endif %}
    {% if item.__class__.__name__ in ['NeoforgePickaxe', 'NeoforgeShovel', 'NeoforgeAxe', 'NeoforgeHoe', 'NeoforgeSord'] %}
        {% if item.item_material not in seen.materials %}
    {{ item.item_material.gen_java_code() }}
            {% set seen.materials = seen.materials + [item.item_material] %}
        {% endif %}
    {% endif %}
    {{ item.gen_java_code() }}
{% endfor %}


    // A method to hook this register into your main mod event bus
    public static void register(IEventBus eventBus) {
        ITEMS.register(eventBus);
    }
}
