# KAJZEN og serveren

Dette dokument viser, hvordan venne-delen er koblet på serveren. Fra 0.76 kører den på Supabase. Appen er bygget, så den virker uden server. Alt, der kræver andre mennesker, går gennem få, faste steder i `index.html`. Der er ingen eksempelpersoner eller falske data i appen. Uden server er listerne tomme, og man ser kun sig selv og de venner, man har byttet kort med.

## 1. Login og synkronisering (klar i 0.73)

Konti med e-mail og adgangskode kører på Supabase fra 0.73. Træningen synkroniseres til kontoen (EU, Stockholm). Se `supabase/001_user_state.sql` og afsnittet om Supabase nederst i `index.html`.

- Apple og Google kommer senere.
- Proton er væk.
- Venner, dueller og feed kører endnu ikke på serveren. Det er resten af dette dokument.

## 2. Brugernavn (live i 0.76)

Brugernavne er unikke på serveren (`supabase/002_usernames.sql`). Med en konto spørger opsætningen og Rediger profil, om navnet er ledigt, og tager det til kontoen. Har en anden taget det først, beder appen om et nyt.

## 0.76: sådan kører det nu

- SQL: `supabase/003_social.sql` (tabellerne er lukkede; alt går gennem funktioner, der tjekker login og venskab).
- I appen: afsnittet "friends on the server (0.76)" i Supabase-delen sætter `NET.live`, `NET.send` og `NET.sync`.
- Før hver `GET /social` sender appen `publish_me`: kortet, ranks og streak hvis venner må se dem, de seneste træninger til feedet, det aktive split hvis venner må se splits, og sin side af duellerne (antal dage eller procent, aldrig vægte).
- Byttede kort og scannede vennekoder bliver til venneanmodninger én gang.
- Træn sammen med vægt kører med `supabase/004_together.sql` (se "Træn sammen" nedenfor). Ikke på serveren endnu: notifikationer om venners træninger.

## 3. Venner, dueller og feed: `NET`

Søg efter `const NET = {`.

- `NET.live`: sæt til `true`, når serveren svarer.
- `NET.send(method, path, body)`: skal returnere svaret som JSON, eller afvise (reject), når der ikke er forbindelse eller konto. Det kan bygges på den Supabase-klient, appen allerede har (tabeller, RPC eller Edge Functions); stierne nedenfor er kun navne på handlingerne.
- `NET.sync()`: kalder `GET /social` og lægger svaret i `NET.data`. Den kører, når appen åbner, og når appen kommer frem igen. Kald den også efter login.
- Så længe `NET.live` er `false`, sender knapperne intet og viser "Det kræver vores server".

### `GET /social` svarer med `NET.data`

Alle lister må være tomme. En ven har de samme felter som et byttet kort (se `cardOk`):

```
friend = { id, user, name, w, since, st, rt, rd, live: { day, start } | null }
```

- `w`: træninger på kortet. `since`: år. `st`: ugestreak. `rt`/`rd`: samlet rank (tier 0 til 6, division 1 til 3), eller `null`.
- `live`: sat, mens vennen træner.

| Felt | Form |
|---|---|
| `friends` | `[friend]` |
| `requests` | `[{ id, from: friend, at }]` (venneanmodninger til dig) |
| `duels` | `[{ id, kind: 'att' \| 'str', lift, len: 'week' \| 'month', start, end, state: 'invite' \| 'live' \| 'done', by: 'me' \| 'them', friend, them }]` |
| `feed` | `[{ id, friend, kind: 'workout' \| 'rank' \| 'card', at, title, sub, rank: { t, div, was }, card, reacts: { fire, strong, clap }, mine }]` |
| `together` | `{ friend, ex, set, of, resting }` eller `null` (vennen, man træner med lige nu) |
| `splits` | `{ [friendId]: { name, mode, days: [{ name, rest, ex: [{ exId, sets, min, max }] }] } }` |
| `board` | se afsnit 4 |

- I en duel er `them` `{ n, days }` for fremmøde og `{ from, to }` (anslået 1RM i kg) for styrke.
- Ens egne tal regnes ud i appen ud fra ens egne træninger. Serveren skal kun sende vennens.
- Privatliv: en ven ser kun antal træninger i en fremmøde-duel og kun procenten i en styrke-duel. Aldrig vægtene.

