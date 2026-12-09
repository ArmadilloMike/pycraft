"""
Holds all the classes for neoforge modding
"""
import io
import json
import os
import shutil
import subprocess
import urllib.request
import urllib.error
import zipfile
from dataclasses import dataclass
from pathlib import Path
from jinja2 import Environment, PackageLoader

from ._utils import find_and_replace
from .shared import ModConfig
from .vanilla import VanillaItems

class NeoforgeMod:
    """Main mod class for neoforge mods"""

    def __init__(self, config: ModConfig) -> None:
        self.config = config
        self.mod_folder_name = f"{config.mod_id}-modfiles"
        group_id_to_folder = str(self.config.mod_group_id).replace(".", "/")
        self.mod_java_folder = f"{self.mod_folder_name}/src/main/java/{group_id_to_folder}"
        self.lang_file_loc = f"{self.mod_folder_name}/src/main/resources/assets/{self.config.mod_id}/lang/en_us.json"

    def _clone_neoforge_repo(self, destination_path: str) -> None:
        """Clones the neoforge repo for the version of minecraft"""
        if self.config.minecraft_version == "1.21.1":
            git_url = "https://github.com/pycraft-repos/1.21.1-neoforge-base".rstrip("/")
        elif self.config.minecraft_version == "26.1":
            git_url = "https://github.com/NeoForgeMDKs/MDK-26.1-ModDevGradle".rstrip("/")
        else:
            git_url = "https://github.com/NeoForgeMDKs/MDK-1.21.1-ModDevGradle".rstrip("/")
        zip_url = f"{git_url}/archive/refs/heads/main.zip"

        try:
            print("Downloading mod files, please be patient")

            with urllib.request.urlopen(zip_url) as response:
                zip_buffer = io.BytesIO(response.read())

            print("Extracting mod files, please be patient")
            with zipfile.ZipFile(zip_buffer) as zip_ref:
                original_root_folder = zip_ref.namelist()[0].split('/')[0]
                zip_ref.extractall(destination_path)

            old_folder_path = os.path.join(destination_path, original_root_folder)
            new_folder_path = os.path.join(destination_path, self.mod_folder_name)

            os.rename(old_folder_path, new_folder_path)

            print("Mod files successfully extracted")
        except urllib.error.HTTPError as e:
            print(f"An HTTP error occurred: {e.code}. Try running again")
        except Exception as e:
            print(f"An unexpected error occurred: {e}")

    def _fill_gradle_props(self) -> None:
        """Fill the default gradle.properties file with correct content"""
        properties = self.config.gen_neo_gradle_prop()
        gradle_props_file = Path(f"{self.mod_folder_name}/gradle.properties")
        gradle_props_file.write_text(properties)

    def _replace_neoforge_mods_toml(self) -> None:
        """Replace default values in neoforge.mods.tol with updated contents from config object"""
        mod_toml_path = f"{self.mod_folder_name}/src/main/templates/META-INF/neoforge.mods.toml"
        if self.config.mod_homepage_url is not None:
            find_and_replace('#displayURL="https://change.me.to.your.mods.homepage.example.invalid/" #optional', f'displayURL="{self.config.mod_homepage_url}"', mod_toml_path)
        if self.config.mod_logo_file is not None:
            find_and_replace('#logoFile="examplemod.png" #optional', f'logoFile="{self.config.mod_logo_file}"', mod_toml_path)
        if self.config.mod_credits is not None:
            find_and_replace('#credits="" #optional', f'credits="{self.config.mod_credits}"', mod_toml_path)
        if self.config.mod_authors is not None:
            find_and_replace('#authors=""', f'authors="{self.config.mod_authors}"', mod_toml_path)
        if self.config.mod_description is not None:
            find_and_replace("""description='''
Example mod description.
'''""", f"""description='''
{self.config.mod_description}
'''""", mod_toml_path)

    def _add_entries_to_lang_file(self, entries: dict) -> None:
        """Add specified entries to the en_us lang file"""
        if Path(self.lang_file_loc).exists():
            with open(self.lang_file_loc, "r") as file:
                en_us = json.load(file)
        else:
            Path(self.lang_file_loc).parent.mkdir(parents=True, exist_ok=True)
            en_us = {}

        en_us.update(entries)

        with open(self.lang_file_loc, "w") as file:
            json.dump(en_us, file, indent=4)

    def gen_base_mod_file(self) -> None:
        """Generate the base mod file"""
        env = Environment(loader=PackageLoader("pycraft", "templates"))
        template = env.get_template('BaseMod.java')

        data = {
            "group_id": self.config.mod_group_id,
            "class_name": self.config.mod_class_name,
            "mod_id": self.config.mod_id
        }
        rendered_file = template.render(data)

        output_path = Path(f"{self.mod_java_folder}/{self.config.mod_class_name}.java")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered_file)

    def add_items(self, items: list["NeoforgeItem | NeoforgePickaxe | NeoforgeShovel | NeoforgeAxe | NeoforgeHoe | NeoforgeSword"]) -> None:
        """Pass in a list of items and it will add them to the mod"""
        env = Environment(loader=PackageLoader("pycraft", "templates"))
        template = env.get_template("ModItems.java")

        data = {
            "group_id": self.config.mod_group_id,
            "class_name": self.config.mod_class_name,
            "items": items
        }
        rendered_file = template.render(data)

        output_path = Path(f"{self.mod_java_folder}/item/ModItems.java")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(rendered_file)

        if Path(self.lang_file_loc).exists():
            with open(self.lang_file_loc, "w") as file:
                json.dump({}, file)

        for item in items:
            lang_lines = item.gen_lang_lines()
            self._add_entries_to_lang_file(lang_lines)
            item.gen_texture_files()

    def run_neoforge_client(self) -> None:
        """Starts the Neoforge client using gradle. Also checks if the mod files are found and fills the gradle.properties and neoforge.mods.toml"""

        # Check if the mod folder exists, if not clone the directory
        if not Path(self.mod_folder_name).exists():
            self._clone_neoforge_repo(".")

        # fill the gradle.properties and neoforge.mods.toml
        self._fill_gradle_props()
        self._replace_neoforge_mods_toml()

        print("Applying code changes")
        self.gen_base_mod_file()

        gradle_exe = 'gradlew.bat' if os.name == 'nt' else './gradlew'
        gradle_command = [gradle_exe, 'runClient']

        print("Launching the NeoForge client")

        try:
            is_windows = os.name == 'nt'
            subprocess.run(gradle_command, cwd=self.mod_folder_name, shell=is_windows, check=True)
        except subprocess.CalledProcessError as e:
            print(f"An error occurred while trying to start the NeoForge client: {e}")
        except FileNotFoundError:
            print("The gradle exe was not found, try deleting the mod folder and running again.")

