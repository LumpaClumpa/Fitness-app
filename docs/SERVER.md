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
- Ikke på serveren endnu: Træn sammen og notifikationer om venners træninger.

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
| Træn sammen | `POST /together { friend }` |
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

## Træn sammen (0.77)

Ingen ny tabel eller funktion. Mens du træner sammen med en ven (`state.active.together`), sender `publish_me` mere i `live`: `{ day, start, ex, set, of, resting }`. Det er øvelsens id, sættets nummer, antallet af sæt og om du holder pause. Aldrig vægte. Appen synkroniserer hvert 20. sekund, så længe I træner sammen.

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

