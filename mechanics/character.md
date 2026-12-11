# Character basics

Base values every character starts from (game file Character.ot) and the experience table. Attribute effects: see the glossary: [Strength](../mechanics/glossary/strength.md), [Dexterity](../mechanics/glossary/dexterity.md), [Intelligence](../mechanics/glossary/intelligence.md).

## Constants

| Value | Amount | Game stat |
|---|---|---|
| Maximum life per character level | 12 | `life_per_level` |
| Maximum mana per character level | 4 | `mana_per_level` |
| Accuracy rating per character level | 6 | `accuracy_rating_per_level` |
| Base evasion rating | 7 | `base_evasion_rating` |
| Maximum resistances (%) | 75 | `base_maximum_all_resistances_%` |
| Physical damage reduction cap (%) | 90 | `maximum_physical_damage_reduction_%` |
| Block chance cap (%) | 50 | `object_inherent_base_maximum_block_%_from_ot` |
| Energy shield recharge (% per minute) | 750 | `energy_shield_recharge_rate_per_minute_%` |
| Inherent mana regeneration (% per minute) | 240 | `character_inherent_mana_regeneration_rate_per_minute_%` |
| Unarmed critical hit chance (1/100 %) | 500 | `unarmed_base_critical_strike_chance` |
| Base critical damage bonus (%) | 100 | `base_critical_hit_damage_bonus` |
| Maximum endurance charges | 3 | `max_endurance_charges` |
| Maximum frenzy charges | 3 | `max_frenzy_charges` |
| Maximum power charges | 3 | `max_power_charges` |
| Weapon sets | 2 | `base_number_of_weapon_sets` |
| Presence radius (1/10 metres) | 40 | `base_presence_radius` |
| Corpses you can store | 10 | `base_maximum_number_of_stored_corpses` |

## Starting attributes

| Class | Str | Dex | Int |
|---|---|---|---|
| Witch | 7 | 7 | 15 |
| Ranger | 7 | 15 | 7 |
| Duelist | 11 | 11 | 7 |
| Shadow | 7 | 11 | 11 |
| Warrior | 15 | 7 | 7 |
| Sorceress | 7 | 7 | 15 |
| Huntress | 7 | 15 | 7 |
| Mercenary | 11 | 11 | 7 |
| Monk | 7 | 11 | 11 |
| Druid | 11 | 7 | 11 |

## Experience

Total experience needed to reach each level.

| Level | Experience |
|---|---|
| 1 | 0 |
| 2 | 525 |
| 3 | 1,760 |
| 4 | 3,781 |
| 5 | 7,184 |
| 6 | 12,186 |
| 7 | 19,324 |
| 8 | 29,377 |
| 9 | 43,181 |
| 10 | 61,693 |
| 11 | 85,990 |
| 12 | 117,506 |
| 13 | 157,384 |
| 14 | 207,736 |
| 15 | 269,997 |
| 16 | 346,462 |
| 17 | 439,268 |
| 18 | 551,295 |
| 19 | 685,171 |
| 20 | 843,709 |
| 21 | 1,030,734 |
| 22 | 1,249,629 |
| 23 | 1,504,995 |
| 24 | 1,800,847 |
| 25 | 2,142,652 |
| 26 | 2,535,122 |
| 27 | 2,984,677 |
| 28 | 3,496,798 |
| 29 | 4,080,655 |
| 30 | 4,742,836 |
| 31 | 5,490,247 |
| 32 | 6,334,393 |
| 33 | 7,283,446 |
| 34 | 8,348,398 |
| 35 | 9,541,110 |
| 36 | 10,874,351 |
| 37 | 12,361,842 |
| 38 | 14,018,289 |
| 39 | 15,859,432 |
| 40 | 17,905,634 |
| 41 | 20,171,471 |
| 42 | 22,679,999 |
| 43 | 25,456,123 |
| 44 | 28,517,857 |
| 45 | 31,897,771 |
| 46 | 35,621,447 |
| 47 | 39,721,017 |
| 48 | 44,225,461 |
| 49 | 49,176,560 |
| 50 | 54,607,467 |
| 51 | 60,565,335 |
| 52 | 67,094,245 |
| 53 | 74,247,659 |
| 54 | 82,075,627 |
| 55 | 90,631,041 |
| 56 | 99,984,974 |
| 57 | 110,197,515 |
| 58 | 121,340,161 |
| 59 | 133,497,202 |
| 60 | 146,749,362 |
| 61 | 161,191,120 |
| 62 | 176,922,628 |
| 63 | 194,049,893 |
| 64 | 212,684,946 |
| 65 | 232,956,711 |
| 66 | 255,001,620 |
| 67 | 278,952,403 |
| 68 | 304,972,236 |
| 69 | 333,233,648 |
| 70 | 363,906,163 |
| 71 | 397,194,041 |
| 72 | 433,312,945 |
| 73 | 472,476,370 |
| 74 | 514,937,180 |
| 75 | 560,961,898 |
| 76 | 610,815,862 |
| 77 | 664,824,416 |
| 78 | 723,298,169 |
| 79 | 786,612,664 |
| 80 | 855,129,128 |
| 81 | 929,261,318 |
| 82 | 1,009,443,795 |
| 83 | 1,096,169,525 |
| 84 | 1,189,918,242 |
| 85 | 1,291,270,350 |
| 86 | 1,400,795,257 |
| 87 | 1,519,130,326 |
| 88 | 1,646,943,474 |
| 89 | 1,784,977,296 |
| 90 | 1,934,009,687 |
| 91 | 2,094,900,291 |
| 92 | 2,268,549,086 |
| 93 | 2,455,921,256 |
| 94 | 2,658,074,992 |
| 95 | 2,876,116,901 |
| 96 | 3,111,280,300 |
| 97 | 3,364,828,162 |
| 98 | 3,638,186,694 |
| 99 | 3,932,818,530 |
| 100 | 4,250,334,444 |
