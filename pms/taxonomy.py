# -*- coding: utf-8 -*-
"""Semantic classification of models: item / block / entity / scene / fx / ui / other.

规则（按优先级）：
  1. cube 方块模型                            -> block
  2. 路径目录含 ui / gui / hud / menu / font  -> ui
  3. 路径或名字含 kill_effect / victory_dance / animations / emote 等 -> fx
  4. 路径目录含 entity / mob / npc / pet / mount 等                    -> entity
  5. 路径目录含 block / blocks，或 via 物品是方块类物品                -> block
  6. 路径目录含 decor / scene / structure / prop 等，或 item/cosmetics/models -> scene
  7. 路径以 item/ 开头（工具/武器/护甲/穿戴/食物/滑翔翼…）             -> item
  8. 其余（如 ModelEngine 风格无固定目录）：按名字关键词判定
     fx 标记 > scene 标记 > item 提示词 > entity 词 > 默认 item
"""

CATS = ['item', 'block', 'entity', 'scene', 'fx', 'ui', 'other']
CAT_LABEL = {
    'item': '物品', 'block': '方块', 'entity': '实体',
    'scene': '场景', 'fx': '特效', 'ui': '界面', 'other': '其他',
}

UI_DIRS = {'ui', 'gui', 'hud', 'interface', 'interfaces', 'menu', 'menus', 'font', 'fonts',
           'screen', 'screens', 'widget', 'widgets', 'icon', 'icons', 'skill_tree', 'tooltip'}

FX_DIRS = {'animation', 'animations', 'emote', 'emotes', 'fx', 'vfx', 'particles', 'particle',
           'kill_effect', 'kill_effects', 'victory_dance'}

ENTITY_DIRS = {'entity', 'entities', 'mob', 'mobs', 'npc', 'npcs', 'creature', 'creatures',
               'monster', 'monsters', 'pet', 'pets', 'mount', 'mounts', 'boss', 'bosses',
               'character', 'characters', 'char', 'chars'}

BLOCK_DIRS = {'block', 'blocks'}

SCENE_DIRS = {'decor', 'decoration', 'decorations', 'decorative', 'scene', 'scenes',
              'structure', 'structures', 'prop', 'props', 'camera', 'cameras', 'scenery',
              'map', 'maps', 'world', 'worlds', 'building', 'buildings', 'banner', 'banners'}

# 名字里的特效标记（子串）
FX_SUBS = ('kill_effect', 'victory_dance', 'curtain_call')

# 名字里的特效词（整词）
FX_TOKENS = {'emote', 'emotes', 'vfx', 'fx', 'effect', 'effects', 'explosion', 'explosions',
             'aura', 'whirlwind', 'shockwave', 'fireworks', 'swarm', 'descent', 'haunting',
             'opener', 'ability'}

# 名字里的场景 / 建筑 / 载具词（整词）
SCENE_TOKENS = {'pod', 'pods', 'crate', 'crates', 'podium', 'flagpole', 'refinery', 'tanker',
                'barrel', 'truck', 'kart', 'skateboard', 'skate', 'ramp', 'ramps', 'trampoline',
                'surfboard', 'balloon', 'balloons', 'portal', 'portals', 'statue', 'fountain',
                'tower', 'temple', 'pillar', 'altar', 'throne', 'board', 'leaderboard',
                'scoreboard', 'bush', 'tree', 'cloud', 'clouds', 'gate', 'gates', 'turnstile',
                'elevator', 'garage', 'containment', 'platform', 'bench', 'quarry', 'drill',
                'ufo', 'plane', 'planes', 'helicopter', 'helicopters', 'sled', 'sleds',
                'vehicle', 'vehicles', 'ship', 'boat', 'train', 'tunnel', 'bridge', 'camp',
                'supply', 'drop', 'drops', 'vault', 'cache', 'chest', 'target', 'targets',
                'dummy', 'arena', 'lobby', 'hall', 'room', 'stage', 'stage_'}

