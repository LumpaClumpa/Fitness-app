# The ticket tears when a workout starts (0.66)

**Replaced in 0.70** by the card reader (draft A, Indtjekning): the Start button becomes a card reader, the card turns to its punches, today's spot gets a ring (the punch comes when the workout is saved), the card slides into the slot and the workout opens from it. See `readerPlay` in index.html.

**Why:** starting a workout should feel like having your ticket torn at the door. Until now the workout just slid up.

**What you see (about 0.8 s):**
1. The lower half of the ticket on Today rips off along the dashed line, from left to right, and falls off the screen.
2. The workout rolls out from the torn edge like a dropdown, as wide as the ticket, down to the bottom of the screen.
3. The upper half rises, the paper widens to the whole screen, and the day's name lands as the title of the workout.

**Rules**
- Start workout and Resume workout on the ticket both tear it; Resume is faster (about 0.55 s).
- The workout is saved and its clock runs from the tap. The real screen is there at once; the ticket is only a picture on top.
- Anywhere without the ticket (Repeat, the bar at the bottom, the tour) opens as before.
- Reduced animations: the short fade, as before. Dark and light.

**Approaches:** (a) tear, unroll and become the screen: chosen, it ties the ticket and the workout together. (b) Only tear the ticket and keep the old slide: simpler, but the two would have nothing to do with each other.

**Not included:** the ticket is not put back together when you minimise.