### Det, appen sender

| Handling | Kald |
|---|---|
| Send en udfordring | `POST /duels { friend, kind, lift, len }` |
| Tag imod / sig nej | `POST /duels/:id/accept`, `POST /duels/:id/decline` |
| Reagér i feedet | `POST /feed/:id/react { kind }` (`kind`: `fire`, `strong`, `clap` eller `null` for at fjerne) |
| Skjul en ven i feedet | `POST /friends/:id/mute` |
| Fjern en ven | `DELETE /friends/:id` |
| Træn sammen | `POST /together { friend, start, share, line }`, `POST /together/end { friend, share, sum }`, `GET /together/:id`, `DELETE /together` (se "Træn sammen") |
| Hent en vens split | `GET /friends/:id/split` (form som `splits` ovenfor) |
| Svar på en venneanmodning | `POST /requests/:id { yes }` |
| Søg efter brugernavn | `GET /users?q=` (søgefeltet under Venner viser i dag "kommer med serveropdateringen") |

## 4. Ranglisterne

Søg efter `function leaderboard(`.

`NET.data.board` har to dele, `global` og `friends`. Hver del har én liste pr. tavle:

- `overall`: samlet styrkerank.
- `streak`: ugestreak.
- Et løfts id, fx `bench`, for det løfts rangliste.

Hver liste har formen `{ entries, me, total }`:

- `entries` for styrke: `[{ name, score, pos, w, id }]`. `score` går fra 0 til 21, hvor tier = `floor(score / 3)`.
- `entries` for streak: `[{ name, n, w, pos }]`.
- `me`: `{ pos, score }` eller `{ pos, n }`.
- `total`: antallet på hele listen.

Uden `board` er Global tom, og Venner viser kun byttede kort.

## 5. Notifikationer

Typen `friends` ("Venners træninger") i `NOTE_KINDS` er markeret `soon`. Når serveren sender venners træninger, fjernes `soon`, og der laves en note pr. træning.

### Reaktioner (0.79)

Typen `reacts` ("Reaktioner") i `NOTE_KINDS` har sin egen kontakt under Indstillinger › Notifikationer. `reactNotes(d)` kaldes fra `NET.sync` og fra `checkNotes`: højst én notifikation hver 3. time, samlet ("Jonas og 2 andre reagerede på din træning"). Telefonen husker hvert par (opslag, ven) i `state.reacts`, så en ven ikke kan fjerne og give en reaktion igen for at lave en ny notifikation. Første gang lærer den kun, hvad der allerede er.

Appen læser `NET.data.reacted = [{ post, key, title, friend: k_card(member) }]`, én række pr. vens reaktion på et af dine egne opslag. Fra 0.80 sender `social_v2` feltet (se "Hastighed" nederst). Den gamle `social()` sender det ikke, så uden `005_speed.sql` sker der intet.

## 6. Før venne-delen går live

- Tilføj venner, dueller og feed i privatlivspolitikken (`PRIVACY_UPDATED` og teksten): hvad en ven kan se, og hvad der ligger på serveren.
- Sæt `NET.live` til `true`.

## Træn sammen (0.80: med vægt)

Fra 0.80 ser man hele sin vens træning: øvelse, sæt, reps, hvilket sæt vennen er ved, og hvad der kommer bagefter. Vægten vises kun, hvis ejeren selv slår **Vis mine vægte** til (fra som standard), og hver bestemmer kun over sine egne. Det kører i en ny fil, `supabase/004_together.sql`, med sin egen tabel og sine egne funktioner. Vægt kommer aldrig i `members.live`, for den sendes ud til hele vennelisten i `k_card`.

Det gør filen (den tilføjer kun, kan køres flere gange, og virker både før og efter `005_speed.sql`):