# 名字里的物品提示词（优先于实体词，如 villager_wand_beam / zombie_clown_balloon）
ITEM_HINT_TOKENS = {'wand', 'sword', 'blade', 'saber', 'scythe', 'hammer', 'mallet', 'staff',
                    'swatter', 'firecracker', 'firecrackers', 'balloon', 'balloons', 'wings',
                    'tv', 'flare', 'flares', 'noisemaker', 'noisemakers', 'kit', 'cannon',
                    'gun', 'guns', 'blaster', 'blasters', 'tnt', 'bomb', 'bombs', 'charge',
                    'charges', 'brew', 'potion', 'potions', 'crystal', 'crystals', 'cup',
                    'trophy', 'medal', 'key', 'keys', 'token', 'ticket', 'map', 'scroll',
                    'book', 'bag', 'pouch', 'bottle', 'flask', 'orb', 'coin',
                    'coins', 'arrow', 'arrows', 'bow', 'crossbow', 'pickaxe', 'axe', 'shovel',
                    'hoe', 'fishing', 'rod', 'shield', 'helmet', 'hat', 'armor', 'boots',
                    'pick', 'drillbit'}

# 名字里的实体词（整词）
ENTITY_TOKENS = {
    'npc', 'npcs', 'mob', 'mobs', 'entity', 'entities', 'creature', 'creatures', 'monster',
    'monsters', 'boss', 'bosses', 'pet', 'pets', 'mount', 'mounts', 'rider', 'riders',
    'zombie', 'zombies', 'skeleton', 'skeletons', 'creeper', 'creepers', 'spider', 'spiders',
    'enderman', 'endermen', 'blaze', 'ghast', 'ghasts', 'ghastling', 'slime', 'slimes',
    'villager', 'villagers', 'trader', 'traders', 'merchant', 'merchants', 'wizard', 'wizards',
    'witch', 'witches', 'blacksmith', 'blacksmiths', 'golem', 'golems', 'guard', 'guards',
    'knight', 'knights', 'soldier', 'soldiers', 'captain', 'captains', 'butcher', 'butchers',
    'clown', 'clowns', 'hunter', 'hunters', 'cannibal', 'cannibals', 'paparazzi', 'goblin',
    'goblins', 'orc', 'orcs', 'ogre', 'ogres', 'troll', 'trolls', 'werewolf', 'werewolves',
    'wolf', 'wolves', 'dog', 'dogs', 'cat', 'cats', 'fox', 'foxes', 'rabbit', 'rabbits',
    'bunny', 'chicken', 'chickens', 'cow', 'cows', 'pig', 'pigs', 'sheep', 'horse', 'horses',
    'donkey', "mule", 'llama', 'camel', 'panda', 'bear', 'bears', 'penguin', 'penguins',
    'parrot', 'parrots', 'raven', 'ravens', 'falcon', 'falcons', 'eagle', 'eagles', 'owl',
    'owls', 'bat', 'bats', 'bee', 'bees', 'butterfly', 'butterflies', 'crab', 'crabs',
    'turkey', 'turkeys', 'capybara', 'capybaras', 'sniffer', 'sniffers', 'allay', 'allays',
    'vex', 'vexes', 'warden', 'wardens', 'breeze', 'breezes', 'piglin', 'piglins', 'hoglin',
    'hoglins', 'strider', 'striders', 'drowned', 'husk', 'husks', 'stray', 'strays',
    'phantom', 'phantoms', 'shulker', 'shulkers', 'silverfish', 'endermite', 'guardian',
    'guardians', 'evoker', 'evokers', 'vindicator', 'pillager', 'ravager', 'illusioner',
    'wither', 'withers', 'dragon', 'dragons', 'wyvern', 'wyverns', 'pegasus', 'unicorn',
    'phoenix', 'kraken', 'shark', 'sharks', 'sharkdog', 'beluga', 'whale', 'whales',
    'dolphin', 'squid', 'fish', 'fishes', 'pufferfish', 'turtle', 'turtles', 'axolotl',
    'frog', 'frogs', 'tadpole', 'mooshroom', 'goat', 'goats', 'ram', 'rams', 'chibi',
    'dracula', 'cerberus', 'gruntilda', 'titan', 'titans', 'giant', 'giants', 'imp', 'imps',
    'demon', 'demons', 'devil', 'angel', 'angels', 'fairy', 'fairies', 'sprite', 'sprites',
    'spirit', 'spirits', 'ghost', 'ghosts', 'brute', 'brutes', 'berserker', 'shaman',
    'archer', 'scout', 'warrior', 'mage', 'summoner', 'necromancer', 'rogue', 'assassin',
    'abomination', 'cavedweller', 'roofdweller', 'grabber', 'screamer', 'scavenger',
    'minion', 'minions', 'hitchhiker', 'friend', 'friends', 'dove', 'doves', 'hawk', 'hawks',
    'transmuter', 'calculator', 'enchanter', 'tinkerer', 'collector', 'mayor', 'king', 'queen',
    'prince', 'princess', 'chef', 'farmer', 'librarian', 'miner', 'lumberjack', 'fisherman', 'pilot',
    'elemental', 'elementals', 'yeti', 'minotaur', 'cyclops', 'hydra', 'griffin', 'sphinx',
    'mummy', 'vampire', 'banshee', 'slenderman', 'alien', 'aliens', 'robot', 'robots',
    'mech', 'mecha', 'gargoyle', 'scorpion', 'scorpions', 'snake', 'snakes', 'serpent',
    'boar', 'boars', 'deer', 'moose', 'elk', 'bison', 'buffalo', 'rhino', 'hippo', 'croc',
    'crocodile', 'lion', 'tiger', 'leopard', 'panther', 'monkey', 'gorilla', 'sloth', 'otter',
    'seal', 'walrus', 'raccoon', 'squirrel', 'hedgehog', 'mouse', 'mice', 'rat', 'rats',
    'bird', 'birds', 'duck', 'ducks', 'goose', 'geese', 'swan', 'peacock', 'ostrich',
    'emu', 'penguin', 'jellyfish', 'octopus', 'lobster', 'shrimp', 'piranha', 'stingray',
    'narwhal', 'orca', 'puffer', 'clownfish', 'angelfish', 'tropical', 'cod', 'salmon',
    'mammoth', 'dodo', 'pterodactyl', 'raptor', 'trex', 'ankylosaurus', 'triceratops',
    'spino', 'mosasaurus', 'plesiosaur', 'dragonfly', 'beetle', 'mantis', 'caterpillar',
    'worm', 'snail', 'frog', 'newt', 'salamander', 'lizard', 'gecko', 'iguana', 'chameleon',
}


