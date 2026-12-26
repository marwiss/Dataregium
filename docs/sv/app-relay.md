# Reläet till appen (tillägg)

Ett AI-program i molnet når inte appen på en persons egen enhet. Det vanliga
fallet är Claude på en surfplatta: Dataspatium är öppet i webbläsaren bredvid, men
inget förbinder de två. Med reläet skickar programmet sina kommandon till
servern, samma persons öppna Dataspatium hämtar dem, kör dem efter sina egna
regler och svarar (ADR 0048).

Personen bestämmer i appen. Dataspatium frågar innan ett nytt program får läsa
något, frågar före varje ändring och har ett Stopp. Servern bär bara fram:
kommandon och svar ligger i minnet och glöms inom en halvtimme.

## Att slå på det

Reläet är av tills den som driver servern sätter båda de här, och ingen får
använda det utan att vara nämnd:

```sh
DATAREGIUM_APP_RELAY_ENABLED=true
DATAREGIUM_APP_RELAY_USERS=["anna"]
```

`DATAREGIUM_CORS_ORIGINS` måste nämna adressen som Dataspatium öppnas från; `*`
öppnar inte reläet. Reläet kräver en enda serverprocess, som Compose-filerna
kör den.

En administratör registrerar sedan AI-programmet som klient, med hemlighet och
programmets egen återvändsadress. För Claude är den
`https://claude.ai/api/mcp/auth_callback`. Ett program som registrerar sig självt
får aldrig reläet.

## Ansluta Claude

1. Lägg till en egen anslutning i Claude med adressen
   `https://cde.example.org/app/mcp` och klientens id och hemlighet.
2. Logga in på serverns sida och tillåt det.
3. Logga in på servern i Dataspatium, öppna *Koppla en AI-chatt* och slå på
   reläet.

## Vad programmet kan göra

| Verktyg | Vad det gör |
|---|---|
| `list_commands` | Vad den öppna appen kan göra; med `command` ett kommandos argument |
| `run_reading_command` | Kör ett kommando som bara läser |
| `run_changing_command` | Kör ett som kan ändra eller skicka något; personen godkänner det i appen |
| `read_run` | Svaret på ett kommando som tog mer än 50 sekunder |
| `stop_run` | Stoppar ett kommando |

Ett kommando är läsande bara när appen säger både att det inte ändrar något och
att det inte skickar något. Inget kommando sätter ett godkännande. Ett svar rymmer
högst 150 000 tecken text och en bild på en miljon tecken i base64.

Ett projekts [AI-policy](mcp.md#ai-policyn) avgör vad servern själv ger AI-program
genom `/mcp`. Dataspatium följer den också, från 0.7.0: ett program som når appen
genom reläet räknas som ett moln, så data från ett projekt med `local`, eller vars
policy inte kan läsas, lämnas inte ut. En ändrad policy gäller i appen inom två
minuter. En äldre Dataspatium följer den inte.

## För den som bygger appens sida

Appen har en egen inloggning med scopet `app:serve`, som begärs ensamt och utan
`resource`. Dess token öppnar adresserna nedan och inget annat. Programmets token
har scopet `app:control` ensamt, med `resource=<public_url>/app/mcp`.

| Adress | |
|---|---|
| `GET /app/1.0/allowed` | Med den vanliga token: `{"allowed": true}` när kontot är nämnt |
| `POST /app/1.0/commands/catalog` | `{"commands": […], "tab": …, "take_over": …}`; svarar `tab`. `409` när en annan flik är ansluten |
| `GET /app/1.0/commands/next?tab=…&wait=20` | Nästa kommando, `{"id", "name", "args", "client": {"id", "name"}}`, eller `{}`. `404`: skicka katalogen igen. `409`: en annan flik tog över |
| `GET /app/1.0/commands/{id}?tab=…&wait=20` | Dess `state`; `cancelling` när appen ska stoppa det |
| `POST /app/1.0/commands/{id}/result` | `{"ok", "result", "error", "tab"}`; det första svaret gäller |
| `POST /app/1.0/commands/{id}/cancel` | `{"tab"}` |
| `DELETE /app/1.0/commands/catalog?tab=…` | Slår av det; det som väntar och körs avslutas |

Ett kommando delas ut en gång. Är fliken borta i en minut medan det körs får
programmet veta att det är oklart om det blev gjort, och det körs aldrig igen.
`client.id` är detsamma så länge programmet är inloggat; `client.name` är vad
programmet kallar sig. Kapabilitetsdokumentet nämner reläet som `app_relay`.