- **Tabellen `k_together`**: én række pr. person: hvem man træner med, hvornår træningen startede, om vægten deles, og træningen som en kort linje `{ day, cur, set, resting, ex: [{ id, s: [{ r, kg, d, w }] }] }` (r = reps, d = lavet, w = opvarmning). Tabellen er lukket for appen; alt går gennem funktionerne.
- **Vægt kun når det er tilladt**: serveren fjerner selv `kg` fra linjen, når deling er slået fra, også hvis appen sender den. En ven læser kun linjen, når I er venner og træner sammen lige nu (begge rækker peger på hinanden).
- **Slettes igen**: slår man vægten fra, skrives linjen om uden vægt med det samme. Når træningen slutter, slettes linjen, og kun en kort opsummering bliver (tid, sæt, og volumen og bedste løft kun hvis man delte), til vennen har set den. Alle rækker er væk efter højst 6 timer. Stopper man (×), logger ud eller kasserer træningen, slettes rækken med det samme.
- **Funktioner** (kun for loggede ind):
  - `together_put(card, start, share, line)`: hvert 20. sekund, mens man træner sammen, og med det samme ved start og når vægten slås til eller fra. Svarer med det, man må se af vennen.
  - `together_get(card)`: vennens side uden at sende sin egen (slutskærmen spørger, mens vennen stadig træner).
  - `together_end(card, share, summary)`: træningen er slut. Svarer med vennens opsummering, eller hvor langt vennen er (uden vægt).
  - `together_stop()`: sletter ens egen række.

I appen:

- `NET.send` kender stierne `POST /together`, `POST /together/end`, `GET /together/:id` og `DELETE /together` (Supabase-delen, `NET_PATHS`).
- **Træn sammen** åbner et ark: hvem vennen er, at øvelse, sæt og reps altid ses, og kontakten "Vis mine vægte for [navn]" (fra). **Start sammen** starter træningen.
- Øverst i træningen vælger man Dig eller vennen; man kan også trykke på navnet eller swipe sidelæns. Vennens side er kun til at se på. En hængelås betyder, at vennen holder sin vægt skjult.
- Når man afslutter, kommer "I trænede sammen" med begge kort og tallene side om side, før ens egen opsummering. Volumen og bedste løft kun, hvis begge delte vægten.
- **Uden 004 på serveren** virker appen som før: fejlen "Could not find the function" (`PGRST202`) får appen til at bruge linjen fra `members.live` (øvelse og sæt, aldrig vægt), og den husker det på telefonen (`kajzen:tog4`). Så længe man træner sammen, sender `publish_me` stadig `live: { day, start, ex, set, of, resting }` som i 0.77.

### Sådan køres den

1. Åbn projektet i Supabase, og vælg **SQL Editor** og **New query**.
2. Kopiér hele indholdet af `supabase/004_together.sql` ind, og tryk **Run**. Den skal svare **Success. No rows returned**. Filen kan køres efter `003_social.sql` og må gerne køres igen, også efter `005_speed.sql`.
3. Tjek, at den er der: kør

   ```sql
   select proname from pg_proc where proname in ('together_put', 'together_get', 'together_end', 'together_stop');
   select count(*) from public.k_together;
   ```

   Det skal give fire funktioner og tallet 0 (eller det antal, der træner sammen lige nu).
4. Kør testen: en ny query med hele `supabase/test_004.sql`. Den laver tre testkonti (`t004a`, `t004b`, `t004c` @example.invalid). A og B træner sammen, C er A's ven men træner ikke med A, og C er ikke B's ven. Den prøver, at C ikke kan læse noget, at vægten kun er der, når ejeren deler den, at den slettes, når deling slås fra, og at alt er væk efter træningen og efter 6 timer. Den sletter konti igen til sidst. Den sidste tabel skal have `ok = true` i alle rækker.
5. Åbn appen på to telefoner med to konti, der er venner. Start en træning på den ene, og tryk **Træn sammen** hos vennen på den anden (og omvendt). I Supabase under **Logs** (API-loggen) skal der komme `rpc/together_put` cirka hvert 20. sekund fra hver telefon, og `rpc/together_end`, når I afslutter.

## Hastighed (005_speed.sql)