@dataclass
class NeoforgeItem:
    """A NeoForge item definition"""
    item_name: str
    texture: "NeoforgeItemTexture"
    config: ModConfig
    item_description: str | None = None
    max_stack_size: int | None = None
    durability: int | None = None
    fire_resistant: bool = False
    rarity: int | None = None
    food_properties: "NeoforgeFoodProperties | None" = None

    def __post_init__(self) -> None:
        self.item_id = self.item_name.lower().replace(" ", "_")

    def gen_java_code(self) -> str:
        if self.rarity is not None:
            if self.rarity == 1:
                rarity_line = ".rarity(Rarity.COMMON)"
            elif self.rarity == 2:
                rarity_line = ".rarity(Rarity.UNCOMMON)"
            elif self.rarity == 3:
                rarity_line = ".rarity(Rarity.RARE)"
            elif self.rarity == 4:
                rarity_line = ".rarity(Rarity.EPIC)"
            elif self.rarity < 0:
                rarity_line = ".rarity(Rarity.COMMON)"
            elif self.rarity > 4:
                rarity_line = ".rarity(Rarity.EPIC)"
            else:
                rarity_line = ".rarity(Rarity.COMMON)"
        else:
            rarity_line = ".rarity(Rarity.COMMON)"
        properties = []
        if self.max_stack_size is not None:
            properties.append(f".stacksTo({self.max_stack_size})")
        if self.durability is not None:
            properties.append(f".durability({self.durability})")
        if getattr(self, 'fire_resistant', False):
            properties.append(".fireResistant()")
        if rarity_line:
            properties.append(rarity_line)
        if self.food_properties is not None:
            properties.append(f".food({self.item_id.upper() + "_PROPERTIES"})")

        prop_string = "\n            ".join(properties)
        if self.item_description is not None:
            code = f'''public static final DeferredItem<Item> {self.item_id.upper()} = ITEMS.registerItem(
        "{self.item_id}",
        props -> new Item(props
            {prop_string}
        ) {{
            @Override
            public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> tooltipComponents, TooltipFlag tooltipFlag) {{
                tooltipComponents.add(Component.translatable("item.{self.config.mod_id}.{self.item_id}.desc"));
                super.appendHoverText(stack, context, tooltipComponents, tooltipFlag);
            }}
        }}
    );'''
        else:
            code = f'''public static final DeferredItem<Item> {self.item_id.upper()} = ITEMS.registerSimpleItem(
        "{self.item_id}",
        new Item.Properties()
            {prop_string}
    );'''
        return code

    def gen_lang_lines(self) -> dict:
        """Generate the lines for the language file. Returns a dict wih the info"""
        if self.item_description is not None:
            en_us = {
                f"item.{self.config.mod_id}.{self.item_id}": self.item_name,
                f"item.{self.config.mod_id}.{self.item_id}.desc": self.item_description
            }
        else:
            en_us = {
                f"item.{self.config.mod_id}.{self.item_id}": self.item_name
            }
        return en_us

    def gen_texture_files(self) -> None:
        """Generate the model files and move the texture"""
        texture_path = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/textures/item/")
        texture_path.mkdir(parents=True, exist_ok=True)
        model_dir = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/models/item/")
        model_path = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/models/item/{self.item_id}.json")
        model_json = self.texture.gen_model_file()
        model_dir.mkdir(parents=True, exist_ok=True)

        shutil.copy(self.texture.texture_path, f"{str(texture_path)}/{self.item_id}.png")

        with open(model_path, "w") as file:
            json.dump(model_json, file, indent=4)

