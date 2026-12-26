# The relay to the app (extension)

An AI program in the cloud cannot reach the app on a person's own device. Claude
on a tablet is the common case: Dataspatium is open in the browser beside it, but
nothing connects the two. With the relay, the program sends its commands to the
server, the same person's open Dataspatium fetches them, runs them under its own
rules and answers (ADR 0048).

The person decides in the app. Dataspatium asks before a new program may read
anything, asks before each change, and has a Stop. The server only carries: it
keeps the commands and answers in memory and forgets them within half an hour.

## Turning it on

The relay is off until the operator sets both of these, and nobody may use it
unless named:

```sh
DATAREGIUM_APP_RELAY_ENABLED=true
DATAREGIUM_APP_RELAY_USERS=["anna"]
```

`DATAREGIUM_CORS_ORIGINS` must name the address Dataspatium is opened from; `*`
does not open the relay. The relay needs one server process, as the Compose
files run it.

An administrator then registers the AI program as a client, confidential, with
the program's own callback address. For Claude it is
`https://claude.ai/api/mcp/auth_callback`. A program that registers itself is
never given the relay.

## Connecting Claude

1. In Claude, add a custom connector with the address
   `https://cde.example.org/app/mcp`, and the client's id and secret.
2. Sign in on the server's page and allow it.
3. In Dataspatium, sign in to the server, open *Connect an AI chat* and turn the
   relay on.

## What the program can do

| Tool | What it does |
|---|---|
| `list_commands` | What the open app can do; with `command`, one command's arguments |
| `run_reading_command` | Runs a command that only reads |
| `run_changing_command` | Runs one that can change or send something; the person approves it in the app |
| `read_run` | The answer of a command that took more than 50 seconds |
| `stop_run` | Stops a command |

A command is reading only when the app says both that it changes nothing and that
it sends nothing. No command sets an approval. An answer holds at most 150,000
characters of text and a picture of one million characters in base64.

The [AI policy](mcp.md#the-ai-policy) of a project decides what the server itself
gives to AI programs through `/mcp`. Dataspatium goes by it too, from 0.7.0: a
program that reaches the app through the relay counts as a cloud service, so data
of a project with `local`, or whose policy cannot be read, is not handed out. A
changed policy holds in the app within two minutes. An older Dataspatium does not
go by it.

## For whoever builds the app's side

The app has a sign-in of its own with the scope `app:serve`, asked for alone and
without a `resource`. Its token opens the addresses below and nothing else. The
program's token has the scope `app:control` alone, with
`resource=<public_url>/app/mcp`.

| Address | |
|---|---|
| `GET /app/1.0/allowed` | With the ordinary token: `{"allowed": true}` when the account is named |
| `POST /app/1.0/commands/catalog` | `{"commands": […], "tab": …, "take_over": …}`; answers `tab`. `409` when another tab is connected |
| `GET /app/1.0/commands/next?tab=…&wait=20` | The next command, `{"id", "name", "args", "client": {"id", "name"}}`, or `{}`. `404`: send the catalogue again. `409`: another tab took over |
| `GET /app/1.0/commands/{id}?tab=…&wait=20` | Its `state`; `cancelling` when the app should stop it |
| `POST /app/1.0/commands/{id}/result` | `{"ok", "result", "error", "tab"}`; the first answer counts |
| `POST /app/1.0/commands/{id}/cancel` | `{"tab"}` |
| `DELETE /app/1.0/commands/catalog?tab=…` | Turns it off; what waits and runs ends |

A command is handed out once. If the tab is gone for a minute while it runs, the
program is told that it is unclear whether it was done, and it is never run again.
`client.id` is the same for as long as the program stays signed in; `client.name`
is what the program calls itself. The capabilities document names the relay as
`app_relay`.