def _tokens(s):
    out = []
    cur = []
    for ch in (s or '').lower():
        if ch.isalnum():
            cur.append(ch)
        elif cur:
            out.append(''.join(cur))
            cur = []
    if cur:
        out.append(''.join(cur))
    return out


def _dirs(path):
    p = (path or '').lower().replace('\\', '/')
    segs = [s for s in p.split('/') if s]
    return segs[:-1] if segs else []


def _path_under(rel, prefix):
    return rel == prefix or rel.startswith(prefix + '/')


def classify(rel, kind='3d', via=None, texs=None):
    """Classify one model. rel: model path without namespace. via: iterable of item ids."""
    rel_l = (rel or '').lower().replace('\\', '/').strip('/')
    kind = (kind or '3d').lower()
    dirs = _dirs(rel_l)
    dset = set(dirs)
    full_tokens = set(_tokens(rel_l))

    # 1. cube 方块
    if kind == 'cube':
        return 'block'

    # 2. 界面
    if dset & UI_DIRS:
        return 'ui'

    # 3. 特效：路径 / 名字标记
    if dset & FX_DIRS:
        return 'fx'
    if any(s in rel_l for s in FX_SUBS):
        return 'fx'

    # 4. 实体：路径目录（entity/、mob/、npc/、pets/、mount/…）
    if dset & ENTITY_DIRS:
        return 'entity'

    # 5. 方块：路径目录（block/、blocks/、item/blocks/…）
    if dset & BLOCK_DIRS:
        return 'block'
    # 方块类 via 物品（仅当所有 via 都是方块物品时）
    if via:
        items = [str(v[0] if isinstance(v, (tuple, list)) else v).lower() for v in via]
        if items and all(_is_block_item(it) for it in items):
            return 'block'

    # 6. 场景：decor/、scene/、structure/、item/cosmetics/models 等
    if dset & SCENE_DIRS:
        return 'scene'
    if _path_under(rel_l, 'item/cosmetics/models') or _path_under(rel_l, 'cosmetics/models'):
        return 'scene'

    # 7. 物品：item/ 下的模型（工具、武器、护甲、穿戴、食物、滑翔翼、UI 图标以外的）
    if _path_under(rel_l, 'item') or _path_under(rel_l, 'items'):
        return 'item'

    # 8. 其余按名字关键词（场景结构词优先于特效词，如 ominous_aura_pod_decoration）
    if full_tokens & SCENE_TOKENS:
        return 'scene'
    if full_tokens & FX_TOKENS:
        return 'fx'
    if full_tokens & ITEM_HINT_TOKENS:
        return 'item'
    if full_tokens & ENTITY_TOKENS:
        return 'entity'
    if kind == '2d':
        return 'item'
    return 'item'