@dataclass
class NeoforgePickaxe:
    """A NeoForge item definition"""
    item_name: str
    texture: "NeoforgeItemTexture"
    config: ModConfig
    item_material: "NeoforgeItemMaterial"
    damage_bonus: float | int = 1.0
    attack_speed_modifier: float | int = -2.8
    item_description: str | None = None
    max_stack_size: int | None = None
    fire_resistant: bool = False
    rarity: int | None = None

    def __post_init__(self) -> None:
        self.item_id = self.item_name.lower().replace(" ", "_")

    def gen_java_code(self) -> str:
        properties = [
            f'.attributes(PickaxeItem.createAttributes({self.item_material.name.upper()}, {float(self.damage_bonus)}f, {float(self.attack_speed_modifier)}f))']
        if self.rarity is not None:
            if self.rarity == 1:
                rarity_line = ".rarity(Rarity.COMMON)"
            elif self.rarity == 2:
                rarity_line = ".rarity(Rarity.UNCOMMON)"
            elif self.rarity == 3:
                rarity_line = ".rarity(Rarity.RARE)"
            elif self.rarity == 4:
                rarity_line = ".rarity(Rarity.EPIC)"
            elif self.rarity < 0:
                rarity_line = ".rarity(Rarity.COMMON)"
            elif self.rarity > 4:
                rarity_line = ".rarity(Rarity.EPIC)"
            else:
                rarity_line = ".rarity(Rarity.COMMON)"
        else:
            rarity_line = ".rarity(Rarity.COMMON)"
        if self.max_stack_size is not None:
            properties.append(f".stacksTo({self.max_stack_size})")
        if getattr(self, 'fire_resistant', False):
            properties.append(".fireResistant()")
        if rarity_line:
            properties.append(rarity_line)


        prop_string = "\n            ".join(properties)

        if self.item_description is not None:
            code = f'''public static final DeferredItem<PickaxeItem> {self.item_id.upper()} = ITEMS.registerItem(
        "{self.item_id}", 
        props -> new PickaxeItem(
            {self.item_material.name.upper()},
            props
                {prop_string}
        ) {{
            @Override
            public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> tooltipComponents, TooltipFlag tooltipFlag) {{
                tooltipComponents.add(Component.translatable("item.{self.config.mod_id}.{self.item_id}.desc"));
                super.appendHoverText(stack, context, tooltipComponents, tooltipFlag);
            }}
        }}
    );'''
        else:
            code = f'''public static final DeferredItem<PickaxeItem> {self.item_id.upper()} = ITEMS.registerItem(
        "{self.item_id}", 
        props -> new PickaxeItem(
            {self.item_material.name.upper()},
            props
                {prop_string}
        )
    );'''
        return code

    def gen_lang_lines(self) -> dict:
        """Generate the lines for the language file. Returns a dict wih the info"""
        if self.item_description is not None:
            en_us = {
                f"item.{self.config.mod_id}.{self.item_id}": self.item_name,
                f"item.{self.config.mod_id}.{self.item_id}.desc": self.item_description
            }
        else:
            en_us = {
                f"item.{self.config.mod_id}.{self.item_id}": self.item_name
            }
        return en_us

    def gen_texture_files(self) -> None:
        """Generate the model files and move the texture"""
        texture_path = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/textures/item/")
        texture_path.mkdir(parents=True, exist_ok=True)
        model_dir = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/models/item/")
        model_path = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/models/item/{self.item_id}.json")
        model_json = self.texture.gen_model_file()
        model_dir.mkdir(parents=True, exist_ok=True)

        shutil.copy(self.texture.texture_path, f"{str(texture_path)}/{self.item_id}.png")

        with open(model_path, "w") as file:
            json.dump(model_json, file, indent=4)

