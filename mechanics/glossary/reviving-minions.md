# Reviving Minions

Reviving Minions automatically revive when killed, after a short delay. 

Each Minion that dies adds up to 8 seconds to the Reviving Minion timer, proportionately scaled based on how many minions have died since the timer started.

For example, the 1st Minion death starts the timer at 8 seconds, the 2nd Minion death adds 4 seconds (8/2), the 3rd Minion death adds 2.67 seconds (8/3), and so on, with each addition to the timer capped at the maximum 8 seconds.

Reviving Minions will rapidly heal if they have not taken damage for 8 seconds.

Monster periodically revives Pack Minions.
