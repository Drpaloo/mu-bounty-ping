# MU bounty ping (Discord webhook)

Skript `bounty_ping.py` šalje u Discord kad aukcija bounty ugovora pređe u status won za jedan od MU-ova (Anakonde, Vukovi, Sokolovi), sa pingom role tog MU-a i linkom bitke.

## Postavljanje (korak po korak)
1. Napravi NOVI JAVNI repo (npr. `mu-bounty-ping`). Mora javni: privatni ima 2000 besplatnih minuta mesečno, a bot radi stalno.
2. U repo ide: `bounty_ping.py`, `.github/workflows/bounty-ping.yml` (iz `workflow/bounty-ping.yml`).
3. Repo Settings > Secrets and variables > Actions > New repository secret:
   - `WARERA_API_KEY` (poseban ključ samo za bota)
   - `DISCORD_WEBHOOK_URL` (Discord kanal > Edit Channel > Integrations > Webhooks)
4. Actions tab > bounty-ping > Run workflow (prvi put ručno). Posle toga se sam obnavlja svakih 10 min (red čekanja, bez rupe).

## Ograničenja (iskreno)
- Ping stiže oko 3-4 s posle isteka aukcije (igra sama prebaci u won ~2 s kasnije).
- GitHub može da zakasni ili preskoči zakazane poslove; GitHub isključuje zakazane poslove u javnom repou posle 60 dana bez aktivnosti (treba povremeno commit ili ručno pokrenuti).
- Pri prelasku između dva posla moguć je dupli ping ako je aukcija istekla u poslednjih 20 s (SEED_WINDOW_SEC).
- Ručna komanda: `python3 bounty_ping.py --send ID_AUKCIJE`.