@dataclass
class NeoforgeShovel:
    """A NeoForge Shovel Item"""
    item_name: str
    texture: "NeoforgeItemTexture"
    config: ModConfig
    item_material: "NeoforgeItemMaterial"
    damage_bonus: float | int = 1.5
    attack_speed_modifier: float | int = -3.0
    item_description: str | None = None
    max_stack_size: int | None = None
    fire_resistant: bool = False
    rarity: int | None = None

    def __post_init__(self) -> None:
        self.item_id = self.item_name.lower().replace(" ", "_")

    def gen_java_code(self) -> str:
        properties = [
            f'.attributes(ShovelItem.createAttributes({self.item_material.name.upper()}, {float(self.damage_bonus)}f, {float(self.attack_speed_modifier)}f))']
        if self.rarity is not None:
            if self.rarity == 1:
                rarity_line = ".rarity(Rarity.COMMON)"
            elif self.rarity == 2:
                rarity_line = ".rarity(Rarity.UNCOMMON)"
            elif self.rarity == 3:
                rarity_line = ".rarity(Rarity.RARE)"
            elif self.rarity == 4:
                rarity_line = ".rarity(Rarity.EPIC)"
            elif self.rarity < 0:
                rarity_line = ".rarity(Rarity.COMMON)"
            elif self.rarity > 4:
                rarity_line = ".rarity(Rarity.EPIC)"
            else:
                rarity_line = ".rarity(Rarity.COMMON)"
        else:
            rarity_line = ".rarity(Rarity.COMMON)"
        if self.max_stack_size is not None:
            properties.append(f".stacksTo({self.max_stack_size})")
        if getattr(self, 'fire_resistant', False):
            properties.append(".fireResistant()")
        if rarity_line:
            properties.append(rarity_line)


        prop_string = "\n            ".join(properties)

        if self.item_description is not None:
            code = f'''public static final DeferredItem<ShovelItem> {self.item_id.upper()} = ITEMS.registerItem(
        "{self.item_id}", 
        props -> new ShovelItem(
            {self.item_material.name.upper()},
            props
                {prop_string}
        ) {{
            @Override
            public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> tooltipComponents, TooltipFlag tooltipFlag) {{
                tooltipComponents.add(Component.translatable("item.{self.config.mod_id}.{self.item_id}.desc"));
                super.appendHoverText(stack, context, tooltipComponents, tooltipFlag);
            }}
        }}
    );'''
        else:
            code = f'''public static final DeferredItem<ShovelItem> {self.item_id.upper()} = ITEMS.registerItem(
        "{self.item_id}", 
        props -> new ShovelItem(
            {self.item_material.name.upper()},
            props
                {prop_string}
        )
    );'''
        return code

    def gen_lang_lines(self) -> dict:
        """Generate the lines for the language file. Returns a dict wih the info"""
        if self.item_description is not None:
            en_us = {
                f"item.{self.config.mod_id}.{self.item_id}": self.item_name,
                f"item.{self.config.mod_id}.{self.item_id}.desc": self.item_description
            }
        else:
            en_us = {
                f"item.{self.config.mod_id}.{self.item_id}": self.item_name
            }
        return en_us

    def gen_texture_files(self) -> None:
        """Generate the model files and move the texture"""
        texture_path = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/textures/item/")
        texture_path.mkdir(parents=True, exist_ok=True)
        model_dir = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/models/item/")
        model_path = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/models/item/{self.item_id}.json")
        model_json = self.texture.gen_model_file()
        model_dir.mkdir(parents=True, exist_ok=True)

        shutil.copy(self.texture.texture_path, f"{str(texture_path)}/{self.item_id}.png")

        with open(model_path, "w") as file:
            json.dump(model_json, file, indent=4)