Fra 0.80 kan serveren svare meget lettere. Filen `supabase/005_speed.sql` køres efter `003_social.sql`. Den tilføjer kun (tabeller, indeks, triggere og nye funktioner) og kan køres flere gange uden at gå i stykker. Den gamle `social()` er uændret, så telefoner med en ældre app virker som før.

Det gør filen:

- **Indeks** til de opslag, funktionerne laver: venskaber (`b`), anmodninger til dig, dueller, feedet (bruger og tid), reaktioner (bruger), ranglisterne og søgning på brugernavn.
- **Et stempel pr. medlem** (`k_changes`). Triggere flytter det, når noget, du kan se, ændrer sig: en vens kort, en anmodning, en duel, et opslag eller en reaktion. Appen sender sit sidste stempel, og er intet ændret, svarer serveren kun `{ same: true }`.
- **`publish_me` skriver kun, når noget har ændret sig.** Samme kald som før; et uændret kort rører ikke rækken (og flytter ikke vennernes stempel).
- **De globale ranglister regnes ud én gang for alle**, højst hvert 3. minut, og gemmes i `k_board_cache` og `k_board_pos`. Din egen plads regnes ud fra dit kort lige nu. Vennelisterne regnes kun ud, når appen beder om dem.
- **`social_v2(known, boards)`**: samme form som `social()`, plus `stamp` og `reacted` (vennernes reaktioner på dine egne opslag). Reaktionerne tælles i én samlet forespørgsel. Ranglisterne kommer kun med, når `boards` er sand.
- **Grænser mod spam** (tabellen `k_hits`). Overskrides en grænse, svarer serveren med fejlkoden `KZ429` og beskeden `rate_limited`, og appen viser "Rolig nu. Vent lidt, og prøv igen".
  - `friend_ask`: 30 nye anmodninger om dagen, samme person højst én gang på 10 minutter og 3 gange om dagen (og 120 kald i timen i alt).
  - `feed_react`: 6 ændringer i minuttet på samme opslag, 120 i timen i alt.
  - `duel_new`: 10 udfordringer om dagen, 3 til samme ven.
  - `search_users`: 30 søgninger i minuttet.

I appen (0.80):

- Det sidste svar gemmes på telefonen (`kajzen:social`), så venneskærmene tegnes med det samme. Det slettes, når du logger ud, og når en anden konto logger ind.
- `publish_me` sendes kun, når det, du deler, har ændret sig (eller højst hvert 10. minut). At starte eller afslutte en træning sendes med det samme.
- Ranglisterne hentes kun, mens Arena eller en rangliste er på skærmen, eller når dem på telefonen er over 5 minutter gamle.
- Synkronisering deles: kald på samme tid bliver til ét, og et kald uden handling springes over, hvis det sidste var under 15 sekunder siden. Når appen kommer frem igen, synkroniserer den kun efter 30 sekunder eller mere væk.
- Kontoens synkronisering spørger først kun om tidspunktet og henter først hele profilen, når den er ændret på en anden telefon.
- Knapper, der sender noget, er låst, mens de sender, og et øjeblik efter.
- Findes `social_v2` ikke på serveren endnu, bruger appen `social()` som før.

### Sådan køres den

1. Åbn projektet i Supabase, og vælg **SQL Editor** og **New query**.
2. Kopiér hele indholdet af `supabase/005_speed.sql` ind, og tryk **Run**. Den skal svare **Success** (den sidste linje viser en tom række fra `k_board_refresh`).
3. Tjek, at den er der: kør

   ```sql
   select proname from pg_proc where proname in ('social_v2', 'k_board_refresh', 'k_limit');
   select at from public.k_board_meta;
   ```

   Det skal give tre funktioner og ét tidspunkt.
4. Kør testen: en ny query med hele `supabase/test_005.sql`. Den laver tre testkonti (`t005a`, `t005b`, `t005c` @example.invalid), prøver grænserne og at en tredje bruger ikke kan læse de andres data, og sletter konti igen til sidst. Den sidste tabel skal have `ok = true` i alle rækker.
5. Åbn appen logget ind og gå til Venner. I Supabase under **Logs** (API-loggen) skal der nu stå `rpc/social_v2` i stedet for `rpc/social`, og `rpc/publish_me` skal kun komme, når noget har ændret sig.

