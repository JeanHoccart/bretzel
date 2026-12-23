# Putting it online

A Bretzel app is a standard Python web app (ASGI). Anything that runs
FastAPI runs it: a small virtual machine, a server at work, a container.
This page goes from your laptop to an address your colleagues can open.

## The command

```
python -m pip install "bretzel[css]"
uvicorn main:app --host 0.0.0.0 --port 8000 --timeout-graceful-shutdown 5
```

- Started with `uvicorn` rather than `bretzel dev`, the app runs in
  production mode: error details stay out of the page, and the CSS is
  compiled once at startup. `bretzel[css]` installs the compiler.
- `--timeout-graceful-shutdown 5` matters: every open page keeps a stream
  open for live updates, and without a limit a restart waits for all of
  them to close.

## The secret key

The key signs sessions and clicks. On its first start the app writes one
to `.bretzel/secret_key`, next to where it runs, and reuses it after. Keep
that folder when you redeploy, and keep it out of git. If you'd rather
manage it yourself, set `BRETZEL_SECRET_KEY`:

```
python -c "import secrets; print(secrets.token_hex(32))"
```

Changing the key signs everyone out.

## HTTPS and a proxy

Put the app behind the web server you already use (nginx, Caddy, IIS,
Traefik) and let it handle HTTPS. Tell uvicorn to trust the proxy's
headers, so the app knows the page was served over HTTPS:

```
uvicorn main:app --port 8000 --forwarded-allow-ips 127.0.0.1 --timeout-graceful-shutdown 5
```

Use the proxy's address instead of `127.0.0.1` if it runs on another
machine. The proxy must not hold back the stream of live updates. Bretzel
sends `X-Accel-Buffering: no`, which nginx follows; with another proxy,
look for its buffering setting.

## Keeping it running

On Linux, a systemd service restarts the app when it stops and when the
machine reboots:

```
[Unit]
Description=Equipment tracker
After=network.target

[Service]
WorkingDirectory=/srv/loans
ExecStart=/srv/loans/.venv/bin/uvicorn loans:app --port 8000 --forwarded-allow-ips 127.0.0.1 --timeout-graceful-shutdown 5
Restart=always
User=loans

[Install]
WantedBy=multi-user.target
```

In a container, the same `uvicorn` line is the `CMD`. Put `.bretzel/`
and your database on a volume, so they survive a new image.

## Keeping state across restarts

Out of the box, Bretzel keeps its state in memory. A restart empties every
`SessionState`, `UserState` and `AppState`. People stay signed in, since
their cookie is signed with your key, but the list of sign-outs is lost
too: a cookie copied before someone signed out works again. To keep all of
it, give the app a file:

```python
from bretzel import Bretzel

app = Bretzel(title="Equipment", state_url="sqlite:///state.db")
```

## More than one process

One process serves a team without trouble, since slow work runs on
threads. If you need several, they have to share their state, so Bretzel
asks for Redis:

```python
from bretzel import Bretzel

app = Bretzel(title="Equipment", workers=4, state_url="redis://localhost:6379/0")
```

Then start uvicorn with the same `--workers 4`. Install the Redis client
with `python -m pip install "bretzel[redis]"`. Bretzel refuses `workers`
above 1 without Redis, because each process would otherwise keep its own
sessions.

## Before you open it to others

- Run `bretzel check .` and `bretzel probe main:app` once more. See
  [Testing](/testing).
- Back up your database and `.bretzel/`.
- Add [sign-in](/auth) if the app shouldn't be open to everyone who can
  reach the address.