@dataclass
class NeoforgeAxe:
    """A NeoForge Axe Item"""
    item_name: str
    texture: "NeoforgeItemTexture"
    config: ModConfig
    item_material: "NeoforgeItemMaterial"
    damage_bonus: float | int = 6.0
    attack_speed_modifier: float | int = -3.2
    item_description: str | None = None
    max_stack_size: int | None = None
    fire_resistant: bool = False
    rarity: int | None = None

    def __post_init__(self) -> None:
        self.item_id = self.item_name.lower().replace(" ", "_")

    def gen_java_code(self) -> str:
        properties = [
            f'.attributes(AxeItem.createAttributes({self.item_material.name.upper()}, {float(self.damage_bonus)}f, {float(self.attack_speed_modifier)}f))']
        if self.rarity is not None:
            if self.rarity == 1:
                rarity_line = ".rarity(Rarity.COMMON)"
            elif self.rarity == 2:
                rarity_line = ".rarity(Rarity.UNCOMMON)"
            elif self.rarity == 3:
                rarity_line = ".rarity(Rarity.RARE)"
            elif self.rarity == 4:
                rarity_line = ".rarity(Rarity.EPIC)"
            elif self.rarity < 0:
                rarity_line = ".rarity(Rarity.COMMON)"
            elif self.rarity > 4:
                rarity_line = ".rarity(Rarity.EPIC)"
            else:
                rarity_line = ".rarity(Rarity.COMMON)"
        else:
            rarity_line = ".rarity(Rarity.COMMON)"
        if self.max_stack_size is not None:
            properties.append(f".stacksTo({self.max_stack_size})")
        if getattr(self, 'fire_resistant', False):
            properties.append(".fireResistant()")
        if rarity_line:
            properties.append(rarity_line)


        prop_string = "\n            ".join(properties)

        if self.item_description is not None:
            code = f'''public static final DeferredItem<AxeItem> {self.item_id.upper()} = ITEMS.registerItem(
        "{self.item_id}", 
        props -> new AxeItem(
            {self.item_material.name.upper()},
            props
                {prop_string}
        ) {{
            @Override
            public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> tooltipComponents, TooltipFlag tooltipFlag) {{
                tooltipComponents.add(Component.translatable("item.{self.config.mod_id}.{self.item_id}.desc"));
                super.appendHoverText(stack, context, tooltipComponents, tooltipFlag);
            }}
        }}
    );'''
        else:
            code = f'''public static final DeferredItem<AxeItem> {self.item_id.upper()} = ITEMS.registerItem(
        "{self.item_id}", 
        props -> new AxeItem(
            {self.item_material.name.upper()},
            props
                {prop_string}
        )
    );'''
        return code

    def gen_lang_lines(self) -> dict:
        """Generate the lines for the language file. Returns a dict wih the info"""
        if self.item_description is not None:
            en_us = {
                f"item.{self.config.mod_id}.{self.item_id}": self.item_name,
                f"item.{self.config.mod_id}.{self.item_id}.desc": self.item_description
            }
        else:
            en_us = {
                f"item.{self.config.mod_id}.{self.item_id}": self.item_name
            }
        return en_us

    def gen_texture_files(self) -> None:
        """Generate the model files and move the texture"""
        texture_path = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/textures/item/")
        texture_path.mkdir(parents=True, exist_ok=True)
        model_dir = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/models/item/")
        model_path = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/models/item/{self.item_id}.json")
        model_json = self.texture.gen_model_file()
        model_dir.mkdir(parents=True, exist_ok=True)

        shutil.copy(self.texture.texture_path, f"{str(texture_path)}/{self.item_id}.png")

        with open(model_path, "w") as file:
            json.dump(model_json, file, indent=4)