# 方块类物品名（via 判定用）
_BLOCK_WORDS = {'stone', 'granite', 'diorite', 'andesite', 'deepslate', 'tuff', 'calcite',
                'dirt', 'grass', 'podzol', 'mycelium', 'sand', 'gravel', 'clay', 'mud',
                'oak', 'spruce', 'birch', 'jungle', 'acacia', 'dark_oak', 'mangrove',
                'cherry', 'bamboo', 'crimson', 'warped', 'log', 'wood', 'planks', 'slab',
                'stairs', 'fence', 'fence_gate', 'door', 'trapdoor', 'sign', 'button',
                'pressure_plate', 'wool', 'carpet', 'concrete', 'concrete_powder', 'terracotta',
                'glass', 'glass_pane', 'bricks', 'brick', 'wall', 'cobblestone', 'mossy',
                'smooth', 'chiseled', 'cut', 'polished', 'quartz', 'sandstone', 'prismarine',
                'purpur', 'nether', 'end_stone', 'obsidian', 'bedrock', 'ore', 'coal_block',
                'iron_block', 'gold_block', 'diamond_block', 'emerald_block', 'lapis_block',
                'redstone_block', 'copper_block', 'amethyst', 'budding', 'chest', 'barrel',
                'furnace', 'smoker', 'blast_furnace', 'crafting_table', 'loom', 'grindstone',
                'smithing_table', 'stonecutter', 'cartography_table', 'fletching_table',
                'anvil', 'chipped_anvil', 'damaged_anvil', 'enchanting_table', 'brewing_stand',
                'beacon', 'conduit', 'lectern', 'composter', 'cauldron', 'hopper', 'dropper',
                'dispenser', 'observer', 'piston', 'sticky_piston', 'note_block', 'jukebox',
                'target', 'lamp', 'lantern', 'torch', 'candle', 'chain', 'iron_bars',
                'ladder', 'scaffolding', 'hay_block', 'bookshelf', 'tnt', 'sponge', 'ice',
                'snow', 'powder_snow', 'pointed_dripstone', 'dripstone_block', 'basalt',
                'blackstone', 'magma_block', 'soul_sand', 'soul_soil', 'glowstone', 'shroomlight',
                'sea_lantern', 'froglight', 'jack_o_lantern', 'melon', 'pumpkin', 'carved_pumpkin',
                'cactus', 'bamboo_block', 'chorus_plant', 'chorus_flower', 'sea_pickle',
                'lily_pad', 'vine', 'leaves', 'sapling', 'flower_pot', 'decorated_pot',
                'bell', 'campfire', 'soul_campfire', 'respawn_anchor', 'lodestone', 'beehive',
                'bee_nest', 'sculk', 'sculk_catalyst', 'sculk_sensor', 'sculk_shrieker',
                'calibrated_sculk_sensor', 'suspicious_sand', 'suspicious_gravel', 'sniffer_egg',
                'turtle_egg', 'frogspawn', 'spawner', 'trial_spawner', 'vault', 'heavy_core',
                'creaking_heart', 'mace', 'breeze_rod'}


def _is_block_item(item):
    """Rough check: does this vanilla item id look like a block item?"""
    it = str(item).lower()
    if ':' in it:
        ns, it = it.split(':', 1)
    else:
        ns = 'minecraft'
    if ns != 'minecraft':
        return False
    toks = set(it.split('_'))
    if it.endswith('_block') or it.endswith('_planks') or it.endswith('_log') or it.endswith('_wood'):
        return True
    if it in ('tnt', 'chest', 'barrel', 'furnace', 'anvil', 'note_block', 'jukebox', 'bookshelf',
              'crafting_table', 'enchanting_table', 'brewing_stand', 'beacon', 'spawner'):
        return True
    # 出现方块类词且不含工具/物品类词
    if toks & _BLOCK_WORDS:
        if toks & {'sword', 'pickaxe', 'axe', 'shovel', 'hoe', 'helmet', 'chestplate',
                   'leggings', 'boots', 'horse_armor', 'door'}:
            # door 是方块类，单独处理
            if 'door' in toks and not (toks & {'sword', 'pickaxe', 'axe', 'shovel', 'hoe',
                                               'helmet', 'chestplate', 'leggings', 'boots'}):
                return True
            return False
        return True
    return False


def cat_label(cat):
    return CAT_LABEL.get(cat or 'other', '其他')
