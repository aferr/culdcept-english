"""The PC version cuts card names to 11 characters without spaces. Both console screens fit the full names.
Keyed by text_key() of the PC name."""
from .pctext import text_key

FULL_NAMES = {
    'h:5d1dc5d3edda2c70c947': 'Unseen Stalker',
    'h:51287127d8e7ebe88fcf': 'Amber Mosquito',
    'h:dfa0e38e45d8822ace54': 'Giant Spider',
    'h:5b4d5a86637f90a988d1': 'Lunatic Hare',
    'h:322ae0c4d25baf075418': 'Living Legend',
    'h:63006ee7cf76414cd715': 'Barrow Wight',
    'h:2783478ce86b5f142bfd': 'Pillar of Flame',
    'h:9139f29c2aeeec44ff4d': 'Blast Sphere',
    'h:74a5ba9e7b61fbd59557': 'Flame Weevil',
    'h:3900083668a88d0ce515': 'Giant Amoeba',
    'h:abe5f02a8387e4c111ef': 'Deadly Fungus',
    'h:b835dc462f65697f2ce7': 'Bloody Pudding',
    'h:fd3c5e36d89f30ee1ef9': 'Wall of Stone',
    'h:e2d04c673692d79fa4ea': 'Tiger Beetle',
    'h:b75dc6ebe7edda318395': 'Toxic Flower',
    'h:99d9a96ddf5acd639a36': 'Dragon Zombie',
    'h:0b42b8f110142df413ba': 'Thunder Beak',
    'h:92369322ed2e6e594acc': 'Strangle Vine',
    'h:27fb1084833ff426d179': 'Powder Eater',
}


def full_name(pc_name):
    return FULL_NAMES.get(text_key(pc_name), pc_name)


def is_short_name(pc_name):
    return text_key(pc_name) in FULL_NAMES