@dataclass
class NeoforgeHoe:
    """A NeoForge Hoe Item"""
    item_name: str
    texture: "NeoforgeItemTexture"
    config: ModConfig
    item_material: "NeoforgeItemMaterial"
    damage_bonus: float | int = -2.0
    attack_speed_modifier: float | int = 0.0
    item_description: str | None = None
    max_stack_size: int | None = None
    fire_resistant: bool = False
    rarity: int | None = None

    def __post_init__(self) -> None:
        self.item_id = self.item_name.lower().replace(" ", "_")

    def gen_java_code(self) -> str:
        properties = [
            f'.attributes(HoeItem.createAttributes({self.item_material.name.upper()}, {float(self.damage_bonus)}f, {float(self.attack_speed_modifier)}f))']
        if self.rarity is not None:
            if self.rarity == 1:
                rarity_line = ".rarity(Rarity.COMMON)"
            elif self.rarity == 2:
                rarity_line = ".rarity(Rarity.UNCOMMON)"
            elif self.rarity == 3:
                rarity_line = ".rarity(Rarity.RARE)"
            elif self.rarity == 4:
                rarity_line = ".rarity(Rarity.EPIC)"
            elif self.rarity < 0:
                rarity_line = ".rarity(Rarity.COMMON)"
            elif self.rarity > 4:
                rarity_line = ".rarity(Rarity.EPIC)"
            else:
                rarity_line = ".rarity(Rarity.COMMON)"
        else:
            rarity_line = ".rarity(Rarity.COMMON)"
        if self.max_stack_size is not None:
            properties.append(f".stacksTo({self.max_stack_size})")
        if getattr(self, 'fire_resistant', False):
            properties.append(".fireResistant()")
        if rarity_line:
            properties.append(rarity_line)


        prop_string = "\n            ".join(properties)

        if self.item_description is not None:
            code = f'''public static final DeferredItem<HoeItem> {self.item_id.upper()} = ITEMS.registerItem(
        "{self.item_id}", 
        props -> new HoeItem(
            {self.item_material.name.upper()},
            props
                {prop_string}
        ) {{
            @Override
            public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> tooltipComponents, TooltipFlag tooltipFlag) {{
                tooltipComponents.add(Component.translatable("item.{self.config.mod_id}.{self.item_id}.desc"));
                super.appendHoverText(stack, context, tooltipComponents, tooltipFlag);
            }}
        }}
    );'''
        else:
            code = f'''public static final DeferredItem<HoeItem> {self.item_id.upper()} = ITEMS.registerItem(
        "{self.item_id}", 
        props -> new HoeItem(
            {self.item_material.name.upper()},
            props
                {prop_string}
        )
    );'''
        return code

    def gen_lang_lines(self) -> dict:
        """Generate the lines for the language file. Returns a dict wih the info"""
        if self.item_description is not None:
            en_us = {
                f"item.{self.config.mod_id}.{self.item_id}": self.item_name,
                f"item.{self.config.mod_id}.{self.item_id}.desc": self.item_description
            }
        else:
            en_us = {
                f"item.{self.config.mod_id}.{self.item_id}": self.item_name
            }
        return en_us

    def gen_texture_files(self) -> None:
        """Generate the model files and move the texture"""
        texture_path = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/textures/item/")
        texture_path.mkdir(parents=True, exist_ok=True)
        model_dir = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/models/item/")
        model_path = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/models/item/{self.item_id}.json")
        model_json = self.texture.gen_model_file()
        model_dir.mkdir(parents=True, exist_ok=True)

        shutil.copy(self.texture.texture_path, f"{str(texture_path)}/{self.item_id}.png")

        with open(model_path, "w") as file:
            json.dump(model_json, file, indent=4)

@dataclass
class NeoforgeSword:
    """A NeoForge Sword Item"""
    item_name: str
    texture: "NeoforgeItemTexture"
    config: ModConfig
    item_material: "NeoforgeItemMaterial"
    damage_bonus: float | int = 3.0
    attack_speed_modifier: float | int = -2.4
    item_description: str | None = None
    max_stack_size: int | None = None
    fire_resistant: bool = False
    rarity: int | None = None

    def __post_init__(self) -> None:
        self.item_id = self.item_name.lower().replace(" ", "_")

    def gen_java_code(self) -> str:
        properties = [
            f'.attributes(SwordItem.createAttributes({self.item_material.name.upper()}, {float(self.damage_bonus)}f, {float(self.attack_speed_modifier)}f))']
        if self.rarity is not None:
            if self.rarity == 1:
                rarity_line = ".rarity(Rarity.COMMON)"
            elif self.rarity == 2:
                rarity_line = ".rarity(Rarity.UNCOMMON)"
            elif self.rarity == 3:
                rarity_line = ".rarity(Rarity.RARE)"
            elif self.rarity == 4:
                rarity_line = ".rarity(Rarity.EPIC)"
            elif self.rarity < 0:
                rarity_line = ".rarity(Rarity.COMMON)"
            elif self.rarity > 4:
                rarity_line = ".rarity(Rarity.EPIC)"
            else:
                rarity_line = ".rarity(Rarity.COMMON)"
        else:
            rarity_line = ".rarity(Rarity.COMMON)"
        if self.max_stack_size is not None:
            properties.append(f".stacksTo({self.max_stack_size})")
        if getattr(self, 'fire_resistant', False):
            properties.append(".fireResistant()")
        if rarity_line:
            properties.append(rarity_line)


        prop_string = "\n            ".join(properties)

        if self.item_description is not None:
            code = f'''public static final DeferredItem<SwordItem> {self.item_id.upper()} = ITEMS.registerItem(
        "{self.item_id}", 
        props -> new SwordItem(
            {self.item_material.name.upper()},
            props
                {prop_string}
        ) {{
            @Override
            public void appendHoverText(ItemStack stack, TooltipContext context, List<Component> tooltipComponents, TooltipFlag tooltipFlag) {{
                tooltipComponents.add(Component.translatable("item.{self.config.mod_id}.{self.item_id}.desc"));
                super.appendHoverText(stack, context, tooltipComponents, tooltipFlag);
            }}
        }}
    );'''
        else:
            code = f'''public static final DeferredItem<SwordItem> {self.item_id.upper()} = ITEMS.registerItem(
        "{self.item_id}", 
        props -> new SwordItem(
            {self.item_material.name.upper()},
            props
                {prop_string}
        )
    );'''
        return code

    def gen_lang_lines(self) -> dict:
        """Generate the lines for the language file. Returns a dict wih the info"""
        if self.item_description is not None:
            en_us = {
                f"item.{self.config.mod_id}.{self.item_id}": self.item_name,
                f"item.{self.config.mod_id}.{self.item_id}.desc": self.item_description
            }
        else:
            en_us = {
                f"item.{self.config.mod_id}.{self.item_id}": self.item_name
            }
        return en_us

    def gen_texture_files(self) -> None:
        """Generate the model files and move the texture"""
        texture_path = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/textures/item/")
        texture_path.mkdir(parents=True, exist_ok=True)
        model_dir = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/models/item/")
        model_path = Path(f"{self.config.mod_id}-modfiles/src/main/resources/assets/{self.config.mod_id}/models/item/{self.item_id}.json")
        model_json = self.texture.gen_model_file()
        model_dir.mkdir(parents=True, exist_ok=True)

        shutil.copy(self.texture.texture_path, f"{str(texture_path)}/{self.item_id}.png")

        with open(model_path, "w") as file:
            json.dump(model_json, file, indent=4)

@dataclass
class NeoforgeItemTexture:
    """A texture for a neoforge item"""
    item_name: str
    mod_id: str
    texture_path: Path
    tool: bool = False

    def __post_init__(self):
        self.item_id = self.item_name.lower().replace(" ", "_")

    def gen_model_file(self) -> dict:
        """Generate the model file for the item"""
        model = {
            "parent": f"{"minecraft:item/handheld" if self.tool else "minecraft:item/generated"}",
            "textures": {
                "layer0": f"{self.mod_id}:item/{self.item_id}"
            }
        }
        return model

@dataclass
class NeoforgeFoodProperties:
    nutrition: int
    saturation: float | int = 0.5
    always_edible: bool = False
    fast_eating: bool = False

    def gen_food_properties_line(self, item_id: str) -> str:
        properties = [f".nutrition({self.nutrition})", f".saturationModifier({self.saturation}f)"]
        if self.always_edible:
            properties.append(".alwaysEdible()")
        if self.fast_eating:
            properties.append(".fast()")
        properties.append(".build();")

        prop_string = "\n            ".join(properties)

        code = f'''public static final net.minecraft.world.food.FoodProperties {item_id.upper() + "_PROPERTIES"} = new net.minecraft.world.food.FoodProperties.Builder()
    {prop_string}'''
        return code

@dataclass
class NeoforgeItemMaterial:
    """Create an item material for a neoforge item"""
    name: str
    durability: int = 250
    mining_speed: float | int = 6.0
    damage_modifier: float | int = 3.0
    enchantability: int = 14
    repair_item: NeoforgeItem | VanillaItems = VanillaItems.IRON_INGOT

    def gen_java_code(self) -> str:
        """Generate java code for a NeoforgeItemMaterial"""
        if self.repair_item is NeoforgeItem:
            repair_line = f"() -> Ingredient.of(ModItems.{self.repair_item.item_id.upper()}.get())"
        elif self.repair_item is VanillaItems:
            repair_line = f"() -> Ingredient.of(Items.{self.repair_item.id[9:].upper()})"
        else:
            repair_line = "() -> Ingredient.of(Items.IRON_INGOT)"

        if "_tier" in self.name.lower() or "_material" in self.name.lower():
            material_name = self.name
        else:
            material_name = self.name  + "_material"
        material_name = material_name.upper()

        block = f"""public static final Tier {material_name} = new SimpleTier(
    BlockTags.INCORRECT_FOR_IRON_TOOL,
        {self.durability},
        {float(self.mining_speed)}F,
        {float(self.damage_modifier)}F,
        {self.enchantability},
        {repair_line}
    );"""
        return block